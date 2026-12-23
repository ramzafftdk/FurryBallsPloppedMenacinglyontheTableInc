package io.github.ramzafftdk.games.pairs

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import io.github.ramzafftdk.games.common.BestScore
import io.github.ramzafftdk.games.common.GameView
import io.github.ramzafftdk.games.common.Palette
import io.github.ramzafftdk.games.common.PillButton
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class PairsView(context: Context) : GameView(context) {
    private val columns = 4
    private val rows = 4
    private var game = PairsGame(columns * rows / 2, Random.Default)
    private val best = BestScore(context, "pairs", lowerIsBetter = true)
    private var newBest = false

    private val grid = RectF()
    private val cardRect = RectF()
    private var cellWidth = 0f
    private var cellHeight = 0f

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val path = Path()
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private var buttonPressed = false

    private val hideMismatch = Runnable {
        game.hideMismatch()
        invalidate()
    }

    /** Each symbol is a different shape and a different colour, so it works without colour too. */
    private val symbolColours = intArrayOf(
        Palette.BAD, Palette.BLUE, Palette.GOOD, Palette.ACCENT,
        Palette.PURPLE, Palette.TEAL, Palette.PINK, Palette.LIME,
    )

    init {
        contentDescription = context.getString(R.string.app_name)
    }

    override fun onLayoutGame() {
        val margin = dp(16f)
        val headerBottom = safe.top + margin + sp(30f) + sp(18f) * 2 + dp(28f)
        val buttonHeight = dp(52f)
        val footerTop = safe.bottom - margin - buttonHeight
        val availableWidth = safe.width() - 2 * margin
        val availableHeight = footerTop - margin - headerBottom
        // Cards are a little taller than wide.
        val cell = min(availableWidth / columns, availableHeight / (rows * 1.25f))
        cellWidth = cell
        cellHeight = cell * 1.25f
        val width = cellWidth * columns
        val height = cellHeight * rows
        val left = safe.centerX() - width / 2f
        val top = headerBottom + ((availableHeight - height) / 2f).coerceAtLeast(0f)
        grid.set(left, top, left + width, top + height)
        val buttonWidth = min(dp(200f), safe.width() - 2 * margin)
        newGameButton.rect.set(safe.centerX() - buttonWidth / 2f, footerTop, safe.centerX() + buttonWidth / 2f, footerTop + buttonHeight)
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Palette.BACKGROUND)
        val margin = dp(16f)

        var y = safe.top + margin + sp(15f)
        text.textSize = sp(30f)
        text.color = Palette.TEXT
        canvas.drawCentredText(context.getString(R.string.app_name), safe.centerX(), y, text)
        y += sp(15f) + dp(10f) + sp(9f)
        text.textSize = sp(18f)
        text.color = Palette.MUTED
        val bestValue = best.value
        val bestText = if (bestValue == null) context.getString(CommonR.string.best_none)
        else context.getString(CommonR.string.best, bestValue)
        canvas.drawCentredText(context.getString(CommonR.string.moves, game.moves) + "     " + bestText, safe.centerX(), y, text)
        y += sp(18f) + dp(8f)
        text.textSize = sp(16f)
        if (game.isWon) {
            text.color = Palette.GOOD
            var message = resources.getQuantityString(R.plurals.won, game.moves, game.moves)
            if (newBest) message += "  " + context.getString(CommonR.string.new_best)
            canvas.drawCentredText(message, safe.centerX(), y, text)
        } else {
            text.color = Palette.MUTED
            canvas.drawCentredText(context.getString(R.string.hint), safe.centerX(), y, text)
        }

        val pad = dp(5f)
        val corner = dp(10f)
        for (i in game.cards.indices) {
            val left = grid.left + (i % columns) * cellWidth
            val top = grid.top + (i / columns) * cellHeight
            cardRect.set(left + pad, top + pad, left + cellWidth - pad, top + cellHeight - pad)
            if (game.faceUp[i]) {
                fill.color = Palette.CARD_FACE
                fill.alpha = if (game.matched[i] && !game.isWon) 150 else 255
                canvas.drawRoundRect(cardRect, corner, corner, fill)
                fill.alpha = 255
                drawSymbol(canvas, game.cards[i], cardRect.centerX(), cardRect.centerY(), min(cardRect.width(), cardRect.height()) * 0.3f)
            } else {
                fill.color = Palette.SURFACE
                canvas.drawRoundRect(cardRect, corner, corner, fill)
                stroke.color = Palette.SURFACE_PRESSED
                stroke.strokeWidth = dp(3f)
                val inset = dp(9f)
                canvas.drawRoundRect(cardRect.left + inset, cardRect.top + inset, cardRect.right - inset, cardRect.bottom - inset, corner / 2f, corner / 2f, stroke)
            }
        }

        newGameButton.pressed = buttonPressed
        text.textSize = sp(17f)
        newGameButton.draw(canvas, fill, text)
    }

    private fun drawSymbol(canvas: Canvas, symbol: Int, cx: Float, cy: Float, r: Float) {
        fill.color = symbolColours[symbol]
        path.reset()
        when (symbol) {
            0 -> canvas.drawCircle(cx, cy, r, fill)
            1 -> canvas.drawRect(cx - r * 0.85f, cy - r * 0.85f, cx + r * 0.85f, cy + r * 0.85f, fill)
            2 -> polygon(cx, cy + r * 0.15f, r * 1.1f, 3, -90f)
            3 -> polygon(cx, cy, r * 1.05f, 4, -90f)
            4 -> star(cx, cy, r * 1.1f)
            5 -> {
                val arm = r * 0.32f
                canvas.drawRect(cx - r, cy - arm, cx + r, cy + arm, fill)
                canvas.drawRect(cx - arm, cy - r, cx + arm, cy + r, fill)
            }
            6 -> {
                stroke.color = symbolColours[symbol]
                stroke.strokeWidth = r * 0.4f
                canvas.drawCircle(cx, cy, r * 0.8f, stroke)
            }
            else -> polygon(cx, cy, r, 6, 0f)
        }
        if (!path.isEmpty) canvas.drawPath(path, fill)
    }

    private fun polygon(cx: Float, cy: Float, r: Float, sides: Int, startDegrees: Float) {
        for (k in 0 until sides) {
            val a = Math.toRadians((startDegrees + k * 360f / sides).toDouble())
            val x = cx + r * cos(a).toFloat()
            val y = cy + r * sin(a).toFloat()
            if (k == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        path.close()
    }

    private fun star(cx: Float, cy: Float, r: Float) {
        for (k in 0 until 10) {
            val a = Math.toRadians((-90 + k * 36).toDouble())
            val radius = if (k % 2 == 0) r else r * 0.45f
            val x = cx + radius * cos(a).toFloat()
            val y = cy + radius * sin(a).toFloat()
            if (k == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        path.close()
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (newGameButton.contains(x, y)) {
                    buttonPressed = true
                } else {
                    tapCard(x, y)
                }
                invalidate()
            }
            MotionEvent.ACTION_UP -> {
                if (buttonPressed && newGameButton.contains(x, y)) {
                    performClick()
                    newGame()
                }
                buttonPressed = false
                invalidate()
            }
            MotionEvent.ACTION_CANCEL -> {
                buttonPressed = false
                invalidate()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun tapCard(x: Float, y: Float) {
        if (!grid.contains(x, y) || game.isWon) return
        val index = ((y - grid.top) / cellHeight).toInt().coerceIn(0, rows - 1) * columns +
            ((x - grid.left) / cellWidth).toInt().coerceIn(0, columns - 1)
        // Tapping on while two wrong cards still show turns them back straight away.
        if (game.showingMismatch && !game.faceUp[index]) {
            removeCallbacks(hideMismatch)
            game.hideMismatch()
        }
        when (game.flip(index)) {
            PairsGame.Result.MISMATCH -> postDelayed(hideMismatch, 900)
            PairsGame.Result.MATCH -> {
                performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
                if (game.isWon) newBest = best.submit(game.moves)
            }
            else -> Unit
        }
    }

    private fun newGame() {
        removeCallbacks(hideMismatch)
        game = PairsGame(columns * rows / 2, Random.Default)
        newBest = false
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(hideMismatch)
        super.onDetachedFromWindow()
    }
}
