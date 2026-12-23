package io.github.ramzafftdk.games.slide

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import io.github.ramzafftdk.games.common.BestScore
import io.github.ramzafftdk.games.common.GameView
import io.github.ramzafftdk.games.common.Palette
import io.github.ramzafftdk.games.common.PillButton
import kotlin.math.min
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class SlideView(context: Context) : GameView(context) {
    private var size = 4
    private var board = newBoard()
    private var best = bestFor(size)
    private var solved = false
    private var newBest = false

    private val boardRect = RectF()
    private val tileRect = RectF()
    private var cell = 0f
    private var headerBottom = 0f

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private val sizeButton = PillButton(context.getString(R.string.size, size))
    private val buttons = listOf(newGameButton, sizeButton)
    private var pressedButton: PillButton? = null

    init {
        contentDescription = context.getString(R.string.app_name)
    }

    private fun newBoard() = SlideBoard(size).also { it.shuffle(Random.Default) }

    private fun bestFor(size: Int) = BestScore(context, "slide_$size", lowerIsBetter = true)

    override fun onLayoutGame() {
        val margin = dp(16f)
        headerBottom = safe.top + margin + sp(30f) + sp(18f) * 2 + dp(28f)
        val buttonHeight = dp(52f)
        val footerTop = safe.bottom - margin - buttonHeight
        val availableWidth = safe.width() - 2 * margin
        val availableHeight = footerTop - margin - headerBottom
        val side = min(availableWidth, availableHeight).coerceAtLeast(dp(120f))
        val left = safe.centerX() - side / 2f
        val top = headerBottom + ((availableHeight - side) / 2f).coerceAtLeast(0f)
        boardRect.set(left, top, left + side, top + side)
        cell = side / size

        val buttonWidth = min(dp(170f), (safe.width() - 3 * margin) / 2f)
        newGameButton.rect.set(safe.centerX() - margin / 2f - buttonWidth, footerTop, safe.centerX() - margin / 2f, footerTop + buttonHeight)
        sizeButton.rect.set(safe.centerX() + margin / 2f, footerTop, safe.centerX() + margin / 2f + buttonWidth, footerTop + buttonHeight)
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Palette.BACKGROUND)
        val margin = dp(16f)

        // Title, moves and best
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
        canvas.drawCentredText(context.getString(CommonR.string.moves, board.moves) + "     " + bestText, safe.centerX(), y, text)
        y += sp(18f) + dp(8f)
        text.textSize = sp(16f)
        if (solved) {
            text.color = Palette.GOOD
            var message = resources.getQuantityString(R.plurals.solved, board.moves, board.moves)
            if (newBest) message += "  " + context.getString(CommonR.string.new_best)
            canvas.drawCentredText(message, safe.centerX(), y, text)
        } else {
            text.color = Palette.MUTED
            canvas.drawCentredText(context.getString(R.string.hint), safe.centerX(), y, text)
        }

        // Board and tiles
        fill.color = Palette.BOARD
        canvas.drawRoundRect(boardRect, dp(14f), dp(14f), fill)
        val pad = dp(4f)
        text.textSize = cell * if (size == 3) 0.42f else 0.36f
        for (i in board.tiles.indices) {
            val value = board.tiles[i]
            if (value == 0) continue
            val left = boardRect.left + board.col(i) * cell
            val top = boardRect.top + board.row(i) * cell
            tileRect.set(left + pad, top + pad, left + cell - pad, top + cell - pad)
            fill.color = if (solved) Palette.GOOD else Palette.SURFACE
            canvas.drawRoundRect(tileRect, dp(10f), dp(10f), fill)
            text.color = if (solved) Palette.BACKGROUND else Palette.TEXT
            canvas.drawCentredText(value.toString(), tileRect.centerX(), tileRect.centerY(), text)
        }

        // Buttons
        text.textSize = sp(17f)
        for (button in buttons) button.draw(canvas, fill, text)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                pressedButton = buttons.firstOrNull { it.contains(x, y) }?.also { it.pressed = true }
                if (pressedButton == null) tapBoard(x, y)
                invalidate()
            }
            MotionEvent.ACTION_UP -> {
                val button = pressedButton
                pressedButton = null
                if (button != null) {
                    button.pressed = false
                    if (button.contains(x, y)) {
                        performClick()
                        onButton(button)
                    }
                }
                invalidate()
            }
            MotionEvent.ACTION_CANCEL -> {
                pressedButton?.pressed = false
                pressedButton = null
                invalidate()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun tapBoard(x: Float, y: Float) {
        if (solved || !boardRect.contains(x, y)) return
        val col = ((x - boardRect.left) / cell).toInt().coerceIn(0, size - 1)
        val row = ((y - boardRect.top) / cell).toInt().coerceIn(0, size - 1)
        if (board.move(row * size + col) > 0) {
            performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
            if (board.isSolved()) {
                solved = true
                newBest = best.submit(board.moves)
            }
        }
    }

    private fun onButton(button: PillButton) {
        if (button === sizeButton) {
            size = if (size == 4) 3 else 4
            best = bestFor(size)
            sizeButton.label = context.getString(R.string.size, size)
            onLayoutGame()
        }
        board = newBoard()
        solved = false
        newBest = false
    }
}
