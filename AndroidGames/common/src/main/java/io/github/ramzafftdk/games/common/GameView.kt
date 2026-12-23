package io.github.ramzafftdk.games.common

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Build
import android.util.TypedValue
import android.view.View
import android.view.WindowInsets

/**
 * A full-screen view for a game. It works out which part of the screen the status bar,
 * navigation bar and camera cutout leave free ([safe]), so games can draw edge to edge
 * while keeping text and buttons where they can be seen and tapped.
 */
abstract class GameView(context: Context) : View(context) {

    /** The part of the view that system bars and display cutouts don't cover. */
    protected val safe = RectF()

    private var insetLeft = 0
    private var insetTop = 0
    private var insetRight = 0
    private var insetBottom = 0

    init {
        isFocusable = true
    }

    protected fun dp(value: Float): Float =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, resources.displayMetrics)

    protected fun sp(value: Float): Float =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, value, resources.displayMetrics)

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        requestApplyInsets()
    }

    override fun onApplyWindowInsets(insets: WindowInsets): WindowInsets {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            setInsets(bars.left, bars.top, bars.right, bars.bottom)
        } else {
            @Suppress("DEPRECATION")
            setInsets(
                insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                insets.systemWindowInsetRight, insets.systemWindowInsetBottom,
            )
        }
        return insets
    }

    private fun setInsets(left: Int, top: Int, right: Int, bottom: Int) {
        if (left == insetLeft && top == insetTop && right == insetRight && bottom == insetBottom) return
        insetLeft = left
        insetTop = top
        insetRight = right
        insetBottom = bottom
        updateSafeArea()
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        updateSafeArea()
    }

    private fun updateSafeArea() {
        if (width == 0 || height == 0) return
        safe.set(
            insetLeft.toFloat(), insetTop.toFloat(),
            (width - insetRight).toFloat(), (height - insetBottom).toFloat(),
        )
        onLayoutGame()
        invalidate()
    }

    /** Called when the size or the safe area changes: lay the game out inside [safe]. */
    protected abstract fun onLayoutGame()

    /** Draws [text] centred on ([x], [y]). */
    protected fun Canvas.drawCentredText(text: String, x: Float, y: Float, paint: Paint) {
        paint.textAlign = Paint.Align.CENTER
        drawText(text, x, y - (paint.descent() + paint.ascent()) / 2f, paint)
    }

    /** Like [drawCentredText], but shrinks the text if it would be wider than [maxWidth]. */
    protected fun Canvas.drawFittedText(text: String, x: Float, y: Float, paint: Paint, maxWidth: Float) {
        val size = paint.textSize
        val width = paint.measureText(text)
        if (width > maxWidth) paint.textSize = size * maxWidth / width
        drawCentredText(text, x, y, paint)
        paint.textSize = size
    }

    /** How tall the title, stats and status lines drawn by [drawHeader] are. */
    protected val headerHeight: Float
        get() = dp(44f) + sp(66f)

    /**
     * Draws the game's title, a line of stats and a status line, centred between [left] and [right]
     * and starting at [top]. Long lines shrink to fit.
     */
    protected fun drawHeader(
        canvas: Canvas, paint: Paint, left: Float, right: Float, top: Float,
        title: String, stats: String, status: String, statusColour: Int,
    ) {
        val margin = dp(16f)
        val centre = (left + right) / 2f
        val maxWidth = right - left - 2 * margin
        var y = top + margin + sp(15f)
        paint.textSize = sp(30f)
        paint.color = Palette.TEXT
        canvas.drawFittedText(title, centre, y, paint, maxWidth)
        y += sp(15f) + dp(10f) + sp(9f)
        paint.textSize = sp(18f)
        paint.color = Palette.MUTED
        canvas.drawFittedText(stats, centre, y, paint, maxWidth)
        y += sp(18f) + dp(8f)
        paint.textSize = sp(16f)
        paint.color = statusColour
        canvas.drawFittedText(status, centre, y, paint, maxWidth)
    }

    /** Spreads [buttons] in a centred row between [left] and [right], starting at [top]. */
    protected fun layoutButtonRow(
        buttons: List<PillButton>, left: Float, right: Float, top: Float, height: Float,
        maxWidth: Float = dp(170f),
    ) {
        val margin = dp(16f)
        val gap = dp(10f)
        val count = buttons.size
        val width = minOf(maxWidth, (right - left - 2 * margin - gap * (count - 1)) / count)
        var x = (left + right) / 2f - (width * count + gap * (count - 1)) / 2f
        for (button in buttons) {
            button.rect.set(x, top, x + width, top + height)
            x += width + gap
        }
    }
}

/** Lets the game draw behind the system bars on every Android version (35 and up do this already). */
fun Activity.drawEdgeToEdge() {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM) return
    @Suppress("DEPRECATION")
    window.statusBarColor = Color.TRANSPARENT
    @Suppress("DEPRECATION")
    window.navigationBarColor = Color.TRANSPARENT
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
        window.setDecorFitsSystemWindows(false)
    } else {
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
            View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
    }
}
