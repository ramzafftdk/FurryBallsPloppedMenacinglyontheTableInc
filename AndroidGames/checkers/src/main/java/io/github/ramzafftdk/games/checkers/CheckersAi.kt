package io.github.ramzafftdk.games.checkers

import kotlin.math.abs
import kotlin.random.Random

/** The phone's checkers player: an alpha-beta search that keeps going while jumps are forced. */
class CheckersAi(private val random: Random) {
    private var deadline = Long.MAX_VALUE
    private var checkTime = false
    private var nodes = 0

    private class OutOfTime : RuntimeException() {
        override fun fillInStackTrace(): Throwable = this
    }

    /** Picks a move for the side to play, or null if it has none. [noise] makes the phone weaker. */
    fun chooseMove(board: CheckersBoard, maxDepth: Int, timeLimitMillis: Long = Long.MAX_VALUE, noise: Int = 0): CheckersMove? {
        val moves = board.legalMoves.shuffled(random)
        if (moves.isEmpty()) return null
        if (moves.size == 1) return moves[0]
        deadline = if (timeLimitMillis == Long.MAX_VALUE) Long.MAX_VALUE else System.nanoTime() + timeLimitMillis * 1_000_000
        var ordered = moves.sortedByDescending { it.captured.size }
        var best = ordered.first()
        for (depth in 1..maxDepth) {
            checkTime = depth > 1
            try {
                var alpha = -INFINITY
                var bestThisDepth = ordered.first()
                for (move in ordered) {
                    var score = -search(board.play(move), depth - 1, -INFINITY, -alpha, 1)
                    if (noise > 0) score += random.nextInt(-noise, noise + 1)
                    if (score > alpha) {
                        alpha = score
                        bestThisDepth = move
                    }
                }
                best = bestThisDepth
                if (alpha >= WIN - 100) break
                ordered = listOf(best) + ordered.filter { it != best }
            } catch (_: OutOfTime) {
                break
            }
        }
        return best
    }

    private fun search(board: CheckersBoard, depth: Int, alphaIn: Int, beta: Int, ply: Int): Int {
        if (checkTime && (++nodes and 1023) == 0 && System.nanoTime() > deadline) throw OutOfTime()
        val moves = board.legalMoves
        if (moves.isEmpty()) return -WIN + ply
        if (board.isDraw) return 0
        // Don't stop looking while a jump is forced: the position isn't settled yet.
        if (depth <= 0 && (!moves[0].isJump || depth <= -6)) return evaluate(board)
        var alpha = alphaIn
        var best = -INFINITY
        for (move in moves.sortedByDescending { it.captured.size }) {
            val score = -search(board.play(move), depth - 1, -beta, -alpha, ply + 1)
            if (score > best) best = score
            if (best > alpha) alpha = best
            if (alpha >= beta) break
        }
        return best
    }

    companion object {
        const val WIN = 100_000
        private const val INFINITY = 1_000_000

        /** How good the position is for the side to move. A man is worth 100. */
        fun evaluate(board: CheckersBoard): Int {
            val pieces = board.count(RED) + board.count(WHITE)
            var score = 0
            for (square in 0 until 64) {
                val piece = board[square]
                if (piece == 0) continue
                val colour = if (piece > 0) RED else WHITE
                val row = square / 8
                val column = square % 8
                val advanced = if (colour == RED) 7 - row else row
                var value = if (abs(piece) == KING) 165 else 100 + advanced * 4
                // Men left on the back row stop the other side getting kings, until late in the game.
                if (abs(piece) == MAN && advanced == 0 && pieces > 12) value += 8
                if (row in 2..5 && column in 2..5) value += 6
                score += colour * value
            }
            // When ahead, swapping pieces off brings the win closer.
            val lead = board.count(RED) - board.count(WHITE)
            score += lead * (24 - pieces) * 3
            return score * board.side
        }
    }
}
