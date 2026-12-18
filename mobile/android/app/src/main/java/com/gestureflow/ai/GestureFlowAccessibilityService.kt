package com.gestureflow.ai

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Canvas
import android.graphics.Path
import android.graphics.PixelFormat
import android.media.AudioManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo

/**
 * System-wide Android AccessibilityService giving GestureFlow AI whole-device virtual mouse
 * pointer, tap, drag, double-tap, vertical/horizontal scroll, back/recents, volume, media,
 * and OpenWhispr system typing across every app on phones and tablets.
 */
class GestureFlowAccessibilityService : AccessibilityService() {

    private var windowManager: WindowManager? = null
    private var cursorView: VirtualCursorOverlay? = null
    private var cursorParams: WindowManager.LayoutParams? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var lastX: Float = 400f
    private var lastY: Float = 800f
    private var lastPressed: Boolean = false

    private class VirtualCursorOverlay(context: Context) : View(context) {
        private val arrow = VirtualMouseCursorView(context)
        var cursorPressed: Boolean = false
        override fun onDraw(canvas: Canvas) {
            arrow.drawArrowAt(canvas, MonochromeTheme.dpF(context, 4f), MonochromeTheme.dpF(context, 4f), cursorPressed)
        }
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        windowManager = getSystemService(Context.WINDOW_SERVICE) as? WindowManager
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // Focus updates automatically queried in insertText()
    }

    override fun onInterrupt() {}

    override fun onDestroy() {
        hideCursorOverlay()
        if (instance === this) instance = null
        super.onDestroy()
    }

    private fun ensureOverlayCreated() {
        if (cursorView != null || windowManager == null) return
        val sizePx = MonochromeTheme.dp(this, 36f)
        val lp = WindowManager.LayoutParams(
            sizePx,
            sizePx,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = lastX.toInt() - MonochromeTheme.dp(this@GestureFlowAccessibilityService, 4f)
            y = lastY.toInt() - MonochromeTheme.dp(this@GestureFlowAccessibilityService, 4f)
        }
        val view = VirtualCursorOverlay(this)
        try {
            windowManager?.addView(view, lp)
            cursorView = view
            cursorParams = lp
        } catch (_: Exception) {
        }
    }

    private fun realScreenDimensions(): Pair<Int, Int> {
        val wm = windowManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && wm != null) {
            val b = wm.currentWindowMetrics.bounds
            if (b.width() > 0 && b.height() > 0) return b.width() to b.height()
        }
        val pt = android.graphics.Point()
        @Suppress("DEPRECATION")
        wm?.defaultDisplay?.getRealSize(pt)
        if (pt.x > 0 && pt.y > 0) return pt.x to pt.y
        return resources.displayMetrics.let { it.widthPixels.coerceAtLeast(1) to it.heightPixels.coerceAtLeast(1) }
    }

    private fun updateSystemCursor(normX: Float, normY: Float, visible: Boolean, pressed: Boolean) {
        mainHandler.post {
            val (screenW, screenH) = realScreenDimensions()
            lastX = normX.coerceIn(0.005f, 0.995f) * screenW
            lastY = normY.coerceIn(0.005f, 0.995f) * screenH
            lastPressed = pressed

            // Avoid double cursor if BackgroundCursorService already draws the TYPE_APPLICATION_OVERLAY arrow
            val handledByServiceOverlay = Settings.canDrawOverlays(this) && BackgroundCursorService.isRunning
            if (!visible || handledByServiceOverlay || MonochromeTheme.hasHardwareMouse(this)) {
                hideCursorOverlay()
                return@post
            }
            ensureOverlayCreated()
            val lp = cursorParams ?: return@post
            val v = cursorView ?: return@post
            val hotspot = MonochromeTheme.dp(this, 4f)
            lp.x = (lastX - hotspot).toInt()
            lp.y = (lastY - hotspot).toInt()
            v.cursorPressed = pressed
            v.invalidate()
            try {
                windowManager?.updateViewLayout(v, lp)
            } catch (_: Exception) {
            }
        }
    }

    private fun hideCursorOverlay() {
        mainHandler.post {
            cursorView?.let { v ->
                try {
                    windowManager?.removeView(v)
                } catch (_: Exception) {
                }
            }
            cursorView = null
            cursorParams = null
        }
    }

    private fun dispatchTap(x: Float, y: Float, durationMs: Long = 55L) {
        val path = Path().apply { moveTo(x, y) }
        val stroke = GestureDescription.StrokeDescription(path, 0L, durationMs)
        val desc = GestureDescription.Builder().addStroke(stroke).build()
        dispatchGesture(desc, null, null)
    }

    private fun dispatchDragStroke(x1: Float, y1: Float, x2: Float, y2: Float) {
        val path = Path().apply {
            moveTo(x1, y1)
            lineTo(x2, y2)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 220L)
        dispatchGesture(GestureDescription.Builder().addStroke(stroke).build(), null, null)
    }

    private fun dispatchScroll(deltaY: Float) {
        val dm = resources.displayMetrics
        val cx = lastX.coerceIn(80f, dm.widthPixels - 80f)
        val startY = (dm.heightPixels * 0.52f)
        val endY = (startY - deltaY).coerceIn(dm.heightPixels * 0.14f, dm.heightPixels * 0.88f)
        val path = Path().apply {
            moveTo(cx, startY)
            lineTo(cx, endY)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 140L)
        dispatchGesture(GestureDescription.Builder().addStroke(stroke).build(), null, null)
    }

    private fun dispatchSwipeHorizontal(forward: Boolean) {
        val dm = resources.displayMetrics
        val cy = lastY.coerceIn(dm.heightPixels * 0.2f, dm.heightPixels * 0.8f)
        val x1 = dm.widthPixels * if (forward) 0.78f else 0.22f
        val x2 = dm.widthPixels * if (forward) 0.22f else 0.78f
        val path = Path().apply {
            moveTo(x1, cy)
            lineTo(x2, cy)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 160L)
        dispatchGesture(GestureDescription.Builder().addStroke(stroke).build(), null, null)
    }

    private fun insertTextIntoFocus(text: String): Boolean {
        val clip = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        clip?.setPrimaryClip(ClipData.newPlainText("OpenWhispr", text))
        val root = rootInActiveWindow ?: return false
        val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
        val args = Bundle().apply {
            val isHint = android.os.Build.VERSION.SDK_INT >= 26 && focused.isShowingHintText
            val existing = if (isHint) "" else focused.text?.toString().orEmpty()
            val combined = if (existing.isBlank()) text else "$existing $text"
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, combined)
        }
        return focused.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
    }

    companion object {
        @Volatile
        var instance: GestureFlowAccessibilityService? = null
            private set

        fun isEnabled(): Boolean = instance != null

        fun updatePointer(normX: Float, normY: Float, visible: Boolean, pressed: Boolean = false) {
            instance?.updateSystemCursor(normX, normY, visible, pressed)
        }

        fun tapCurrent(): Boolean {
            val svc = instance ?: return false
            svc.dispatchTap(svc.lastX, svc.lastY)
            return true
        }

        fun dragBetween(x1Norm: Float, y1Norm: Float, x2Norm: Float, y2Norm: Float): Boolean {
            val svc = instance ?: return false
            val dm = svc.resources.displayMetrics
            svc.dispatchDragStroke(
                x1Norm.coerceIn(0.01f, 0.99f) * dm.widthPixels,
                y1Norm.coerceIn(0.01f, 0.99f) * dm.heightPixels,
                x2Norm.coerceIn(0.01f, 0.99f) * dm.widthPixels,
                y2Norm.coerceIn(0.01f, 0.99f) * dm.heightPixels,
            )
            return true
        }

        fun doubleTapCurrent(): Boolean {
            val svc = instance ?: return false
            svc.dispatchTap(svc.lastX, svc.lastY, 45L)
            svc.mainHandler.postDelayed({ svc.dispatchTap(svc.lastX, svc.lastY, 45L) }, 90L)
            return true
        }

        fun scrollBy(deltaY: Float): Boolean {
            val svc = instance ?: return false
            svc.dispatchScroll(deltaY)
            return true
        }

        fun swipeHorizontal(forward: Boolean): Boolean {
            val svc = instance ?: return false
            svc.dispatchSwipeHorizontal(forward)
            return true
        }

        fun performBack(): Boolean = instance?.performGlobalAction(GLOBAL_ACTION_BACK) == true

        fun performSwitchApps(): Boolean = instance?.performGlobalAction(GLOBAL_ACTION_RECENTS) == true

        fun adjustVolume(context: Context, up: Boolean) {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return
            am.adjustStreamVolume(
                AudioManager.STREAM_MUSIC,
                if (up) AudioManager.ADJUST_RAISE else AudioManager.ADJUST_LOWER,
                AudioManager.FLAG_SHOW_UI,
            )
        }

        fun mediaPlayPause(context: Context) {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return
            val now = SystemClock.uptimeMillis()
            am.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, 0))
            am.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, 0))
        }

        fun toggleMute(context: Context) {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return
            am.adjustStreamVolume(
                AudioManager.STREAM_MUSIC,
                AudioManager.ADJUST_TOGGLE_MUTE,
                AudioManager.FLAG_SHOW_UI,
            )
        }

        fun typeOrCopyText(text: String): Boolean {
            val svc = instance ?: return false
            return svc.insertTextIntoFocus(text)
        }
    }
}
