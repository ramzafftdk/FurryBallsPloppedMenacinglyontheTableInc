package io.github.ramzafftdk.games.chess

import kotlin.math.abs
import kotlin.math.max
import kotlin.random.Random

/**
 * The phone's chess player: an alpha-beta search that looks a few moves ahead,
 * then follows the captures to the end so it doesn't stop counting in the middle of a trade.
 */
class ChessAi(private val random: Random) {
    private var deadline = Long.MAX_VALUE
    private var checkTime = false
    private var nodes = 0

    private class OutOfTime : RuntimeException() {
        override fun fillInStackTrace(): Throwable = this
    }

    /**
     * Picks a move for the side to play, or returns null if there is none.
     * [noise] adds a random amount (in hundredths of a pawn) to each move's score, to make the phone weaker.
     * [seen] holds positions already played in this game; the phone treats going back to one as a draw.
     */
    fun chooseMove(
        position: Position,
        maxDepth: Int,
        timeLimitMillis: Long = Long.MAX_VALUE,
        noise: Int = 0,
        seen: Set<String> = emptySet(),
    ): Int? {
        val moves = position.legalMoves().shuffled(random)
        if (moves.isEmpty()) return null
        deadline = if (timeLimitMillis == Long.MAX_VALUE) Long.MAX_VALUE else System.nanoTime() + timeLimitMillis * 1_000_000
        var ordered = moves.sortedByDescending { orderScore(position, it) }
        var best = ordered.first()
        for (depth in 1..maxDepth) {
            checkTime = depth > 1
            try {
                var alpha = -INFINITY
                var bestThisDepth = ordered.first()
                for (move in ordered) {
                    val next = position.play(move)
                    var score = if (next.key in seen) 0 else -search(next, depth - 1, -INFINITY, -alpha, 1)
                    if (noise > 0) score += random.nextInt(-noise, noise + 1)
                    if (score > alpha) {
                        alpha = score
                        bestThisDepth = move
                    }
                }
                best = bestThisDepth
                if (alpha >= MATE - 100) break
                ordered = listOf(best) + ordered.filter { it != best }
            } catch (_: OutOfTime) {
                break
            }
        }
        return best
    }

    private fun tick() {
        if (checkTime && (++nodes and 1023) == 0 && System.nanoTime() > deadline) throw OutOfTime()
    }

    private fun search(position: Position, depth: Int, alphaIn: Int, beta: Int, ply: Int): Int {
        tick()
        if (depth <= 0) return quiesce(position, alphaIn, beta, 0)
        val moves = position.legalMoves()
        if (moves.isEmpty()) return if (position.inCheck()) -MATE + ply else 0
        if (position.halfmoveClock >= 100 || position.insufficientMaterial()) return 0
        var alpha = alphaIn
        var best = -INFINITY
        for (move in moves.sortedByDescending { orderScore(position, it) }) {
            val score = -search(position.play(move), depth - 1, -beta, -alpha, ply + 1)
            if (score > best) best = score
            if (best > alpha) alpha = best
            if (alpha >= beta) break
        }
        return best
    }

    /** Keeps looking at captures until the position is quiet. */
    private fun quiesce(position: Position, alphaIn: Int, beta: Int, depth: Int): Int {
        tick()
        val standPat = evaluate(position)
        if (standPat >= beta || depth >= 8) return standPat
        var alpha = max(alphaIn, standPat)
        val captures = position.legalMoves(capturesOnly = true)
        for (move in captures.sortedByDescending { orderScore(position, it) }) {
            val score = -quiesce(position.play(move), -beta, -alpha, depth + 1)
            if (score >= beta) return score
            if (score > alpha) alpha = score
        }
        return alpha
    }

    /** Tries taking valuable pieces with cheap ones first, which makes the search much faster. */
    private fun orderScore(position: Position, move: Int): Int {
        var score = 0
        if (position.isCapture(move)) {
            val victim = abs(position[Move.to(move)]).let { if (it == 0) Piece.PAWN else it }
            score += 10_000 + VALUE[victim] * 10 - VALUE[abs(position[Move.from(move)])]
        }
        if (Move.promotion(move) != 0) score += 9_000 + VALUE[Move.promotion(move)]
        return score
    }

    companion object {
        const val MATE = 100_000
        private const val INFINITY = 1_000_000
        private val VALUE = intArrayOf(0, 100, 320, 330, 500, 900, 0)
        private val PAWN_ADVANCE = intArrayOf(0, 0, 5, 10, 20, 35, 60, 0)

        /** How good the position is for the side to move, in hundredths of a pawn. */
        fun evaluate(position: Position): Int {
            var pieceMaterial = 0
            for (square in 0 until 64) {
                val type = abs(position[square])
                if (type in Piece.KNIGHT..Piece.QUEEN) pieceMaterial += VALUE[type]
            }
            val endgame = pieceMaterial <= 1_300
            var score = 0
            val bishops = IntArray(2)
            for (square in 0 until 64) {
                val piece = position[square]
                if (piece == 0) continue
                val colour = if (piece > 0) WHITE else BLACK
                val type = abs(piece)
                val file = square % 8
                val rank = square / 8
                val ownRank = if (colour == WHITE) rank else 7 - rank
                // 3 in the four middle squares, falling to 0 at the edge.
                val centre = 3 - max(abs(2 * file - 7), abs(2 * rank - 7)) / 2
                var value = VALUE[type]
                when (type) {
                    Piece.PAWN -> {
                        value += PAWN_ADVANCE[ownRank]
                        if ((file == 3 || file == 4) && ownRank in 3..4) value += 10
                    }
                    Piece.KNIGHT -> value += centre * 10 - 15
                    Piece.BISHOP -> {
                        value += centre * 5
                        bishops[if (colour == WHITE) 0 else 1]++
                    }
                    Piece.ROOK -> if (ownRank == 6) value += 15
                    Piece.QUEEN -> value += centre * 3
                    Piece.KING -> value += if (endgame) {
                        centre * 10
                    } else {
                        (if (ownRank == 0) 10 else -15 * ownRank) + if (ownRank == 0 && file in intArrayOf(1, 2, 6)) 15 else 0
                    }
                }
                score += colour * value
            }
            if (bishops[0] >= 2) score += 30
            if (bishops[1] >= 2) score -= 30
            return score * position.side
        }
    }
}
