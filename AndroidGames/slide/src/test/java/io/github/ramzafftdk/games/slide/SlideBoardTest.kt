package io.github.ramzafftdk.games.slide

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class SlideBoardTest {
    @Test
    fun newBoardIsSolved() {
        assertTrue(SlideBoard(3).isSolved())
        assertTrue(SlideBoard(4).isSolved())
    }

    @Test
    fun tileNextToTheGapSlidesIntoIt() {
        val board = SlideBoard(3)
        assertEquals(1, board.move(7))
        assertArrayEquals(intArrayOf(1, 2, 3, 4, 5, 6, 7, 0, 8), board.tiles)
        assertEquals(1, board.moves)
        assertFalse(board.isSolved())
    }

    @Test
    fun tappingTheFarEndOfARowSlidesTheWholeRow() {
        val board = SlideBoard(3)
        assertEquals(2, board.move(6))
        assertArrayEquals(intArrayOf(1, 2, 3, 4, 5, 6, 0, 7, 8), board.tiles)
        assertEquals(2, board.moves)
    }

    @Test
    fun columnsSlideToo() {
        val board = SlideBoard(3)
        assertEquals(2, board.move(2))
        assertArrayEquals(intArrayOf(1, 2, 0, 4, 5, 3, 7, 8, 6), board.tiles)
    }

    @Test
    fun tilesOutOfLineWithTheGapDoNotMove() {
        val board = SlideBoard(3)
        assertEquals(0, board.move(0))
        assertEquals(0, board.move(8))
        assertEquals(0, board.move(-1))
        assertTrue(board.isSolved())
        assertEquals(0, board.moves)
    }

    @Test
    fun movingBackSolvesItAgain() {
        val board = SlideBoard(4)
        board.move(12)
        board.move(15)
        assertTrue(board.isSolved())
        assertEquals(6, board.moves)
    }

    @Test
    fun shuffledBoardsAreMixedUpButSolvable() {
        for (size in 3..4) {
            repeat(100) { seed ->
                val board = SlideBoard(size)
                board.shuffle(Random(seed))
                assertFalse(board.isSolved())
                assertTrue(board.isSolvable())
                assertEquals(0, board.moves)
                assertEquals((0 until size * size).toSet(), board.tiles.toSet())
            }
        }
    }
}
