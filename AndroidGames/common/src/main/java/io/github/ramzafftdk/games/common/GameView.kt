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
