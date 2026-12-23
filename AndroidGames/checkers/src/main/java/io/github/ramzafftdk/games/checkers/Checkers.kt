package io.github.ramzafftdk.games.checkers

import kotlin.math.abs
import kotlin.math.sign

/** Red moves first and starts at the bottom of the screen; White starts at the top. */
const val RED = 1
const val WHITE = -1

/** A piece is ±1 for a man and ±2 for a king, positive for Red. */
const val MAN = 1
const val KING = 2

/**
 * One move: the squares the piece visits (two for a step, more for a run of jumps)
 * and the squares of the pieces it jumps. Squares are row * 8 + column, row 0 at the top.
 */
class CheckersMove(val path: IntArray, val captured: IntArray) {
    val from: Int
        get() = path.first()
    val to: Int
        get() = path.last()
    val isJump: Boolean
        get() = captured.isNotEmpty()

    override fun equals(other: Any?): Boolean = other is CheckersMove && path.contentEquals(other.path)
    override fun hashCode(): Int = path.contentHashCode()
    override fun toString(): String = path.joinToString(if (isJump) "x" else "-")
}

/**
 * A position in a game of checkers (English draughts): men move one square diagonally forward,
 * kings one square in any diagonal direction, jumping is compulsory and a run of jumps must be finished.
 * A man that reaches the far row becomes a king, and that ends the move.
 * Positions never change: [play] returns a new one.
 */
class CheckersBoard private constructor(
    private val cells: IntArray,
    /** [RED] or [WHITE]: whose move it is. */
    val side: Int,
    /** Moves by either side since the last jump or man move. After 80 (40 each), the game is a draw. */
    val quietPlies: Int,
) {
    operator fun get(square: Int): Int = cells[square]

    fun count(colour: Int): Int = cells.count { it != 0 && it.sign == colour }

    val legalMoves: List<CheckersMove> by lazy { findMoves() }

    private fun findMoves(): List<CheckersMove> {
        val jumps = ArrayList<CheckersMove>()
        for (square in 0 until 64) {
            val piece = cells[square]
            if (piece != 0 && piece.sign == side) addJumps(jumps, square, piece, square, intArrayOf(square), IntArray(0))
        }
        if (jumps.isNotEmpty()) return jumps
        val steps = ArrayList<CheckersMove>()
        for (square in 0 until 64) {
            val piece = cells[square]
            if (piece == 0 || piece.sign != side) continue
            for (dr in rowDirections(piece)) {
                for (dc in intArrayOf(-1, 1)) {
                    val r = square / 8 + dr
                    val c = square % 8 + dc
                    if (r in 0..7 && c in 0..7 && cells[r * 8 + c] == 0) steps.add(CheckersMove(intArrayOf(square, r * 8 + c), IntArray(0)))
                }
            }
        }
        return steps
    }

    private fun rowDirections(piece: Int): IntArray = when {
        abs(piece) == KING -> intArrayOf(-1, 1)
        piece > 0 -> intArrayOf(-1) // Red men move up the screen.
        else -> intArrayOf(1)
    }

    private fun addJumps(out: MutableList<CheckersMove>, start: Int, piece: Int, square: Int, path: IntArray, captured: IntArray) {
        var extended = false
        for (dr in rowDirections(piece)) {
            for (dc in intArrayOf(-1, 1)) {
                val r = square / 8
                val c = square % 8
                val landRow = r + 2 * dr
                val landColumn = c + 2 * dc
                if (landRow !in 0..7 || landColumn !in 0..7) continue
                val over = (r + dr) * 8 + c + dc
                val land = landRow * 8 + landColumn
                val victim = cells[over]
                if (victim == 0 || victim.sign == side || over in captured) continue
                // The jumping piece has left its starting square, so it may land there again.
                if (cells[land] != 0 && land != start) continue
                extended = true
                val newPath = path + land
                val newCaptured = captured + over
                val crowned = abs(piece) == MAN && landRow == crownRow(piece)
                if (crowned) {
                    out.add(CheckersMove(newPath, newCaptured))
                } else {
                    addJumps(out, start, piece, land, newPath, newCaptured)
                }
            }
        }
        if (!extended && captured.isNotEmpty()) out.add(CheckersMove(path, captured))
    }

    private fun crownRow(piece: Int) = if (piece > 0) 0 else 7

    fun play(move: CheckersMove): CheckersBoard {
        val next = cells.copyOf()
        val piece = next[move.from]
        next[move.from] = 0
        for (square in move.captured) next[square] = 0
        val crowned = abs(piece) == MAN && move.to / 8 == crownRow(piece)
        next[move.to] = if (crowned) piece * KING else piece
        val quiet = if (move.isJump || abs(piece) == MAN) 0 else quietPlies + 1
        return CheckersBoard(next, -side, quiet)
    }

    /** The side to move has lost if it has no moves; a long run of king moves with no jumps is a draw. */
    val isDraw: Boolean
        get() = quietPlies >= 80 && legalMoves.isNotEmpty()

    val isOver: Boolean
        get() = legalMoves.isEmpty() || isDraw

    companion object {
        fun isDark(square: Int) = (square / 8 + square % 8) % 2 == 1

        fun start(): CheckersBoard {
            val cells = IntArray(64)
            for (square in 0 until 64) {
                if (!isDark(square)) continue
                when (square / 8) {
                    in 0..2 -> cells[square] = WHITE * MAN
                    in 5..7 -> cells[square] = RED * MAN
                }
            }
            return CheckersBoard(cells, RED, 0)
        }

        /** Builds a board from eight rows of text: r/R for Red men and kings, w/W for White, anything else empty. */
        fun fromRows(rows: List<String>, side: Int, quietPlies: Int = 0): CheckersBoard {
            val cells = IntArray(64)
            for (r in 0 until 8) {
                for (c in 0 until 8) {
                    cells[r * 8 + c] = when (rows[r].getOrNull(c)) {
                        'r' -> RED * MAN
                        'R' -> RED * KING
                        'w' -> WHITE * MAN
                        'W' -> WHITE * KING
                        else -> 0
                    }
                }
            }
            return CheckersBoard(cells, side, quietPlies)
        }
    }
}

/** A game in progress, with the positions so far so moves can be taken back. */
class CheckersGame(start: CheckersBoard = CheckersBoard.start()) {
    private val boards = arrayListOf(start)
    private val moves = ArrayList<CheckersMove>()

    val board: CheckersBoard
        get() = boards.last()

    val lastMove: CheckersMove?
        get() = moves.lastOrNull()

    val plies: Int
        get() = moves.size

    fun play(move: CheckersMove): Boolean {
        if (board.isOver || move !in board.legalMoves) return false
        boards.add(board.play(move))
        moves.add(move)
        return true
    }

    fun undo(): Boolean {
        if (moves.isEmpty()) return false
        boards.removeAt(boards.size - 1)
        moves.removeAt(moves.size - 1)
        return true
    }
}
