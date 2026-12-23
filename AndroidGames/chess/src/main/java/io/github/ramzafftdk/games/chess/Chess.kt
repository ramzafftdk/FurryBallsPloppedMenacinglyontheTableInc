package io.github.ramzafftdk.games.chess

import kotlin.math.abs
import kotlin.math.sign

/** Pieces are stored as Ints: positive for White, negative for Black, 0 for an empty square. */
object Piece {
    const val PAWN = 1
    const val KNIGHT = 2
    const val BISHOP = 3
    const val ROOK = 4
    const val QUEEN = 5
    const val KING = 6
}

const val WHITE = 1
const val BLACK = -1

/**
 * A move packed into an Int: the square it starts on, the square it ends on, and the piece
 * a pawn becomes when it reaches the far side (0 for any other move).
 * Squares are numbered 0 (a1) to 63 (h8): rank * 8 + file.
 */
object Move {
    fun of(from: Int, to: Int, promotion: Int = 0): Int = from or (to shl 6) or (promotion shl 12)
    fun from(move: Int): Int = move and 63
    fun to(move: Int): Int = (move shr 6) and 63
    fun promotion(move: Int): Int = move shr 12

    /** e2e4, e7e8q and so on. */
    fun name(move: Int): String {
        val promo = when (promotion(move)) {
            Piece.QUEEN -> "q"
            Piece.ROOK -> "r"
            Piece.BISHOP -> "b"
            Piece.KNIGHT -> "n"
            else -> ""
        }
        return squareName(from(move)) + squareName(to(move)) + promo
    }

    fun squareName(square: Int): String = "${'a' + square % 8}${square / 8 + 1}"
}

private val KNIGHT_STEPS = arrayOf(
    intArrayOf(1, 2), intArrayOf(2, 1), intArrayOf(2, -1), intArrayOf(1, -2),
    intArrayOf(-1, -2), intArrayOf(-2, -1), intArrayOf(-2, 1), intArrayOf(-1, 2),
)
private val ROOK_DIRECTIONS = arrayOf(intArrayOf(1, 0), intArrayOf(-1, 0), intArrayOf(0, 1), intArrayOf(0, -1))
private val BISHOP_DIRECTIONS = arrayOf(intArrayOf(1, 1), intArrayOf(1, -1), intArrayOf(-1, 1), intArrayOf(-1, -1))
private val KING_STEPS = ROOK_DIRECTIONS + BISHOP_DIRECTIONS

// Castling rights, one bit each.
private const val WHITE_KING_SIDE = 1
private const val WHITE_QUEEN_SIDE = 2
private const val BLACK_KING_SIDE = 4
private const val BLACK_QUEEN_SIDE = 8

/** Which castling rights survive a move to or from each square (moving a king or rook, or taking a rook). */
private val CASTLING_KEPT = IntArray(64) { 15 }.apply {
    this[0] = 15 and WHITE_QUEEN_SIDE.inv()
    this[7] = 15 and WHITE_KING_SIDE.inv()
    this[4] = 15 and (WHITE_KING_SIDE or WHITE_QUEEN_SIDE).inv()
    this[56] = 15 and BLACK_QUEEN_SIDE.inv()
    this[63] = 15 and BLACK_KING_SIDE.inv()
    this[60] = 15 and (BLACK_KING_SIDE or BLACK_QUEEN_SIDE).inv()
}

/**
 * One position in a game of chess. Positions never change: [play] returns a new one,
 * so a position can be handed to another thread safely.
 */
class Position private constructor(
    private val board: IntArray,
    /** [WHITE] or [BLACK]: whose move it is. */
    val side: Int,
    private val castling: Int,
    /** The square a pawn can capture onto en passant, or -1. */
    private val enPassant: Int,
    /** Moves by either side since the last capture or pawn move, for the 50-move rule. */
    val halfmoveClock: Int,
) {
    operator fun get(square: Int): Int = board[square]

    fun kingSquare(colour: Int): Int {
        val king = colour * Piece.KING
        for (square in 0 until 64) if (board[square] == king) return square
        return -1
    }

    fun inCheck(): Boolean = isAttacked(kingSquare(side), -side)

    /** Whether any piece of colour [by] attacks [square]. */
    fun isAttacked(square: Int, by: Int): Boolean {
        val file = square % 8
        val rank = square / 8
        // A pawn attacks diagonally forward, so a White pawn attacking this square stands one rank below it.
        val pawnRank = rank - by
        if (pawnRank in 0..7) {
            if (file > 0 && board[pawnRank * 8 + file - 1] == by * Piece.PAWN) return true
            if (file < 7 && board[pawnRank * 8 + file + 1] == by * Piece.PAWN) return true
        }
        for (step in KNIGHT_STEPS) {
            val r = rank + step[0]
            val f = file + step[1]
            if (r in 0..7 && f in 0..7 && board[r * 8 + f] == by * Piece.KNIGHT) return true
        }
        for (step in KING_STEPS) {
            val r = rank + step[0]
            val f = file + step[1]
            if (r in 0..7 && f in 0..7 && board[r * 8 + f] == by * Piece.KING) return true
        }
        if (attackedAlong(rank, file, ROOK_DIRECTIONS, by * Piece.ROOK, by * Piece.QUEEN)) return true
        return attackedAlong(rank, file, BISHOP_DIRECTIONS, by * Piece.BISHOP, by * Piece.QUEEN)
    }

    private fun attackedAlong(rank: Int, file: Int, directions: Array<IntArray>, slider: Int, queen: Int): Boolean {
        for (direction in directions) {
            var r = rank + direction[0]
            var f = file + direction[1]
            while (r in 0..7 && f in 0..7) {
                val piece = board[r * 8 + f]
                if (piece != 0) {
                    if (piece == slider || piece == queen) return true
                    break
                }
                r += direction[0]
                f += direction[1]
            }
        }
        return false
    }

    /** Every legal move. With [capturesOnly], only captures and promotions. */
    fun legalMoves(capturesOnly: Boolean = false): List<Int> {
        val pseudo = ArrayList<Int>(48)
        addPseudoMoves(pseudo, capturesOnly)
        val legal = ArrayList<Int>(pseudo.size)
        for (move in pseudo) {
            val next = play(move)
            if (!next.isAttacked(next.kingSquare(side), -side)) legal.add(move)
        }
        return legal
    }

    fun isCapture(move: Int): Boolean {
        val to = Move.to(move)
        if (board[to] != 0) return true
        return abs(board[Move.from(move)]) == Piece.PAWN && to == enPassant && Move.from(move) % 8 != to % 8
    }

    /** Moves that follow how pieces move, before checking whether they leave the king in check. */
    private fun addPseudoMoves(out: MutableList<Int>, capturesOnly: Boolean) {
        for (square in 0 until 64) {
            val piece = board[square]
            if (piece == 0 || piece.sign != side) continue
            val file = square % 8
            val rank = square / 8
            when (abs(piece)) {
                Piece.PAWN -> addPawnMoves(out, square, rank, file, capturesOnly)
                Piece.KNIGHT -> addSteps(out, square, rank, file, KNIGHT_STEPS, capturesOnly)
                Piece.BISHOP -> addSlides(out, square, rank, file, BISHOP_DIRECTIONS, capturesOnly)
                Piece.ROOK -> addSlides(out, square, rank, file, ROOK_DIRECTIONS, capturesOnly)
                Piece.QUEEN -> {
                    addSlides(out, square, rank, file, ROOK_DIRECTIONS, capturesOnly)
                    addSlides(out, square, rank, file, BISHOP_DIRECTIONS, capturesOnly)
                }
                Piece.KING -> {
                    addSteps(out, square, rank, file, KING_STEPS, capturesOnly)
                    if (!capturesOnly) addCastling(out, square)
                }
            }
        }
    }

    private fun addPawnMoves(out: MutableList<Int>, square: Int, rank: Int, file: Int, capturesOnly: Boolean) {
        val next = rank + side
        if (next !in 0..7) return
        val lastRank = if (side == WHITE) 7 else 0
        val ahead = next * 8 + file
        if (board[ahead] == 0) {
            if (next == lastRank) {
                addPromotions(out, square, ahead)
            } else if (!capturesOnly) {
                out.add(Move.of(square, ahead))
                val startRank = if (side == WHITE) 1 else 6
                val twoAhead = (rank + 2 * side) * 8 + file
                if (rank == startRank && board[twoAhead] == 0) out.add(Move.of(square, twoAhead))
            }
        }
        for (df in intArrayOf(-1, 1)) {
            val f = file + df
            if (f !in 0..7) continue
            val target = next * 8 + f
            val victim = board[target]
            if (victim != 0 && victim.sign == -side) {
                if (next == lastRank) addPromotions(out, square, target) else out.add(Move.of(square, target))
            } else if (target == enPassant) {
                out.add(Move.of(square, target))
            }
        }
    }

    private fun addPromotions(out: MutableList<Int>, from: Int, to: Int) {
        for (piece in intArrayOf(Piece.QUEEN, Piece.KNIGHT, Piece.ROOK, Piece.BISHOP)) out.add(Move.of(from, to, piece))
    }

    private fun addSteps(out: MutableList<Int>, square: Int, rank: Int, file: Int, steps: Array<IntArray>, capturesOnly: Boolean) {
        for (step in steps) {
            val r = rank + step[0]
            val f = file + step[1]
            if (r !in 0..7 || f !in 0..7) continue
            val target = board[r * 8 + f]
            if (target == 0) {
                if (!capturesOnly) out.add(Move.of(square, r * 8 + f))
            } else if (target.sign == -side) {
                out.add(Move.of(square, r * 8 + f))
            }
        }
    }

    private fun addSlides(out: MutableList<Int>, square: Int, rank: Int, file: Int, directions: Array<IntArray>, capturesOnly: Boolean) {
        for (direction in directions) {
            var r = rank + direction[0]
            var f = file + direction[1]
            while (r in 0..7 && f in 0..7) {
                val target = board[r * 8 + f]
                if (target == 0) {
                    if (!capturesOnly) out.add(Move.of(square, r * 8 + f))
                } else {
                    if (target.sign == -side) out.add(Move.of(square, r * 8 + f))
                    break
                }
                r += direction[0]
                f += direction[1]
            }
        }
    }

    private fun addCastling(out: MutableList<Int>, square: Int) {
        val home = if (side == WHITE) 4 else 60
        if (square != home) return
        val kingSide = if (side == WHITE) WHITE_KING_SIDE else BLACK_KING_SIDE
        val queenSide = if (side == WHITE) WHITE_QUEEN_SIDE else BLACK_QUEEN_SIDE
        val rook = side * Piece.ROOK
        if (castling and kingSide != 0 && board[home + 1] == 0 && board[home + 2] == 0 && board[home + 3] == rook &&
            !isAttacked(home, -side) && !isAttacked(home + 1, -side) && !isAttacked(home + 2, -side)
        ) {
            out.add(Move.of(home, home + 2))
        }
        if (castling and queenSide != 0 && board[home - 1] == 0 && board[home - 2] == 0 && board[home - 3] == 0 &&
            board[home - 4] == rook && !isAttacked(home, -side) && !isAttacked(home - 1, -side) && !isAttacked(home - 2, -side)
        ) {
            out.add(Move.of(home, home - 2))
        }
    }

    /** The position after [move], which must be legal. */
    fun play(move: Int): Position {
        val from = Move.from(move)
        val to = Move.to(move)
        val promotion = Move.promotion(move)
        val next = board.copyOf()
        val piece = next[from]
        var halfmove = if (next[to] != 0) 0 else halfmoveClock + 1
        var passed = -1
        next[to] = if (promotion != 0) side * promotion else piece
        next[from] = 0
        when (abs(piece)) {
            Piece.PAWN -> {
                halfmove = 0
                if (to == enPassant && from % 8 != to % 8) next[to - 8 * side] = 0
                if (abs(to - from) == 16) passed = (from + to) / 2
            }
            Piece.KING -> if (abs(to - from) == 2) {
                // Castling: the rook jumps over the king.
                if (to > from) {
                    next[from + 1] = next[from + 3]
                    next[from + 3] = 0
                } else {
                    next[from - 1] = next[from - 4]
                    next[from - 4] = 0
                }
            }
        }
        val rights = castling and CASTLING_KEPT[from] and CASTLING_KEPT[to]
        return Position(next, -side, rights, passed, halfmove)
    }

    /** Neither side has enough pieces left to checkmate. */
    fun insufficientMaterial(): Boolean {
        var knights = 0
        var bishops = 0
        var bishopSquareColours = 0
        for (square in 0 until 64) {
            when (abs(board[square])) {
                Piece.PAWN, Piece.ROOK, Piece.QUEEN -> return false
                Piece.KNIGHT -> knights++
                Piece.BISHOP -> {
                    bishops++
                    bishopSquareColours = bishopSquareColours or (1 shl ((square / 8 + square % 8) % 2))
                }
            }
        }
        if (knights + bishops <= 1) return true
        return knights == 0 && bishopSquareColours != 3
    }

    /** Identifies the position for the three-times-repeated rule. */
    val key: String by lazy {
        val text = StringBuilder(72)
        for (piece in board) text.append('a' + (piece + 6))
        text.append(side).append(castling)
        // The en passant square only matters if a pawn could actually capture there.
        if (enPassant >= 0) {
            val victim = enPassant - 8 * side
            val file = victim % 8
            val enemyPawn = side * Piece.PAWN
            if ((file > 0 && board[victim - 1] == enemyPawn) || (file < 7 && board[victim + 1] == enemyPawn)) {
                text.append('e').append(enPassant)
            }
        }
        text.toString()
    }

    companion object {
        const val START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

        fun start(): Position = fromFen(START_FEN)

        /** Reads a position written in Forsyth–Edwards Notation. */
        fun fromFen(fen: String): Position {
            val parts = fen.trim().split(Regex("\\s+"))
            val board = IntArray(64)
            var rank = 7
            var file = 0
            for (c in parts[0]) {
                when {
                    c == '/' -> {
                        rank--
                        file = 0
                    }
                    c.isDigit() -> file += c - '0'
                    else -> {
                        val type = when (c.lowercaseChar()) {
                            'p' -> Piece.PAWN
                            'n' -> Piece.KNIGHT
                            'b' -> Piece.BISHOP
                            'r' -> Piece.ROOK
                            'q' -> Piece.QUEEN
                            'k' -> Piece.KING
                            else -> throw IllegalArgumentException("Unknown piece '$c'")
                        }
                        board[rank * 8 + file] = if (c.isUpperCase()) type else -type
                        file++
                    }
                }
            }
            val side = if (parts.getOrElse(1) { "w" } == "w") WHITE else BLACK
            var castling = 0
            for (c in parts.getOrElse(2) { "-" }) {
                castling = castling or when (c) {
                    'K' -> WHITE_KING_SIDE
                    'Q' -> WHITE_QUEEN_SIDE
                    'k' -> BLACK_KING_SIDE
                    'q' -> BLACK_QUEEN_SIDE
                    else -> 0
                }
            }
            val ep = parts.getOrElse(3) { "-" }
            val enPassant = if (ep == "-") -1 else (ep[1] - '1') * 8 + (ep[0] - 'a')
            val halfmove = parts.getOrElse(4) { "0" }.toInt()
            return Position(board, side, castling, enPassant, halfmove)
        }
    }
}

/** How a game ended, if it has. */
enum class Outcome { PLAYING, CHECKMATE, STALEMATE, FIFTY_MOVES, REPETITION, NO_MATERIAL }

/** A game in progress: the positions so far, so moves can be taken back. */
class ChessGame(start: Position = Position.start()) {
    private val positions = arrayListOf(start)
    private val moves = ArrayList<Int>()

    val position: Position
        get() = positions.last()

    val lastMove: Int?
        get() = moves.lastOrNull()

    /** Moves played by both sides together. */
    val plies: Int
        get() = moves.size

    var legalMoves: List<Int> = start.legalMoves()
        private set

    var outcome: Outcome = findOutcome()
        private set

    /** Keys of the positions so far, for the phone to avoid repeating itself. */
    fun keys(): Set<String> = positions.mapTo(HashSet()) { it.key }

    fun play(move: Int): Boolean {
        if (outcome != Outcome.PLAYING || move !in legalMoves) return false
        positions.add(position.play(move))
        moves.add(move)
        update()
        return true
    }

    fun undo(): Boolean {
        if (moves.isEmpty()) return false
        positions.removeAt(positions.size - 1)
        moves.removeAt(moves.size - 1)
        update()
        return true
    }

    private fun update() {
        legalMoves = position.legalMoves()
        outcome = findOutcome()
    }

    private fun findOutcome(): Outcome {
        val now = position
        return when {
            legalMoves.isEmpty() -> if (now.inCheck()) Outcome.CHECKMATE else Outcome.STALEMATE
            now.insufficientMaterial() -> Outcome.NO_MATERIAL
            now.halfmoveClock >= 100 -> Outcome.FIFTY_MOVES
            positions.count { it.key == now.key } >= 3 -> Outcome.REPETITION
            else -> Outcome.PLAYING
        }
    }
}
