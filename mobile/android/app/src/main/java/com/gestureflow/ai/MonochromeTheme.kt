package com.gestureflow.ai

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.hardware.input.InputManager
import android.util.TypedValue
import android.view.InputDevice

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
