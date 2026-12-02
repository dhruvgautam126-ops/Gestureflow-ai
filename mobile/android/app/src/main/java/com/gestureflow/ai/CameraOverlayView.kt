package com.gestureflow.ai

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.view.View

/**
 * Renders live MediaPipe 21-landmark hand skeletons, active gesture pill badge,
 * and (when mouse is missing & mouse control is ON) the crisp floating white cursor dot.
 */
class CameraOverlayView(context: Context) : View(context) {

    data class HandRenderState(
        val points: List<Pair<Float, Float>>,
        val gesture: String,
        val actionLabel: String,
        val isPinching: Boolean = false,
    )

    private var hands: List<HandRenderState> = emptyList()
    private var badgeText: String = "Standby · Turn camera on"
    private var badgeColor: Int = MonochromeTheme.INK_MUTED
    private var mirrorX: Boolean = true
    private var srcWidth: Float = 480f
    private var srcHeight: Float = 640f
    private var cursorNormX: Float = 0.5f
    private var cursorNormY: Float = 0.5f
    private var cursorVisible: Boolean = false
    private var cursorPressed: Boolean = false

    private val bonePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.CYAN_ACCENT
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 2.3f)
        strokeCap = Paint.Cap.ROUND
    }

    private val jointFillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.WHITE
        style = Paint.Style.FILL
    }

    private val jointRingPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.CYAN_ACCENT
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 1.5f)
    }

    private val pillBgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(218, 10, 18, 30)
        style = Paint.Style.FILL
    }

    private val pillBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.BORDER_BRIGHT
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 1.1f)
    }

    private val pillTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.INK_PRIMARY
        textSize = MonochromeTheme.dpF(context, 12.5f)
        isFakeBoldText = true
    }

    private val dotHaloPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(85, 255, 255, 255)
        style = Paint.Style.FILL
    }

    private val dotCorePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.WHITE
        style = Paint.Style.FILL
    }

    private val dotBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(210, 15, 23, 42)
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 1.6f)
    }

    private val connections = arrayOf(
        0 to 1, 1 to 2, 2 to 3, 3 to 4,
        0 to 5, 5 to 6, 6 to 7, 7 to 8,
        5 to 9, 9 to 10, 10 to 11, 11 to 12,
        9 to 13, 13 to 14, 14 to 15, 15 to 16,
        13 to 17, 0 to 17, 17 to 18, 18 to 19, 19 to 20,
    )

    fun updateFrame(
        hands: List<HandRenderState>,
        badge: String,
        badgeAccent: Int,
        mirrorHorizontally: Boolean,
        frameWidth: Int = 480,
        frameHeight: Int = 640,
    ) {
        this.hands = hands
        this.badgeText = badge
        this.badgeColor = badgeAccent
        this.mirrorX = mirrorHorizontally
        if (frameWidth > 0 && frameHeight > 0) {
            this.srcWidth = frameWidth.toFloat()
            this.srcHeight = frameHeight.toFloat()
        }
        postInvalidateOnAnimation()
    }

    fun updateCursor(normX: Float, normY: Float, visible: Boolean, pressed: Boolean) {
        this.cursorNormX = normX.coerceIn(0.01f, 0.99f)
        this.cursorNormY = normY.coerceIn(0.01f, 0.99f)
        this.cursorVisible = visible
        this.cursorPressed = pressed
        postInvalidateOnAnimation()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat().coerceAtLeast(1f)
        val h = height.toFloat().coerceAtLeast(1f)

        // Match PreviewView.ScaleType.FILL_CENTER geometry precisely so landmarks lock onto fingers
        val scale = maxOf(w / srcWidth.coerceAtLeast(1f), h / srcHeight.coerceAtLeast(1f))
        val dispW = srcWidth.coerceAtLeast(1f) * scale
        val dispH = srcHeight.coerceAtLeast(1f) * scale
        val offX = (w - dispW) * 0.5f
        val offY = (h - dispH) * 0.5f

        for (hand in hands) {
            val pts = hand.points
            if (pts.size < 21) continue
            for ((a, b) in connections) {
                val ax = offX + (if (mirrorX) 1f - pts[a].first else pts[a].first) * dispW
                val ay = offY + pts[a].second * dispH
                val bx = offX + (if (mirrorX) 1f - pts[b].first else pts[b].first) * dispW
                val by = offY + pts[b].second * dispH
                canvas.drawLine(ax, ay, bx, by, bonePaint)
            }
            val tipIndices = setOf(4, 8, 12, 16, 20)
            for (i in 0 until 21) {
                val px = offX + (if (mirrorX) 1f - pts[i].first else pts[i].first) * dispW
                val py = offY + pts[i].second * dispH
                val r = if (i in tipIndices) MonochromeTheme.dpF(context, 4.4f) else MonochromeTheme.dpF(context, 3.0f)
                canvas.drawCircle(px, py, r, jointFillPaint)
                canvas.drawCircle(px, py, r + 1f, jointRingPaint)
            }
        }

        // Monochrome live gesture pill badge (top-left)
        val padH = MonochromeTheme.dpF(context, 12f)
        val padV = MonochromeTheme.dpF(context, 8f)
        pillTextPaint.color = badgeColor
        val tw = pillTextPaint.measureText(badgeText)
        val rect = RectF(
            padH,
            padH,
            padH + tw + padH * 1.8f,
            padH + pillTextPaint.textSize + padV * 1.6f,
        )
        val radius = rect.height() / 2f
        canvas.drawRoundRect(rect, radius, radius, pillBgPaint)
        canvas.drawRoundRect(rect, radius, radius, pillBorderPaint)
        val textY = rect.centerY() - (pillTextPaint.descent() + pillTextPaint.ascent()) / 2f
        canvas.drawText(badgeText, rect.left + padH * 0.9f, textY, pillTextPaint)

        // Touchless white floating cursor dot inside app preview (only shown when no mouse attached)
        if (cursorVisible) {
            val cx = cursorNormX * w
            val cy = cursorNormY * h
            val coreR = MonochromeTheme.dpF(context, if (cursorPressed) 8.5f else 10.5f)
            val haloR = MonochromeTheme.dpF(context, if (cursorPressed) 19f else 16f)
            canvas.drawCircle(cx, cy, haloR, dotHaloPaint)
            canvas.drawCircle(cx, cy, coreR, dotCorePaint)
            canvas.drawCircle(cx, cy, coreR, dotBorderPaint)
        }
    }
}
