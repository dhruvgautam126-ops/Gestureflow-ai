package com.gestureflow.ai

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.camera.view.PreviewView
import androidx.lifecycle.LifecycleOwner
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.util.concurrent.CopyOnWriteArraySet

/**
 * Shared application-wide runtime holding one VoiceCommandManager & one GestureEngine so
 * Camera, All Gestures, Full-Screen Virtual Mouse, Desktop-Style Captions, and OpenWhispr
 * transition seamlessly between MainActivity, Floating Mini View, and Background Shadow Sleep.
 */
object GestureFlowRuntime : GestureEngine.Listener, VoiceCommandManager.Listener {

    interface Client {
        fun onRuntimeCameraState(active: Boolean, label: String, error: String?)
        fun onRuntimeGestureFrame(
            hands: List<CameraOverlayView.HandRenderState>,
            primaryGesture: String,
            actionLabel: String,
            cursorNormX: Float,
            cursorNormY: Float,
            isPinching: Boolean,
            leftClickEvent: Boolean,
            rightClickEvent: Boolean,
            doubleClickEvent: Boolean,
            dragEvent: FloatArray?,
            scrollDeltaY: Float,
            extraAction: String?,
            aiLatencyMs: Int,
            fps: Float,
            frameWidth: Int,
            frameHeight: Int,
        )
        fun onRuntimeVoiceStatus(engineLabel: String, listening: Boolean)
        fun onRuntimeVoiceCommand(action: String, spokenPhrase: String)
        fun onRuntimeWisprState(open: Boolean, partialText: String, rmsLevel: Float)
        fun onRuntimeWisprCommit(cleanedText: String, stoppedByCommand: Boolean)
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private val clients = CopyOnWriteArraySet<Client>()

    @Volatile var gestureEngine: GestureEngine? = null
        private set
    @Volatile var voiceManager: VoiceCommandManager? = null
        private set

    @Volatile var miniModeActive: Boolean = false
    @Volatile var allowBackgroundCamera: Boolean = false
    @Volatile var resumeCameraOnForeground: Boolean = false
    @Volatile var latestCaptionPrimary: String = "STANDBY"
    @Volatile var latestCaptionSecondary: String = "Hold hand in camera"
    @Volatile var latestCaptionPicked: Boolean = false
    @Volatile var latestLatencyMs: Int = 0
    @Volatile var latestFps: Float = 0f
    @Volatile var latestVoiceStatus: String = "Initializing Voice…"
    @Volatile var latestVoiceListening: Boolean = false
    @Volatile var latestWisprOpen: Boolean = false
    @Volatile var latestWisprText: String = ""
    @Volatile private var crashRecorderInstalled: Boolean = false

    fun installCrashRecorder(context: Context) {
        if (crashRecorderInstalled) return
        crashRecorderInstalled = true
        val appCtx = context.applicationContext
        val prev = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            try {
                val sw = StringWriter()
                throwable.printStackTrace(PrintWriter(sw))
                File(appCtx.filesDir, "last_crash.txt").writeText(
                    "Thread=${thread.name}\n${sw.toString().take(3500)}",
                )
            } catch (_: Throwable) {
            }
            prev?.uncaughtException(thread, throwable)
        }
    }

    fun readLastCrash(context: Context): String {
        return try {
            val f = File(context.applicationContext.filesDir, "last_crash.txt")
            if (f.isFile) f.readText().trim() else ""
        } catch (_: Throwable) {
            ""
        }
    }

    fun ensureInitialized(context: Context): Pair<GestureEngine, VoiceCommandManager> {
        val appCtx = context.applicationContext
        val prefs = appCtx.getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE)
        val existingGe = gestureEngine?.takeUnless { it.isClosedEngine() }
        val ge = existingGe ?: synchronized(this) {
            gestureEngine?.takeUnless { it.isClosedEngine() } ?: GestureEngine(appCtx, this).apply {
                sensitivity = prefs.getFloat("sensitivity", 1.35f)
                smoothing = prefs.getFloat("smoothing", 0.55f)
                clickHoldMs = prefs.getLong("clickHoldMs", 160L)
                scrollSpeed = prefs.getFloat("scrollSpeed", 1.25f)
                scrollMode = prefs.getString("scrollMode", "page") ?: "page"
                dwellEnabled = prefs.getBoolean("dwellEnabled", true)
                mouseEnabled = if (prefs.contains("mouseEnabled")) {
                    prefs.getBoolean("mouseEnabled", true)
                } else {
                    true
                }
            }.also { gestureEngine = it }
        }
        val vm = voiceManager ?: synchronized(this) {
            voiceManager ?: VoiceCommandManager(appCtx, this).apply {
                setDictationLanguageMode(
                    prefs.getString("wisprLanguageMode", VoiceCommandManager.DEFAULT_WISPR_LANGUAGE)
                        ?: VoiceCommandManager.DEFAULT_WISPR_LANGUAGE
                )
            }.also { voiceManager = it }
        }
        return ge to vm
    }

    fun registerClient(client: Client) {
        clients.add(client)
    }

    fun unregisterClient(client: Client) {
        clients.remove(client)
    }

    fun bindCameraTo(owner: LifecycleOwner, previewView: PreviewView) {
        if (!miniModeActive && !allowBackgroundCamera && owner is BackgroundCursorService) return
        val ge = gestureEngine ?: return
        if (ge.virtualHandEnabled) return
        ge.startCamera(owner, previewView)
    }

    fun lockCameraForBackground() {
        allowBackgroundCamera = false
        val ge = gestureEngine ?: return
        if (ge.virtualHandEnabled) return
        if (ge.isCameraRunning()) {
            resumeCameraOnForeground = true
            ge.stopCamera()
        }
    }

    override fun onCameraStateChanged(active: Boolean, label: String, error: String?) {
        mainHandler.post {
            for (c in clients) c.onRuntimeCameraState(active, label, error)
        }
    }

    override fun onGestureFrame(
        hands: List<CameraOverlayView.HandRenderState>,
        primaryGesture: String,
        actionLabel: String,
        cursorNormX: Float,
        cursorNormY: Float,
        isPinching: Boolean,
        leftClickEvent: Boolean,
        rightClickEvent: Boolean,
        doubleClickEvent: Boolean,
        dragEvent: FloatArray?,
        scrollDeltaY: Float,
        extraAction: String?,
        aiLatencyMs: Int,
        fps: Float,
        frameWidth: Int,
        frameHeight: Int,
    ) {
        latestLatencyMs = aiLatencyMs
        latestFps = fps
        latestCaptionPrimary = if (hands.isEmpty()) "SCANNING" else primaryGesture
        latestCaptionSecondary = actionLabel
        latestCaptionPicked = leftClickEvent || rightClickEvent || doubleClickEvent || dragEvent != null || extraAction != null
        mainHandler.post {
            for (c in clients) {
                c.onRuntimeGestureFrame(
                    hands, primaryGesture, actionLabel, cursorNormX, cursorNormY,
                    isPinching, leftClickEvent, rightClickEvent, doubleClickEvent, dragEvent,
                    scrollDeltaY, extraAction, aiLatencyMs, fps, frameWidth, frameHeight,
                )
            }
        }
    }

    override fun onVoiceStatus(engineLabel: String, listening: Boolean) {
        latestVoiceStatus = engineLabel
        latestVoiceListening = listening
        mainHandler.post {
            for (c in clients) c.onRuntimeVoiceStatus(engineLabel, listening)
        }
    }

    override fun onVoiceCommand(action: String, spokenPhrase: String) {
        mainHandler.post {
            for (c in clients) c.onRuntimeVoiceCommand(action, spokenPhrase)
        }
    }

    override fun onWisprState(open: Boolean, partialText: String, rmsLevel: Float) {
        latestWisprOpen = open
        if (partialText.isNotBlank()) latestWisprText = partialText
        mainHandler.post {
            for (c in clients) c.onRuntimeWisprState(open, partialText, rmsLevel)
        }
    }

    override fun onWisprCommit(cleanedText: String, stoppedByCommand: Boolean) {
        latestWisprOpen = false
        if (cleanedText.isNotBlank()) latestWisprText = cleanedText
        mainHandler.post {
            for (c in clients) c.onRuntimeWisprCommit(cleanedText, stoppedByCommand)
        }
    }
}
