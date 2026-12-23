package io.github.ramzafftdk.games.chess

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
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
import kotlin.math.sign
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class ChessView(context: Context) : GameView(context) {
    private enum class Mode { PHONE_EASY, PHONE_HARD, TWO_PLAYERS }

    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private var mode = Mode.entries.getOrElse(prefs.getInt("chess_mode", 0)) { Mode.PHONE_EASY }
    private val vsPhone: Boolean
        get() = mode != Mode.TWO_PLAYERS

    private var game = ChessGame()
    private val ai = ChessAi(Random.Default)
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "chess-phone").apply { isDaemon = true } }
    /** Goes up whenever the game changes under the phone's feet, so a stale answer is thrown away. */
    private var generation = 0
    private var thinking = false
    private var winCounted = false

    private var selected = -1
    /** When a pawn reaches the far side: the moves to choose between, one per piece. */
    private var promotionChoices: List<Int>? = null
    private val promotionRects = List(4) { RectF() }

    private val board = RectF()
    private val panel = RectF()
    private var cell = 0f

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val pieceText = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }
    private val pieceOutline = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        style = Paint.Style.STROKE
        strokeJoin = Paint.Join.ROUND
    }

    private val modeButton = PillButton("")
    private val undoButton = PillButton(context.getString(CommonR.string.undo))
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private val buttons = listOf(modeButton, undoButton, newGameButton)
    private val tracker = ButtonTracker { buttons }

    init {
        contentDescription = context.getString(R.string.app_name)
        updateButtons()
    }

    private fun wins() = Tally(context, if (mode == Mode.PHONE_HARD) "chess_wins_hard" else "chess_wins_easy")

    override fun onLayoutGame() {
        val margin = dp(16f)
        val buttonHeight = dp(52f)
        if (safe.width() > safe.height() * 1.2f) {
            // Landscape: the board on the left, everything else beside it.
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

    private fun squareLeft(square: Int) = board.left + (square % 8) * cell
    private fun squareTop(square: Int) = board.top + (7 - square / 8) * cell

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
        val side = game.position.side
        return when (game.outcome) {
            Outcome.CHECKMATE -> {
                val winner = -side
                when {
                    !vsPhone -> context.getString(if (winner == WHITE) R.string.white_wins else R.string.black_wins) to Palette.GOOD
                    winner == WHITE -> context.getString(R.string.you_win) to Palette.GOOD
                    else -> context.getString(R.string.phone_wins) to Palette.BAD
                }
            }
            Outcome.STALEMATE -> context.getString(R.string.stalemate) to Palette.ACCENT
            Outcome.FIFTY_MOVES -> context.getString(R.string.fifty_moves) to Palette.ACCENT
            Outcome.REPETITION -> context.getString(R.string.repetition) to Palette.ACCENT
            Outcome.NO_MATERIAL -> context.getString(R.string.no_material) to Palette.ACCENT
            Outcome.PLAYING -> when {
                promotionChoices != null -> context.getString(R.string.choose_piece) to Palette.ACCENT
                thinking -> context.getString(CommonR.string.thinking) to Palette.MUTED
                vsPhone && game.plies == 0 -> context.getString(R.string.hint) to Palette.MUTED
                else -> {
                    val turn = context.getString(
                        when {
                            vsPhone -> R.string.your_move
                            side == WHITE -> R.string.white_to_move
                            else -> R.string.black_to_move
                        },
                    )
                    if (game.position.inCheck()) context.getString(R.string.check, turn) to Palette.BAD else turn to Palette.TEXT
                }
            }
        }
    }

    private fun drawBoard(canvas: Canvas) {
        val position = game.position
        val last = game.lastMove
        val checked = if (position.inCheck()) position.kingSquare(position.side) else -1
        val targets = if (selected >= 0) game.legalMoves.filter { Move.from(it) == selected }.map { Move.to(it) }.toSet() else emptySet()

        for (square in 0 until 64) {
            val left = squareLeft(square)
            val top = squareTop(square)
            val dark = (square / 8 + square % 8) % 2 == 0
            fill.color = if (dark) Palette.SQUARE_DARK else Palette.SQUARE_LIGHT
            canvas.drawRect(left, top, left + cell, top + cell, fill)
            val tint = when {
                square == selected -> Palette.ACCENT to 190
                square == checked -> Palette.BAD to 200
                last != null && (square == Move.from(last) || square == Move.to(last)) -> Palette.ACCENT to 95
                else -> null
            }
            if (tint != null) {
                fill.color = tint.first
                fill.alpha = tint.second
                canvas.drawRect(left, top, left + cell, top + cell, fill)
                fill.alpha = 255
            }
        }

        // File letters along the bottom and rank numbers down the left, inside the squares.
        text.textSize = cell * 0.2f
        for (i in 0 until 8) {
            text.textAlign = Paint.Align.RIGHT
            text.color = if (i % 2 == 0) Palette.SQUARE_LIGHT else Palette.SQUARE_DARK
            canvas.drawText(('a' + i).toString(), board.left + (i + 1) * cell - cell * 0.06f, board.bottom - cell * 0.06f, text)
            text.textAlign = Paint.Align.LEFT
            text.color = if (i % 2 == 0) Palette.SQUARE_LIGHT else Palette.SQUARE_DARK
            canvas.drawText((i + 1).toString(), board.left + cell * 0.06f, board.bottom - i * cell - cell + cell * 0.22f, text)
        }

        for (square in 0 until 64) {
            val piece = position[square]
            if (piece != 0) drawPiece(canvas, piece, squareLeft(square) + cell / 2f, squareTop(square) + cell / 2f, cell)
        }

        for (square in targets) {
            val cx = squareLeft(square) + cell / 2f
            val cy = squareTop(square) + cell / 2f
            if (position[square] != 0 || position.isCapture(Move.of(selected, square))) {
                stroke.color = Palette.PIECE_DARK
                stroke.alpha = 120
                stroke.strokeWidth = cell * 0.08f
                canvas.drawCircle(cx, cy, cell * 0.44f, stroke)
                stroke.alpha = 255
            } else {
                fill.color = Palette.PIECE_DARK
                fill.alpha = 110
                canvas.drawCircle(cx, cy, cell * 0.15f, fill)
                fill.alpha = 255
            }
        }

        stroke.color = Palette.SURFACE
        stroke.strokeWidth = dp(2f)
        canvas.drawRect(board, stroke)

        promotionChoices?.let { drawPromotionChoices(canvas, it) }
    }

    /** Pieces are the chess symbols in the system font: filled with the side's colour and outlined. */
    private fun drawPiece(canvas: Canvas, piece: Int, cx: Float, cy: Float, size: Float) {
        val glyph = GLYPHS[abs(piece)]
        pieceText.textSize = size * 0.82f
        pieceOutline.textSize = size * 0.82f
        val y = cy - (pieceText.descent() + pieceText.ascent()) / 2f
        if (piece > 0) {
            pieceText.color = Palette.CARD_FACE
            pieceOutline.color = Palette.PIECE_DARK
            pieceOutline.strokeWidth = size * 0.035f
        } else {
            pieceText.color = Palette.PIECE_DARK
            pieceOutline.color = Palette.PIECE_DARK
            pieceOutline.strokeWidth = size * 0.02f
        }
        canvas.drawText(glyph, cx, y, pieceText)
        canvas.drawText(glyph, cx, y, pieceOutline)
    }

    private fun drawPromotionChoices(canvas: Canvas, choices: List<Int>) {
        fill.color = Palette.BACKGROUND
        fill.alpha = 170
        canvas.drawRect(board, fill)
        fill.alpha = 255
        val size = min(cell * 1.6f, board.width() / 4.6f)
        val gap = size * 0.12f
        val total = size * 4 + gap * 3
        var left = board.centerX() - total / 2f
        val top = board.centerY() - size / 2f
        val side = game.position.side
        for ((i, move) in choices.sortedByDescending { Move.promotion(it) }.withIndex()) {
            promotionRects[i].set(left, top, left + size, top + size)
            fill.color = Palette.SQUARE_LIGHT
            canvas.drawRoundRect(promotionRects[i], size * 0.15f, size * 0.15f, fill)
            drawPiece(canvas, side * Move.promotion(move), left + size / 2f, top + size / 2f, size)
            left += size + gap
        }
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
        if (game.outcome != Outcome.PLAYING || thinking) return
        if (vsPhone && game.position.side != WHITE) return
        val choices = promotionChoices
        if (choices != null) {
            val sorted = choices.sortedByDescending { Move.promotion(it) }
            val picked = promotionRects.indexOfFirst { it.contains(x, y) }
            promotionChoices = null
            if (picked >= 0) play(sorted[picked]) else selected = -1
            return
        }
        if (!board.contains(x, y)) {
            selected = -1
            return
        }
        val file = ((x - board.left) / cell).toInt().coerceIn(0, 7)
        val rank = 7 - ((y - board.top) / cell).toInt().coerceIn(0, 7)
        val square = rank * 8 + file
        if (selected >= 0) {
            val moves = game.legalMoves.filter { Move.from(it) == selected && Move.to(it) == square }
            when {
                moves.size == 1 -> {
                    play(moves[0])
                    return
                }
                moves.size > 1 -> {
                    promotionChoices = moves
                    return
                }
            }
        }
        val piece = game.position[square]
        selected = if (square != selected && piece != 0 && piece.sign == game.position.side) square else -1
    }

    private fun play(move: Int) {
        game.play(move)
        selected = -1
        promotionChoices = null
        performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        afterMove()
    }

    private fun afterMove() {
        if (game.outcome == Outcome.CHECKMATE && vsPhone && game.position.side == BLACK && !winCounted) {
            wins().add()
            winCounted = true
        }
        if (game.outcome == Outcome.PLAYING && vsPhone && game.position.side == BLACK) startPhoneMove()
        updateButtons()
        invalidate()
    }

    private fun startPhoneMove() {
        val token = ++generation
        thinking = true
        val position = game.position
        val seen = game.keys()
        val hard = mode == Mode.PHONE_HARD
        worker.execute {
            val started = SystemClock.uptimeMillis()
            val move = if (hard) {
                ai.chooseMove(position, maxDepth = 5, timeLimitMillis = 1_500, seen = seen)
            } else {
                ai.chooseMove(position, maxDepth = 2, timeLimitMillis = 800, noise = 60, seen = seen)
            }
            // Wait a moment, so your own move doesn't seem to vanish under the phone's.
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
        selected = -1
        promotionChoices = null
        if (vsPhone) {
            // Go back to before your last move. If the phone has answered it, take that back too.
            if (game.position.side == WHITE) game.undo()
            game.undo()
        } else {
            game.undo()
        }
        updateButtons()
    }

    private fun changeMode() {
        mode = Mode.entries[(mode.ordinal + 1) % Mode.entries.size]
        prefs.edit().putInt("chess_mode", mode.ordinal).apply()
        newGame()
    }

    private fun newGame() {
        generation++
        thinking = false
        game = ChessGame()
        selected = -1
        promotionChoices = null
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

    private companion object {
        // The filled chess symbols, with U+FE0E asking for the plain text form rather than an emoji.
        val GLYPHS = arrayOf("", "♟︎", "♞︎", "♝︎", "♜︎", "♛︎", "♚︎")
    }
}
