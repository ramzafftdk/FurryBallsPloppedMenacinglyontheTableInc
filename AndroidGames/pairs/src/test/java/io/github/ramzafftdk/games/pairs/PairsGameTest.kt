package io.github.ramzafftdk.games.pairs

import io.github.ramzafftdk.games.pairs.PairsGame.Result
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class PairsGameTest {
    private fun partnerOf(game: PairsGame, index: Int) =
        game.cards.indices.first { it != index && game.cards[it] == game.cards[index] }

    private fun notPartnerOf(game: PairsGame, index: Int) =
        game.cards.indices.first { game.cards[it] != game.cards[index] }

    @Test
    fun everySymbolAppearsExactlyTwice() {
        val game = PairsGame(8, Random(1))
        assertEquals(16, game.cards.size)
        for (symbol in 0 until 8) assertEquals(2, game.cards.count { it == symbol })
    }

    @Test
    fun aMatchingPairStaysFaceUp() {
        val game = PairsGame(8, Random(2))
        assertEquals(Result.FIRST, game.flip(0))
        assertEquals(Result.MATCH, game.flip(partnerOf(game, 0)))
        assertTrue(game.matched[0])
        assertEquals(1, game.moves)
    }

    @Test
    fun twoDifferentCardsTurnBackOver() {
        val game = PairsGame(8, Random(3))
        val other = notPartnerOf(game, 0)
        game.flip(0)
        assertEquals(Result.MISMATCH, game.flip(other))
        assertTrue(game.showingMismatch)
        val third = game.cards.indices.first { !game.faceUp[it] }
        assertEquals(Result.IGNORED, game.flip(third))
        game.hideMismatch()
        assertFalse(game.faceUp[0])
        assertFalse(game.faceUp[other])
        assertFalse(game.showingMismatch)
        assertEquals(1, game.moves)
    }

    @Test
    fun tappingTheSameCardTwiceDoesNothing() {
        val game = PairsGame(8, Random(4))
        game.flip(5)
        assertEquals(Result.IGNORED, game.flip(5))
        assertEquals(0, game.moves)
    }

    @Test
    fun findingEveryPairWins() {
        val game = PairsGame(4, Random(5))
        for (symbol in 0 until 4) {
            val (a, b) = game.cards.indices.filter { game.cards[it] == symbol }
            game.flip(a)
            game.flip(b)
        }
        assertTrue(game.isWon)
        assertEquals(4, game.moves)
    }
}
