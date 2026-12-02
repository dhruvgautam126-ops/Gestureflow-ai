package com.gestureflow.ai

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import org.json.JSONArray
import org.json.JSONObject
import org.vosk.LibVosk
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import kotlin.concurrent.thread
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sqrt

/**
 * Full Laptop-Parity Offline Vosk + Native Speech Voice Controller & OpenWhispr Engine.
 * Supports every desktop command ("arise", "open", "close", "shadow", "shadow sleep",
 * "mini", "find", "camera 0/1/2", "activate camera", "switch on/off the ai",
 * "enable/close the mouse", "full to full screen", "exit full screen", "expand",
 * "display", "show guide", "open repositories", "open wispr", "close wispr", "exit")
 * with strict confidence gating and prefix protection so no accidental triggers occur.
 */
class VoiceCommandManager(
    private val context: Context,
    private val listener: Listener,
) {

    interface Listener {
        fun onVoiceStatus(engineLabel: String, listening: Boolean)
        fun onVoiceCommand(action: String, spokenPhrase: String)
        fun onWisprState(open: Boolean, partialText: String, rmsLevel: Float)
        fun onWisprCommit(cleanedText: String, stoppedByCommand: Boolean)
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    @Volatile var voiceEnabled: Boolean = true
    @Volatile var dictationActive: Boolean = false
    @Volatile private var running: Boolean = false

    private var audioThread: Thread? = null
    private var speechRecognizer: SpeechRecognizer? = null
    private var speechFallbackActive: Boolean = false
    private var voskModel: Model? = null
    private var lastActionAt: Long = 0L
    private var lastRmsLevel: Float = 0f

    private val commandPhrases: List<String> = listOf(
        "open whisper", "whisper open", "start whisper",
        "close whisper", "whisper close", "stop whisper",
        "arise", "arise now", "open", "open app",
        "gesture flow arise", "arise gesture flow", "gesture flow open", "open gesture flow", "show gesture flow",
        "wake up", "wake up gesture flow",
        "shadow", "shadow sleep", "sleep", "close", "close app", "close window", "close the window",
        "hide app", "hide window", "go to tray",
        "gesture flow shadow sleep", "gesture flow sleep", "gesture flow close",
        "close gesture flow", "close the gesture flow", "hide gesture flow", "gesture flow hide",
        "mini", "mini view", "gesture flow mini", "gesture flow mini view", "mini view gesture flow",
        "minimize", "minimize window", "minimize gesture flow",
        "find", "find camera", "find cameras", "search camera",
        "select camera zero", "select camera one", "select camera two",
        "select camera number zero", "select camera number one", "select camera number two",
        "select the camera number zero", "select the camera number one", "select the camera number two",
        "camera zero", "camera one", "camera two",
        "camera number zero", "camera number one", "camera number two",
        "activate camera", "activate the camera", "open camera", "open the camera",
        "close camera", "close the camera", "deactivate camera",
        "turn on camera", "turn on the camera", "turn off camera", "turn off the camera",
        "switch on the ai", "switch off the ai", "turn on the ai", "turn off the ai",
        "enable the ai", "disable the ai", "switch on and off the ai", "switch on and switch off the ai",
        "switch on the mouse", "switch off the mouse", "switch on and switch off the mouse",
        "enable the mouse", "enable mouse", "turn on the mouse",
        "close the mouse", "close mouse", "disable the mouse", "turn off the mouse",
        "full to full screen", "full screen", "go full screen", "enter full screen",
        "exit full screen", "exit from full screen", "leave full screen", "close full screen", "normal screen",
        "expand", "expand window", "expand the window", "maximize", "maximize window",
        "display", "open display", "display guide", "show guide", "open guide",
        "repository", "repositories", "open repositories", "open repository",
        "open gestures", "open share drop", "open tune", "open settings", "open specs",
        "exit", "exit gesture flow", "exit app", "quit gesture flow",
        "[unk]",
    )

    private val allPrefixes: Set<String> by lazy {
        val set = HashSet<String>()
        for (p in commandPhrases) {
            if (p == "[unk]") continue
            val words = p.split(" ")
            for (k in 1 until words.size) {
                set.add(words.subList(0, k).joinToString(" "))
            }
        }
        set
    }

    private val incompletePrefixes: Set<String> by lazy {
        allPrefixes.filterTo(HashSet()) { parseVoicePhrase(it, 1.0f, 0.1f) == null }
    }

    private val ambiguousCompletePrefixes: Set<String> by lazy {
        allPrefixes.filterTo(HashSet()) { !incompletePrefixes.contains(it) }
    }

    private val highConfSingleWords = setOf("display", "exit", "quit", "repository", "repositories")

    fun start() {
        if (running) return
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            mainHandler.post { listener.onVoiceStatus("Mic permission needed", false) }
            return
        }
        running = true
        mainHandler.post { listener.onVoiceStatus("Loading Voice AI…", false) }

        thread(name = "GestureFlowVoiceBoot", isDaemon = true) {
            val modelDir = prepareBundledVoskModel()
            if (modelDir != null && running) {
                runVoskLoop(modelDir)
            } else if (running) {
                mainHandler.post { startAndroidSpeechFallback() }
            }
        }
    }

    fun stop() {
        running = false
        dictationActive = false
        speechFallbackActive = false
        audioThread?.interrupt()
        audioThread = null
        mainHandler.post {
            try {
                speechRecognizer?.destroy()
            } catch (_: Exception) {
            }
            speechRecognizer = null
            listener.onVoiceStatus("Voice off", false)
        }
        try {
            voskModel?.close()
        } catch (_: Exception) {
        }
        voskModel = null
    }

    fun setVoiceWakeEnabled(enabled: Boolean) {
        voiceEnabled = enabled
        if (enabled && !running) {
            start()
        } else {
            mainHandler.post {
                val tag = if (voskModel != null) "Offline Vosk" else "Android Speech"
                listener.onVoiceStatus(if (enabled) "$tag Ready" else "Voice Paused", enabled)
            }
        }
    }

    fun toggleWispr() {
        if (dictationActive) {
            stopWispr()
        } else {
            openWispr()
        }
    }

    fun openWispr() {
        dictationActive = true
        mainHandler.post { listener.onWisprState(true, "Listening… speak naturally", lastRmsLevel) }
    }

    fun stopWispr() {
        dictationActive = false
    }

    private fun prepareBundledVoskModel(): File? {
        return try {
            val entries = context.assets.list("model-en-us") ?: emptyArray()
            if (entries.isEmpty()) return null
            val outDir = File(context.filesDir, "vosk-model-en-us")
            val marker = File(outDir, ".ready_v2")
            if (!marker.isFile) {
                outDir.deleteRecursively()
                copyAssetFolder("model-en-us", outDir)
                marker.writeText("ok")
            }
            outDir
        } catch (_: Exception) {
            null
        }
    }

    private fun copyAssetFolder(assetPath: String, destDir: File) {
        val children = context.assets.list(assetPath) ?: emptyArray()
        if (children.isEmpty()) {
            destDir.parentFile?.mkdirs()
            context.assets.open(assetPath).use { input ->
                FileOutputStream(destDir).use { output -> input.copyTo(output) }
            }
        } else {
            destDir.mkdirs()
            for (child in children) {
                copyAssetFolder("$assetPath/$child", File(destDir, child))
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun runVoskLoop(modelDir: File) {
        try {
            LibVosk.vosk_set_log_level(-1)
            val model = Model(modelDir.absolutePath)
            voskModel = model

            val grammarJson = JSONArray(commandPhrases).toString()
            val cmdRec = Recognizer(model, 16000f, grammarJson).apply { setWords(true) }
            val wisprCloseJson = JSONArray(
                listOf("close whisper", "whisper close", "stop whisper", "stop listening", "[unk]")
            ).toString()
            val closeRec = Recognizer(model, 16000f, wisprCloseJson).apply { setWords(true) }
            val dictRec = Recognizer(model, 16000f)

            val minBuf = AudioRecord.getMinBufferSize(
                16000,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            ).coerceAtLeast(3200)

            val recorder = AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION,
                16000,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                minBuf * 2,
            )
            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                mainHandler.post { startAndroidSpeechFallback() }
                return
            }

            audioThread = Thread.currentThread()
            recorder.startRecording()
            mainHandler.post {
                listener.onVoiceStatus(if (voiceEnabled) "Offline Vosk Active" else "Voice Paused", voiceEnabled)
            }

            val shortBuf = ShortArray(1280) // 80ms @ 16kHz
            var cmdLastPartial = ""
            var cmdPartialChangedAt = 0L
            val dictationParts = ArrayList<String>()
            var lastDictPartial = ""
            var dictLastActivity = SystemClock.uptimeMillis()
            var dictActivePrev = false

            while (running && !Thread.currentThread().isInterrupted) {
                val read = recorder.read(shortBuf, 0, shortBuf.size)
                if (read <= 0) continue

                if (!voiceEnabled && !dictationActive) {
                    continue
                }

                // Gentle soft-mic gain normalization without clipping
                val rms = computeNormalizedRms(shortBuf, read)
                lastRmsLevel = rms

                val now = SystemClock.uptimeMillis()
                if (dictationActive && !dictActivePrev) {
                    dictActivePrev = true
                    dictationParts.clear()
                    lastDictPartial = ""
                    dictLastActivity = now
                    cmdRec.reset()
                    closeRec.reset()
                    dictRec.reset()
                } else if (!dictationActive && dictActivePrev) {
                    dictActivePrev = false
                    val tail = extractPlainText(dictRec.finalResult)
                    commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = false)
                    dictRec.reset()
                    closeRec.reset()
                    cmdRec.reset()
                    continue
                }

                if (dictationActive) {
                    if (rms >= 0.02f) dictLastActivity = now
                    if (dictRec.acceptWaveForm(shortBuf, read)) {
                        val seg = extractPlainText(dictRec.result)
                        if (seg.isNotBlank()) {
                            dictLastActivity = now
                            lastDictPartial = ""
                            if (hasCloseWisprSuffix(seg)) {
                                commitDictation(dictationParts, seg, reason = true)
                                continue
                            }
                            dictationParts.add(seg)
                        }
                    } else {
                        val ptxt = extractPlainPartial(dictRec.partialResult)
                        if (ptxt.isNotBlank()) {
                            if (ptxt != lastDictPartial) {
                                lastDictPartial = ptxt
                                dictLastActivity = now
                            }
                            if (hasCloseWisprSuffix(ptxt)) {
                                val tail = extractPlainText(dictRec.finalResult)
                                commitDictation(dictationParts, tail.ifBlank { ptxt }, reason = true)
                                continue
                            }
                        }
                    }

                    val liveText = (dictationParts + listOfNotNull(lastDictPartial.takeIf { it.isNotBlank() })).joinToString(" ")
                    mainHandler.post { listener.onWisprState(true, liveText.ifBlank { "Listening…" }, rms) }

                    val closeFinal = closeRec.acceptWaveForm(shortBuf, read)
                    val closeTxt = if (closeFinal) extractPlainText(closeRec.result) else extractPlainPartial(closeRec.partialResult)
                    if (closeTxt.isNotBlank() && parseVoicePhrase(closeTxt, 0.95f, 0.22f) == "wispr_close") {
                        val tail = extractPlainText(dictRec.finalResult)
                        commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = true)
                        continue
                    }

                    if ((now - dictLastActivity) >= 6000L) {
                        val tail = extractPlainText(dictRec.finalResult)
                        commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = false)
                    }
                    continue
                }

                // Command Mode: ultra-low latency with prefix protection & confidence gating
                var isFinal = cmdRec.acceptWaveForm(shortBuf, read)
                var spokenClean = ""
                var avgConf = 0f

                if (isFinal) {
                    val (t, c) = extractResultAndConf(cmdRec.result, "")
                    spokenClean = t
                    avgConf = c
                    cmdLastPartial = ""
                } else {
                    val ptxt = extractPlainPartial(cmdRec.partialResult)
                    if (ptxt.isNotBlank()) {
                        if (ptxt != cmdLastPartial) {
                            cmdLastPartial = ptxt
                            cmdPartialChangedAt = now
                        } else if (!incompletePrefixes.contains(ptxt)) {
                            val holdMs = if (ambiguousCompletePrefixes.contains(ptxt)) 400L else 180L
                            if ((now - cmdPartialChangedAt) >= holdMs) {
                                val (t, c) = extractResultAndConf(cmdRec.finalResult, ptxt)
                                spokenClean = t
                                avgConf = c
                                cmdLastPartial = ""
                                isFinal = true
                            }
                        }
                    } else if (cmdLastPartial.isNotEmpty() && (now - cmdPartialChangedAt) >= 1400L) {
                        cmdRec.reset()
                        cmdLastPartial = ""
                    }
                }

                if (!isFinal) continue
                if (spokenClean.isBlank()) {
                    cmdRec.reset()
                    continue
                }

                val wordCount = spokenClean.split(" ").size
                val minConf = when {
                    highConfSingleWords.contains(spokenClean) -> 0.78f
                    ambiguousCompletePrefixes.contains(spokenClean) -> 0.62f
                    wordCount == 1 -> 0.52f
                    else -> 0.45f
                }

                val action = parseVoicePhrase(spokenClean, avgConf, minConf)
                cmdRec.reset()
                if (action == null) continue

                if (action == "wispr_open") {
                    if ((now - lastActionAt) < 450L) continue
                    lastActionAt = now
                    dictationActive = true
                    dictActivePrev = true
                    dictationParts.clear()
                    lastDictPartial = ""
                    dictLastActivity = now
                    dictRec.reset()
                    closeRec.reset()
                    mainHandler.post {
                        listener.onVoiceCommand("wispr_open", spokenClean)
                        listener.onWisprState(true, "OpenWhispr listening…", rms)
                    }
                    continue
                }
                if (action == "wispr_close") continue

                val cooldown = if (action == "show" || action == "hide") 500L else 1100L
                if ((now - lastActionAt) < cooldown) continue
                lastActionAt = now
                mainHandler.post { listener.onVoiceCommand(action, spokenClean) }
            }

            try {
                recorder.stop()
                recorder.release()
            } catch (_: Exception) {
            }
            cmdRec.close()
            closeRec.close()
            dictRec.close()
        } catch (_: Exception) {
            if (running) {
                mainHandler.post { startAndroidSpeechFallback() }
            }
        }
    }

    private fun commitDictation(parts: MutableList<String>, tail: String, reason: Boolean) {
        val raw = (parts + listOfNotNull(tail.takeIf { it.isNotBlank() })).joinToString(" ").trim()
        parts.clear()
        dictationActive = false
        val cleaned = cleanDictationText(raw)
        mainHandler.post {
            listener.onWisprState(false, "", 0f)
            listener.onWisprCommit(cleaned, reason)
        }
    }

    private fun startAndroidSpeechFallback() {
        if (!running || speechFallbackActive) return
        if (!SpeechRecognizer.isRecognitionAvailable(context)) {
            listener.onVoiceStatus("Voice engine unavailable", false)
            return
        }
        speechFallbackActive = true
        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(context).apply {
            setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {
                    lastRmsLevel = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
                    if (dictationActive) listener.onWisprState(true, "", lastRmsLevel)
                }
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onError(error: Int) {
                    if (running && speechFallbackActive && error != SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        val delay = if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT) 600L else 320L
                        mainHandler.postDelayed({ if (running && speechFallbackActive) launchSpeechPass() }, delay)
                    }
                }
                override fun onResults(results: Bundle?) {
                    val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    val confs = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)
                    val conf = confs?.firstOrNull()?.takeIf { it > 0f } ?: 0.88f
                    handleFallbackText(text, conf, true)
                    if (running && speechFallbackActive) {
                        mainHandler.postDelayed({ if (running && speechFallbackActive) launchSpeechPass() }, 180L)
                    }
                }
                override fun onPartialResults(partialResults: Bundle?) {
                    val text = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    handleFallbackText(text, 0.85f, false)
                }
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
        }
        listener.onVoiceStatus("Android Voice Ready", voiceEnabled)
        launchSpeechPass()
    }

    private fun launchSpeechPass() {
        if (!running || !speechFallbackActive) return
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.US.toLanguageTag())
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try {
            speechRecognizer?.startListening(intent)
        } catch (_: Exception) {
        }
    }

    private fun handleFallbackText(raw: String, conf: Float, isFinal: Boolean) {
        if (raw.isBlank()) return
        if (dictationActive) {
            val hasClose = hasCloseWisprSuffix(raw)
            val cleaned = cleanDictationText(raw)
            listener.onWisprState(true, cleaned.ifBlank { "Listening…" }, lastRmsLevel)
            if (hasClose) {
                dictationActive = false
                listener.onWisprState(false, "", 0f)
                listener.onWisprCommit(cleaned, true)
            } else if (isFinal && cleaned.isNotBlank()) {
                dictationActive = false
                listener.onWisprState(false, "", 0f)
                listener.onWisprCommit(cleaned, false)
            }
            return
        }
        if (!voiceEnabled) return
        val norm = normalizeVoicePhrase(raw)
        if (!isFinal && (incompletePrefixes.contains(norm) || ambiguousCompletePrefixes.contains(norm))) return
        val action = parseVoicePhrase(raw, conf, 0.55f) ?: return
        val now = SystemClock.uptimeMillis()
        if (action == "wispr_open") {
            if (now - lastActionAt < 500L) return
            lastActionAt = now
            openWispr()
            listener.onVoiceCommand("wispr_open", raw)
            return
        }
        if (action == "wispr_close") return
        val cooldown = if (action == "show" || action == "hide") 500L else 1100L
        if (now - lastActionAt < cooldown) return
        lastActionAt = now
        listener.onVoiceCommand(action, raw)
    }

    private fun extractPlainText(jsonStr: String?): String {
        return try {
            val raw = JSONObject(jsonStr ?: "{}").optString("text", "")
            raw.replace("[unk]", " ").replace(Regex("\\s+"), " ").trim()
        } catch (_: Exception) {
            ""
        }
    }

    private fun extractPlainPartial(jsonStr: String?): String {
        return try {
            val raw = JSONObject(jsonStr ?: "{}").optString("partial", "")
            raw.replace("[unk]", " ").replace(Regex("\\s+"), " ").trim()
        } catch (_: Exception) {
            ""
        }
    }

    private fun extractResultAndConf(jsonStr: String?, fallback: String): Pair<String, Float> {
        return try {
            val obj = JSONObject(jsonStr ?: "{}")
            val txt = obj.optString("text", "").ifBlank { fallback }
                .replace("[unk]", " ")
                .replace(Regex("\\s+"), " ")
                .trim()
            val arr = obj.optJSONArray("result")
            var sum = 0.0
            var cnt = 0
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val item = arr.optJSONObject(i) ?: continue
                    val w = item.optString("word", "").trim()
                    if (w.isNotEmpty() && w != "[unk]") {
                        sum += item.optDouble("conf", 0.0)
                        cnt += 1
                    }
                }
            }
            val conf = if (cnt > 0) (sum / cnt).toFloat() else if (txt.isNotBlank()) 0.70f else 0f
            txt to conf
        } catch (_: Exception) {
            fallback to if (fallback.isNotBlank()) 0.70f else 0f
        }
    }

    private fun computeNormalizedRms(samples: ShortArray, len: Int): Float {
        var sumSq = 0.0
        for (i in 0 until len) {
            val norm = samples[i] / 32768.0
            sumSq += norm * norm
        }
        val rms = sqrt(sumSq / len.coerceAtLeast(1))
        if (rms < 0.0025) return 0f
        return min(1f, (rms.toFloat() * 8f).pow(0.75f))
    }

    companion object {
        private val digits = mapOf(
            "0" to 0, "zero" to 0, "oh" to 0,
            "1" to 1, "one" to 1, "won" to 1,
            "2" to 2, "two" to 2, "too" to 2, "to" to 2,
            "3" to 3, "three" to 3, "4" to 4, "four" to 4, "for" to 4,
            "5" to 5, "five" to 5,
        )

        fun normalizeVoicePhrase(phrase: String): String {
            var s = phrase.lowercase(Locale.US).replace(Regex("[^a-z0-9\\s]+"), " ")
            s = s.replace(Regex("\\s+"), " ").trim()
            s = s.replace(Regex("\\bgesture\\s+flow\\b"), "gestureflow")
            s = s.replace(Regex("\\bfullscreen\\b"), "full screen")
            s = s.replace(Regex("\\ba\\s+i\\b"), "ai")
            s = s.replace(Regex("\\b(?:whisper|whispr|wispar|vesper|whisp)\\b"), "wispr")
            return s
        }

        fun parseVoicePhrase(phrase: String, confidence: Float = 1f, minConfidence: Float = 0.45f): String? {
            if (confidence < minConfidence) return null
            val norm = normalizeVoicePhrase(phrase)
            if (norm.isBlank()) return null
            val words = norm.split(" ")

            if (words.contains("wispr")) {
                if (words.any { it in setOf("close", "clothes", "closed", "stop") }) return "wispr_close"
                if (words.any { it in setOf("open", "start") }) return "wispr_open"
            }

            if (words.contains("camera")) {
                val idx = words.indexOf("camera")
                val tail = words.subList(idx + 1, words.size).dropWhile { it == "number" || it == "no" }
                for (tok in tail.take(2)) {
                    digits[tok]?.let { return "camera_select:$it" }
                }
                if (words.any { it in setOf("find", "search", "scan") }) return "camera_find"
                if (words.any { it in setOf("activate", "open", "start", "on", "enable") }) return "camera_on"
                if (words.any { it in setOf("deactivate", "close", "stop", "off", "disable") }) return "camera_off"
            }

            if (words.contains("find") && words.size <= 3) return "camera_find"
            if (norm.contains("search camera") || norm.contains("scan camera")) return "camera_find"

            if (words.contains("ai")) {
                val on = words.any { it in setOf("on", "enable", "start", "activate") }
                val off = words.any { it in setOf("off", "disable", "stop", "deactivate") }
                if ((on && off) || words.contains("toggle")) return "ai_toggle"
                if (on) return "ai_on"
                if (off) return "ai_off"
            }

            if (words.contains("mouse")) {
                val on = words.any { it in setOf("on", "enable", "enabled", "start", "activate") }
                val off = words.any { it in setOf("off", "disable", "disabled", "stop", "deactivate", "close") }
                if ((on && off) || words.contains("toggle")) return "mouse_toggle"
                if (on) return "mouse_on"
                if (off) return "mouse_off"
            }

            if (norm.contains("full screen")) {
                return if (words.any { it in setOf("exit", "leave", "off", "close", "stop", "disable", "normal", "restore") }) {
                    "fullscreen_off"
                } else {
                    "fullscreen_on"
                }
            }
            if (words.any { it in setOf("expand", "expanded", "maximize", "maximise") }) return "expand"

            if (words.contains("display") || words.contains("guide")) return "guide_open"
            if (words.any { it in setOf("repository", "repositories", "repo") }) return "repo_open"
            if (words.contains("open") && words.contains("gestures")) return "tab_gestures"
            if (words.contains("open") && words.contains("share")) return "tab_share"
            if (words.contains("open") && words.contains("tune")) return "tab_tune"
            if (words.contains("open") && (words.contains("settings") || words.contains("specs"))) return "tab_specs"

            if (words.any { it in setOf("mini", "minimize") }) return "mini"
            if (words.contains("exit") || (words.contains("quit") && (words.contains("gestureflow") || words.size <= 2))) return "exit"
            if (words.any { it in setOf("shadow", "sleep", "close", "hide") } || norm == "go to tray") return "hide"
            if (words.any { it in setOf("arise", "arises", "wake", "show") } || norm == "open" || norm == "open app" || (words.contains("open") && words.contains("gestureflow"))) {
                return "show"
            }
            return null
        }

        fun hasCloseWisprSuffix(text: String): Boolean {
            val s = normalizeVoicePhrase(text)
            return Regex("(?:close|stop|clothes|closed)\\s+wispr$|wispr\\s+close$").containsMatchIn(s)
        }

        fun cleanDictationText(raw: String): String {
            var s = raw.trim()
            s = s.replace(Regex("^(?:open\\s+(?:wispr|whisper|whispr|vesper)|(?:wispr|whisper)\\s+open)\\b[\\s,.:;-]*", RegexOption.IGNORE_CASE), "")
            s = s.replace(Regex("[\\s,.:;-]*(?:(?:close|stop|clothes|closed)\\s+(?:wispr|whisper|whispr|vesper)|(?:wispr|whisper)\\s+close)[.!?]*$", RegexOption.IGNORE_CASE), "")
            s = s.replace(Regex("\\bi\\b"), "I")
                .replace(Regex("\\bi'(m|ve|ll|d)\\b", RegexOption.IGNORE_CASE)) { "I'${it.groupValues[1].lowercase(Locale.US)}" }
                .replace(Regex("\\bim\\b", RegexOption.IGNORE_CASE), "I'm")
                .replace(Regex("\\bdont\\b", RegexOption.IGNORE_CASE), "don't")
                .replace(Regex("\\bcant\\b", RegexOption.IGNORE_CASE), "can't")
                .replace(Regex("\\bwont\\b", RegexOption.IGNORE_CASE), "won't")
                .replace(Regex("\\s+"), " ")
                .trim()
            if (s.isNotEmpty() && s[0].isLetter()) {
                s = s[0].uppercaseChar() + s.substring(1)
            }
            return s
        }
    }
}
