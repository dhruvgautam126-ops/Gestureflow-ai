package com.gestureflow.ai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Canvas
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.text.TextUtils
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.camera.view.PreviewView
import androidx.core.app.NotificationCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry

/**
 * 24/7 Android Foreground Service providing:
 * - True draggable Floating Mini PiP over EVERY app (with Live Video, Upright Skeleton,
 *   Desktop-Style Live Captions, and Compact OpenWhispr Voice Bar + Language Selector)
 * - System-wide Full-Screen Virtual Mouse Pointer Arrow (`TYPE_APPLICATION_OVERLAY`)
 * - Bottom-center Desktop-Style Floating Caption Pill when hovering over other apps
 * - 24/7 Offline Vosk Voice Wake ("arise", "mini", "open wispr", "shadow sleep")
 */
class BackgroundCursorService : Service(), LifecycleOwner, GestureFlowRuntime.Client {

    private val lifecycleRegistry = LifecycleRegistry(this)
    override val lifecycle: Lifecycle
        get() = lifecycleRegistry

    private val mainHandler = Handler(Looper.getMainLooper())
    private var wakeLock: PowerManager.WakeLock? = null
    private var wm: WindowManager? = null

    // Draggable Mini Glass PiP Window
    private var miniWindow: LinearLayout? = null
    private var miniPreviewView: PreviewView? = null
    private var miniOverlayView: CameraOverlayView? = null
    private var miniCaptionLbl: TextView? = null
    private var miniCaptionSecLbl: TextView? = null
    private var miniWisprStatusLbl: TextView? = null
    private var miniWisprLangBtn: Button? = null
    private var miniWisprMicBtn: Button? = null
    private var miniCamBtn: Button? = null
    private var miniAiBtn: Button? = null
    private var miniMouseBtn: Button? = null

    // Bottom-center Desktop-Style Floating Caption Pill (click-through)
    private var floatingCaptionPill: TextView? = null

    // Full-screen Virtual Mouse Cursor Arrow Overlay (glides across entire screen)
    private var cursorArrowOverlay: CursorArrowOverlayView? = null
    private var cursorArrowLp: WindowManager.LayoutParams? = null

    private class CursorArrowOverlayView(context: Context) : View(context) {
        private val cursorHelper = VirtualMouseCursorView(context)
        var isPressedState: Boolean = false
        override fun onDraw(canvas: Canvas) {
            cursorHelper.drawArrowAt(
                canvas,
                MonochromeTheme.dpF(context, 4f),
                MonochromeTheme.dpF(context, 4f),
                isPressedState,
            )
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_CREATE)
        wm = getSystemService(Context.WINDOW_SERVICE) as? WindowManager
        GestureFlowRuntime.ensureInitialized(this)
        GestureFlowRuntime.registerClient(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        ensureChannel()
        acquireWakeLock()

        val notification = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val fgsType = if (Build.VERSION.SDK_INT >= 30) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC or
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA or
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            } else {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            }
            try {
                startForeground(NOTIFICATION_ID, notification, fgsType)
            } catch (_: Exception) {
                try {
                    startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
                } catch (_: Exception) {
                    stopSelfCleanly()
                    return START_NOT_STICKY
                }
            }
        } else {
            try {
                startForeground(NOTIFICATION_ID, notification)
            } catch (_: Exception) {
                stopSelfCleanly()
                return START_NOT_STICKY
            }
        }
        isRunning = true

        if (!lifecycleRegistry.currentState.isAtLeast(Lifecycle.State.STARTED)) {
            lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_START)
        }
        if (!lifecycleRegistry.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
            lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_RESUME)
        }

        val (_, voiceManager) = GestureFlowRuntime.ensureInitialized(this)
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            if (voiceManager.voiceEnabled) {
                voiceManager.start()
            }
        }

        when (intent?.action) {
            ACTION_STOP -> {
                GestureFlowRuntime.miniModeActive = false
                GestureFlowRuntime.lockCameraForBackground()
                removeMiniUiAndOverlays()
                stopSelfCleanly()
                return START_NOT_STICKY
            }
            ACTION_SHOW_MINI -> {
                GestureFlowRuntime.miniModeActive = true
                showMiniPipWindow()
            }
            ACTION_HIDE_MINI -> {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        isRunning = false
        GestureFlowRuntime.miniModeActive = false
        GestureFlowRuntime.unregisterClient(this)
        removeMiniUiAndOverlays()
        releaseWakeLock()
        try {
            lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_PAUSE)
            lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_STOP)
            lifecycleRegistry.handleLifecycleEvent(Lifecycle.Event.ON_DESTROY)
        } catch (_: Exception) {
        }
        super.onDestroy()
    }

    private fun stopSelfCleanly() {
        isRunning = false
        releaseWakeLock()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun dp(v: Float): Int = MonochromeTheme.dp(this, v)

    private fun showMiniPipWindow() {
        if (!Settings.canDrawOverlays(this) || wm == null) return
        if (miniWindow != null) {
            refreshMiniControls()
            miniPreviewView?.let { pv -> GestureFlowRuntime.bindCameraTo(this, pv) }
            return
        }

        val (gestureEngine, voiceManager) = GestureFlowRuntime.ensureInitialized(this)

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8f), dp(7f), dp(8f), dp(7f))
            background = MonochromeTheme.glassCardDrawable(
                this@BackgroundCursorService,
                bgColor = 0xF00B1320.toInt(),
                borderColor = MonochromeTheme.CYAN_ACCENT,
                radiusDp = 16f,
                strokeDp = 1.3f,
            )
        }

        fun makeMiniBtn(label: String, textColor: Int = MonochromeTheme.INK_PRIMARY, fill: Int = MonochromeTheme.BG_CARD_ALT, onClick: () -> Unit): Button =
            Button(this).apply {
                text = label
                isAllCaps = false
                setTextColor(textColor)
                textSize = 10.5f
                minHeight = 0
                minimumHeight = 0
                minWidth = 0
                minimumWidth = 0
                setPadding(dp(7f), dp(2f), dp(7f), dp(2f))
                background = MonochromeTheme.pillDrawable(this@BackgroundCursorService, fillColor = fill)
                setOnClickListener { onClick() }
            }

        // Row 1: Draggable Header (Mini + Expand + Sleep/Hide)
        val headerRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val titleLbl = TextView(this).apply {
            text = "● GestureFlow Mini"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 11f
            paint.isFakeBoldText = true
            isSingleLine = true
        }
        headerRow.addView(titleLbl, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        headerRow.addView(
            makeMiniBtn("⤢ Expand", MonochromeTheme.BG_OBSIDIAN, MonochromeTheme.CYAN_ACCENT) {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
                val arise = Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("arise", true)
                }
                startActivity(arise)
            },
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(27f)).apply { rightMargin = dp(4f) },
        )
        headerRow.addView(
            makeMiniBtn("—", MonochromeTheme.INK_SECONDARY) {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
            },
            LinearLayout.LayoutParams(dp(28f), dp(27f)),
        )
        card.addView(headerRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(5f) })

        // Row 2: Live Video Output + Upright 21-Landmark Skeleton Preview
        val videoBox = FrameLayout(this).apply {
            background = MonochromeTheme.glassCardDrawable(
                this@BackgroundCursorService,
                bgColor = 0xFF04070D.toInt(),
                radiusDp = 12f,
            )
            clipToOutline = true
        }
        val preview = PreviewView(this).apply {
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            scaleType = PreviewView.ScaleType.FILL_CENTER
        }
        val overlay = CameraOverlayView(this)
        videoBox.addView(preview, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        videoBox.addView(overlay, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        miniPreviewView = preview
        miniOverlayView = overlay
        card.addView(videoBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(142f)).apply { bottomMargin = dp(5f) })

        // Row 3: Two-line Desktop-Style Live Caption Block (small size)
        val captionCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8f), dp(4f), dp(8f), dp(4f))
            background = MonochromeTheme.glassCardDrawable(
                this@BackgroundCursorService,
                bgColor = 0xCC0D1726.toInt(),
                radiusDp = 10f,
                strokeDp = 0.8f,
            )
        }
        val capLbl = TextView(this).apply {
            text = "${GestureFlowRuntime.latestCaptionPrimary} · ${GestureFlowRuntime.latestCaptionSecondary}"
            setTextColor(MonochromeTheme.CYAN_ACCENT)
            textSize = 10.5f
            paint.isFakeBoldText = true
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
        }
        val capSec = TextView(this).apply {
            text = "Virtual Mouse ready · ${GestureFlowRuntime.latestVoiceStatus}"
            setTextColor(MonochromeTheme.INK_SECONDARY)
            textSize = 9.5f
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
        }
        captionCard.addView(capLbl)
        captionCard.addView(capSec)
        miniCaptionLbl = capLbl
        miniCaptionSecLbl = capSec
        card.addView(captionCard, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(5f) })

        // Row 4: Small OpenWhispr Bar (Language Pill + Mic Toggle + Compact Text Readout)
        val wisprRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val langBtn = makeMiniBtn(shortLangTag(voiceManager.dictationLanguageMode)) {
            val next = when (voiceManager.dictationLanguageMode) {
                "hinglish" -> "en"
                "en" -> "hi"
                else -> "hinglish"
            }
            voiceManager.setDictationLanguageMode(next)
            getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putString("wisprLanguageMode", next).apply()
            refreshMiniControls()
        }
        miniWisprLangBtn = langBtn
        wisprRow.addView(langBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(27f)).apply { rightMargin = dp(4f) })

        val wMicBtn = makeMiniBtn("Wispr") {
            voiceManager.toggleWispr()
            refreshMiniControls()
        }
        miniWisprMicBtn = wMicBtn
        wisprRow.addView(wMicBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(27f)).apply { rightMargin = dp(4f) })

        val wTextLbl = TextView(this).apply {
            val latest = GestureFlowRuntime.latestWisprText
            text = if (latest.isBlank()) "OpenWhispr…" else latest
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 10f
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
            setPadding(dp(8f), dp(4f), dp(8f), dp(4f))
            background = MonochromeTheme.pillDrawable(this@BackgroundCursorService)
            setOnClickListener {
                val clipTxt = GestureFlowRuntime.latestWisprText
                if (clipTxt.isNotBlank()) {
                    val clip = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                    clip?.setPrimaryClip(ClipData.newPlainText("OpenWhispr", clipTxt))
                    text = "Copied: $clipTxt"
                }
            }
        }
        miniWisprStatusLbl = wTextLbl
        wisprRow.addView(wTextLbl, LinearLayout.LayoutParams(0, dp(27f), 1f))
        card.addView(wisprRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(5f) })

        // Row 5: Quick Camera / AI / Virtual Mouse / Exit Controls
        val ctrlRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val camBtn = makeMiniBtn(if (gestureEngine.isCameraRunning()) "Cam" else "Cam OFF") {
            if (gestureEngine.isCameraRunning()) {
                gestureEngine.stopCamera()
            } else if (checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                miniPreviewView?.let { pv -> GestureFlowRuntime.bindCameraTo(this@BackgroundCursorService, pv) }
            }
            refreshMiniControls()
        }
        miniCamBtn = camBtn
        ctrlRow.addView(camBtn, LinearLayout.LayoutParams(0, dp(27f), 1f).apply { rightMargin = dp(4f) })

        val aiBtn = makeMiniBtn(if (gestureEngine.aiEnabled) "AI" else "AI OFF") {
            gestureEngine.aiEnabled = !gestureEngine.aiEnabled
            refreshMiniControls()
        }
        miniAiBtn = aiBtn
        ctrlRow.addView(aiBtn, LinearLayout.LayoutParams(0, dp(27f), 0.9f).apply { rightMargin = dp(4f) })

        val mouseBtn = makeMiniBtn(if (gestureEngine.mouseEnabled) "Mouse" else "M.OFF") {
            gestureEngine.mouseEnabled = !gestureEngine.mouseEnabled
            getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putBoolean("mouseEnabled", gestureEngine.mouseEnabled).apply()
            if (!gestureEngine.mouseEnabled) updateFloatingVirtualMouse(0.5f, 0.5f, false, false)
            refreshMiniControls()
        }
        miniMouseBtn = mouseBtn
        ctrlRow.addView(mouseBtn, LinearLayout.LayoutParams(0, dp(27f), 1.1f).apply { rightMargin = dp(4f) })

        ctrlRow.addView(
            makeMiniBtn("Exit", MonochromeTheme.CORAL) {
                GestureFlowRuntime.gestureEngine?.close()
                GestureFlowRuntime.voiceManager?.stop()
                GestureFlowRuntime.miniModeActive = false
                removeMiniUiAndOverlays()
                stopSelfCleanly()
            },
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(27f)),
        )
        card.addView(ctrlRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        val cardWidthPx = dp(242f)
        val lp = WindowManager.LayoutParams(
            cardWidthPx,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.END
            x = dp(10f)
            y = dp(64f)
        }

        // Make header cleanly draggable across any app
        var downX = 0f
        var downY = 0f
        var startX = 0
        var startY = 0
        headerRow.setOnTouchListener { _, ev ->
            val dm = resources.displayMetrics
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = ev.rawX
                    downY = ev.rawY
                    startX = lp.x
                    startY = lp.y
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - downX).toInt()
                    val dy = (ev.rawY - downY).toInt()
                    val maxX = (dm.widthPixels - cardWidthPx).coerceAtLeast(0)
                    val maxY = (dm.heightPixels - dp(120f)).coerceAtLeast(0)
                    lp.x = (startX - dx).coerceIn(0, maxX)
                    lp.y = (startY + dy).coerceIn(0, maxY)
                    try { wm?.updateViewLayout(card, lp) } catch (_: Exception) {}
                    true
                }
                else -> false
            }
        }

        try {
            wm?.addView(card, lp)
            miniWindow = card
            showFloatingCaptionPill()
            refreshMiniControls()
            if (checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                mainHandler.postDelayed({
                    if (miniWindow != null && miniPreviewView === preview) {
                        GestureFlowRuntime.bindCameraTo(this, preview)
                    }
                }, 95L)
            }
        } catch (_: Exception) {
        }
    }

    private fun shortLangTag(mode: String): String = VoiceCommandManager.shortLanguageTag(mode)

    private fun refreshMiniControls() {
        val ge = GestureFlowRuntime.gestureEngine ?: return
        val vm = GestureFlowRuntime.voiceManager ?: return
        miniCamBtn?.text = if (ge.isCameraRunning()) "Cam" else "Cam OFF"
        miniAiBtn?.apply {
            text = if (ge.aiEnabled) "AI" else "AI OFF"
            background = MonochromeTheme.pillDrawable(
                this@BackgroundCursorService,
                fillColor = if (ge.aiEnabled) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
            )
            setTextColor(if (ge.aiEnabled) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        miniMouseBtn?.apply {
            text = if (ge.mouseEnabled) "Mouse" else "M.OFF"
            background = MonochromeTheme.pillDrawable(
                this@BackgroundCursorService,
                fillColor = if (ge.mouseEnabled) MonochromeTheme.WHITE else MonochromeTheme.BG_CARD_ALT,
            )
            setTextColor(if (ge.mouseEnabled) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        miniWisprLangBtn?.text = shortLangTag(vm.dictationLanguageMode)
        miniWisprMicBtn?.apply {
            text = if (vm.dictationActive) "Stop" else "Wispr"
            background = MonochromeTheme.pillDrawable(
                this@BackgroundCursorService,
                fillColor = if (vm.dictationActive) MonochromeTheme.CORAL else MonochromeTheme.CYAN_ACCENT,
            )
            setTextColor(MonochromeTheme.BG_OBSIDIAN)
        }
    }

    private fun showFloatingCaptionPill() {
        if (!Settings.canDrawOverlays(this) || wm == null || floatingCaptionPill != null) return
        val pill = TextView(this).apply {
            text = "● ${GestureFlowRuntime.latestCaptionPrimary}  |  ${GestureFlowRuntime.latestCaptionSecondary}"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 11.5f
            paint.isFakeBoldText = true
            isSingleLine = true
            ellipsize = TextUtils.TruncateAt.END
            setPadding(dp(14f), dp(7f), dp(14f), dp(7f))
            background = MonochromeTheme.glassCardDrawable(
                this@BackgroundCursorService,
                bgColor = 0xE60B1320.toInt(),
                borderColor = MonochromeTheme.BORDER_BRIGHT,
                radiusDp = 999f,
                strokeDp = 1.1f,
            )
        }
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
            y = dp(24f)
        }
        try {
            wm?.addView(pill, lp)
            floatingCaptionPill = pill
        } catch (_: Exception) {
        }
    }

    private fun updateFloatingVirtualMouse(normX: Float, normY: Float, visible: Boolean, pressed: Boolean) {
        if (!visible || !Settings.canDrawOverlays(this) || wm == null || MonochromeTheme.hasHardwareMouse(this)) {
            removeCursorArrowOverlay()
            return
        }
        val (screenW, screenH) = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && wm != null) {
            val b = wm!!.currentWindowMetrics.bounds
            b.width().coerceAtLeast(1) to b.height().coerceAtLeast(1)
        } else {
            val pt = android.graphics.Point()
            @Suppress("DEPRECATION")
            wm?.defaultDisplay?.getRealSize(pt)
            if (pt.x > 0 && pt.y > 0) pt.x to pt.y
            else resources.displayMetrics.let { it.widthPixels.coerceAtLeast(1) to it.heightPixels.coerceAtLeast(1) }
        }
        val px = normX.coerceIn(0.005f, 0.995f) * screenW
        val py = normY.coerceIn(0.005f, 0.995f) * screenH
        val hotspot = dp(4f)

        if (cursorArrowOverlay == null) {
            val sizePx = dp(38f)
            val lp = WindowManager.LayoutParams(
                sizePx,
                sizePx,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                    WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP or Gravity.START
                x = (px - hotspot).toInt()
                y = (py - hotspot).toInt()
            }
            val view = CursorArrowOverlayView(this).apply { isPressedState = pressed }
            try {
                wm?.addView(view, lp)
                cursorArrowOverlay = view
                cursorArrowLp = lp
            } catch (_: Exception) {
            }
        } else {
            val lp = cursorArrowLp ?: return
            val view = cursorArrowOverlay ?: return
            lp.x = (px - hotspot).toInt()
            lp.y = (py - hotspot).toInt()
            view.isPressedState = pressed
            view.invalidate()
            try {
                wm?.updateViewLayout(view, lp)
            } catch (_: Exception) {
            }
        }
    }

    private fun removeMiniWindow() {
        miniWindow?.let { v -> try { wm?.removeView(v) } catch (_: Exception) {} }
        miniWindow = null
        miniPreviewView = null
        miniOverlayView = null
        miniCaptionLbl = null
        miniCaptionSecLbl = null
        miniWisprStatusLbl = null
        miniWisprLangBtn = null
        miniWisprMicBtn = null
        miniCamBtn = null
        miniAiBtn = null
        miniMouseBtn = null
    }

    private fun removeFloatingCaptionPill() {
        floatingCaptionPill?.let { v -> try { wm?.removeView(v) } catch (_: Exception) {} }
        floatingCaptionPill = null
    }

    private fun removeCursorArrowOverlay() {
        cursorArrowOverlay?.let { v -> try { wm?.removeView(v) } catch (_: Exception) {} }
        cursorArrowOverlay = null
        cursorArrowLp = null
    }

    private fun removeMiniUiAndOverlays() {
        removeMiniWindow()
        removeFloatingCaptionPill()
        removeCursorArrowOverlay()
    }

    // --- GestureFlowRuntime.Client ---
    override fun onRuntimeCameraState(active: Boolean, label: String, error: String?) {
        refreshMiniControls()
    }

    override fun onRuntimeGestureFrame(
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
        val ge = GestureFlowRuntime.gestureEngine ?: return
        val showOverlayCursor = ge.mouseEnabled && hands.isNotEmpty() && Settings.canDrawOverlays(this)
        updateFloatingVirtualMouse(cursorNormX, cursorNormY, showOverlayCursor, isPinching)
        GestureFlowAccessibilityService.updatePointer(cursorNormX, cursorNormY, ge.mouseEnabled && hands.isNotEmpty(), isPinching)

        if (miniWindow != null) {
            val mirrorHoriz = ge.isFrontCamera() && ge.mirrorPreview
            val wantScaleX = if (ge.isFrontCamera() && !ge.mirrorPreview) -1f else 1f
            miniPreviewView?.let { pv -> if (pv.scaleX != wantScaleX) pv.scaleX = wantScaleX }
            val badge = if (hands.isEmpty()) actionLabel else "$primaryGesture · $actionLabel"
            val accent = if (hands.isEmpty()) MonochromeTheme.INK_MUTED else MonochromeTheme.CYAN_ACCENT
            miniOverlayView?.updateFrame(hands, badge, accent, mirrorHoriz, frameWidth, frameHeight)
            miniCaptionLbl?.apply {
                text = badge
                setTextColor(if (GestureFlowRuntime.latestCaptionPicked) MonochromeTheme.EMERALD else accent)
            }
            val cxPct = (cursorNormX * 100).toInt()
            val cyPct = (cursorNormY * 100).toInt()
            miniCaptionSecLbl?.text = "Cursor ($cxPct%,$cyPct%) · ${fps.toInt()} FPS · ${aiLatencyMs}ms"
            floatingCaptionPill?.text = if (hands.isEmpty()) "○ STANDBY  |  Hold hand in Mini frame" else "● $primaryGesture  |  $actionLabel"
        }

        // Dispatch global gestures when in Mini / Background mode over other apps!
        if (GestureFlowRuntime.miniModeActive || !MainActivity.isForegroundActive) {
            if (leftClickEvent) GestureFlowAccessibilityService.tapCurrent()
            if (dragEvent != null && dragEvent.size >= 4) {
                GestureFlowAccessibilityService.dragBetween(dragEvent[0], dragEvent[1], dragEvent[2], dragEvent[3])
            }
            if (doubleClickEvent) GestureFlowAccessibilityService.doubleTapCurrent()
            if (rightClickEvent) GestureFlowAccessibilityService.performBack()
            if (kotlin.math.abs(scrollDeltaY) > 12f) GestureFlowAccessibilityService.scrollBy(scrollDeltaY)
            when (extraAction) {
                "MIDDLE_CLICK" -> GestureFlowAccessibilityService.tapCurrent()
                "MEDIA_PLAY_PAUSE" -> GestureFlowAccessibilityService.mediaPlayPause(this)
                "MUTE_AUDIO" -> GestureFlowAccessibilityService.toggleMute(this)
                "APP_SWITCH_PREV" -> {
                    if (!GestureFlowAccessibilityService.swipeHorizontal(false)) {
                        GestureFlowAccessibilityService.performSwitchApps()
                    }
                }
                "APP_SWITCH_NEXT" -> {
                    if (!GestureFlowAccessibilityService.swipeHorizontal(true)) {
                        GestureFlowAccessibilityService.performSwitchApps()
                    }
                }
            }
        }
    }

    override fun onRuntimeVoiceStatus(engineLabel: String, listening: Boolean) {
        refreshMiniControls()
        if (listening && engineLabel.contains("Voice ·")) {
            miniCaptionSecLbl?.text = engineLabel
            floatingCaptionPill?.text = "● $engineLabel"
        }
    }

    override fun onRuntimeVoiceCommand(action: String, spokenPhrase: String) {
        val ge = GestureFlowRuntime.gestureEngine
        val vm = GestureFlowRuntime.voiceManager
        if (MainActivity.isForegroundActive) return
        when {
            action == "show" || action == "expand" || action == "fullscreen_on" -> {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
                val arise = Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("arise", true)
                }
                startActivity(arise)
            }
            action == "guide_open" -> {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
                startActivity(Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("arise", true)
                    putExtra("openGuide", true)
                })
            }
            action == "repo_open" -> {
                startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse("https://github.com/dhruvgautam126-ops/Gestureflow-ai")).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK
                })
            }
            action.startsWith("tab_") -> {
                val tabKey = action.removePrefix("tab_")
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
                startActivity(Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("arise", true)
                    putExtra("openTab", tabKey)
                })
            }
            action == "mini" -> {
                GestureFlowRuntime.miniModeActive = true
                showMiniPipWindow()
            }
            action == "hide" -> {
                GestureFlowRuntime.miniModeActive = false
                removeMiniWindow()
                removeFloatingCaptionPill()
            }
            action == "exit" -> {
                ge?.close()
                vm?.stop()
                removeMiniUiAndOverlays()
                stopSelfCleanly()
            }
            action == "camera_on" -> {
                if (checkSelfPermission(android.Manifest.permission.CAMERA) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    miniPreviewView?.let { pv -> GestureFlowRuntime.bindCameraTo(this, pv) }
                }
            }
            action == "camera_off" -> ge?.stopCamera()
            action == "voice_on" -> vm?.setVoiceWakeEnabled(true)
            action == "voice_off" -> vm?.setVoiceWakeEnabled(false)
            action == "mirror_on" -> ge?.mirrorPreview = true
            action == "mirror_off" -> ge?.mirrorPreview = false
            action == "mirror_toggle" && ge != null -> ge.mirrorPreview = !ge.mirrorPreview
            action == "mouse_on" -> {
                ge?.mouseEnabled = true
                getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putBoolean("mouseEnabled", true).apply()
            }
            action == "mouse_off" -> {
                ge?.mouseEnabled = false
                getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putBoolean("mouseEnabled", false).apply()
                updateFloatingVirtualMouse(0.5f, 0.5f, false, false)
            }
            action == "mouse_toggle" && ge != null -> {
                ge.mouseEnabled = !ge.mouseEnabled
                getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putBoolean("mouseEnabled", ge.mouseEnabled).apply()
                if (!ge.mouseEnabled) updateFloatingVirtualMouse(0.5f, 0.5f, false, false)
            }
            action == "ai_on" -> ge?.aiEnabled = true
            action == "ai_off" -> {
                ge?.aiEnabled = false
                miniOverlayView?.updateFrame(emptyList(), "AI Paused", MonochromeTheme.INK_MUTED, false)
                updateFloatingVirtualMouse(0.5f, 0.5f, false, false)
                GestureFlowAccessibilityService.updatePointer(0.5f, 0.5f, false, false)
            }
            action == "ai_toggle" && ge != null -> {
                ge.aiEnabled = !ge.aiEnabled
                if (!ge.aiEnabled) {
                    miniOverlayView?.updateFrame(emptyList(), "AI Paused", MonochromeTheme.INK_MUTED, false)
                    updateFloatingVirtualMouse(0.5f, 0.5f, false, false)
                    GestureFlowAccessibilityService.updatePointer(0.5f, 0.5f, false, false)
                }
            }
            action == "wispr_open" || action.startsWith("wispr_open:") -> {
                if (action.contains(":")) {
                    val mode = action.substringAfter(":")
                    getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putString("wisprLanguageMode", mode).apply()
                }
                miniWisprStatusLbl?.text = "Listening (${shortLangTag(vm?.dictationLanguageMode ?: "hinglish")})…"
            }
            action.startsWith("wispr_lang:") -> {
                val mode = action.substringAfter(":")
                getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE).edit().putString("wisprLanguageMode", mode).apply()
            }
        }
        refreshMiniControls()
    }

    override fun onRuntimeWisprState(open: Boolean, partialText: String, rmsLevel: Float) {
        refreshMiniControls()
        if (partialText.isNotBlank()) {
            miniWisprStatusLbl?.text = partialText
            floatingCaptionPill?.text = "● WISPR  |  $partialText"
        }
    }

    override fun onRuntimeWisprCommit(cleanedText: String, stoppedByCommand: Boolean) {
        refreshMiniControls()
        if (cleanedText.isNotBlank()) {
            val clip = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
            clip?.setPrimaryClip(ClipData.newPlainText("OpenWhispr", cleanedText))
            GestureFlowAccessibilityService.typeOrCopyText(cleanedText)
            miniWisprStatusLbl?.text = cleanedText
            floatingCaptionPill?.text = "● TYPED  |  $cleanedText"
        }
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        if (manager.getNotificationChannel(CHANNEL_ID) != null) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "GestureFlow AI 24/7 Service",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Keeps offline voice commands, Virtual Mouse Cursor, OpenWhispr, and Mini Video active."
        }
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        val arisePending = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                putExtra("arise", true)
            },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        val miniPending = PendingIntent.getService(
            this,
            2,
            Intent(this, BackgroundCursorService::class.java).apply { action = ACTION_SHOW_MINI },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        val stopPending = PendingIntent.getService(
            this,
            1,
            Intent(this, BackgroundCursorService::class.java).apply { action = ACTION_STOP },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("GestureFlow AI Active")
            .setContentText("Voice Wake & Virtual Mouse ready · Tap Arise, Mini, or Stop.")
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentIntent(arisePending)
            .addAction(NotificationCompat.Action.Builder(android.R.drawable.ic_menu_view, "Arise", arisePending).build())
            .addAction(NotificationCompat.Action.Builder(android.R.drawable.ic_menu_crop, "Mini", miniPending).build())
            .addAction(NotificationCompat.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, "Stop", stopPending).build())
            .setOngoing(true)
            .build()
    }

    private fun acquireWakeLock() {
        if (wakeLock?.isHeld == true) return
        val pm = getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return
        wakeLock = pm.newWakeLock(
            PowerManager.PARTIAL_WAKE_LOCK,
            "GestureFlowAI::BackgroundWakeLock",
        ).apply {
            setReferenceCounted(false)
            acquire(6 * 60 * 60 * 1000L)
        }
    }

    private fun releaseWakeLock() {
        try {
            if (wakeLock?.isHeld == true) wakeLock?.release()
        } catch (_: Exception) {
        }
        wakeLock = null
    }

    companion object {
        const val CHANNEL_ID = "gestureflow_bg_channel"
        const val NOTIFICATION_ID = 2001
        const val ACTION_STOP = "com.gestureflow.ai.ACTION_STOP"
        const val ACTION_SHOW_MINI = "com.gestureflow.ai.ACTION_SHOW_MINI"
        const val ACTION_HIDE_MINI = "com.gestureflow.ai.ACTION_HIDE_MINI"

        @Volatile
        var isRunning: Boolean = false
            private set

        fun start(context: Context, showMini: Boolean = false) {
            val intent = Intent(context, BackgroundCursorService::class.java).apply {
                action = if (showMini) ACTION_SHOW_MINI else ACTION_HIDE_MINI
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            if (!isRunning) return
            try {
                context.stopService(Intent(context, BackgroundCursorService::class.java))
            } catch (_: Exception) {
            }
        }
    }
}
