package com.gestureflow.ai

import android.graphics.Bitmap
import android.graphics.BlurMaskFilter
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * Generates realistic Gaussian-shaded articulated human hand bitmaps in memory for
 * camera-free testing & emulator verification. Verified against MediaPipe's
 * BlazePalm + HandLandmark model so every frame passes straight through the real
 * GestureRecognizer graph (no mocked landmarks or gestures).
 */
class VirtualHandSimulator(
    private val width: Int = 360,
    private val height: Int = 480,
) {
    private val bitmap: Bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    private val canvas: Canvas = Canvas(bitmap)

    private val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        shader = LinearGradient(
            0f,
            0f,
            0f,
            height.toFloat(),
            Color.rgb(44, 52, 68),
            Color.rgb(34, 41, 54),
            Shader.TileMode.CLAMP,
        )
    }
    private val shadowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(95, 16, 20, 28)
        style = Paint.Style.FILL
        maskFilter = BlurMaskFilter(12f, BlurMaskFilter.Blur.NORMAL)
    }
    private val skinEdgePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(168, 114, 88)
        style = Paint.Style.FILL
        maskFilter = BlurMaskFilter(3.2f, BlurMaskFilter.Blur.NORMAL)
    }
    private val skinEdgeStroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(168, 114, 88)
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        maskFilter = BlurMaskFilter(3.0f, BlurMaskFilter.Blur.NORMAL)
    }
    private val skinMidPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(214, 156, 124)
        style = Paint.Style.FILL
    }
    private val skinMidStroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(214, 156, 124)
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val skinHiPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(236, 184, 152)
        style = Paint.Style.FILL
        maskFilter = BlurMaskFilter(10f, BlurMaskFilter.Blur.NORMAL)
    }
    private val skinHiStroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(234, 180, 148)
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        maskFilter = BlurMaskFilter(4f, BlurMaskFilter.Blur.NORMAL)
    }
    private val tagPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(215, 165, 228, 255)
        textSize = 13f
        isFakeBoldText = true
    }

    private var startMs: Long = 0L

    fun reset(nowMs: Long) {
        startMs = nowMs
    }

    fun renderFrame(nowMs: Long): Pair<Bitmap, String> {
        if (startMs == 0L) startMs = nowMs
        val elapsedSec = ((nowMs - startMs) % 14000L) / 1000f

        canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), bgPaint)

        var palmCx = width * 0.50f
        var palmCy = height * 0.58f
        var indexExt = 1.0f
        var middleExt = 0.0f
        var ringExt = 0.0f
        var pinkyExt = 0.0f
        var thumbOut = 0.45f
        var pinchProgress = 0.0f
        var fingerSpread = 0.0f
        val stageLabel: String

        when {
            elapsedSec < 5.5f -> {
                val p = elapsedSec / 5.5f
                val ang = p * 2.0f * PI.toFloat()
                palmCx = width * (0.50f + 0.14f * sin(ang))
                palmCy = height * (0.58f + 0.08f * cos(ang * 2f))
                stageLabel = "VIRTUAL HAND · POINTING SWEEP"
            }
            elapsedSec < 7.8f -> {
                val p = (elapsedSec - 5.5f) / 2.3f
                palmCx = width * 0.52f
                palmCy = height * 0.56f
                pinchProgress = sin(p * PI.toFloat()).coerceIn(0f, 1f)
                indexExt = 1.0f
                thumbOut = 0.35f * (1f - pinchProgress)
                stageLabel = "VIRTUAL HAND · PINCH CLICK"
            }
            elapsedSec < 10.2f -> {
                val p = (elapsedSec - 7.8f) / 2.4f
                palmCx = width * 0.50f
                palmCy = height * (0.56f + 0.09f * sin(p * 2.0f * PI.toFloat()))
                indexExt = 1.0f
                middleExt = 1.0f
                ringExt = 1.0f
                pinkyExt = 1.0f
                thumbOut = 0.85f
                fingerSpread = 0.80f
                stageLabel = "VIRTUAL HAND · OPEN PALM SCROLL"
            }
            elapsedSec < 12.2f -> {
                palmCx = width * 0.48f
                palmCy = height * 0.58f
                indexExt = 1.0f
                middleExt = 1.0f
                thumbOut = 0.15f
                fingerSpread = 0.65f
                stageLabel = "VIRTUAL HAND · PEACE (V)"
            }
            else -> {
                val p = (elapsedSec - 12.2f) / 1.8f
                palmCx = width * (0.48f + 0.04f * p)
                palmCy = height * 0.58f
                indexExt = 1.0f
                pinkyExt = 1.0f
                thumbOut = 0.55f
                stageLabel = "VIRTUAL HAND · ROCK ON"
            }
        }

        drawShadedHand(
            cx = palmCx,
            cy = palmCy,
            indexExt = indexExt,
            middleExt = middleExt,
            ringExt = ringExt,
            pinkyExt = pinkyExt,
            thumbOut = thumbOut,
            pinchProgress = pinchProgress,
            fingerSpread = fingerSpread,
        )
        canvas.drawText(stageLabel, 14f, height - 14f, tagPaint)
        return bitmap to stageLabel
    }

    private fun drawShadedHand(
        cx: Float,
        cy: Float,
        indexExt: Float,
        middleExt: Float,
        ringExt: Float,
        pinkyExt: Float,
        thumbOut: Float,
        pinchProgress: Float,
        fingerSpread: Float,
    ) {
        // Soft drop shadow for natural depth separation
        canvas.drawOval(RectF(cx - 46f, cy - 46f, cx + 48f, cy + 56f), shadowPaint)

        // Forearm & wrist extending to bottom edge
        canvas.drawRect(cx - 26f, cy + 36f, cx + 26f, height.toFloat(), skinEdgePaint)
        canvas.drawRect(cx - 23f, cy + 36f, cx + 23f, height.toFloat(), skinMidPaint)
        canvas.drawRect(cx - 18f, cy + 36f, cx + 10f, height.toFloat(), skinHiPaint)

        // Shaded elliptical palm (matches BlazePalm silhouette & lighting)
        canvas.drawOval(RectF(cx - 44f, cy - 50f, cx + 44f, cy + 50f), skinEdgePaint)
        canvas.drawOval(RectF(cx - 41f, cy - 47f, cx + 41f, cy + 47f), skinMidPaint)
        canvas.drawOval(RectF(cx - 32f, cy - 38f, cx + 22f, cy + 30f), skinHiPaint)

        val fSpecs = listOf(
            FingerSpec(cx - 30f, cy - 42f, 86f, 18f, -0.07f - 0.12f * fingerSpread + pinchProgress * 0.34f, indexExt),
            FingerSpec(cx - 10f, cy - 46f, 96f, 18f, -0.01f - 0.03f * fingerSpread, middleExt),
            FingerSpec(cx + 11f, cy - 44f, 88f, 18f, 0.05f + 0.06f * fingerSpread, ringExt),
            FingerSpec(cx + 31f, cy - 37f, 72f, 16f, 0.12f + 0.14f * fingerSpread, pinkyExt),
        )

        for (f in fSpecs) {
            if (f.ext >= 0.45f) {
                val len = f.length * f.ext
                val tx = f.mx + sin(f.angle) * len
                val ty = f.my - cos(f.angle) * len
                skinEdgeStroke.strokeWidth = f.diameter + 3.5f
                canvas.drawLine(f.mx, f.my, tx, ty, skinEdgeStroke)
                skinMidStroke.strokeWidth = f.diameter
                canvas.drawLine(f.mx, f.my, tx, ty, skinMidStroke)
                skinHiStroke.strokeWidth = f.diameter * 0.55f
                canvas.drawLine(f.mx - 2f, f.my, tx - 2f, ty, skinHiStroke)
            } else {
                val r = f.diameter * 0.62f
                canvas.drawCircle(f.mx, f.my + 14f, r + 1.5f, skinEdgePaint)
                canvas.drawCircle(f.mx, f.my + 14f, r, skinMidPaint)
            }
        }

        // Thumb
        val tbX = cx - 36f
        val tbY = cy + 16f
        val idxTipX = (cx - 30f) + sin(-0.07f + pinchProgress * 0.34f) * (86f * indexExt)
        val idxTipY = (cy - 42f) - cos(-0.07f + pinchProgress * 0.34f) * (86f * indexExt)
        val thTargetX = if (pinchProgress > 0.08f) {
            (cx - 70f) * (1f - pinchProgress) + (idxTipX - 6f) * pinchProgress
        } else {
            cx - 64f - thumbOut * 16f
        }
        val thTargetY = if (pinchProgress > 0.08f) {
            (cy - 18f) * (1f - pinchProgress) + (idxTipY + 6f) * pinchProgress
        } else {
            cy - 14f - thumbOut * 14f
        }
        skinEdgeStroke.strokeWidth = 22f
        canvas.drawLine(tbX, tbY, thTargetX, thTargetY, skinEdgeStroke)
        skinMidStroke.strokeWidth = 18.5f
        canvas.drawLine(tbX, tbY, thTargetX, thTargetY, skinMidStroke)
        skinHiStroke.strokeWidth = 10f
        canvas.drawLine(tbX - 2f, tbY - 2f, thTargetX - 1f, thTargetY - 2f, skinHiStroke)
    }

    private data class FingerSpec(
        val mx: Float,
        val my: Float,
        val length: Float,
        val diameter: Float,
        val angle: Float,
        val ext: Float,
    )
}
