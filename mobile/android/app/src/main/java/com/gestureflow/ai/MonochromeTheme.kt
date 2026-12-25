package com.gestureflow.ai

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.hardware.input.InputManager
import android.util.TypedValue
import android.view.InputDevice
import kotlin.math.cos
import kotlin.math.sin

/** Monochrome Liquid Glass design tokens & hardware-mouse detection matching Laptop UI. */
object MonochromeTheme {
    val BG_OBSIDIAN: Int = Color.parseColor("#060A12")
    val BG_CARD: Int = Color.parseColor("#0E1624")
    val BG_CARD_ALT: Int = Color.parseColor("#131F31")
    val BORDER_GLASS: Int = Color.parseColor("#2A3D58")
    val BORDER_BRIGHT: Int = Color.parseColor("#476287")
    val INK_PRIMARY: Int = Color.parseColor("#F8FAFC")
    val INK_SECONDARY: Int = Color.parseColor("#94A3B8")
    val INK_MUTED: Int = Color.parseColor("#64748B")
    val ELECTRIC_BLUE: Int = Color.parseColor("#3B82F6")
    val ELECTRIC_BLUE_SOFT: Int = Color.parseColor("#1E3A8A")
    val CYAN_ACCENT: Int = Color.parseColor("#22D3EE")
    val EMERALD: Int = Color.parseColor("#10B981")
    val CORAL: Int = Color.parseColor("#FB7185")
    val VIOLET: Int = Color.parseColor("#A78BFA")
    val WHITE: Int = Color.WHITE

    fun dp(context: Context, value: Float): Int =
        TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value,
            context.resources.displayMetrics,
        ).toInt()

    fun dpF(context: Context, value: Float): Float =
        TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value,
            context.resources.displayMetrics,
        )

    fun glassCardDrawable(
        context: Context,
        bgColor: Int = BG_CARD,
        borderColor: Int = BORDER_GLASS,
        radiusDp: Float = 18f,
        strokeDp: Float = 1.1f,
    ): GradientDrawable = GradientDrawable().apply {
        shape = GradientDrawable.RECTANGLE
        setColor(bgColor)
        cornerRadius = dpF(context, radiusDp)
        setStroke(maxOf(1, dp(context, strokeDp)), borderColor)
    }

    fun pillDrawable(
        context: Context,
        fillColor: Int = BG_CARD_ALT,
        borderColor: Int = BORDER_GLASS,
    ): GradientDrawable = GradientDrawable().apply {
        shape = GradientDrawable.RECTANGLE
        setColor(fillColor)
        cornerRadius = dpF(context, 999f)
        setStroke(maxOf(1, dp(context, 1f)), borderColor)
    }

    /** Crisp normal gear/cog settings icon drawable. */
    fun settingsGearDrawable(
        context: Context,
        color: Int = INK_PRIMARY,
        sizeDp: Float = 20f,
    ): Drawable = object : Drawable() {
        private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            this.color = color
            style = Paint.Style.STROKE
            strokeWidth = dpF(context, 1.8f)
            strokeCap = Paint.Cap.ROUND
        }
        private val sizePx = dp(context, sizeDp)

        override fun getIntrinsicWidth(): Int = sizePx
        override fun getIntrinsicHeight(): Int = sizePx

        override fun draw(canvas: Canvas) {
            val cx = bounds.exactCenterX()
            val cy = bounds.exactCenterY()
            val rBase = minOf(bounds.width(), bounds.height()) * 0.34f
            val rInner = rBase * 0.48f
            val rToothStart = rBase * 0.96f
            val rToothEnd = rBase * 1.26f
            canvas.drawCircle(cx, cy, rBase, strokePaint)
            canvas.drawCircle(cx, cy, rInner, strokePaint)
            for (i in 0 until 8) {
                val angle = Math.toRadians(i * 45.0)
                val cosA = cos(angle).toFloat()
                val sinA = sin(angle).toFloat()
                canvas.drawLine(
                    cx + rToothStart * cosA,
                    cy + rToothStart * sinA,
                    cx + rToothEnd * cosA,
                    cy + rToothEnd * sinA,
                    strokePaint,
                )
            }
        }

        override fun setAlpha(alpha: Int) {
            strokePaint.alpha = alpha
        }

        override fun setColorFilter(colorFilter: ColorFilter?) {
            strokePaint.colorFilter = colorFilter
        }

        @Deprecated("Deprecated in Java")
        override fun getOpacity(): Int = PixelFormat.TRANSLUCENT
    }

    /** Crisp crisp vector magnifying-glass search icon for OpenWhispr language search bars. */
    fun searchIconDrawable(context: Context, tint: Int = INK_SECONDARY): Drawable = object : Drawable() {
        private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = tint
            style = Paint.Style.STROKE
            strokeWidth = dpF(context, 1.9f)
            strokeCap = Paint.Cap.ROUND
            strokeJoin = Paint.Join.ROUND
        }

        override fun draw(canvas: Canvas) {
            val w = bounds.width().toFloat()
            val h = bounds.height().toFloat()
            val cx = bounds.left + w * 0.43f
            val cy = bounds.top + h * 0.43f
            val r = minOf(w, h) * 0.27f
            canvas.drawCircle(cx, cy, r, strokePaint)
            val offset = r * 0.72f
            canvas.drawLine(
                cx + offset,
                cy + offset,
                bounds.left + w * 0.84f,
                bounds.top + h * 0.84f,
                strokePaint,
            )
        }

        override fun setAlpha(alpha: Int) {
            strokePaint.alpha = alpha
        }

        override fun setColorFilter(colorFilter: ColorFilter?) {
            strokePaint.colorFilter = colorFilter
        }

        @Deprecated("Deprecated in Java")
        override fun getOpacity(): Int = PixelFormat.TRANSLUCENT
    }

    /**
     * Mirror desktop/web policy cleanly:
     * Show the floating white cursor dot ONLY when no physical hardware mouse is connected.
     */
    fun hasHardwareMouse(context: Context): Boolean {
        val im = context.getSystemService(Context.INPUT_SERVICE) as? InputManager ?: return false
        return try {
            im.inputDeviceIds.any { id ->
                val dev = im.getInputDevice(id) ?: return@any false
                !dev.isVirtual && (dev.sources and InputDevice.SOURCE_MOUSE) == InputDevice.SOURCE_MOUSE
            }
        } catch (_: Exception) {
            false
        }
    }
}
