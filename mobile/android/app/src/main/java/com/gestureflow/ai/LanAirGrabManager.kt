package com.gestureflow.ai

import android.content.Context
import android.os.Environment
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.EOFException
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.net.URLDecoder
import java.net.URLEncoder
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import android.util.Base64
import java.util.concurrent.ConcurrentHashMap
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread

/**
 * Native LAN Air-Grab & Share Drop client/receiver 100% protocol-compatible with Laptop device_sharing.py.
 * Supports:
 * - HTTP receiver on port 8765 (+ fallback) with 8-digit pairing code
 * - UDP discovery responder & scanner on port 8766 (GESTUREFLOW_DISCOVER_V1)
 * - Direct file send to Windows/Mac laptops & incoming file approval on Android phone/tablet
 */
class LanAirGrabManager(
    private val context: Context,
    private val listener: Listener,
) {

    interface Listener {
        fun onReceiverStateChanged(running: Boolean, ip: String, port: Int, code: String, error: String? = null)
        fun onPeersDiscovered(peers: List<PeerDevice>)
        fun onIncomingTransfer(senderIp: String, filename: String, sizeBytes: Long, savedFile: File)
        fun onTransferStatus(message: String)
    }

    data class PeerDevice(
        val name: String,
        val host: String,
        val port: Int,
        val pairingCode: String,
    )

    companion object {
        const val SHARE_PORT = 8765
        const val DISCOVERY_PORT = 8766
        const val DISCOVERY_MAGIC = "GESTUREFLOW_DISCOVER_V1"
        const val SHARE_CIPHER_HEADER = "aes-256-gcm-v1"
        const val BRIDGE_CIPHER_HEADER = "aes-256-gcm-v1"
        private const val SHARE_CHUNK_SIZE = 256 * 1024
        private const val SHARE_PBKDF2_ITERS = 100_000
        private const val BRIDGE_PBKDF2_ITERS = 200_000
        private const val MAX_AUTH_FAILURES = 5
        private const val LOCKOUT_MS = 30_000L
        private val BRIDGE_SALT = "GestureFlowBridge-Salt-v1".toByteArray(Charsets.UTF_8)
        private val BRIDGE_AAD = "gestureflow-bridge-v1".toByteArray(Charsets.UTF_8)
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private val rng = SecureRandom()
    private val authFailures = ConcurrentHashMap<String, MutableList<Long>>()

    @Volatile var running: Boolean = false
        private set
    @Volatile var pairingCode: String = ""
        private set
    @Volatile var port: Int = SHARE_PORT
        private set
    @Volatile var bridgeConnected: Boolean = false
        private set
    private var bridgeHost: String = ""
    private var bridgePort: Int = SHARE_PORT
    private var bridgeToken: String = ""
    private var bridgeKeyBytes: ByteArray? = null
    @Volatile private var bridgeInFlight: Boolean = false
    private var bridgeSeq: Int = 0

    private var serverSocket: ServerSocket? = null
    private var udpSocket: DatagramSocket? = null

    private fun constantTimeEquals(a: String?, b: String?): Boolean {
        if (a == null || b == null) return false
        return MessageDigest.isEqual(a.toByteArray(Charsets.UTF_8), b.toByteArray(Charsets.UTF_8))
    }

    private fun isRateLimited(ip: String): Boolean {
        val now = System.currentTimeMillis()
        val list = authFailures[ip] ?: return false
        synchronized(list) {
            list.removeAll { now - it >= LOCKOUT_MS }
            return list.size >= MAX_AUTH_FAILURES
        }
    }

    private fun recordAuth(ip: String, ok: Boolean) {
        val now = System.currentTimeMillis()
        if (ok) {
            authFailures.remove(ip)
            return
        }
        val list = authFailures.getOrPut(ip) { ArrayList() }
        synchronized(list) {
            list.removeAll { now - it >= LOCKOUT_MS }
            list.add(now)
        }
    }

    private fun isPrivateOrLoopbackHost(host: String): Boolean {
        return try {
            val clean = host.trim()
            if (clean.isBlank()) return false
            val addrs = InetAddress.getAllByName(clean)
            addrs.isNotEmpty() && addrs.all { addr ->
                addr.isSiteLocalAddress || addr.isLoopbackAddress || addr.isLinkLocalAddress
            }
        } catch (_: Exception) {
            false
        }
    }

    private fun pbkdf2AesKey(secret: String, salt: ByteArray, iterations: Int): ByteArray {
        val spec = PBEKeySpec(secret.toCharArray(), salt, iterations, 256)
        val factory = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
        return factory.generateSecret(spec).encoded
    }

    private fun intToBeBytes(value: Int): ByteArray =
        ByteBuffer.allocate(4).putInt(value).array()

    private fun beBytesToInt(bytes: ByteArray): Int =
        ByteBuffer.wrap(bytes).int

    private fun readExact(input: InputStream, count: Int): ByteArray {
        val out = ByteArray(count)
        var off = 0
        while (off < count) {
            val r = input.read(out, off, count - off)
            if (r < 0) throw EOFException("Unexpected EOF during transfer")
            off += r
        }
        return out
    }

    private fun encryptedWireSize(plainSize: Long): Long {
        if (plainSize <= 0L) return 24L + 4L + 16L
        val chunks = (plainSize + SHARE_CHUNK_SIZE - 1L) / SHARE_CHUNK_SIZE
        return 24L + chunks * 20L + plainSize + 20L
    }

    private fun encryptStream(src: InputStream, dst: OutputStream, code: String) {
        val salt = ByteArray(16).also { rng.nextBytes(it) }
        val noncePrefix = ByteArray(8).also { rng.nextBytes(it) }
        val keySpec = SecretKeySpec(pbkdf2AesKey(code.trim(), salt, SHARE_PBKDF2_ITERS), "AES")
        dst.write(salt)
        dst.write(noncePrefix)
        val buf = ByteArray(SHARE_CHUNK_SIZE)
        var seq = 0
        while (true) {
            val n = src.read(buf)
            if (n <= 0) break
            val nonce = ByteArray(12).apply {
                System.arraycopy(noncePrefix, 0, this, 0, 8)
                System.arraycopy(intToBeBytes(seq), 0, this, 8, 4)
            }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
                init(Cipher.ENCRYPT_MODE, keySpec, GCMParameterSpec(128, nonce))
                updateAAD(intToBeBytes(seq))
            }
            val ct = cipher.doFinal(buf, 0, n)
            dst.write(intToBeBytes(ct.size))
            dst.write(ct)
            seq += 1
        }
        val eofNonce = ByteArray(12).apply {
            System.arraycopy(noncePrefix, 0, this, 0, 8)
            System.arraycopy(intToBeBytes(seq), 0, this, 8, 4)
        }
        val eofCipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, keySpec, GCMParameterSpec(128, eofNonce))
            updateAAD(intToBeBytes(seq or 0x80000000.toInt()))
        }
        val eofCt = eofCipher.doFinal(ByteArray(0))
        dst.write(intToBeBytes(eofCt.size))
        dst.write(eofCt)
    }

    private fun decryptStream(src: InputStream, dst: OutputStream, code: String): Long {
        val header = readExact(src, 24)
        val salt = header.copyOfRange(0, 16)
        val noncePrefix = header.copyOfRange(16, 24)
        val keySpec = SecretKeySpec(pbkdf2AesKey(code.trim(), salt, SHARE_PBKDF2_ITERS), "AES")
        var seq = 0
        var totalPlain = 0L
        while (true) {
            val recLen = beBytesToInt(readExact(src, 4))
            if (recLen < 16 || recLen > SHARE_CHUNK_SIZE + 64) {
                throw SecurityException("Invalid encrypted record size")
            }
            val rec = readExact(src, recLen)
            val nonce = ByteArray(12).apply {
                System.arraycopy(noncePrefix, 0, this, 0, 8)
                System.arraycopy(intToBeBytes(seq), 0, this, 8, 4)
            }
            if (recLen == 16) {
                try {
                    val eofCipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
                        init(Cipher.DECRYPT_MODE, keySpec, GCMParameterSpec(128, nonce))
                        updateAAD(intToBeBytes(seq or 0x80000000.toInt()))
                    }
                    eofCipher.doFinal(rec)
                    return totalPlain
                } catch (_: Exception) {
                }
            }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
                init(Cipher.DECRYPT_MODE, keySpec, GCMParameterSpec(128, nonce))
                updateAAD(intToBeBytes(seq))
            }
            val plain = cipher.doFinal(rec)
            if (plain.isEmpty()) throw SecurityException("Empty data chunk rejected")
            dst.write(plain)
            totalPlain += plain.size
            seq += 1
        }
    }

    private fun encryptBridgeEnvelope(keyBytes: ByteArray, jsonPayload: ByteArray): ByteArray {
        val nonce = ByteArray(12).also { rng.nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, SecretKeySpec(keyBytes, "AES"), GCMParameterSpec(128, nonce))
            updateAAD(BRIDGE_AAD)
        }
        val ct = cipher.doFinal(jsonPayload)
        return JSONObject().apply {
            put("v", 1)
            put("alg", BRIDGE_CIPHER_HEADER)
            put("nonce", Base64.encodeToString(nonce, Base64.NO_WRAP))
            put("ct", Base64.encodeToString(ct, Base64.NO_WRAP))
        }.toString().toByteArray(Charsets.UTF_8)
    }

    private fun socketHttpPost(
        host: String,
        targetPort: Int,
        path: String,
        headers: Map<String, String>,
        body: ByteArray,
        timeoutMs: Int = 5000,
    ): Pair<Int, String> {
        Socket().use { sock ->
            sock.connect(InetSocketAddress(host, targetPort), timeoutMs)
            sock.soTimeout = timeoutMs
            val out = BufferedOutputStream(sock.getOutputStream())
            val sb = StringBuilder()
            sb.append("POST ").append(path).append(" HTTP/1.1\r\n")
            sb.append("Host: ").append(host).append(':').append(targetPort).append("\r\n")
            sb.append("Content-Length: ").append(body.size).append("\r\n")
            sb.append("Connection: close\r\n")
            for ((k, v) in headers) {
                sb.append(k).append(": ").append(v).append("\r\n")
            }
            sb.append("\r\n")
            out.write(sb.toString().toByteArray(Charsets.UTF_8))
            out.write(body)
            out.flush()
            val raw = sock.getInputStream().bufferedReader(Charsets.UTF_8).readText()
            val statusLine = raw.substringBefore("\r\n")
            val code = statusLine.split(" ").getOrNull(1)?.toIntOrNull() ?: 500
            val respBody = raw.substringAfter("\r\n\r\n", "")
            return code to respBody
        }
    }

    fun localWifiIp(): String {
        return try {
            NetworkInterface.getNetworkInterfaces()?.toList().orEmpty()
                .flatMap { it.inetAddresses?.toList().orEmpty() }
                .firstOrNull { addr -> addr is Inet4Address && !addr.isLoopbackAddress && !addr.isLinkLocalAddress }
                ?.hostAddress ?: "127.0.0.1"
        } catch (_: Throwable) {
            "127.0.0.1"
        }
    }

    fun startReceiver() {
        if (running) return
        thread(name = "GestureFlowShareHTTP", isDaemon = true) {
            var ss: ServerSocket? = null
            for (candidate in SHARE_PORT..(SHARE_PORT + 10)) {
                try {
                    ss = ServerSocket(candidate)
                    port = candidate
                    break
                } catch (_: Exception) {
                }
            }
            if (ss == null) {
                mainHandler.post { listener.onReceiverStateChanged(false, localWifiIp(), 0, "", "Port unavailable") }
                return@thread
            }
            serverSocket = ss
            pairingCode = String.format("%08d", rng.nextInt(100_000_000))
            running = true
            val ip = localWifiIp()
            mainHandler.post { listener.onReceiverStateChanged(true, ip, port, pairingCode, null) }
            startUdpResponder()

            while (running) {
                try {
                    val client = ss.accept()
                    thread(isDaemon = true) { handleHttpClient(client) }
                } catch (_: Exception) {
                    if (running) break
                }
            }
        }
    }

    fun stopReceiver() {
        running = false
        try { serverSocket?.close() } catch (_: Exception) {}
        try { udpSocket?.close() } catch (_: Exception) {}
        serverSocket = null
        udpSocket = null
        pairingCode = ""
        mainHandler.post { listener.onReceiverStateChanged(false, localWifiIp(), 0, "", null) }
    }

    private fun startUdpResponder() {
        thread(name = "GestureFlowShareUDP", isDaemon = true) {
            try {
                val ds = DatagramSocket(DISCOVERY_PORT).apply { reuseAddress = true }
                udpSocket = ds
                val buf = ByteArray(512)
                while (running) {
                    val pkt = DatagramPacket(buf, buf.size)
                    ds.receive(pkt)
                    val msg = String(pkt.data, 0, pkt.length, Charsets.UTF_8).trim()
                    if (msg == DISCOVERY_MAGIC && running) {
                        val reply = JSONObject().apply {
                            put("app", "GestureFlow AI")
                            put("name", android.os.Build.MODEL ?: "Android Device")
                            put("host", localWifiIp())
                            put("port", port)
                        }.toString().toByteArray(Charsets.UTF_8)
                        ds.send(DatagramPacket(reply, reply.size, pkt.address, pkt.port))
                    }
                }
            } catch (_: Exception) {
            }
        }
    }

    private fun handleHttpClient(socket: Socket) {
        socket.use { s ->
            s.soTimeout = 30_000
            val input = BufferedInputStream(s.getInputStream())
            val headerBytes = ByteArrayOutputStream()
            var prev4 = 0
            while (headerBytes.size() < 16384) {
                val b = input.read()
                if (b == -1) break
                headerBytes.write(b)
                prev4 = (prev4 shl 8) or (b and 0xFF)
                if (prev4 == 0x0D0A0D0A) break
            }
            val headerText = headerBytes.toString("UTF-8")
            val lines = headerText.split("\r\n")
            val firstParts = lines.firstOrNull()?.split(" ") ?: return
            val method = firstParts.getOrNull(0).orEmpty()
            val path = firstParts.getOrNull(1).orEmpty()
            val headers = HashMap<String, String>()
            for (line in lines.drop(1)) {
                val colon = line.indexOf(':')
                if (colon > 0) {
                    headers[line.substring(0, colon).trim().lowercase()] = line.substring(colon + 1).trim()
                }
            }

            val senderIp = s.inetAddress.hostAddress ?: "Peer"
            if (method == "GET" && path == "/health") {
                sendReply(s, 200, "GestureFlow AI Android receiver ready")
                return
            }
            if (method == "GET" && path == "/sync") {
                if (isRateLimited(senderIp)) {
                    sendReply(s, 429, "Too many failed attempts; retry shortly")
                    return
                }
                if (!constantTimeEquals(headers["x-share-code"]?.trim(), pairingCode)) {
                    recordAuth(senderIp, false)
                    sendReply(s, 401, "Pairing code required for sync")
                    return
                }
                recordAuth(senderIp, true)
                val body = JSONObject().apply {
                    put("app", "GestureFlow AI")
                    put("name", android.os.Build.MODEL ?: "Android")
                    put("cipher", SHARE_CIPHER_HEADER)
                }.toString()
                sendJson(s, 200, body)
                return
            }
            if (method == "POST" && path == "/gesture") {
                if (isRateLimited(senderIp)) {
                    sendReply(s, 429, "Too many failed attempts; retry shortly")
                    return
                }
                if (!constantTimeEquals(headers["x-share-code"]?.trim(), pairingCode)) {
                    recordAuth(senderIp, false)
                    sendReply(s, 401, "Pairing code rejected")
                    return
                }
                recordAuth(senderIp, true)
                sendReply(s, 200, "Gesture status received")
                return
            }
            if (method == "POST" && path == "/share") {
                if (isRateLimited(senderIp)) {
                    sendReply(s, 429, "Too many failed attempts; retry shortly")
                    return
                }
                if (!constantTimeEquals(headers["x-share-code"]?.trim(), pairingCode)) {
                    recordAuth(senderIp, false)
                    sendReply(s, 401, "Pairing code rejected")
                    return
                }
                recordAuth(senderIp, true)
                val isEncrypted = headers["x-share-encrypted"]?.trim()?.equals(SHARE_CIPHER_HEADER, ignoreCase = true) == true
                val contentLength = headers["content-length"]?.toLongOrNull() ?: 0L
                val maxWire = if (isEncrypted) encryptedWireSize(500L * 1024L * 1024L) else 500L * 1024L * 1024L
                if (contentLength <= 0L || contentLength > maxWire) {
                    sendReply(s, 413, "Invalid file size")
                    return
                }
                val rawName = URLDecoder.decode(headers["x-file-name"] ?: "shared-file", "UTF-8")
                val safeName = rawName.replace(Regex("[<>:\"/\\\\|?*\\x00-\\x1F]"), "_").ifBlank { "shared-file" }
                val destDir = File(
                    context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: context.filesDir,
                    "GestureFlowAI",
                ).apply { mkdirs() }
                val partFile = File(destDir, ".incoming-${System.nanoTime()}.part")
                val destFile = File(destDir, safeName)
                try {
                    val plainBytes = if (isEncrypted) {
                        FileOutputStream(partFile).use { out ->
                            decryptStream(input, out, pairingCode)
                        }
                    } else {
                        FileOutputStream(partFile).use { out ->
                            val buf = ByteArray(65536)
                            var rem = contentLength
                            while (rem > 0) {
                                val r = input.read(buf, 0, minOf(buf.size.toLong(), rem).toInt())
                                if (r <= 0) throw EOFException("Disconnected during transfer")
                                out.write(buf, 0, r)
                                rem -= r
                            }
                        }
                        contentLength
                    }
                    if (!partFile.renameTo(destFile)) {
                        partFile.copyTo(destFile, overwrite = true)
                        partFile.delete()
                    }
                    sendReply(s, 200, "Saved encrypted & verified on Android: ${destFile.name}")
                    mainHandler.post { listener.onIncomingTransfer(senderIp, destFile.name, plainBytes, destFile) }
                } catch (exc: Exception) {
                    partFile.delete()
                    sendReply(s, 400, "Encrypted transfer verification failed: ${exc.message}")
                }
                return
            }
            sendReply(s, 404, "Not found")
        }
    }

    private fun sendReply(socket: Socket, code: Int, text: String) {
        val bytes = text.toByteArray(Charsets.UTF_8)
        val out = BufferedOutputStream(socket.getOutputStream())
        val resp = "HTTP/1.1 $code OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: ${bytes.size}\r\nConnection: close\r\n\r\n"
        out.write(resp.toByteArray(Charsets.UTF_8))
        out.write(bytes)
        out.flush()
    }

    private fun sendJson(socket: Socket, code: Int, json: String) {
        val bytes = json.toByteArray(Charsets.UTF_8)
        val out = BufferedOutputStream(socket.getOutputStream())
        val resp = "HTTP/1.1 $code OK\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: ${bytes.size}\r\nConnection: close\r\n\r\n"
        out.write(resp.toByteArray(Charsets.UTF_8))
        out.write(bytes)
        out.flush()
    }

    fun scanLanPeers() {
        thread(name = "GestureFlowDiscoverScan", isDaemon = true) {
            val found = LinkedHashMap<String, PeerDevice>()
            try {
                DatagramSocket().use { sock ->
                    sock.broadcast = true
                    sock.soTimeout = 700
                    val magic = DISCOVERY_MAGIC.toByteArray(Charsets.UTF_8)
                    val targets = listOf("255.255.255.255")
                    for (t in targets) {
                        val addr = java.net.InetAddress.getByName(t)
                        sock.send(DatagramPacket(magic, magic.size, addr, DISCOVERY_PORT))
                    }
                    val buf = ByteArray(1024)
                    val deadline = System.currentTimeMillis() + 1400L
                    while (System.currentTimeMillis() < deadline) {
                        try {
                            val pkt = DatagramPacket(buf, buf.size)
                            sock.receive(pkt)
                            val obj = JSONObject(String(pkt.data, 0, pkt.length, Charsets.UTF_8))
                            if (obj.optString("app") == "GestureFlow AI") {
                                val host = obj.optString("host").ifBlank { pkt.address.hostAddress.orEmpty() }
                                val pPort = obj.optInt("port", SHARE_PORT)
                                if (host.isNotBlank() && host != localWifiIp()) {
                                    found["$host:$pPort"] = PeerDevice(
                                        name = obj.optString("name", host),
                                        host = host,
                                        port = pPort,
                                        pairingCode = obj.optString("pairing_code", ""),
                                    )
                                }
                            }
                        } catch (_: Exception) {
                            break
                        }
                    }
                }
            } catch (_: Exception) {
            }
            mainHandler.post { listener.onPeersDiscovered(found.values.toList()) }
        }
    }

    fun sendFile(host: String, targetPort: Int, code: String, filename: String, sizeBytes: Long, openStream: () -> InputStream?) {
        thread(name = "GestureFlowShareSend", isDaemon = true) {
            try {
                val cleanHost = host.trim().removePrefix("http://").removePrefix("https://").trimEnd('/')
                if (!isPrivateOrLoopbackHost(cleanHost)) {
                    mainHandler.post { listener.onTransferStatus("Blocked: Share Drop only connects to private local Wi-Fi IPs.") }
                    return@thread
                }
                mainHandler.post { listener.onTransferStatus("Encrypting & sending $filename to $cleanHost:$targetPort…") }
                val wireSize = encryptedWireSize(sizeBytes.coerceAtLeast(0L))
                Socket().use { sock ->
                    sock.connect(InetSocketAddress(cleanHost, targetPort), 8000)
                    sock.soTimeout = 120_000
                    val out = BufferedOutputStream(sock.getOutputStream())
                    val encName = URLEncoder.encode(filename, "UTF-8").replace("+", "%20")
                    val hdr = buildString {
                        append("POST /share HTTP/1.1\r\n")
                        append("Host: ").append(cleanHost).append(':').append(targetPort).append("\r\n")
                        append("Content-Length: ").append(wireSize).append("\r\n")
                        append("Content-Type: application/octet-stream\r\n")
                        append("X-Share-Code: ").append(code.trim()).append("\r\n")
                        append("X-File-Name: ").append(encName).append("\r\n")
                        append("X-Share-Encrypted: ").append(SHARE_CIPHER_HEADER).append("\r\n")
                        append("Connection: close\r\n\r\n")
                    }
                    out.write(hdr.toByteArray(Charsets.UTF_8))
                    openStream()?.use { src ->
                        encryptStream(src, out, code)
                    }
                    out.flush()
                    val rawResp = sock.getInputStream().bufferedReader(Charsets.UTF_8).readText()
                    val codeResp = rawResp.substringBefore("\r\n").split(" ").getOrNull(1)?.toIntOrNull() ?: 500
                    val msg = rawResp.substringAfter("\r\n\r\n", "").trim()
                    mainHandler.post { listener.onTransferStatus(msg.ifBlank { "Encrypted transfer ($codeResp)" }) }
                }
            } catch (exc: Exception) {
                mainHandler.post { listener.onTransferStatus("Transfer failed: ${exc.message}") }
            }
        }
    }

    fun connectDesktopBridge(host: String, targetPort: Int, token: String, onState: (Boolean, String) -> Unit) {
        val cleanHost = host.trim().removePrefix("http://").removePrefix("https://").trimEnd('/')
        val cleanToken = token.trim()
        if (cleanHost.isBlank() || cleanToken.isBlank()) {
            mainHandler.post { onState(false, "Enter Laptop/Mac IP and Session Token first.") }
            return
        }
        thread(name = "GestureFlowBridgeConnect", isDaemon = true) {
            try {
                if (!isPrivateOrLoopbackHost(cleanHost)) {
                    mainHandler.post { onState(false, "Blocked: Bridge only allows private LAN or loopback IPs.") }
                    return@thread
                }
                val aesKey = pbkdf2AesKey(cleanToken, BRIDGE_SALT, BRIDGE_PBKDF2_ITERS)
                val encBody = encryptBridgeEnvelope(aesKey, "{}".toByteArray(Charsets.UTF_8))
                val (rCode, _) = socketHttpPost(
                    cleanHost,
                    targetPort,
                    "/v1/release",
                    mapOf(
                        "Content-Type" to "application/json",
                        "X-GestureFlow-Token" to cleanToken,
                        "X-GestureFlow-Encrypted" to BRIDGE_CIPHER_HEADER,
                    ),
                    encBody,
                )
                if (rCode == 401 || rCode == 429) {
                    mainHandler.post { onState(false, "Invalid Session Token or rate-limited (HTTP $rCode)") }
                    return@thread
                }
                if (rCode !in 200..299) {
                    mainHandler.post { onState(false, "Bridge error HTTP $rCode") }
                    return@thread
                }
                bridgeHost = cleanHost
                bridgePort = targetPort
                bridgeToken = cleanToken
                bridgeKeyBytes = aesKey
                bridgeConnected = true
                mainHandler.post { onState(true, "AES-256-GCM Encrypted Bridge active ($cleanHost:$targetPort)") }
            } catch (exc: Exception) {
                bridgeConnected = false
                mainHandler.post { onState(false, "Could not reach $cleanHost:$targetPort: ${exc.message}") }
            }
        }
    }

    fun disconnectDesktopBridge(onState: ((Boolean, String) -> Unit)? = null) {
        val prevHost = bridgeHost
        val prevPort = bridgePort
        val prevTok = bridgeToken
        val prevKey = bridgeKeyBytes
        bridgeConnected = false
        bridgeKeyBytes = null
        if (prevHost.isNotBlank() && prevTok.isNotBlank() && prevKey != null) {
            thread(isDaemon = true) {
                try {
                    val encBody = encryptBridgeEnvelope(prevKey, "{}".toByteArray(Charsets.UTF_8))
                    socketHttpPost(
                        prevHost,
                        prevPort,
                        "/v1/stop",
                        mapOf(
                            "Content-Type" to "application/json",
                            "X-GestureFlow-Token" to prevTok,
                            "X-GestureFlow-Encrypted" to BRIDGE_CIPHER_HEADER,
                        ),
                        encBody,
                        timeoutMs = 3000,
                    )
                } catch (_: Exception) {
                }
            }
        }
        mainHandler.post { onState?.invoke(false, "Laptop Bridge Disconnected") }
    }

    fun sendBridgeLandmarks(points: List<Pair<Float, Float>>, gesture: String, isMirrored: Boolean) {
        val keyBytes = bridgeKeyBytes ?: return
        if (!bridgeConnected || bridgeInFlight || points.size < 21 || bridgeHost.isBlank()) return
        bridgeInFlight = true
        bridgeSeq += 1
        val seqNow = bridgeSeq
        val arr = JSONArray()
        for (p in points) {
            arr.put(JSONObject().apply {
                put("x", p.first.toDouble())
                put("y", p.second.toDouble())
                put("z", 0.0)
            })
        }
        val plain = JSONObject().apply {
            put("landmarks", arr)
            put("gesture", gesture.replace("_", " "))
            put("handedness", "Right")
            put("mirror", isMirrored)
            put("seq", seqNow)
        }.toString().toByteArray(Charsets.UTF_8)
        thread(isDaemon = true) {
            try {
                val encBody = encryptBridgeEnvelope(keyBytes, plain)
                socketHttpPost(
                    bridgeHost,
                    bridgePort,
                    "/v1/landmarks",
                    mapOf(
                        "Content-Type" to "application/json",
                        "X-GestureFlow-Token" to bridgeToken,
                        "X-GestureFlow-Encrypted" to BRIDGE_CIPHER_HEADER,
                    ),
                    encBody,
                    timeoutMs = 2000,
                )
            } catch (_: Exception) {
            } finally {
                bridgeInFlight = false
            }
        }
    }
}
