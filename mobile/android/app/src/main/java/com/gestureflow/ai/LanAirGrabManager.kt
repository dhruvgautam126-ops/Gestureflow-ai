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
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import java.net.URLDecoder
import java.net.URLEncoder
import java.security.SecureRandom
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
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private val rng = SecureRandom()

    @Volatile var running: Boolean = false
        private set
    @Volatile var pairingCode: String = ""
        private set
    @Volatile var port: Int = SHARE_PORT
        private set
    @Volatile var bridgeConnected: Boolean = false
        private set
    private var bridgeBaseUrl: String = ""
    private var bridgeToken: String = ""
    @Volatile private var bridgeInFlight: Boolean = false
    private var bridgeSeq: Int = 0

    private var serverSocket: ServerSocket? = null
    private var udpSocket: DatagramSocket? = null

    fun localWifiIp(): String {
        return try {
            NetworkInterface.getNetworkInterfaces().toList().flatMap { it.inetAddresses.toList() }
                .firstOrNull { addr -> addr is Inet4Address && !addr.isLoopbackAddress && !addr.isLinkLocalAddress }
                ?.hostAddress ?: "127.0.0.1"
        } catch (_: Exception) {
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
                            put("pairing_code", pairingCode)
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

            if (method == "GET" && path == "/health") {
                sendReply(s, 200, "GestureFlow AI Android receiver ready")
                return
            }
            if (method == "GET" && path == "/sync") {
                val body = JSONObject().apply {
                    put("app", "GestureFlow AI")
                    put("name", android.os.Build.MODEL ?: "Android")
                    put("pairing_code", pairingCode)
                }.toString()
                sendJson(s, 200, body)
                return
            }
            if (method == "POST" && path == "/gesture") {
                if (headers["x-share-code"] != pairingCode) {
                    sendReply(s, 401, "Pairing code rejected")
                    return
                }
                sendReply(s, 200, "Gesture status received")
                return
            }
            if (method == "POST" && path == "/share") {
                if (headers["x-share-code"] != pairingCode) {
                    sendReply(s, 401, "Pairing code rejected")
                    return
                }
                val contentLength = headers["content-length"]?.toLongOrNull() ?: 0L
                if (contentLength <= 0L || contentLength > 500L * 1024L * 1024L) {
                    sendReply(s, 413, "Invalid file size")
                    return
                }
                val rawName = URLDecoder.decode(headers["x-file-name"] ?: "shared-file", "UTF-8")
                val safeName = rawName.replace(Regex("[<>:\"/\\\\|?*\\x00-\\x1F]"), "_").ifBlank { "shared-file" }
                val destDir = File(
                    context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: context.filesDir,
                    "GestureFlowAI",
                ).apply { mkdirs() }
                val destFile = File(destDir, safeName)
                FileOutputStream(destFile).use { out ->
                    val buf = ByteArray(65536)
                    var rem = contentLength
                    while (rem > 0) {
                        val r = input.read(buf, 0, minOf(buf.size.toLong(), rem).toInt())
                        if (r <= 0) break
                        out.write(buf, 0, r)
                        rem -= r
                    }
                }
                val senderIp = s.inetAddress.hostAddress ?: "Peer"
                sendReply(s, 200, "Saved on Android: ${destFile.name}")
                mainHandler.post { listener.onIncomingTransfer(senderIp, destFile.name, contentLength, destFile) }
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
                mainHandler.post { listener.onTransferStatus("Sending $filename to $host:$targetPort…") }
                val conn = (URL("http://$host:$targetPort/share").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    doOutput = true
                    connectTimeout = 8000
                    readTimeout = 120_000
                    setFixedLengthStreamingMode(sizeBytes)
                    setRequestProperty("X-Share-Code", code)
                    setRequestProperty("X-File-Name", URLEncoder.encode(filename, "UTF-8").replace("+", "%20"))
                    setRequestProperty("Content-Type", "application/octet-stream")
                }
                openStream()?.use { src ->
                    conn.outputStream.use { dst ->
                        src.copyTo(dst, 65536)
                        dst.flush()
                    }
                }
                val codeResp = conn.responseCode
                val msg = try {
                    (if (codeResp in 200..299) conn.inputStream else conn.errorStream)?.bufferedReader()?.readText().orEmpty()
                } catch (_: Exception) {
                    "HTTP $codeResp"
                }
                mainHandler.post { listener.onTransferStatus(msg.ifBlank { "Sent ($codeResp)" }) }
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
        val base = "http://$cleanHost:$targetPort"
        thread(name = "GestureFlowBridgeConnect", isDaemon = true) {
            try {
                val healthConn = (URL("$base/v1/health").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 5000
                    readTimeout = 5000
                }
                val hCode = healthConn.responseCode
                if (hCode !in 200..299) {
                    mainHandler.post { onState(false, "Bridge offline on $base (HTTP $hCode)") }
                    return@thread
                }
                val relConn = (URL("$base/v1/release").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    doOutput = true
                    connectTimeout = 5000
                    readTimeout = 5000
                    setRequestProperty("Content-Type", "application/json")
                    setRequestProperty("X-GestureFlow-Token", cleanToken)
                }
                relConn.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
                val rCode = relConn.responseCode
                if (rCode == 401) {
                    mainHandler.post { onState(false, "Invalid Desktop Bridge Session Token") }
                    return@thread
                }
                if (rCode !in 200..299) {
                    mainHandler.post { onState(false, "Bridge error HTTP $rCode") }
                    return@thread
                }
                bridgeBaseUrl = base
                bridgeToken = cleanToken
                bridgeConnected = true
                mainHandler.post { onState(true, "Connected to Laptop Bridge ($base) · Driving PC/Mac cursor") }
            } catch (exc: Exception) {
                bridgeConnected = false
                mainHandler.post { onState(false, "Could not reach $base: ${exc.message}") }
            }
        }
    }

    fun disconnectDesktopBridge(onState: ((Boolean, String) -> Unit)? = null) {
        val prevBase = bridgeBaseUrl
        val prevTok = bridgeToken
        bridgeConnected = false
        if (prevBase.isNotBlank() && prevTok.isNotBlank()) {
            thread(isDaemon = true) {
                try {
                    val conn = (URL("$prevBase/v1/stop").openConnection() as HttpURLConnection).apply {
                        requestMethod = "POST"
                        doOutput = true
                        connectTimeout = 3000
                        readTimeout = 3000
                        setRequestProperty("Content-Type", "application/json")
                        setRequestProperty("X-GestureFlow-Token", prevTok)
                    }
                    conn.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
                    conn.responseCode
                } catch (_: Exception) {
                }
            }
        }
        mainHandler.post { onState?.invoke(false, "Laptop Bridge Disconnected") }
    }

    fun sendBridgeLandmarks(points: List<Pair<Float, Float>>, gesture: String, isMirrored: Boolean) {
        if (!bridgeConnected || bridgeInFlight || points.size < 21 || bridgeBaseUrl.isBlank()) return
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
        val body = JSONObject().apply {
            put("landmarks", arr)
            put("gesture", gesture.replace("_", " "))
            put("handedness", "Right")
            put("mirror", isMirrored)
            put("seq", seqNow)
        }.toString().toByteArray(Charsets.UTF_8)
        thread(isDaemon = true) {
            try {
                val conn = (URL("$bridgeBaseUrl/v1/landmarks").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    doOutput = true
                    connectTimeout = 2000
                    readTimeout = 2000
                    setRequestProperty("Content-Type", "application/json")
                    setRequestProperty("X-GestureFlow-Token", bridgeToken)
                }
                conn.outputStream.use { it.write(body) }
                conn.responseCode
            } catch (_: Exception) {
            } finally {
                bridgeInFlight = false
            }
        }
    }
}
