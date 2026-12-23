package io.github.ramzafftdk.games.chess

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class ChessTest {
    private fun perft(position: Position, depth: Int): Long {
        val moves = position.legalMoves()
        if (depth == 1) return moves.size.toLong()
        var total = 0L
        for (move in moves) total += perft(position.play(move), depth - 1)
        return total
    }

    private fun move(name: String): Int {
        val from = (name[1] - '1') * 8 + (name[0] - 'a')
        val to = (name[3] - '1') * 8 + (name[2] - 'a')
        val promotion = when (name.getOrNull(4)) {
            'q' -> Piece.QUEEN
            'r' -> Piece.ROOK
            'b' -> Piece.BISHOP
            'n' -> Piece.KNIGHT
            else -> 0
        }
        return Move.of(from, to, promotion)
    }

    // The move counts below are the standard published "perft" results used to check chess programs.

    @Test
    fun startPositionMoveCounts() {
        val start = Position.start()
        assertEquals(20, perft(start, 1))
        assertEquals(400, perft(start, 2))
        assertEquals(8_902, perft(start, 3))
        assertEquals(197_281, perft(start, 4))
    }

    @Test
    fun castlingEnPassantAndPromotionPositionMoveCounts() {
        val kiwipete = Position.fromFen("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        assertEquals(48, perft(kiwipete, 1))
        assertEquals(2_039, perft(kiwipete, 2))
        assertEquals(97_862, perft(kiwipete, 3))

        val endgame = Position.fromFen("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1")
        assertEquals(14, perft(endgame, 1))
        assertEquals(191, perft(endgame, 2))
        assertEquals(2_812, perft(endgame, 3))
        assertEquals(43_238, perft(endgame, 4))

        val promotions = Position.fromFen("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1")
        assertEquals(6, perft(promotions, 1))
        assertEquals(264, perft(promotions, 2))
        assertEquals(9_467, perft(promotions, 3))

        val tricky = Position.fromFen("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8")
        assertEquals(44, perft(tricky, 1))
        assertEquals(1_486, perft(tricky, 2))
        assertEquals(62_379, perft(tricky, 3))
    }

    @Test
    fun foolsMateIsCheckmate() {
        val game = ChessGame()
        for (name in listOf("f2f3", "e7e5", "g2g4", "d8h4")) assertTrue(name, game.play(move(name)))
        assertEquals(Outcome.CHECKMATE, game.outcome)
        assertTrue(game.position.inCheck())
        assertFalse(game.play(move("a2a3")))
    }

    @Test
    fun stalemateAndDraws() {
        assertEquals(Outcome.STALEMATE, ChessGame(Position.fromFen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")).outcome)
        assertEquals(Outcome.NO_MATERIAL, ChessGame(Position.fromFen("8/8/4k3/8/8/2N5/4K3/8 w - - 0 1")).outcome)
        assertEquals(Outcome.PLAYING, ChessGame(Position.fromFen("8/8/4k3/8/8/2R5/4K3/8 w - - 0 1")).outcome)
        assertEquals(Outcome.FIFTY_MOVES, ChessGame(Position.fromFen("8/8/4k3/8/8/2R5/4K3/8 w - - 100 80")).outcome)

        val game = ChessGame()
        repeat(2) {
            for (name in listOf("g1f3", "g8f6", "f3g1", "f6g8")) game.play(move(name))
        }
        assertEquals(Outcome.REPETITION, game.outcome)
    }

    @Test
    fun undoGoesBackOneMove() {
        val game = ChessGame()
        game.play(move("e2e4"))
        game.play(move("e7e5"))
        assertTrue(game.undo())
        assertEquals(BLACK, game.position.side)
        assertEquals(move("e2e4"), game.lastMove)
        assertTrue(game.undo())
        assertFalse(game.undo())
        assertEquals(Position.start().key, game.position.key)
    }

    @Test
    fun castlingMovesTheRookAndEnPassantRemovesThePawn() {
        val castled = Position.fromFen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").play(move("e1g1"))
        assertEquals(Piece.KING, castled[6])
        assertEquals(Piece.ROOK, castled[5])
        assertEquals(0, castled[7])

        val enPassant = Position.fromFen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1").play(move("e5d6"))
        assertEquals(Piece.PAWN, enPassant[43])
        assertEquals(0, enPassant[35])
    }

    @Test
    fun phoneFindsMateInOne() {
        val position = Position.fromFen("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
        assertEquals(move("a1a8"), ChessAi(Random(1)).chooseMove(position, maxDepth = 3))
    }

    @Test
    fun phoneTakesAFreeQueenAndAvoidsLosingItsOwn() {
        val free = Position.fromFen("4k3/8/8/3q4/8/8/3R4/4K3 w - - 0 1")
        assertEquals(move("d2d5"), ChessAi(Random(2)).chooseMove(free, maxDepth = 3))

        // The Black queen is attacked by a pawn and must move.
        val attacked = Position.fromFen("4k3/8/8/3q4/2P5/8/8/4K3 b - - 0 1")
        val reply = ChessAi(Random(3)).chooseMove(attacked, maxDepth = 3)!!
        assertEquals(35, Move.from(reply))
        val after = attacked.play(reply)
        assertFalse(after.isAttacked(Move.to(reply), WHITE))
    }

    @Test
    fun phoneAlwaysReturnsALegalMoveQuickly() {
        val ai = ChessAi(Random(4))
        val game = ChessGame()
        var plies = 0
        while (game.outcome == Outcome.PLAYING && plies < 40) {
            val started = System.nanoTime()
            val move = ai.chooseMove(game.position, maxDepth = 3, timeLimitMillis = 500)!!
            assertTrue((System.nanoTime() - started) / 1_000_000 < 3_000)
            assertTrue(game.play(move))
            plies++
        }
    }
}
