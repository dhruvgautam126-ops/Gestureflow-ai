package com.gestureflow.ai

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * Generates realistic articulated 2D shaded hand bitmaps in memory for camera-free
 * testing & live emulator verification. Output frames pass straight through the
 * real MediaPipe GestureRecognizer pipeline (no mocked landmarks or gestures).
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
            Color.rgb(18, 25, 38),
            Color.rgb(10, 14, 22),
            Shader.TileMode.CLAMP,
        )
    }
    private val cuffPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(34, 44, 62)
        style = Paint.Style.FILL
    }
    private val skinDarkPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(176, 118, 90)
        style = Paint.Style.FILL
    }
    private val skinBasePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(222, 162, 129)
        style = Paint.Style.FILL
    }
    private val skinHiPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(238, 186, 156)
        style = Paint.Style.FILL
    }
    private val creasePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(65, 115, 65, 45)
        style = Paint.Style.STROKE
        strokeWidth = 2.0f
        strokeCap = Paint.Cap.ROUND
    }
    private val tagPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(185, 148, 224, 255)
        textSize = 14f
        isFakeBoldText = true
    }

    private val palmPath = Path()
    private var startMs: Long = 0L

    fun reset(nowMs: Long) {
        startMs = nowMs
    }

    fun renderFrame(nowMs: Long): Pair<Bitmap, String> {
        if (startMs == 0L) startMs = nowMs
        val elapsedSec = ((nowMs - startMs) % 14000L) / 1000f

        canvas.drawRect(0f, 0f, width.toFloat(), height.toFloat(), bgPaint)

        // Subtle studio grid lines so hand sweep feels spatial
        val gridPaint = Paint().apply {
            color = Color.argb(24, 90, 140, 190)
            strokeWidth = 1f
        }
        for (gx in 60 until width step 60) {
            canvas.drawLine(gx.toFloat(), 0f, gx.toFloat(), height.toFloat(), gridPaint)
        }
        for (gy in 60 until height step 60) {
            canvas.drawLine(0f, gy.toFloat(), width.toFloat(), gy.toFloat(), gridPaint)
        }

        // Compute pose parameters cleanly across the 14s cycle
        var palmCx = width * 0.50f
        var palmCy = height * 0.58f
        var indexExt = 1.0f
        var middleExt = 0.08f
        var ringExt = 0.08f
        var pinkyExt = 0.08f
        var thumbOut = 0.25f
        var pinchProgress = 0.0f
        var fingerSpread = 0.0f
        val stageLabel: String

        when {
            elapsedSec < 5.5f -> {
                val p = elapsedSec / 5.5f
                val ang = p * 2.0f * PI.toFloat()
                palmCx = width * (0.50f + 0.16f * sin(ang))
                palmCy = height * (0.56f + 0.10f * cos(ang * 2f) - 0.04f)
                stageLabel = "VIRTUAL HAND · POINTING SWEEP"
            }
            elapsedSec < 7.8f -> {
                val p = (elapsedSec - 5.5f) / 2.3f
                palmCx = width * 0.52f
                palmCy = height * 0.54f
                pinchProgress = sin(p * PI.toFloat()).coerceIn(0f, 1f)
                indexExt = 0.92f - 0.24f * pinchProgress
                thumbOut = 0.55f * (1f - pinchProgress * 0.65f)
                stageLabel = "VIRTUAL HAND · PINCH CLICK"
            }
            elapsedSec < 10.2f -> {
                val p = (elapsedSec - 7.8f) / 2.4f
                palmCx = width * 0.50f
                palmCy = height * (0.52f + 0.11f * sin(p * 2.0f * PI.toFloat()))
                indexExt = 1.0f
                middleExt = 1.0f
                ringExt = 1.0f
                pinkyExt = 1.0f
                thumbOut = 0.85f
                fingerSpread = 0.85f
                stageLabel = "VIRTUAL HAND · OPEN PALM SCROLL"
            }
            elapsedSec < 12.2f -> {
                palmCx = width * 0.48f
                palmCy = height * 0.56f
                indexExt = 1.0f
                middleExt = 1.0f
                ringExt = 0.08f
                pinkyExt = 0.08f
                fingerSpread = 0.7f
                stageLabel = "VIRTUAL HAND · PEACE (V)"
            }
            else -> {
                val p = (elapsedSec - 12.2f) / 1.8f
                palmCx = width * (0.48f + 0.04f * p)
                palmCy = height * 0.56f
                indexExt = 1.0f
                middleExt = 0.08f
                ringExt = 0.08f
                pinkyExt = 0.95f
                thumbOut = 0.45f
                stageLabel = "VIRTUAL HAND · ROCK ON"
            }
        }

        drawArticulatedHand(
            palmCx = palmCx,
            palmCy = palmCy,
            scale = 1.05f,
            indexExt = indexExt,
            middleExt = middleExt,
            ringExt = ringExt,
            pinkyExt = pinkyExt,
            thumbOut = thumbOut,
            pinchProgress = pinchProgress,
            fingerSpread = fingerSpread,
        )
        canvas.drawText(stageLabel, 14f, height - 16f, tagPaint)
        return bitmap to stageLabel
    }

    private fun drawArticulatedHand(
        palmCx: Float,
        palmCy: Float,
        scale: Float,
        indexExt: Float,
        middleExt: Float,
        ringExt: Float,
        pinkyExt: Float,
        thumbOut: Float,
        pinchProgress: Float,
        fingerSpread: Float,
    ) {
        val pw = 88f * scale
        val ph = 98f * scale

        val wristL = palmCx - pw * 0.36f
        val wristR = palmCx + pw * 0.36f
        val wristY = palmCy + ph * 0.50f

        // Forearm extending cleanly off bottom edge
        canvas.drawRoundRect(
            RectF(wristL - 6f * scale, wristY - 6f, wristR + 6f * scale, height + 24f),
            22f,
            22f,
            cuffPaint,
        )
        canvas.drawRoundRect(
            RectF(wristL + 2f, wristY - 12f, wristR - 2f, wristY + 34f),
            16f,
            16f,
            skinDarkPaint,
        )

        // Knuckle bridge points
        val idxMcpX = palmCx - pw * 0.34f
        val idxMcpY = palmCy - ph * 0.45f
        val midMcpX = palmCx - pw * 0.10f
        val midMcpY = palmCy - ph * 0.50f
        val ringMcpX = palmCx + pw * 0.14f
        val ringMcpY = palmCy - ph * 0.47f
        val pnkMcpX = palmCx + pw * 0.36f
        val pnkMcpY = palmCy - ph * 0.39f

        // Palm body polygon
        palmPath.reset()
        palmPath.moveTo(wristL, wristY)
        palmPath.lineTo(palmCx - pw * 0.48f, palmCy + ph * 0.08f)
        palmPath.lineTo(idxMcpX - 9f * scale, idxMcpY)
        palmPath.lineTo(midMcpX, midMcpY - 4f * scale)
        palmPath.lineTo(ringMcpX, ringMcpY - 2f * scale)
        palmPath.lineTo(pnkMcpX + 9f * scale, pnkMcpY)
        palmPath.lineTo(palmCx + pw * 0.46f, palmCy + ph * 0.14f)
        palmPath.lineTo(wristR, wristY)
        palmPath.close()
        canvas.drawPath(palmPath, skinDarkPaint)
        canvas.drawOval(
            RectF(
                palmCx - pw * 0.46f,
                palmCy - ph * 0.48f,
                palmCx + pw * 0.45f,
                palmCy + ph * 0.50f,
            ),
            skinBasePaint,
        )
        canvas.drawOval(
            RectF(
                palmCx - pw * 0.28f,
                palmCy - ph * 0.28f,
                palmCx + pw * 0.22f,
                palmCy + ph * 0.30f,
            ),
            skinHiPaint,
        )
        canvas.drawArc(
            RectF(palmCx - pw * 0.30f, palmCy - ph * 0.20f, palmCx + pw * 0.28f, palmCy + ph * 0.24f),
            200f,
            125f,
            false,
            creasePaint,
        )

        // Finger chains (draw curled fingers first, extended on top)
        val idxAngle = (-0.08f - 0.14f * fingerSpread) + pinchProgress * 0.38f
        val midAngle = (-0.01f - 0.04f * fingerSpread)
        val ringAngle = (0.05f + 0.07f * fingerSpread)
        val pnkAngle = (0.12f + 0.16f * fingerSpread)

        val fingerSpecs = listOf(
            FingerSpec(midMcpX, midMcpY, 96f * scale, 10.5f * scale, middleExt, midAngle),
            FingerSpec(ringMcpX, ringMcpY, 88f * scale, 9.8f * scale, ringExt, ringAngle),
            FingerSpec(pnkMcpX, pnkMcpY, 72f * scale, 8.6f * scale, pinkyExt, pnkAngle),
            FingerSpec(idxMcpX, idxMcpY, 88f * scale, 10.2f * scale, indexExt, idxAngle),
        )
        // Draw curled first, extended second for crisp visual depth
        for (f in fingerSpecs.sortedBy { it.ext }) {
            drawFinger(f)
        }

        // Thumb from lower-left palm edge
        val thBaseX = palmCx - pw * 0.42f
        val thBaseY = palmCy + ph * 0.20f
        val thAngle = if (pinchProgress > 0.05f) {
            -0.55f + pinchProgress * 0.42f
        } else {
            -0.78f - thumbOut * 0.42f
        }
        val thLen = (64f + thumbOut * 14f) * scale
        val thMidX = thBaseX + sin(thAngle) * (thLen * 0.52f)
        val thMidY = thBaseY - cos(thAngle) * (thLen * 0.52f)
        val thTipX = if (pinchProgress > 0.05f) {
            val idxTipX = idxMcpX + sin(idxAngle) * (88f * scale * indexExt)
            val idxTipY = idxMcpY - cos(idxAngle) * (88f * scale * indexExt)
            val targetX = idxTipX - 4f
            thMidX + (targetX - thMidX) * (0.4f + 0.6f * pinchProgress) +
                (sin(thAngle) * thLen * 0.48f) * (1f - pinchProgress)
        } else {
            thMidX + sin(thAngle + 0.12f) * (thLen * 0.48f)
        }
        val thTipY = if (pinchProgress > 0.05f) {
            val idxTipY = idxMcpY - cos(idxAngle) * (88f * scale * indexExt)
            thMidY + (idxTipY + 4f - thMidY) * (0.4f + 0.6f * pinchProgress) -
                (cos(thAngle) * thLen * 0.48f) * (1f - pinchProgress)
        } else {
            thMidY - cos(thAngle + 0.12f) * (thLen * 0.48f)
        }
        drawSegment(thBaseX, thBaseY, thMidX, thMidY, 13.5f * scale, 11.5f * scale)
        drawSegment(thMidX, thMidY, thTipX, thTipY, 11.2f * scale, 9.2f * scale)
    }

    private data class FingerSpec(
        val mcpX: Float,
        val mcpY: Float,
        val maxLen: Float,
        val radius: Float,
        val ext: Float,
        val angle: Float,
    )

    private fun drawFinger(f: FingerSpec) {
        if (f.ext < 0.25f) {
            // Curled finger folded down cleanly onto palm
            val foldLen = f.maxLen * 0.26f
            val pipX = f.mcpX
            val pipY = f.mcpY + foldLen * 0.45f
            val tipX = f.mcpX
            val tipY = f.mcpY + foldLen
            drawSegment(f.mcpX, f.mcpY, pipX, pipY, f.radius * 1.04f, f.radius * 0.96f)
            drawSegment(pipX, pipY, tipX, tipY, f.radius * 0.95f, f.radius * 0.85f)
            return
        }
        val len = f.maxLen * f.ext
        val p1x = f.mcpX + sin(f.angle) * (len * 0.40f)
        val p1y = f.mcpY - cos(f.angle) * (len * 0.40f)
        val p2x = p1x + sin(f.angle) * (len * 0.34f)
        val p2y = p1y - cos(f.angle) * (len * 0.34f)
        val tipX = p2x + sin(f.angle) * (len * 0.26f)
        val tipY = p2y - cos(f.angle) * (len * 0.26f)

        drawSegment(f.mcpX, f.mcpY, p1x, p1y, f.radius * 1.05f, f.radius * 0.94f)
        drawSegment(p1x, p1y, p2x, p2y, f.radius * 0.94f, f.radius * 0.84f)
        drawSegment(p2x, p2y, tipX, tipY, f.radius * 0.84f, f.radius * 0.72f)
    }

    private fun drawSegment(x1: Float, y1: Float, x2: Float, y2: Float, r1: Float, r2: Float) {
        val steps = 5
        for (i in 0..steps) {
            val t = i / steps.toFloat()
            val cx = x1 + (x2 - x1) * t
            val cy = y1 + (y2 - y1) * t
            val r = r1 + (r2 - r1) * t
            canvas.drawCircle(cx, cy, r + 1.1f, skinDarkPaint)
            canvas.drawCircle(cx, cy, r, skinBasePaint)
        }
        canvas.drawCircle(x2 - 1.5f, y2 - 1.5f, r2 * 0.55f, skinHiPaint)
    }
}
