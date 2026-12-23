package io.github.ramzafftdk.games.sudoku

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class SudokuTest {
    private fun assertValidSolution(grid: IntArray) {
        for (cell in 0 until 81) {
            assertTrue(grid[cell] in 1..9)
            for (peer in Cells.peers[cell]) assertTrue(grid[cell] != grid[peer])
        }
    }

    @Test
    fun everyCellHasTwentyPeers() {
        for (cell in 0 until 81) assertEquals(20, Cells.peers[cell].size)
    }

    @Test
    fun madePuzzlesHaveExactlyOneSolution() {
        for (difficulty in Difficulty.entries) {
            repeat(5) { seed ->
                val puzzle = PuzzleMaker.make(difficulty, Random(seed))
                assertValidSolution(puzzle.solution)
                for (cell in 0 until 81) {
                    if (puzzle.givens[cell] != 0) assertEquals(puzzle.solution[cell], puzzle.givens[cell])
                    assertEquals(puzzle.givens[cell] == 0, puzzle.givens[80 - cell] == 0)
                }
                val solver = Solver(puzzle.givens)
                assertEquals(1, solver.count(2))
                assertTrue(puzzle.solution.contentEquals(solver.firstSolution))
                val showing = puzzle.givens.count { it != 0 }
                assertTrue("$difficulty showed $showing", showing <= difficulty.clues + 8)
            }
        }
        val easy = PuzzleMaker.make(Difficulty.EASY, Random(9)).givens.count { it != 0 }
        val hard = PuzzleMaker.make(Difficulty.HARD, Random(9)).givens.count { it != 0 }
        assertTrue(hard < easy)
    }

    @Test
    fun solverCountsSolutions() {
        assertEquals(2, Solver(IntArray(81)).count(2))
        val clash = IntArray(81).apply {
            this[0] = 5
            this[1] = 5
        }
        assertEquals(0, Solver(clash).count(2))
    }

    @Test
    fun placingClearsNotesAndUndoPutsThemBack() {
        val game = SudokuGame(PuzzleMaker.make(Difficulty.MEDIUM, Random(1)))
        val empty = (0 until 81).filter { !game.isGiven(it) }
        val cell = empty[0]
        val peer = Cells.peers[cell].first { !game.isGiven(it) }
        assertTrue(game.toggleNote(peer, 4))
        assertTrue(game.toggleNote(peer, 7))
        assertTrue(game.place(cell, 4))
        assertEquals(1 shl 7, game.notes[peer])
        assertTrue(game.undo())
        assertEquals(0, game.values[cell])
        assertEquals((1 shl 4) or (1 shl 7), game.notes[peer])
    }

    @Test
    fun givenCellsCantBeChangedAndClashesAreSpotted() {
        val game = SudokuGame(PuzzleMaker.make(Difficulty.EASY, Random(2)))
        val given = (0 until 81).first { game.isGiven(it) }
        assertFalse(game.place(given, 1))
        assertFalse(game.erase(given))
        val cell = Cells.peers[given].first { !game.isGiven(it) }
        assertTrue(game.place(cell, game.values[given]))
        assertTrue(game.clashes(cell))
        assertTrue(game.clashes(given))
    }

    @Test
    fun fillingInTheSolutionSolvesIt() {
        val game = SudokuGame(PuzzleMaker.make(Difficulty.HARD, Random(3)))
        assertFalse(game.isSolved)
        for (cell in 0 until 81) if (!game.isGiven(cell)) game.place(cell, game.puzzle.solution[cell])
        assertTrue(game.isSolved)
        for (digit in 1..9) assertEquals(9, game.placed(digit))
        assertFalse(game.erase((0 until 81).first { !game.isGiven(it) }))
    }
}
