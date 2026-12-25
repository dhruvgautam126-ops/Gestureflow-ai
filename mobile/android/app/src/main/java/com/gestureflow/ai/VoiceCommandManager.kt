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
    @Volatile var dictationLanguageMode: String = DEFAULT_WISPR_LANGUAGE
        private set
    @Volatile private var running: Boolean = false
    @Volatile private var pauseAudioForSpeech: Boolean = false
    @Volatile private var speechDictationActive: Boolean = false
    private var lastSpeechDictPartial: String = ""

    private var audioThread: Thread? = null
    private var speechRecognizer: SpeechRecognizer? = null
    private var speechFallbackActive: Boolean = false
    private var voskModel: Model? = null
    private var enInModel: Model? = null
    private var hiModel: Model? = null
    private var lastActionAt: Long = 0L
    private var lastRmsLevel: Float = 0f
    @Volatile private var dictationStartedAt: Long = 0L
    private var speechRetryCount: Int = 0

    private val commandPhrases: List<String> = listOf(
        "open listener", "listener open", "start listener",
        "close listener", "listener close", "stop listener",
        "open listener english", "open listener hindi", "open listener hindi english",
        "open whisper", "whisper open", "start whisper",
        "close whisper", "whisper close", "stop whisper", "stop listening",
        "open whisper english", "open whisper hindi", "open whisper hindi english",
        "hinglish", "hinglish mode", "use hinglish", "open hinglish",
        "english mode", "hindi mode", "hindi english mode", "bilingual mode",
        "use english", "use proper hindi", "use hindi", "use hindi english",
        "arise", "arise now", "open", "open app",
        "gesture flow arise", "arise gesture flow", "gesture flow open", "open gesture flow", "show gesture flow",
        "wake up", "wake up gesture flow",
        "shadow sleep", "close app", "close window", "close the window",
        "hide app", "hide window", "go to tray",
        "gesture flow shadow sleep", "gesture flow sleep", "gesture flow close",
        "close gesture flow", "close the gesture flow", "hide gesture flow", "gesture flow hide",
        "mini view", "mini mode", "go mini", "open mini",
        "gesture flow mini", "gesture flow mini view", "mini view gesture flow",
        "minimize window", "minimize gesture flow",
        "find", "find camera", "find cameras", "search camera", "scan camera",
        "select camera zero", "select camera one", "select camera two",
        "select camera number zero", "select camera number one", "select camera number two",
        "select the camera number zero", "select the camera number one", "select the camera number two",
        "camera zero", "camera one", "camera two", "camera three",
        "open camera zero", "open camera one", "open camera two",
        "camera number zero", "camera number one", "camera number two",
        "activate camera", "activate the camera", "open camera", "open the camera", "camera on",
        "close camera", "close the camera", "deactivate camera", "camera off",
        "turn on camera", "turn on the camera", "turn off camera", "turn off the camera",
        "start camera", "start the camera", "stop camera", "stop the camera",
        "switch on the ai", "switch off the ai", "turn on the ai", "turn off the ai",
        "ai on", "ai off", "pause ai", "resume ai",
        "start ai", "start the ai", "stop ai", "stop the ai", "turn on ai", "turn off ai",
        "enable the ai", "disable the ai", "switch on and off the ai", "switch on and switch off the ai",
        "switch on the mouse", "switch off the mouse", "switch on and switch off the mouse",
        "mouse on", "mouse off", "mouse enable", "mouse disable",
        "start mouse", "start the mouse", "stop mouse", "stop the mouse",
        "start all", "stop all", "turn on all", "turn off all",
        "enable the mouse", "enable mouse", "turn on the mouse", "turn on mouse",
        "close the mouse", "close mouse", "disable the mouse", "turn off the mouse", "turn off mouse",
        "voice on", "voice off", "turn on voice", "turn off voice", "mute", "unmute",
        "mirror on", "mirror off", "toggle mirror", "switch mirror",
        "full to full screen", "full screen", "go full screen", "enter full screen",
        "exit full screen", "exit from full screen", "leave full screen", "close full screen", "normal screen",
        "expand", "expand window", "expand the window", "maximize", "maximize window",
        "display", "open display", "display guide", "show guide", "open guide",
        "repository", "repositories", "open repositories", "open repository",
        "open gestures", "show gestures", "open share drop", "open share", "open tune", "open settings", "open specs", "open privacy", "show privacy",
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
            try {
                val modelDir = prepareBundledVoskModel()
                if (modelDir != null && running) {
                    runVoskLoop(modelDir)
                } else if (running) {
                    mainHandler.post { startAndroidSpeechFallback() }
                }
            } catch (_: Throwable) {
                if (running) {
                    mainHandler.post { startAndroidSpeechFallback() }
                }
            }
        }
    }

    private var fallbackErrorStreak = 0

    fun stop() {
        running = false
        dictationActive = false
        speechFallbackActive = false
        val t = audioThread
        audioThread = null
        t?.interrupt()
        if (t != null && t !== Thread.currentThread()) {
            try {
                t.join(700L)
            } catch (_: InterruptedException) {
            }
        }
        mainHandler.post {
            try {
                speechRecognizer?.destroy()
            } catch (_: Exception) {
            }
            speechRecognizer = null
            listener.onVoiceStatus("Voice off", false)
        }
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

    fun setDictationLanguageMode(mode: String) {
        val next = normalizeLanguageMode(mode)
        val changed = next != dictationLanguageMode
        dictationLanguageMode = next
        if (dictationActive) {
            val label = languageDisplayName(next)
            mainHandler.post { listener.onWisprState(true, "Listening ($label)…", lastRmsLevel) }
            if (changed && (speechDictationActive || speechFallbackActive)) {
                mainHandler.post {
                    try {
                        speechRecognizer?.cancel()
                    } catch (_: Exception) {
                    }
                    if (running && dictationActive) {
                        launchSpeechPass()
                    }
                }
            }
        } else if (changed) {
            mainHandler.post {
                val tag = if (voskModel != null) "Offline Vosk" else "Android Speech"
                listener.onVoiceStatus(if (voiceEnabled) "$tag · ${languageDisplayName(next)}" else "Voice Paused", voiceEnabled)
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

    fun openWispr(languageOverride: String? = null) {
        if (!languageOverride.isNullOrBlank()) {
            dictationLanguageMode = normalizeLanguageMode(languageOverride)
        }
        val label = languageDisplayName(dictationLanguageMode)
        dictationActive = true
        dictationStartedAt = SystemClock.uptimeMillis()
        speechRetryCount = 0
        lastSpeechDictPartial = ""
        val canUseGoogle = MainActivity.isForegroundActive &&
            SpeechRecognizer.isRecognitionAvailable(context) &&
            (dictationLanguageMode != "en" && dictationLanguageMode != "hi")
        if (canUseGoogle) {
            speechDictationActive = true
            if (running && !speechFallbackActive) {
                pauseAudioForSpeech = true
            } else {
                mainHandler.post { launchSpeechPass() }
            }
        } else {
            speechDictationActive = false
            pauseAudioForSpeech = false
        }
        mainHandler.post { listener.onWisprState(true, "Listening ($label)… speak naturally", lastRmsLevel) }
    }

    fun stopWispr() {
        if (speechDictationActive) {
            val buffered = lastSpeechDictPartial.trim()
            lastSpeechDictPartial = ""
            speechDictationActive = false
            dictationActive = false
            pauseAudioForSpeech = false
            mainHandler.post {
                try {
                    speechRecognizer?.cancel()
                } catch (_: Exception) {
                }
                val cleaned = cleanDictationText(buffered, forceCloseStrip = false, languageMode = dictationLanguageMode)
                listener.onWisprState(false, "", 0f)
                listener.onWisprCommit(cleaned, false)
            }
            return
        }
        dictationActive = false
    }

    private fun prepareBundledVoskModel(): File? =
        prepareAssetModel("model-en-us") ?: prepareAssetModel("model-en-in")

    private fun prepareAssetModel(assetName: String): File? {
        return try {
            val entries = context.assets.list(assetName) ?: emptyArray()
            if (entries.isEmpty()) return null
            val outDir = File(context.filesDir, "vosk-$assetName")
            val marker = File(outDir, ".ready_v2")
            if (!marker.isFile) {
                outDir.deleteRecursively()
                copyAssetFolder(assetName, outDir)
                marker.writeText("ok")
            }
            outDir
        } catch (_: Throwable) {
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
                listOf("check", "close listener", "listener close", "stop listener", "close whisper", "whisper close", "stop whisper", "stop listening", "[unk]")
            ).toString()
            val closeRec = Recognizer(model, 16000f, wisprCloseJson).apply { setWords(true) }
            val dictRec = Recognizer(model, 16000f)
            var enInRec: Recognizer? = null
            var hiRec: Recognizer? = null
            var lastDictRec: Recognizer = dictRec

            fun selectDictRecognizer(): Recognizer {
                return when (dictationLanguageMode) {
                    "hi" -> {
                        if (hiRec == null) {
                            val dir = prepareAssetModel("model-hi")
                            if (dir != null) {
                                try {
                                    hiModel = Model(dir.absolutePath)
                                    hiRec = Recognizer(hiModel!!, 16000f)
                                } catch (_: Throwable) {
                                }
                            }
                        }
                        hiRec ?: dictRec
                    }
                    "en" -> {
                        if (enInRec == null) {
                            val dir = prepareAssetModel("model-en-in")
                            if (dir != null) {
                                try {
                                    enInModel = Model(dir.absolutePath)
                                    enInRec = Recognizer(enInModel!!, 16000f)
                                } catch (_: Throwable) {
                                }
                            }
                        }
                        enInRec ?: dictRec
                    }
                    else -> enInRec ?: dictRec
                }
            }

            val minBuf = AudioRecord.getMinBufferSize(
                16000,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            ).coerceAtLeast(3200)

            var recorder = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                16000,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                minBuf * 2,
            )
            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                try { recorder.release() } catch (_: Exception) {}
                recorder = AudioRecord(
                    MediaRecorder.AudioSource.VOICE_RECOGNITION,
                    16000,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    minBuf * 2,
                )
            }
            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                try { recorder.release() } catch (_: Exception) {}
                try { cmdRec.close() } catch (_: Exception) {}
                try { closeRec.close() } catch (_: Exception) {}
                try { dictRec.close() } catch (_: Exception) {}
                mainHandler.post { startAndroidSpeechFallback() }
                return
            }

            audioThread = Thread.currentThread()
            recorder.startRecording()
            var recorderRecording = true
            mainHandler.post {
                listener.onVoiceStatus(if (voiceEnabled) "Offline Vosk Active" else "Voice Paused", voiceEnabled)
            }

            val shortBuf = ShortArray(1280) // 80ms @ 16kHz
            val silenceBuf = ShortArray(1280)
            var cmdSpeechHoldUntil = 0L
            var cmdLastPartial = ""
            var cmdPartialChangedAt = 0L
            val dictationParts = ArrayList<String>()
            var lastDictPartial = ""
            var dictLastActivity = SystemClock.uptimeMillis()
            var dictActivePrev = false

            var lastCmdResetAt = SystemClock.uptimeMillis()
            var zeroReads = 0
            var flatZeroFrames = 0
            try {
            while (running && !Thread.currentThread().isInterrupted) {
                if (pauseAudioForSpeech) {
                    if (recorderRecording) {
                        try {
                            recorder.stop()
                        } catch (_: Exception) {
                        }
                        recorderRecording = false
                        cmdLastPartial = ""
                        dictActivePrev = false
                        mainHandler.post {
                            if (running && speechDictationActive) {
                                startAndroidSpeechDictation()
                            }
                        }
                    }
                    try {
                        Thread.sleep(40L)
                    } catch (_: InterruptedException) {
                        break
                    }
                    continue
                } else if (!recorderRecording) {
                    try {
                        recorder.startRecording()
                        recorderRecording = true
                        cmdRec.reset()
                        closeRec.reset()
                        dictRec.reset()
                    } catch (_: Exception) {
                        try {
                            Thread.sleep(80L)
                        } catch (_: InterruptedException) {
                            break
                        }
                        continue
                    }
                }

                val read = recorder.read(shortBuf, 0, shortBuf.size)
                if (read < 0) break
                if (read == 0) {
                    zeroReads += 1
                    if (zeroReads >= 30) break
                    continue
                }
                zeroReads = 0

                if (!voiceEnabled && !dictationActive && !dictActivePrev) {
                    continue
                }

                // Gentle soft-mic gain normalization so normal speaking volume reaches Vosk cleanly
                val rms = normalizeAndBoostMic(shortBuf, read)
                lastRmsLevel = rms
                if (rms == 0f) {
                    flatZeroFrames += 1
                    if (flatZeroFrames >= 160 && !speechFallbackActive && MainActivity.isForegroundActive && SpeechRecognizer.isRecognitionAvailable(context)) {
                        // Mic HAL delivering pure dead silence; switch to Android SpeechRecognizer fallback automatically
                        flatZeroFrames = 0
                        mainHandler.post { startAndroidSpeechFallback() }
                        break
                    }
                } else {
                    flatZeroFrames = 0
                }

                val now = SystemClock.uptimeMillis()
                val activeDictRec = if (dictationActive) selectDictRecognizer() else lastDictRec
                if (activeDictRec !== lastDictRec && dictationActive) {
                    activeDictRec.reset()
                    lastDictRec = activeDictRec
                }
                if (dictationActive && !dictActivePrev) {
                    dictActivePrev = true
                    dictationParts.clear()
                    lastDictPartial = ""
                    dictLastActivity = now
                    cmdRec.reset()
                    closeRec.reset()
                    activeDictRec.reset()
                } else if (!dictationActive && dictActivePrev) {
                    dictActivePrev = false
                    val tail = extractPlainText(activeDictRec.finalResult)
                    commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = false)
                    activeDictRec.reset()
                    closeRec.reset()
                    cmdRec.reset()
                    continue
                }

                if (dictationActive) {
                    if (rms >= 0.02f) dictLastActivity = now
                    if (activeDictRec.acceptWaveForm(shortBuf, read)) {
                        val seg = extractPlainText(activeDictRec.result)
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
                        val ptxt = extractPlainPartial(activeDictRec.partialResult)
                        if (ptxt.isNotBlank()) {
                            if (ptxt != lastDictPartial) {
                                lastDictPartial = ptxt
                                dictLastActivity = now
                            }
                            if (hasCloseWisprSuffix(ptxt)) {
                                val tail = extractPlainText(activeDictRec.finalResult)
                                commitDictation(dictationParts, tail.ifBlank { ptxt }, reason = true)
                                continue
                            }
                        }
                    }

                    val liveText = (dictationParts + listOfNotNull(lastDictPartial.takeIf { it.isNotBlank() })).joinToString(" ")
                    mainHandler.post { listener.onWisprState(true, liveText.ifBlank { "Listening (${languageDisplayName(dictationLanguageMode)})…" }, rms) }

                    val closeFinal = closeRec.acceptWaveForm(shortBuf, read)
                    val closeTxt = if (closeFinal) extractPlainText(closeRec.result) else extractPlainPartial(closeRec.partialResult)
                    if (closeTxt.isNotBlank() && parseVoicePhrase(closeTxt, 0.95f, 0.22f) == "wispr_close") {
                        val tail = extractPlainText(activeDictRec.finalResult)
                        commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = true)
                        continue
                    }

                    if ((now - dictLastActivity) >= 6000L) {
                        val tail = extractPlainText(activeDictRec.finalResult)
                        commitDictation(dictationParts, tail.ifBlank { lastDictPartial }, reason = false)
                    }
                    continue
                }

                // Command Mode: acoustic RMS gate + prefix protection & strict minimize/hide gating
                if (rms >= 0.008f) {
                    cmdSpeechHoldUntil = now + 700L
                }
                val cmdInput = if (rms >= 0.006f || now <= cmdSpeechHoldUntil) shortBuf else silenceBuf
                var isFinal = cmdRec.acceptWaveForm(cmdInput, read)
                var spokenClean = ""
                var avgConf = 0f

                if (isFinal) {
                    val (t, c) = extractResultAndConf(cmdRec.result, "")
                    spokenClean = t
                    avgConf = c
                    cmdLastPartial = ""
                    lastCmdResetAt = now
                } else {
                    val rawPartial = try {
                        JSONObject(cmdRec.partialResult ?: "{}").optString("partial", "")
                    } catch (_: Exception) {
                        ""
                    }
                    val ptxt = rawPartial.replace("[unk]", " ").replace(Regex("\\s+"), " ").trim()
                    if (ptxt.isNotBlank()) {
                        if (ptxt != cmdLastPartial) {
                            cmdLastPartial = ptxt
                            cmdPartialChangedAt = now
                        } else if (!incompletePrefixes.contains(ptxt) && parseVoicePhrase(ptxt, 1.0f, 0.1f) != null) {
                            val holdMs = if (ambiguousCompletePrefixes.contains(ptxt)) 620L else 160L
                            if ((now - cmdPartialChangedAt) >= holdMs) {
                                val (t, c) = extractResultAndConf(cmdRec.finalResult, ptxt)
                                spokenClean = t
                                avgConf = c
                                cmdLastPartial = ""
                                isFinal = true
                                lastCmdResetAt = now
                            }
                        } else if ((now - cmdPartialChangedAt) >= 2100L) {
                            val (t, c) = extractResultAndConf(cmdRec.finalResult, "")
                            cmdRec.reset()
                            cmdLastPartial = ""
                            lastCmdResetAt = now
                            if (t.isNotBlank()) {
                                spokenClean = t
                                avgConf = c
                                isFinal = true
                            }
                        }
                    } else if (cmdLastPartial.isNotEmpty() && (now - cmdPartialChangedAt) >= 1250L) {
                        cmdRec.reset()
                        cmdLastPartial = ""
                        lastCmdResetAt = now
                    } else if (rms < 0.008f && (now - lastCmdResetAt) >= 20000L) {
                        cmdRec.reset()
                        lastCmdResetAt = now
                    }
                }

                if (!isFinal) continue
                if (spokenClean.isBlank()) {
                    cmdRec.reset()
                    continue
                }

                val wordCount = spokenClean.split(" ").size
                val preAction = parseVoicePhrase(spokenClean, 1.0f, 0.1f)
                val minConf = when {
                    preAction == "mini" || preAction == "hide" || preAction == "exit" -> if (wordCount == 1) 0.72f else 0.58f
                    highConfSingleWords.contains(spokenClean) -> 0.62f
                    ambiguousCompletePrefixes.contains(spokenClean) -> 0.50f
                    wordCount == 1 -> 0.44f
                    else -> 0.36f
                }

                var action = parseVoicePhrase(spokenClean, avgConf, minConf)
                if (action == "show" && MainActivity.isForegroundActive && spokenClean == "open") {
                    action = null
                }
                cmdRec.reset()
                if (action == null) continue

                if (action.startsWith("wispr_lang:")) {
                    if ((now - lastActionAt) < 400L) continue
                    lastActionAt = now
                    val mode = action.substringAfter(":")
                    setDictationLanguageMode(mode)
                    mainHandler.post {
                        listener.onVoiceStatus("Voice · \"$spokenClean\"", voiceEnabled)
                        listener.onVoiceCommand(action, spokenClean)
                    }
                    continue
                }

                if (action == "wispr_open" || action.startsWith("wispr_open:")) {
                    if ((now - lastActionAt) < 400L) continue
                    lastActionAt = now
                    val langOverride = if (action.contains(":")) action.substringAfter(":") else null
                    mainHandler.post {
                        listener.onVoiceStatus("Voice · \"$spokenClean\"", voiceEnabled)
                        listener.onVoiceCommand(action, spokenClean)
                    }
                    openWispr(langOverride)
                    continue
                }
                if (action == "wispr_close") continue

                val cooldown = if (action == "show" || action == "hide") 450L else 950L
                if ((now - lastActionAt) < cooldown) continue
                lastActionAt = now
                mainHandler.post {
                    listener.onVoiceStatus("Voice · \"$spokenClean\"", voiceEnabled)
                    listener.onVoiceCommand(action, spokenClean)
                }
            }
            } finally {
                try {
                    if (recorderRecording) recorder.stop()
                } catch (_: Exception) {
                }
                try { recorder.release() } catch (_: Exception) {}
                try { cmdRec.close() } catch (_: Exception) {}
                try { closeRec.close() } catch (_: Exception) {}
                try { dictRec.close() } catch (_: Exception) {}
                try { enInRec?.close() } catch (_: Exception) {}
                try { hiRec?.close() } catch (_: Exception) {}
                try { voskModel?.close() } catch (_: Exception) {}
                try { enInModel?.close() } catch (_: Exception) {}
                try { hiModel?.close() } catch (_: Exception) {}
                voskModel = null
                enInModel = null
                hiModel = null
            }
        } catch (_: Throwable) {
            if (running) {
                mainHandler.post { startAndroidSpeechFallback() }
            }
        }
    }

    private fun commitDictation(parts: MutableList<String>, tail: String, reason: Boolean) {
        val raw = (parts + listOfNotNull(tail.takeIf { it.isNotBlank() })).joinToString(" ").trim()
        parts.clear()
        dictationActive = false
        val cleaned = cleanDictationText(raw, forceCloseStrip = reason, languageMode = dictationLanguageMode)
        mainHandler.post {
            listener.onWisprState(false, "", 0f)
            listener.onWisprCommit(cleaned, reason)
        }
    }

    private fun ensureSpeechRecognizer(): Boolean {
        if (speechRecognizer != null) return true
        if (!SpeechRecognizer.isRecognitionAvailable(context)) return false
        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(context).apply {
            setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {
                    lastRmsLevel = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
                    if (dictationActive) listener.onWisprState(true, lastSpeechDictPartial, lastRmsLevel)
                }
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onError(error: Int) {
                    if (speechDictationActive) {
                        val elapsed = SystemClock.uptimeMillis() - dictationStartedAt
                        val isTransient =
                            error == SpeechRecognizer.ERROR_NO_MATCH ||
                                error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT ||
                                error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY ||
                                error == SpeechRecognizer.ERROR_CLIENT
                        if (isTransient && elapsed < 5200L && speechRetryCount < 3 && lastSpeechDictPartial.isBlank()) {
                            speechRetryCount += 1
                            mainHandler.postDelayed({ if (running && speechDictationActive) launchSpeechPass() }, 180L)
                            return
                        }
                        if (!speechFallbackActive && voskModel != null && error != SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS && lastSpeechDictPartial.isBlank()) {
                            speechDictationActive = false
                            pauseAudioForSpeech = false
                            listener.onWisprState(true, "Listening Offline (Vosk · ${languageDisplayName(dictationLanguageMode)})…", 0f)
                            return
                        }
                        val partial = lastSpeechDictPartial.trim()
                        lastSpeechDictPartial = ""
                        speechDictationActive = false
                        dictationActive = false
                        pauseAudioForSpeech = false
                        val cleaned = cleanDictationText(partial, forceCloseStrip = false, languageMode = dictationLanguageMode)
                        listener.onWisprState(false, "", 0f)
                        listener.onWisprCommit(cleaned, false)
                        return
                    }
                    if (running && speechFallbackActive && error != SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        val isQuiet =
                            error == SpeechRecognizer.ERROR_NO_MATCH ||
                                error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
                        if (isQuiet) {
                            fallbackErrorStreak = 0
                        } else {
                            fallbackErrorStreak += 1
                        }
                        val delay = when {
                            isQuiet -> 240L
                            fallbackErrorStreak <= 5 -> 500L
                            else -> 1600L
                        }
                        mainHandler.postDelayed({ if (running && speechFallbackActive) launchSpeechPass() }, delay)
                    } else if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        speechFallbackActive = false
                        listener.onVoiceStatus("Mic permission needed", false)
                    }
                }
                override fun onResults(results: Bundle?) {
                    fallbackErrorStreak = 0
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
        return true
    }

    private fun startAndroidSpeechDictation() {
        if (!running || !dictationActive || !speechDictationActive) {
            pauseAudioForSpeech = false
            return
        }
        if (!ensureSpeechRecognizer()) {
            speechDictationActive = false
            pauseAudioForSpeech = false
            return
        }
        launchSpeechPass()
    }

    private fun startAndroidSpeechFallback() {
        if (!running || speechFallbackActive) return
        if (!ensureSpeechRecognizer()) {
            listener.onVoiceStatus("Voice engine unavailable", false)
            return
        }
        speechFallbackActive = true
        listener.onVoiceStatus("Android Voice Ready", voiceEnabled)
        launchSpeechPass()
    }

    private fun launchSpeechPass() {
        if (!running || (!speechFallbackActive && !speechDictationActive)) return
        val langTag = if (dictationActive) {
            bcp47ForMode(dictationLanguageMode)
        } else {
            "en-IN"
        }
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, langTag)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, langTag)
            if (dictationActive && dictationLanguageMode == "hinglish") {
                putExtra(RecognizerIntent.EXTRA_ONLY_RETURN_LANGUAGE_PREFERENCE, false)
            }
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 2200L)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try {
            speechRecognizer?.startListening(intent)
        } catch (_: Exception) {
            if (speechDictationActive && !speechFallbackActive) {
                speechDictationActive = false
                pauseAudioForSpeech = false
            }
        }
    }

    private fun handleFallbackText(raw: String, conf: Float, isFinal: Boolean) {
        if (dictationActive) {
            val hasClose = hasCloseWisprSuffix(raw)
            val cleaned = cleanDictationText(raw, forceCloseStrip = hasClose, languageMode = dictationLanguageMode)
            if (cleaned.isNotBlank()) {
                lastSpeechDictPartial = cleaned
            }
            if (raw.isNotBlank()) {
                listener.onWisprState(true, cleaned.ifBlank { "Listening (${languageDisplayName(dictationLanguageMode)})…" }, lastRmsLevel)
            }
            if (hasClose || isFinal) {
                val commitText = if (cleaned.isNotBlank()) cleaned else lastSpeechDictPartial
                lastSpeechDictPartial = ""
                dictationActive = false
                speechDictationActive = false
                pauseAudioForSpeech = false
                if (hasClose) {
                    try {
                        speechRecognizer?.cancel()
                    } catch (_: Exception) {
                    }
                }
                listener.onWisprState(false, "", 0f)
                if (commitText.isNotBlank() || hasClose) {
                    listener.onWisprCommit(commitText, hasClose)
                }
            }
            return
        }
        if (raw.isBlank() || !voiceEnabled) return
        val norm = normalizeVoicePhrase(raw)
        if (!isFinal && (incompletePrefixes.contains(norm) || ambiguousCompletePrefixes.contains(norm))) return
        val minFallbackConf = if (norm in setOf("mini", "close", "hide", "sleep", "shadow", "exit", "quit")) 0.72f else 0.56f
        val action = parseVoicePhrase(raw, conf, minFallbackConf) ?: return
        if (!isFinal && action in setOf("mini", "hide", "exit")) return
        val now = SystemClock.uptimeMillis()
        if (action.startsWith("wispr_lang:")) {
            if (now - lastActionAt < 450L) return
            lastActionAt = now
            val mode = action.substringAfter(":")
            setDictationLanguageMode(mode)
            listener.onVoiceCommand(action, raw)
            return
        }
        if (action == "wispr_open" || action.startsWith("wispr_open:")) {
            if (now - lastActionAt < 500L) return
            lastActionAt = now
            val langOverride = if (action.contains(":")) action.substringAfter(":") else null
            openWispr(langOverride)
            listener.onVoiceCommand(action, raw)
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
            val conf = if (cnt > 0) (sum / cnt).toFloat() else if (txt.isNotBlank()) 0.50f else 0f
            txt to conf
        } catch (_: Exception) {
            fallback to if (fallback.isNotBlank()) 0.70f else 0f
        }
    }

    private fun normalizeAndBoostMic(samples: ShortArray, len: Int): Float {
        if (len <= 0) return 0f
        var meanSum = 0L
        for (i in 0 until len) meanSum += samples[i].toInt()
        val dcOffset = (meanSum / len).toInt()
        var peak = 0
        var sumSq = 0.0
        for (i in 0 until len) {
            val centered = (samples[i].toInt() - dcOffset).coerceIn(Short.MIN_VALUE.toInt(), Short.MAX_VALUE.toInt())
            samples[i] = centered.toShort()
            val v = kotlin.math.abs(centered)
            if (v > peak) peak = v
        }
        // Gently amplify quiet Android phone/tablet mic frames before Vosk sees them
        val gain = if (peak in 20..6200) (7200f / peak).coerceAtMost(8.5f) else 1f
        for (i in 0 until len) {
            val raw = if (gain > 1.05f) {
                (samples[i] * gain).toInt().coerceIn(Short.MIN_VALUE.toInt(), Short.MAX_VALUE.toInt()).also {
                    samples[i] = it.toShort()
                }
            } else {
                samples[i].toInt()
            }
            val norm = raw / 32768.0
            sumSq += norm * norm
        }
        val rms = sqrt(sumSq / len.coerceAtLeast(1))
        if (rms < 0.0007f) return 0f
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

        data class WisprLanguageOption(
            val code: String,
            val label: String,
            val shortLabel: String,
            val bcp47: String,
            val aliases: List<String>,
        )

        const val DEFAULT_WISPR_LANGUAGE = "en"

        val WISPR_LANGUAGES: List<WisprLanguageOption> = listOf(
            WisprLanguageOption("en", "English (IN / Global)", "EN", "en-IN", listOf("english", "indian english", "en-in", "en-us", "en-gb")),
            WisprLanguageOption("hinglish", "Hinglish (हिन्दी + EN)", "Hinglish", "hi-IN", listOf("bilingual", "hindi english", "hindi + english")),
            WisprLanguageOption("hi", "हिन्दी (Devanagari)", "हिन्दी", "hi-IN", listOf("hindi", "proper hindi", "hi-in")),
            WisprLanguageOption("bn", "বাংলা (Bengali)", "BN", "bn-IN", listOf("bengali", "bangla")),
            WisprLanguageOption("ta", "தமிழ் (Tamil)", "TA", "ta-IN", listOf("tamil")),
            WisprLanguageOption("te", "తెలుగు (Telugu)", "TE", "te-IN", listOf("telugu")),
            WisprLanguageOption("mr", "मराठी (Marathi)", "MR", "mr-IN", listOf("marathi")),
            WisprLanguageOption("pa", "ਪੰਜਾਬੀ (Punjabi)", "PA", "pa-IN", listOf("punjabi")),
            WisprLanguageOption("gu", "ગુજરાતી (Gujarati)", "GU", "gu-IN", listOf("gujarati")),
            WisprLanguageOption("kn", "ಕನ್ನಡ (Kannada)", "KN", "kn-IN", listOf("kannada")),
            WisprLanguageOption("ml", "മലയാളം (Malayalam)", "ML", "ml-IN", listOf("malayalam")),
            WisprLanguageOption("ne", "नेपाली (Nepali)", "NE", "ne-NP", listOf("nepali")),
            WisprLanguageOption("ur", "اردو (Urdu)", "UR", "ur-IN", listOf("urdu")),
            WisprLanguageOption("ar", "العربية (Arabic)", "AR", "ar-SA", listOf("arabic")),
            WisprLanguageOption("es", "Español (Spanish)", "ES", "es-ES", listOf("spanish", "espanol")),
            WisprLanguageOption("fr", "Français (French)", "FR", "fr-FR", listOf("french", "francais")),
            WisprLanguageOption("de", "Deutsch (German)", "DE", "de-DE", listOf("german", "deutsch")),
            WisprLanguageOption("pt", "Português (Portuguese)", "PT", "pt-PT", listOf("portuguese", "portugues")),
            WisprLanguageOption("it", "Italiano (Italian)", "IT", "it-IT", listOf("italian", "italiano")),
            WisprLanguageOption("nl", "Nederlands (Dutch)", "NL", "nl-NL", listOf("dutch", "nederlands")),
            WisprLanguageOption("ru", "Русский (Russian)", "RU", "ru-RU", listOf("russian")),
            WisprLanguageOption("uk", "Українська (Ukrainian)", "UK", "uk-UA", listOf("ukrainian")),
            WisprLanguageOption("pl", "Polski (Polish)", "PL", "pl-PL", listOf("polish", "polski")),
            WisprLanguageOption("tr", "Türkçe (Turkish)", "TR", "tr-TR", listOf("turkish", "turkce")),
            WisprLanguageOption("fa", "فارسی (Persian / Farsi)", "FA", "fa-IR", listOf("persian", "farsi")),
            WisprLanguageOption("ja", "日本語 (Japanese)", "JA", "ja-JP", listOf("japanese")),
            WisprLanguageOption("ko", "한국어 (Korean)", "KO", "ko-KR", listOf("korean")),
            WisprLanguageOption("zh", "中文 (Chinese Mandarin)", "ZH", "zh-CN", listOf("chinese", "mandarin")),
            WisprLanguageOption("vi", "Tiếng Việt (Vietnamese)", "VI", "vi-VN", listOf("vietnamese")),
            WisprLanguageOption("th", "ไทย (Thai)", "TH", "th-TH", listOf("thai")),
            WisprLanguageOption("id", "Bahasa Indonesia (Indonesian)", "ID", "id-ID", listOf("indonesian")),
            WisprLanguageOption("ms", "Bahasa Melayu (Malay)", "MS", "ms-MY", listOf("malay")),
            WisprLanguageOption("tl", "Tagalog (Filipino)", "TL", "fil-PH", listOf("tagalog", "filipino")),
            WisprLanguageOption("sv", "Svenska (Swedish)", "SV", "sv-SE", listOf("swedish", "svenska")),
            WisprLanguageOption("no", "Norsk (Norwegian)", "NO", "nb-NO", listOf("norwegian", "norsk")),
            WisprLanguageOption("da", "Dansk (Danish)", "DA", "da-DK", listOf("danish", "dansk")),
            WisprLanguageOption("fi", "Suomi (Finnish)", "FI", "fi-FI", listOf("finnish", "suomi")),
            WisprLanguageOption("el", "Ελληνικά (Greek)", "EL", "el-GR", listOf("greek")),
            WisprLanguageOption("he", "עברית (Hebrew)", "HE", "he-IL", listOf("hebrew")),
            WisprLanguageOption("ro", "Română (Romanian)", "RO", "ro-RO", listOf("romanian", "romana")),
            WisprLanguageOption("sw", "Kiswahili (Swahili)", "SW", "sw-KE", listOf("swahili", "kiswahili")),
            WisprLanguageOption("af", "Afrikaans", "AF", "af", listOf("afrikaans")),
            WisprLanguageOption("am", "አማርኛ (Amharic)", "AM", "am", listOf("amharic")),
            WisprLanguageOption("as", "অসমীয়া (Assamese)", "AS", "as", listOf("assamese")),
            WisprLanguageOption("az", "Azərbaycanca (Azerbaijani)", "AZ", "az", listOf("azerbaijani")),
            WisprLanguageOption("ba", "Башҡортса (Bashkir)", "BA", "ba", listOf("bashkir")),
            WisprLanguageOption("be", "Беларуская (Belarusian)", "BE", "be", listOf("belarusian")),
            WisprLanguageOption("bg", "Български (Bulgarian)", "BG", "bg", listOf("bulgarian")),
            WisprLanguageOption("bo", "བོད་ཡིག (Tibetan)", "BO", "bo", listOf("tibetan")),
            WisprLanguageOption("br", "Brezhoneg (Breton)", "BR", "br", listOf("breton")),
            WisprLanguageOption("bs", "Bosanski (Bosnian)", "BS", "bs", listOf("bosnian")),
            WisprLanguageOption("ca", "Català (Catalan)", "CA", "ca", listOf("catalan")),
            WisprLanguageOption("cs", "Čeština (Czech)", "CS", "cs", listOf("czech")),
            WisprLanguageOption("cy", "Cymraeg (Welsh)", "CY", "cy", listOf("welsh")),
            WisprLanguageOption("et", "Eesti (Estonian)", "ET", "et", listOf("estonian")),
            WisprLanguageOption("eu", "Euskara (Basque)", "EU", "eu", listOf("basque")),
            WisprLanguageOption("fo", "Føroyskt (Faroese)", "FO", "fo", listOf("faroese")),
            WisprLanguageOption("gl", "Galego (Galician)", "GL", "gl", listOf("galician")),
            WisprLanguageOption("ha", "Hausa", "HA", "ha", listOf("hausa")),
            WisprLanguageOption("haw", "ʻŌlelo Hawaiʻi (Hawaiian)", "HAW", "haw", listOf("hawaiian")),
            WisprLanguageOption("hr", "Hrvatski (Croatian)", "HR", "hr", listOf("croatian")),
            WisprLanguageOption("ht", "Kreyòl Ayisyen (Haitian Creole)", "HT", "ht", listOf("haitian creole")),
            WisprLanguageOption("hu", "Magyar (Hungarian)", "HU", "hu", listOf("hungarian")),
            WisprLanguageOption("hy", "Հայերեն (Armenian)", "HY", "hy", listOf("armenian")),
            WisprLanguageOption("is", "Íslenska (Icelandic)", "IS", "is", listOf("icelandic")),
            WisprLanguageOption("jw", "Basa Jawa (Javanese)", "JW", "jv-ID", listOf("javanese")),
            WisprLanguageOption("ka", "ქართული (Georgian)", "KA", "ka", listOf("georgian")),
            WisprLanguageOption("kk", "Қазақша (Kazakh)", "KK", "kk", listOf("kazakh")),
            WisprLanguageOption("km", "ភាសាខ្មែរ (Khmer)", "KM", "km", listOf("khmer")),
            WisprLanguageOption("la", "Latina (Latin)", "LA", "la", listOf("latin")),
            WisprLanguageOption("lb", "Lëtzebuergesch (Luxembourgish)", "LB", "lb", listOf("luxembourgish")),
            WisprLanguageOption("ln", "Lingála (Lingala)", "LN", "ln", listOf("lingala")),
            WisprLanguageOption("lo", "ລາວ (Lao)", "LO", "lo", listOf("lao")),
            WisprLanguageOption("lt", "Lietuvių (Lithuanian)", "LT", "lt", listOf("lithuanian")),
            WisprLanguageOption("lv", "Latviešu (Latvian)", "LV", "lv", listOf("latvian")),
            WisprLanguageOption("mg", "Malagasy", "MG", "mg", listOf("malagasy")),
            WisprLanguageOption("mi", "Te Reo Māori (Maori)", "MI", "mi", listOf("maori")),
            WisprLanguageOption("mk", "Македонски (Macedonian)", "MK", "mk", listOf("macedonian")),
            WisprLanguageOption("mn", "Монгол (Mongolian)", "MN", "mn", listOf("mongolian")),
            WisprLanguageOption("mt", "Malti (Maltese)", "MT", "mt", listOf("maltese")),
            WisprLanguageOption("my", "မြန်မာ (Burmese)", "MY", "my", listOf("burmese", "myanmar")),
            WisprLanguageOption("nn", "Nynorsk (Norwegian Nynorsk)", "NN", "nn", listOf("nynorsk")),
            WisprLanguageOption("oc", "Occitan", "OC", "oc", listOf("occitan")),
            WisprLanguageOption("ps", "پښتو (Pashto)", "PS", "ps", listOf("pashto")),
            WisprLanguageOption("sa", "संस्कृतम् (Sanskrit)", "SA", "sa", listOf("sanskrit")),
            WisprLanguageOption("sd", "سنڌي (Sindhi)", "SD", "sd", listOf("sindhi")),
            WisprLanguageOption("si", "සිංහල (Sinhala)", "SI", "si", listOf("sinhala")),
            WisprLanguageOption("sk", "Slovenčina (Slovak)", "SK", "sk", listOf("slovak")),
            WisprLanguageOption("sl", "Slovenščina (Slovenian)", "SL", "sl", listOf("slovenian")),
            WisprLanguageOption("sn", "chiShona (Shona)", "SN", "sn", listOf("shona")),
            WisprLanguageOption("so", "Soomaali (Somali)", "SO", "so", listOf("somali")),
            WisprLanguageOption("sq", "Shqip (Albanian)", "SQ", "sq", listOf("albanian")),
            WisprLanguageOption("sr", "Српски (Serbian)", "SR", "sr", listOf("serbian")),
            WisprLanguageOption("su", "Basa Sunda (Sundanese)", "SU", "su", listOf("sundanese")),
            WisprLanguageOption("tg", "Тоҷикӣ (Tajik)", "TG", "tg", listOf("tajik")),
            WisprLanguageOption("tk", "Türkmençe (Turkmen)", "TK", "tk", listOf("turkmen")),
            WisprLanguageOption("tt", "Татарча (Tatar)", "TT", "tt", listOf("tatar")),
            WisprLanguageOption("uz", "Oʻzbekcha (Uzbek)", "UZ", "uz", listOf("uzbek")),
            WisprLanguageOption("yi", "ייִדיש (Yiddish)", "YI", "yi", listOf("yiddish")),
            WisprLanguageOption("yo", "Yorùbá (Yoruba)", "YO", "yo", listOf("yoruba")),
            WisprLanguageOption("yue", "粵語 (Cantonese)", "YUE", "yue-Hant-HK", listOf("cantonese")),
        )

        private val wisprLanguageMap: Map<String, WisprLanguageOption> =
            WISPR_LANGUAGES.associateBy { it.code }

        private val wisprAliasToCode: Map<String, String> = buildMap {
            for (entry in WISPR_LANGUAGES) {
                put(entry.code, entry.code)
                for (alias in entry.aliases) {
                    put(alias, entry.code)
                }
            }
        }

        fun normalizeLanguageMode(mode: String?): String {
            val clean = mode?.trim()?.lowercase(Locale.US)?.replace("_", "-") ?: return DEFAULT_WISPR_LANGUAGE
            if (clean.isBlank()) return DEFAULT_WISPR_LANGUAGE
            if (wisprLanguageMap.containsKey(clean)) return clean
            wisprAliasToCode[clean]?.let { return it }
            val spaced = clean.replace("-", " ")
            wisprAliasToCode[spaced]?.let { return it }
            return DEFAULT_WISPR_LANGUAGE
        }

        fun languageDisplayName(mode: String): String {
            val key = normalizeLanguageMode(mode)
            return wisprLanguageMap[key]?.label ?: "English (IN / Global)"
        }

        fun shortLanguageTag(mode: String): String {
            val key = normalizeLanguageMode(mode)
            return wisprLanguageMap[key]?.shortLabel ?: key.uppercase(Locale.US)
        }

        fun bcp47ForMode(mode: String): String {
            val key = normalizeLanguageMode(mode)
            return wisprLanguageMap[key]?.bcp47 ?: "en-IN"
        }

        fun searchLanguages(query: String): List<WisprLanguageOption> {
            val needle = query.trim().lowercase(Locale.US)
            if (needle.isEmpty()) return WISPR_LANGUAGES
            return WISPR_LANGUAGES.filter { entry ->
                entry.code.contains(needle) ||
                    entry.label.lowercase(Locale.US).contains(needle) ||
                    entry.aliases.any { it.contains(needle) }
            }
        }

        fun normalizeVoicePhrase(phrase: String): String {
            var s = phrase.lowercase(Locale.US).replace(Regex("[^a-z0-9\\s]+"), " ")
            s = s.replace(Regex("\\s+"), " ").trim()
            if (s.startsWith("listening ", ignoreCase = true) || s.startsWith("listening offline ", ignoreCase = true)) {
                return ""
            }
            s = s.replace(Regex("\\b(?:hinglish|hindi\\s+plus\\s+english|hindi\\s+and\\s+english)\\b"), "hindi english")
            s = s.replace(Regex("\\b(?:gesture\\s*flow|just\\s*a\\s*flow|just\\s*airflow|jest\\s*airflow)\\b"), "gestureflow")
            s = s.replace(Regex("\\bfullscreen\\b"), "full screen")
            s = s.replace(Regex("\\ba\\s+i\\b"), "ai")
            s = s.replace(Regex("\\b(?:listener|listner|whisper|whispr|wispar|vesper|whisp|with\\s+spear|with\\s+severe|this\\s+per)\\b"), "wispr")
            return s
        }

        fun parseVoicePhrase(phrase: String, confidence: Float = 1f, minConfidence: Float = 0.45f): String? {
            if (confidence < minConfidence) return null
            val norm = normalizeVoicePhrase(phrase)
            if (norm.isBlank()) return null
            val words = norm.split(" ")

            val spokenLang: String? = when {
                words.contains("hindi") && words.contains("english") -> "hinglish"
                words.contains("hindi") -> "hi"
                words.contains("english") -> "en"
                else -> words.firstNotNullOfOrNull { if (it.length >= 3) wisprAliasToCode[it] else null }
            }

            if (words.contains("wispr")) {
                if (words.any { it in setOf("close", "clothes", "closed", "stop", "exit", "end") }) return "wispr_close"
                if (words.any { it in setOf("open", "start", "english", "hindi", "bilingual") } || spokenLang != null) {
                    if (spokenLang != null) return "wispr_open:$spokenLang"
                    return "wispr_open"
                }
            }

            if (norm == "hindi english" || norm == "hindi english mode" || norm == "bilingual mode" || norm == "switch to hindi english" || norm == "use hindi english" || norm == "open hindi english") {
                return "wispr_lang:hinglish"
            }
            if (norm == "hindi mode" || norm == "switch to hindi" || norm == "use proper hindi" || norm == "use hindi") {
                return "wispr_lang:hi"
            }
            if (norm == "english mode" || norm == "switch to english" || norm == "use english" || norm == "indian english") {
                return "wispr_lang:en"
            }
            if (spokenLang != null && words.any { it in setOf("mode", "use", "switch") }) {
                return "wispr_lang:$spokenLang"
            }

            if (words.contains("voice")) {
                val on = words.any { it in setOf("on", "enable", "start", "activate", "unmute") }
                val off = words.any { it in setOf("off", "disable", "stop", "mute") }
                if (on) return "voice_on"
                if (off) return "voice_off"
            }
            if (norm == "mute" || norm == "unmute") {
                return if (norm == "mute") "voice_off" else "voice_on"
            }
            if (words.contains("mirror")) {
                val on = words.any { it in setOf("on", "enable") }
                val off = words.any { it in setOf("off", "disable") }
                if (on) return "mirror_on"
                if (off) return "mirror_off"
                return "mirror_toggle"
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
                val on = words.any { it in setOf("on", "enable", "start", "activate", "resume") }
                val off = words.any { it in setOf("off", "disable", "stop", "deactivate", "pause") }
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

            if (words.contains("all")) {
                if (words.any { it in setOf("start", "on", "enable", "activate") }) return "start_all"
                if (words.any { it in setOf("stop", "off", "disable", "deactivate") }) return "stop_all"
            }

            if (norm == "normal screen" || norm.contains("full screen")) {
                return if (norm == "normal screen" || words.any { it in setOf("exit", "leave", "off", "close", "stop", "disable", "normal", "restore") }) {
                    "fullscreen_off"
                } else {
                    "fullscreen_on"
                }
            }
            if (words.any { it in setOf("expand", "expanded", "maximize", "maximise") }) return "expand"

            if (words.contains("display") || words.contains("guide")) return "guide_open"
            if (words.any { it in setOf("repository", "repositories", "repo") }) return "repo_open"
            val hasOpenOrShow = words.contains("open") || words.contains("show")
            if (hasOpenOrShow && words.contains("gestures")) return "tab_gestures"
            if (hasOpenOrShow && words.contains("share")) return "tab_share"
            if (hasOpenOrShow && words.contains("tune")) return "tab_tune"
            if (hasOpenOrShow && (words.contains("settings") || words.contains("specs"))) return "tab_specs"
            if (words.contains("privacy") || words.contains("terms")) return "tab_privacy"

            if (
                norm == "mini" || norm == "minimize" ||
                norm == "go mini" || norm == "open mini" ||
                norm.contains("mini view") || norm.contains("mini mode") ||
                norm.contains("minimize window") || norm.contains("minimize gestureflow") ||
                (words.contains("mini") && words.contains("gestureflow"))
            ) {
                return "mini"
            }
            if (
                norm == "exit" || norm == "quit" ||
                ((words.contains("exit") || words.contains("quit")) && words.contains("gestureflow"))
            ) {
                return "exit"
            }
            if (
                norm == "close" || norm == "hide" || norm == "sleep" ||
                norm.contains("shadow sleep") || norm == "go to tray" ||
                norm.contains("close gestureflow") || norm.contains("hide gestureflow") ||
                norm.contains("close app") || norm.contains("close window") ||
                norm.contains("hide app") || norm.contains("hide window")
            ) {
                return "hide"
            }
            if (words.any { it in setOf("arise", "arises", "wake", "show") } || norm == "open" || norm == "open app" || (words.contains("open") && words.contains("gestureflow"))) {
                return "show"
            }
            return null
        }

        fun hasCloseWisprSuffix(text: String): Boolean {
            if (text.trim().endsWith("बंद करो")) return true
            val s = normalizeVoicePhrase(text)
            return Regex("(?:^|\\s)(?:check|cheque|chek)$|(?:close|stop|clothes|closed|exit|end)\\s+(?:wispr|listener)$|(?:wispr|listener)\\s+close$|band\\s+karo$").containsMatchIn(s)
        }

        fun cleanDictationText(
            raw: String,
            forceCloseStrip: Boolean = false,
            languageMode: String = "hinglish",
        ): String {
            val mode = normalizeLanguageMode(languageMode)
            var s = raw.trim()
            s = s.replace(
                Regex("^(?:open\\s+(?:listener|listner|wispr|whisper|whispr|vesper|with\\s+spear|with\\s+severe)(?:\\s+(?:in\\s+)?(?:indian\\s+english|proper\\s+hindi|hindi\\s+english|hinglish|hindi|english))?|(?:listener|listner|wispr|whisper)\\s+open)\\b[\\s,.:;-]*", RegexOption.IGNORE_CASE),
                "",
            )
            val closePattern = Regex(
                "[\\s,.:;-]*(?:(?:close|stop|clothes|closed|exit|end)\\s+(?:listener|listner|wispr|whisper|whispr|vesper|with\\s+spear|with\\s+severe)|(?:listener|listner|wispr|whisper)\\s+close|band\\s+karo|बंद\\s+करो|\\b(?:check|cheque|chek))[.!?]*$",
                RegexOption.IGNORE_CASE,
            )
            val hadCloseCmd = closePattern.containsMatchIn(s)
            s = s.replace(closePattern, "").trim()
            if (mode == "en" || mode == "hinglish") {
                s = s.replace(Regex("\\b(?:uh|um|erm)\\b", RegexOption.IGNORE_CASE), "")
                    .replace(Regex("\\b(?:drove\\s+them|dhruv\\s+gotham|dhruv\\s+gautham|drew\\s+gotham|dhruv\\s+got\\s+them)\\b", RegexOption.IGNORE_CASE), "Dhruv Gautam")
                    .replace(Regex("\\b(?:vansh\\s+chaudhary|once\\s+chaudhary|vansh\\s+choudhary|vansh\\s+chaudhry)\\b", RegexOption.IGNORE_CASE), "Vansh Chaudhary")
                    .replace(Regex("\\b(?:kaimnati|keimnati|carry\\s*minati|kerry\\s*minati|carrie\\s*minati|cari\\s*minati|kari\\s*minati|kairi\\s*minati|karri\\s*minati|carry\\s+me\\s+nati|carey\\s+minati|keriminati)\\b", RegexOption.IGNORE_CASE), "CarryMinati")
                    .replace(Regex("\\b(?:tanmay\\s+bhatt|tanmay\\s+bhat|tanmay\\s+bat|tanmay\\s+but|thanmay\\s+bhatt?)\\b", RegexOption.IGNORE_CASE), "Tanmay Bhat")
                    .replace(Regex("\\b(?:thanmay|tonmay|tan\\s+mai|tan\\s+may|tanmy|tanmei)\\b", RegexOption.IGNORE_CASE), "Tanmay")
                    .replace(Regex("\\b(?:ajey\\s+nagar|ajay\\s+nager|ajay\\s+nagar)\\b", RegexOption.IGNORE_CASE), "Ajey Nagar")
                    .replace(Regex("\\b(?:bhuvan\\s+bam|bhuvan\\s+bomb|bhuwan\\s+bam|bhuvan\\s+bum)\\b", RegexOption.IGNORE_CASE), "Bhuvan Bam")
                    .replace(Regex("\\b(?:ashish\\s+chanchlani|aashish\\s+chanchlani|ashish\\s+chanclani)\\b", RegexOption.IGNORE_CASE), "Ashish Chanchlani")
                    .replace(Regex("\\b(?:triggered\\s+insaan|triggered\\s+insan|triggred\\s+insaan)\\b", RegexOption.IGNORE_CASE), "Triggered Insaan")
                    .replace(Regex("\\b(?:samay\\s+raina|samai\\s+raina|samey\\s+raina)\\b", RegexOption.IGNORE_CASE), "Samay Raina")
                    .replace(Regex("\\b(?:dhruv\\s+rathee|dhruv\\s+rathi)\\b", RegexOption.IGNORE_CASE), "Dhruv Rathee")
                    .replace(Regex("\\b(?:virat\\s+kohli|virat\\s+koli)\\b", RegexOption.IGNORE_CASE), "Virat Kohli")
                    .replace(Regex("\\b(?:m\\.?\\s*s\\.?\\s*dhoni|ms\\s+doni)\\b", RegexOption.IGNORE_CASE), "MS Dhoni")
                    .replace(Regex("\\b(?:or|of)\\s+(?:just\\s+airflow|jest\\s+airflow|chest\\s+airflow|just\\s+air\\s+flow|gesture\\s*flow)(?:\\s+(?:ai|a\\s+i|a\\s+clause|a))?\\b", RegexOption.IGNORE_CASE), "of GestureFlow AI")
                    .replace(Regex("\\b(?:just\\s+airflow|jest\\s+airflow|chest\\s+airflow|just\\s+air\\s+flow|gesture\\s*flow)(?:\\s+(?:ai|a\\s+i|a\\s+clause))?\\b", RegexOption.IGNORE_CASE), "GestureFlow AI")
                    .replace(Regex("\\b(?:open\\s+(?:wispr|whisper|vesper|with\\s+spear))\\b", RegexOption.IGNORE_CASE), "OpenWhispr")
                    .replace(Regex("\\b(?:blue\\s*stacks)\\b", RegexOption.IGNORE_CASE), "BlueStacks")
                    .replace(Regex("\\b(?:cursor\\s*flow)\\b", RegexOption.IGNORE_CASE), "CursorFlow")
                    .replace(Regex("\\b(?:anti\\s*gravity)\\b", RegexOption.IGNORE_CASE), "Antigravity")
                    .replace(Regex("\\b(?:media\\s*pipe)\\b", RegexOption.IGNORE_CASE), "MediaPipe")
                    .replace(Regex("\\b(?:you\\s*tube)\\b", RegexOption.IGNORE_CASE), "YouTube")
                    .replace(Regex("\\b(?:whats\\s*app)\\b", RegexOption.IGNORE_CASE), "WhatsApp")
                    .replace(Regex("\\b(?:linked\\s*in)\\b", RegexOption.IGNORE_CASE), "LinkedIn")
                    .replace(Regex("\\b(?:git\\s*hub)\\b", RegexOption.IGNORE_CASE), "GitHub")
                    .replace(Regex("\\b(open|on|in|from|to|check)\\s+get\\s+up\\b", RegexOption.IGNORE_CASE)) { "${it.groupValues[1]} GitHub" }
                    .replace(Regex("\\b(the|a|an|i|to|in|is|it|of|and|my|we)\\s+\\1\\b", RegexOption.IGNORE_CASE), "$1")
                    .replace(Regex("\\bi\\b"), "I")
                    .replace(Regex("\\bi'(m|ve|ll|d)\\b", RegexOption.IGNORE_CASE)) { "I'${it.groupValues[1].lowercase(Locale.US)}" }
                    .replace(Regex("\\bim\\b", RegexOption.IGNORE_CASE), "I'm")
                    .replace(Regex("\\bdont\\b", RegexOption.IGNORE_CASE), "don't")
                    .replace(Regex("\\bcant\\b", RegexOption.IGNORE_CASE), "can't")
                    .replace(Regex("\\bwont\\b", RegexOption.IGNORE_CASE), "won't")
                    .replace(Regex("\\bdidnt\\b", RegexOption.IGNORE_CASE), "didn't")
                    .replace(Regex("\\bdoesnt\\b", RegexOption.IGNORE_CASE), "doesn't")
                    .replace(Regex("\\byoure\\b", RegexOption.IGNORE_CASE), "you're")
                    .replace(Regex("\\bthats\\b", RegexOption.IGNORE_CASE), "that's")
                    .replace(Regex("\\btheres\\b", RegexOption.IGNORE_CASE), "there's")
                    .replace(Regex("^(Hey|Hi|Hello)\\s+(?=my\\s+name\\s+is\\b)", RegexOption.IGNORE_CASE)) { "${it.groupValues[1]}, " }
            }
            if (hadCloseCmd || forceCloseStrip) {
                s = s.replace(Regex("[\\s,.:;-]+(?:the\\s+clause|a\\s+clause|clause)[.!?]*$", RegexOption.IGNORE_CASE), "").trim()
            }
            s = s.replace(Regex("\\s+"), " ").trim()
            if (s.startsWith("listening ", ignoreCase = true) || s.startsWith("listening offline ", ignoreCase = true)) {
                return ""
            }
            if (s.isNotEmpty() && s[0] in 'a'..'z') {
                s = s[0].uppercaseChar() + s.substring(1)
            }
            return s
        }
    }
}
