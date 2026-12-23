package io.github.ramzafftdk.games.checkers

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class CheckersTest {
    private fun perft(board: CheckersBoard, depth: Int): Long {
        if (depth == 1) return board.legalMoves.size.toLong()
        return board.legalMoves.sumOf { perft(board.play(it), depth - 1) }
    }

    private fun sq(row: Int, column: Int) = row * 8 + column

    @Test
    fun startingMoveCountsMatchThePublishedFigures() {
        val start = CheckersBoard.start()
        assertEquals(12, start.count(RED))
        assertEquals(12, start.count(WHITE))
        assertEquals(listOf(7L, 49L, 302L, 1_469L, 7_361L, 36_768L), (1..6).map { perft(start, it) })
    }

    @Test
    fun jumpingIsCompulsory() {
        val board = CheckersBoard.fromRows(
            listOf(
                "........",
                "........",
                "........",
                "........",
                "...w....",
                "..r.....",
                ".....r..",
                "........",
            ),
            RED,
        )
        val moves = board.legalMoves
        assertEquals(1, moves.size)
        assertTrue(moves[0].isJump)
        assertEquals(sq(3, 4), moves[0].to)
        assertEquals(0, board.play(moves[0]).count(WHITE))
    }

    @Test
    fun aRunOfJumpsIsOneMove() {
        val board = CheckersBoard.fromRows(
            listOf(
                "........",
                "........",
                ".....w..",
                "........",
                "...w....",
                "..r.....",
                "........",
                "........",
            ),
            RED,
        )
        val moves = board.legalMoves
        assertEquals(1, moves.size)
        assertEquals(listOf(sq(5, 2), sq(3, 4), sq(1, 6)), moves[0].path.toList())
        assertEquals(2, moves[0].captured.size)
    }

    @Test
    fun aManThatReachesTheFarRowIsCrownedAndStops() {
        // After crowning on the far row the new king could jump again, but its move is over.
        val board = CheckersBoard.fromRows(
            listOf(
                "........",
                "..w.w...",
                ".r......",
                "........",
                "........",
                "........",
                "........",
                "........",
            ),
            RED,
        )
        val move = board.legalMoves.single()
        assertEquals(sq(0, 3), move.to)
        assertEquals(1, move.captured.size)
        assertEquals(RED * KING, board.play(move)[sq(0, 3)])
    }

    @Test
    fun kingsMoveBackwardsAndMenDoNot() {
        val king = CheckersBoard.fromRows(listOf("........", "........", "........", "....R...", "........", "........", "........", "........"), RED)
        assertEquals(4, king.legalMoves.size)
        val man = CheckersBoard.fromRows(listOf("........", "........", "........", "....r...", "........", "........", "........", "........"), RED)
        assertEquals(setOf(sq(2, 3), sq(2, 5)), man.legalMoves.map { it.to }.toSet())
    }

    @Test
    fun noMovesLosesAndLongKingShufflesDraw() {
        val stuck = CheckersBoard.fromRows(listOf("........", "........", "........", "........", "........", "w.......", ".r......", "..r....."), WHITE)
        // The White man on the left edge is blocked: the Red man below it is guarded from behind.
        assertTrue(stuck.legalMoves.isEmpty())
        assertTrue(stuck.isOver)

        val kings = CheckersBoard.fromRows(listOf("........", "..W.....", "........", "........", "........", "........", "...R....", "........"), RED, quietPlies = 80)
        assertTrue(kings.isDraw)
    }

    @Test
    fun undoTakesBackAMove() {
        val game = CheckersGame()
        val first = game.board.legalMoves.first()
        assertTrue(game.play(first))
        assertEquals(WHITE, game.board.side)
        assertFalse(game.play(first))
        assertTrue(game.undo())
        assertEquals(RED, game.board.side)
        assertFalse(game.undo())
    }

    @Test
    fun phonePrefersTheDoubleJumpAndAvoidsGivingPiecesAway() {
        val board = CheckersBoard.fromRows(
            listOf(
                "........",
                "........",
                ".....w..",
                "........",
                "...w....",
                "..r...w.",
                ".......r",
                "........",
            ),
            RED,
        )
        val move = CheckersAi(Random(1)).chooseMove(board, maxDepth = 4)!!
        assertEquals(2, move.captured.size)

        // Moving the Red man forward would let White jump it; the other move is safe.
        val safe = CheckersBoard.fromRows(
            listOf(
                "........",
                "........",
                "...w....",
                "........",
                "...r....",
                "........",
                "........",
                "r.......",
            ),
            RED,
        )
        val reply = CheckersAi(Random(2)).chooseMove(safe, maxDepth = 4)!!
        val after = safe.play(reply)
        assertTrue(after.legalMoves.none { it.isJump })
    }

    @Test
    fun phonePlaysAWholeGameAgainstItself() {
        val ai = CheckersAi(Random(3))
        val game = CheckersGame()
        while (!game.board.isOver && game.plies < 200) {
            val move = ai.chooseMove(game.board, maxDepth = 4, timeLimitMillis = 300)!!
            assertTrue(game.play(move))
        }
        assertTrue(game.plies > 10)
    }
}
