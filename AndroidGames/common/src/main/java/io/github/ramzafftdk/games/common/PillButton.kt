package io.github.ramzafftdk.games.common

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF

/** A rounded button drawn straight onto the game's canvas. */
class PillButton(var label: String) {
    val rect = RectF()
    var pressed = false

    /** A button that can't be used right now is drawn faded and ignores taps. */
    var enabled = true

    /** A selected button (such as Notes being on) is drawn in the accent colour. */
    var selected = false

    fun contains(x: Float, y: Float): Boolean = enabled && rect.contains(x, y)

    fun draw(canvas: Canvas, fill: Paint, text: Paint) {
        fill.color = when {
            selected -> Palette.ACCENT
            pressed -> Palette.SURFACE_PRESSED
            else -> Palette.SURFACE
        }
        if (!enabled) fill.alpha = 110
        val radius = rect.height() / 2f
        canvas.drawRoundRect(rect, radius, radius, fill)
        fill.alpha = 255
        text.color = if (selected) Palette.BACKGROUND else Palette.TEXT
        if (!enabled) text.alpha = 110
        text.textAlign = Paint.Align.CENTER
        // Shrink a label that's too long for the button.
        val size = text.textSize
        val room = rect.width() - minOf(rect.height() * 0.6f, rect.width() * 0.2f)
        val width = text.measureText(label)
        if (width > room) text.textSize = size * room / width
        canvas.drawText(label, rect.centerX(), rect.centerY() - (text.descent() + text.ascent()) / 2f, text)
        text.textSize = size
        text.alpha = 255
    }
}
