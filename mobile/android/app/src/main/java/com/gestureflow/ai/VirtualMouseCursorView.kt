package com.gestureflow.ai

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.view.View

/**
 * Full-screen Android Virtual Mouse Arrow Pointer matching OS/Desktop mouse cursors
 * (replaces the trapped finger circle inside the video box).
 */
class VirtualMouseCursorView(context: Context) : View(context) {

    var normX: Float = 0.5f
        private set
    var normY: Float = 0.5f
        private set
    var pointerVisible: Boolean = false
        private set
    var pointerPressed: Boolean = false
        private set

    private val arrowPath = Path()
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(145, 34, 211, 238)
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 2.2f)
    }
    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = MonochromeTheme.WHITE
        style = Paint.Style.FILL
    }
    private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(240, 8, 12, 22)
        style = Paint.Style.STROKE
        strokeWidth = MonochromeTheme.dpF(context, 1.8f)
        strokeJoin = Paint.Join.ROUND
        strokeCap = Paint.Cap.ROUND
    }

    fun updatePointer(x: Float, y: Float, visible: Boolean, pressed: Boolean) {
        this.normX = x.coerceIn(0.005f, 0.995f)
        this.normY = y.coerceIn(0.005f, 0.995f)
        this.pointerVisible = visible
        this.pointerPressed = pressed
        visibility = if (visible) VISIBLE else GONE
        if (visible) postInvalidateOnAnimation()
    }

    /** Draw the crisp arrow cursor at (0,0) hotspot when used as a standalone floating window. */
    fun drawArrowAt(canvas: Canvas, tipX: Float, tipY: Float, pressed: Boolean) {
        val s = MonochromeTheme.dpF(context, 22f)
        if (pressed) {
            canvas.drawCircle(tipX + s * 0.14f, tipY + s * 0.14f, MonochromeTheme.dpF(context, 11f), ringPaint)
        }
        arrowPath.reset()
        arrowPath.moveTo(tipX, tipY)
        arrowPath.lineTo(tipX, tipY + s * 0.96f)
        arrowPath.lineTo(tipX + s * 0.27f, tipY + s * 0.72f)
        arrowPath.lineTo(tipX + s * 0.48f, tipY + s * 1.10f)
        arrowPath.lineTo(tipX + s * 0.62f, tipY + s * 1.03f)
        arrowPath.lineTo(tipX + s * 0.42f, tipY + s * 0.65f)
        arrowPath.lineTo(tipX + s * 0.74f, tipY + s * 0.64f)
        arrowPath.close()
        fillPaint.color = if (pressed) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.WHITE
        canvas.drawPath(arrowPath, fillPaint)
        canvas.drawPath(arrowPath, strokePaint)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!pointerVisible) return
        val w = width.toFloat().coerceAtLeast(1f)
        val h = height.toFloat().coerceAtLeast(1f)
        drawArrowAt(canvas, normX * w, normY * h, pointerPressed)
    }
}
