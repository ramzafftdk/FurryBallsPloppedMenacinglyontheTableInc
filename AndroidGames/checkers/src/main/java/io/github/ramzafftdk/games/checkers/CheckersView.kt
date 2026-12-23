package io.github.ramzafftdk.games.checkers

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import io.github.ramzafftdk.games.common.ButtonTracker
import io.github.ramzafftdk.games.common.GameView
import io.github.ramzafftdk.games.common.Palette
import io.github.ramzafftdk.games.common.PillButton
import io.github.ramzafftdk.games.common.Tally
import java.util.concurrent.Executors
import kotlin.math.abs
import kotlin.math.min
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class CheckersView(context: Context) : GameView(context) {
    private enum class Mode { PHONE_EASY, PHONE_HARD, TWO_PLAYERS }

    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private var mode = Mode.entries.getOrElse(prefs.getInt("checkers_mode", 0)) { Mode.PHONE_EASY }
    private val vsPhone: Boolean
        get() = mode != Mode.TWO_PLAYERS

    private var game = CheckersGame()
    private val ai = CheckersAi(Random.Default)
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "checkers-phone").apply { isDaemon = true } }
    private var generation = 0
    private var thinking = false
    private var winCounted = false

    /** The squares picked so far for the move being made: the piece, then each landing square. */
    private val path = ArrayList<Int>()

    private val board = RectF()
    private val panel = RectF()
    private var cell = 0f

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val crown = Path()

    private val modeButton = PillButton("")
    private val undoButton = PillButton(context.getString(CommonR.string.undo))
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private val buttons = listOf(modeButton, undoButton, newGameButton)
    private val tracker = ButtonTracker { buttons }

    init {
        contentDescription = context.getString(R.string.app_name)
        updateButtons()
    }

    private fun wins() = Tally(context, if (mode == Mode.PHONE_HARD) "checkers_wins_hard" else "checkers_wins_easy")

    override fun onLayoutGame() {
        val margin = dp(16f)
        val buttonHeight = dp(52f)
        if (safe.width() > safe.height() * 1.2f) {
            val size = min(safe.height() - 2 * margin, safe.width() * 0.55f)
            board.set(safe.left + margin, safe.centerY() - size / 2f, safe.left + margin + size, safe.centerY() + size / 2f)
            panel.set(board.right, safe.top, safe.right, safe.bottom)
        } else {
            val top = safe.top + headerHeight
            val bottom = safe.bottom - 2 * margin - buttonHeight
            val size = min(safe.width() - 2 * margin, bottom - top)
            val boardTop = top + (bottom - top - size) / 2f
            board.set(safe.centerX() - size / 2f, boardTop, safe.centerX() + size / 2f, boardTop + size)
            panel.set(safe)
        }
        cell = board.width() / 8f
        layoutButtonRow(buttons, panel.left, panel.right, panel.bottom - margin - buttonHeight, buttonHeight)
    }

    private fun centreX(square: Int) = board.left + (square % 8 + 0.5f) * cell
    private fun centreY(square: Int) = board.top + (square / 8 + 0.5f) * cell

    /** Moves that start with the squares picked so far. */
    private fun candidates(): List<CheckersMove> =
        game.board.legalMoves.filter { move -> path.indices.all { move.path.getOrNull(it) == path[it] } }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Palette.BACKGROUND)
        val (status, colour) = status()
        val stats = if (vsPhone) {
            context.getString(R.string.move_number, game.plies / 2 + 1) + "     " +
                context.getString(CommonR.string.wins_vs_phone, wins().value)
        } else {
            context.getString(R.string.move_number, game.plies / 2 + 1)
        }
        drawHeader(canvas, text, panel.left, panel.right, panel.top, context.getString(R.string.app_name), stats, status, colour)
        drawBoard(canvas)
        text.textSize = sp(16f)
        for (button in buttons) button.draw(canvas, fill, text)
    }

    private fun status(): Pair<String, Int> {
        val position = game.board
        val side = position.side
        if (position.isDraw) return context.getString(R.string.draw) to Palette.ACCENT
        if (position.legalMoves.isEmpty()) {
            val winner = -side
            return when {
                !vsPhone -> context.getString(if (winner == RED) R.string.red_wins else R.string.white_wins) to Palette.GOOD
                winner == RED -> context.getString(R.string.you_win) to Palette.GOOD
                else -> context.getString(R.string.phone_wins) to Palette.BAD
            }
        }
        if (thinking) return context.getString(CommonR.string.thinking) to Palette.MUTED
        if (path.size > 1) return context.getString(R.string.keep_jumping) to Palette.ACCENT
        val turn = context.getString(
            when {
                vsPhone -> R.string.your_move
                side == RED -> R.string.red_to_move
                else -> R.string.white_to_move
            },
        )
        return when {
            position.legalMoves[0].isJump -> context.getString(R.string.must_jump, turn) to Palette.ACCENT
            vsPhone && game.plies == 0 -> context.getString(R.string.hint) to Palette.MUTED
            else -> turn to Palette.TEXT
        }
    }

    private fun drawBoard(canvas: Canvas) {
        val position = game.board
        val last = game.lastMove
        val options = candidates()
        val nextSquares = if (path.isEmpty()) emptySet() else options.mapNotNull { it.path.getOrNull(path.size) }.toSet()
        // Pieces already jumped in a run of jumps that isn't finished yet.
        val capturedSoFar = if (path.size > 1) options.first().captured.take(path.size - 1).toSet() else emptySet()
        val mustJump = !thinking && position.legalMoves.firstOrNull()?.isJump == true && path.isEmpty()
        val jumpers = if (mustJump) position.legalMoves.map { it.from }.toSet() else emptySet()

        for (square in 0 until 64) {
            val left = board.left + (square % 8) * cell
            val top = board.top + (square / 8) * cell
            fill.color = if (CheckersBoard.isDark(square)) Palette.SQUARE_DARK else Palette.SQUARE_LIGHT
            canvas.drawRect(left, top, left + cell, top + cell, fill)
            if (last != null && square in last.path && path.isEmpty()) {
                fill.color = Palette.ACCENT
                fill.alpha = 80
                canvas.drawRect(left, top, left + cell, top + cell, fill)
                fill.alpha = 255
            }
        }

        val moving = path.firstOrNull()
        for (square in 0 until 64) {
            val piece = position[square]
            if (piece == 0 || square == moving) continue
            val faded = square in capturedSoFar
            drawPiece(canvas, piece, centreX(square), centreY(square), cell * 0.38f, if (faded) 90 else 255)
            if (square in jumpers) {
                stroke.color = Palette.ACCENT
                stroke.strokeWidth = cell * 0.07f
                canvas.drawCircle(centreX(square), centreY(square), cell * 0.45f, stroke)
            }
        }
        if (moving != null) {
            // The picked piece is drawn where it has got to, with a ring round it.
            val at = path.last()
            fill.color = Palette.ACCENT
            fill.alpha = 150
            canvas.drawCircle(centreX(at), centreY(at), cell * 0.47f, fill)
            fill.alpha = 255
            drawPiece(canvas, position[moving], centreX(at), centreY(at), cell * 0.38f, 255)
        }
        for (square in nextSquares) {
            fill.color = Palette.ACCENT
            fill.alpha = 200
            canvas.drawCircle(centreX(square), centreY(square), cell * 0.14f, fill)
            fill.alpha = 255
        }
        stroke.color = Palette.SURFACE
        stroke.strokeWidth = dp(2f)
        canvas.drawRect(board, stroke)
    }

    private fun drawPiece(canvas: Canvas, piece: Int, cx: Float, cy: Float, r: Float, alpha: Int) {
        val red = piece > 0
        fill.color = if (red) 0xFFA83232.toInt() else 0xFFAEB6C4.toInt()
        fill.alpha = alpha
        canvas.drawCircle(cx, cy + r * 0.1f, r, fill)
        fill.color = if (red) Palette.BAD else Palette.CARD_FACE
        fill.alpha = alpha
        canvas.drawCircle(cx, cy, r * 0.94f, fill)
        stroke.color = if (red) 0xFFC94444.toInt() else 0xFFC9CED8.toInt()
        stroke.alpha = alpha
        stroke.strokeWidth = r * 0.1f
        canvas.drawCircle(cx, cy, r * 0.62f, stroke)
        stroke.alpha = 255
        if (abs(piece) == KING) {
            crown.reset()
            val w = r * 0.5f
            val base = cy + r * 0.28f
            val top = cy - r * 0.32f
            crown.moveTo(cx - w, base)
            crown.lineTo(cx - w, top)
            crown.lineTo(cx - w * 0.5f, cy - r * 0.02f)
            crown.lineTo(cx, top - r * 0.08f)
            crown.lineTo(cx + w * 0.5f, cy - r * 0.02f)
            crown.lineTo(cx + w, top)
            crown.lineTo(cx + w, base)
            crown.close()
            fill.color = if (red) 0xFFFFE08A.toInt() else Palette.ACCENT
            fill.alpha = alpha
            canvas.drawPath(crown, fill)
        }
        fill.alpha = 255
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (!tracker.down(x, y)) tapBoard(x, y)
                invalidate()
            }
            MotionEvent.ACTION_UP -> {
                when (tracker.up(x, y)) {
                    modeButton -> changeMode()
                    undoButton -> undo()
                    newGameButton -> newGame()
                    else -> Unit
                }
                performClick()
                invalidate()
            }
            MotionEvent.ACTION_CANCEL -> {
                tracker.cancel()
                invalidate()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun tapBoard(x: Float, y: Float) {
        val position = game.board
        if (position.isOver || thinking) return
        if (vsPhone && position.side != RED) return
        if (!board.contains(x, y)) {
            if (path.size <= 1) path.clear()
            return
        }
        val square = ((y - board.top) / cell).toInt().coerceIn(0, 7) * 8 + ((x - board.left) / cell).toInt().coerceIn(0, 7)
        if (path.isEmpty()) {
            if (position.legalMoves.any { it.from == square }) path.add(square)
            return
        }
        val options = candidates()
        val next = options.filter { it.path.getOrNull(path.size) == square }
        if (next.isNotEmpty()) {
            path.add(square)
            options.firstOrNull { it.path.size == path.size && it.path.last() == square }?.let { play(it) }
            return
        }
        // Tapping the end of a run of jumps plays the whole run, if only one run ends there.
        val endingHere = options.filter { it.to == square }
        if (endingHere.size == 1) {
            play(endingHere[0])
            return
        }
        if (path.size == 1) {
            val from = path[0]
            path.clear()
            if (square != from && position.legalMoves.any { it.from == square }) path.add(square)
        } else if (square == path[0]) {
            path.clear()
        }
    }

    private fun play(move: CheckersMove) {
        game.play(move)
        path.clear()
        performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        afterMove()
    }

    private fun afterMove() {
        val position = game.board
        if (vsPhone && position.side == WHITE && position.legalMoves.isEmpty() && !winCounted) {
            wins().add()
            winCounted = true
        }
        if (!position.isOver && vsPhone && position.side == WHITE) startPhoneMove()
        updateButtons()
        invalidate()
    }

    private fun startPhoneMove() {
        val token = ++generation
        thinking = true
        val position = game.board
        val hard = mode == Mode.PHONE_HARD
        worker.execute {
            val started = SystemClock.uptimeMillis()
            val move = if (hard) {
                ai.chooseMove(position, maxDepth = 12, timeLimitMillis = 1_500)
            } else {
                ai.chooseMove(position, maxDepth = 3, timeLimitMillis = 800, noise = 45)
            }
            val wait = (450 - (SystemClock.uptimeMillis() - started)).coerceAtLeast(0)
            postDelayed({
                if (token == generation) {
                    thinking = false
                    if (move != null) game.play(move)
                    afterMove()
                }
            }, wait)
        }
    }

    private fun undo() {
        generation++
        thinking = false
        path.clear()
        if (vsPhone) {
            if (game.board.side == RED) game.undo()
            game.undo()
        } else {
            game.undo()
        }
        updateButtons()
    }

    private fun changeMode() {
        mode = Mode.entries[(mode.ordinal + 1) % Mode.entries.size]
        prefs.edit().putInt("checkers_mode", mode.ordinal).apply()
        newGame()
    }

    private fun newGame() {
        generation++
        thinking = false
        game = CheckersGame()
        path.clear()
        winCounted = false
        updateButtons()
    }

    private fun updateButtons() {
        modeButton.label = context.getString(
            when (mode) {
                Mode.PHONE_EASY -> CommonR.string.mode_phone_easy
                Mode.PHONE_HARD -> CommonR.string.mode_phone_hard
                Mode.TWO_PLAYERS -> CommonR.string.mode_two_players
            },
        )
        undoButton.enabled = game.plies > 0
    }

    override fun onDetachedFromWindow() {
        generation++
        worker.shutdownNow()
        super.onDetachedFromWindow()
    }
}
