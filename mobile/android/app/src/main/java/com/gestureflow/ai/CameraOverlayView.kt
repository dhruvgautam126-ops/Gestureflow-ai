package com.gestureflow.ai

import android.content.Context
import android.graphics.Bitmap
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
    private var fallbackBitmap: Bitmap? = null
    private val frameDestRect = RectF()
    private val bitmapPaint = Paint(Paint.FILTER_BITMAP_FLAG)
    private var badgeText: String = "Standby · Turn camera on"
    private var badgeColor: Int = MonochromeTheme.INK_MUTED
    private var mirrorX: Boolean = true
    private var srcWidth: Float = 480f
    private var srcHeight: Float = 640f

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

    private val palmLinkPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(120, 120, 210, 240)
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 1.3f)
    }

    private val palmTracerRingPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.WHITE
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 2.0f)
    }

    private val palmTracerCorePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.CYAN_ACCENT
        style = Paint.Style.FILL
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
        fallbackFrame: Bitmap? = null,
    ) {
        this.hands = hands
        this.badgeText = badge
        this.badgeColor = badgeAccent
        this.mirrorX = mirrorHorizontally
        this.fallbackBitmap = fallbackFrame
        if (frameWidth > 0 && frameHeight > 0) {
            this.srcWidth = frameWidth.toFloat()
            this.srcHeight = frameHeight.toFloat()
        }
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

        // Emulator/BlueStacks software fallback when PreviewView GL surface renders black
        val bmp = fallbackBitmap
        if (bmp != null && !bmp.isRecycled) {
            try {
                frameDestRect.set(offX, offY, offX + dispW, offY + dispH)
                if (mirrorX) {
                    canvas.save()
                    canvas.translate(w, 0f)
                    canvas.scale(-1f, 1f)
                    canvas.drawBitmap(bmp, null, frameDestRect, bitmapPaint)
                    canvas.restore()
                } else {
                    canvas.drawBitmap(bmp, null, frameDestRect, bitmapPaint)
                }
            } catch (_: Throwable) {
            }
        }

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
            // Middle-of-palm pointer origin tracer (landmarks 0, 5, 9, 13, 17) matching Desktop
            val palmIdxs = intArrayOf(0, 5, 9, 13, 17)
            var pmx = 0f
            var pmy = 0f
            for (idx in palmIdxs) {
                pmx += offX + (if (mirrorX) 1f - pts[idx].first else pts[idx].first) * dispW
                pmy += offY + pts[idx].second * dispH
            }
            pmx /= 5f
            pmy /= 5f
            val tipX = offX + (if (mirrorX) 1f - pts[8].first else pts[8].first) * dispW
            val tipY = offY + pts[8].second * dispH
            canvas.drawLine(pmx, pmy, tipX, tipY, palmLinkPaint)
            val tracerR = MonochromeTheme.dpF(context, 8.5f)
            canvas.drawCircle(pmx, pmy, tracerR, palmTracerRingPaint)
            canvas.drawCircle(pmx, pmy, MonochromeTheme.dpF(context, 3.6f), palmTracerCorePaint)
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
    }
}
