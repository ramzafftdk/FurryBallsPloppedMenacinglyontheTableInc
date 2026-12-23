package io.github.ramzafftdk.games.pairs

import kotlin.random.Random

/**
 * A memory game: [pairs] pairs of cards are shuffled face down. Turn over two at a time;
 * a matching pair stays face up, any other two turn back over. Each pair of turns is a move.
 */
class PairsGame(pairs: Int, random: Random) {
    enum class Result { IGNORED, FIRST, MATCH, MISMATCH }

    /** The symbol on each card, 0 until [pairs]; every symbol appears twice. */
    val cards: IntArray = (0 until pairs).flatMap { listOf(it, it) }.shuffled(random).toIntArray()
    val faceUp = BooleanArray(cards.size)
    val matched = BooleanArray(cards.size)

    var moves = 0
        private set

    private var first = -1
    private var second = -1

    /** True while two different cards are showing and waiting to be turned back. */
    val showingMismatch: Boolean
        get() = second != -1

    val isWon: Boolean
        get() = matched.all { it }

    fun flip(index: Int): Result {
        if (index !in cards.indices || showingMismatch || faceUp[index]) return Result.IGNORED
        faceUp[index] = true
        if (first == -1) {
            first = index
            return Result.FIRST
        }
        moves++
        return if (cards[first] == cards[index]) {
            matched[first] = true
            matched[index] = true
            first = -1
            Result.MATCH
        } else {
            second = index
            Result.MISMATCH
        }
    }

    /** Turns the two non-matching cards back over. */
    fun hideMismatch() {
        if (!showingMismatch) return
        faceUp[first] = false
        faceUp[second] = false
        first = -1
        second = -1
    }
}
