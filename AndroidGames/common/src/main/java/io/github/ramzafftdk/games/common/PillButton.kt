package io.github.ramzafftdk.games.common

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF

/** A rounded button drawn straight onto the game's canvas. */
class PillButton(var label: String) {
    val rect = RectF()
    var pressed = false

    fun contains(x: Float, y: Float): Boolean = rect.contains(x, y)

    fun draw(canvas: Canvas, fill: Paint, text: Paint) {
        fill.color = if (pressed) Palette.SURFACE_PRESSED else Palette.SURFACE
        val radius = rect.height() / 2f
        canvas.drawRoundRect(rect, radius, radius, fill)
        text.color = Palette.TEXT
        text.textAlign = Paint.Align.CENTER
        canvas.drawText(label, rect.centerX(), rect.centerY() - (text.descent() + text.ascent()) / 2f, text)
    }
}
