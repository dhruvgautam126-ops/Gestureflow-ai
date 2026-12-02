package com.gestureflow.ai

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo

/**
 * Optional system-wide Android AccessibilityService giving GestureFlow AI
 * true whole-device touchless white-dot cursor, tap, scroll, back navigation,
 * and OpenWhispr voice typing across every installed app on phone & tablet.
 */
class GestureFlowAccessibilityService : AccessibilityService() {

    private var windowManager: WindowManager? = null
    private var cursorView: FloatingDotView? = null
    private var cursorParams: WindowManager.LayoutParams? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var lastX: Float = 400f
    private var lastY: Float = 800f

    private class FloatingDotView(context: Context) : View(context) {
        private val halo = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.argb(90, 255, 255, 255)
            style = Paint.Style.FILL
        }
        private val dot = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            style = Paint.Style.FILL
        }
        private val border = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.argb(220, 15, 23, 42)
            style = Paint.Style.STROKE
            strokeWidth = 3f
        }
        override fun onDraw(canvas: Canvas) {
            val cx = width / 2f
            val cy = height / 2f
            canvas.drawCircle(cx, cy, width * 0.44f, halo)
            canvas.drawCircle(cx, cy, width * 0.28f, dot)
            canvas.drawCircle(cx, cy, width * 0.28f, border)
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
        val sizePx = MonochromeTheme.dp(this, 34f)
        val lp = WindowManager.LayoutParams(
            sizePx,
            sizePx,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = lastX.toInt() - sizePx / 2
            y = lastY.toInt() - sizePx / 2
        }
        val view = FloatingDotView(this)
        try {
            windowManager?.addView(view, lp)
            cursorView = view
            cursorParams = lp
        } catch (_: Exception) {
        }
    }

    private fun updateSystemCursor(normX: Float, normY: Float, visible: Boolean) {
        mainHandler.post {
            if (!visible || MonochromeTheme.hasHardwareMouse(this)) {
                hideCursorOverlay()
                return@post
            }
            val dm = resources.displayMetrics
            lastX = normX.coerceIn(0.02f, 0.98f) * dm.widthPixels
            lastY = normY.coerceIn(0.02f, 0.98f) * dm.heightPixels
            ensureOverlayCreated()
            val lp = cursorParams ?: return@post
            val v = cursorView ?: return@post
            val half = lp.width / 2
            lp.x = (lastX - half).toInt()
            lp.y = (lastY - half).toInt()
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

    private fun dispatchScroll(deltaY: Float) {
        val dm = resources.displayMetrics
        val cx = lastX.coerceIn(100f, dm.widthPixels - 100f)
        val startY = (dm.heightPixels * 0.52f)
        val endY = (startY - deltaY).coerceIn(dm.heightPixels * 0.16f, dm.heightPixels * 0.86f)
        val path = Path().apply {
            moveTo(cx, startY)
            lineTo(cx, endY)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, 140L)
        dispatchGesture(GestureDescription.Builder().addStroke(stroke).build(), null, null)
    }

    private fun insertTextIntoFocus(text: String): Boolean {
        val clip = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
        clip?.setPrimaryClip(ClipData.newPlainText("OpenWhispr", text))
        val root = rootInActiveWindow ?: return false
        val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
        val args = Bundle().apply {
            val existing = focused.text?.toString().orEmpty()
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

        fun updatePointer(normX: Float, normY: Float, visible: Boolean) {
            instance?.updateSystemCursor(normX, normY, visible)
        }

        fun tapCurrent(): Boolean {
            val svc = instance ?: return false
            svc.dispatchTap(svc.lastX, svc.lastY)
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

        fun performBack(): Boolean = instance?.performGlobalAction(GLOBAL_ACTION_BACK) == true

        fun typeOrCopyText(text: String): Boolean {
            val svc = instance ?: return false
            return svc.insertTextIntoFocus(text)
        }
    }
}
