package io.github.ramzafftdk.games.wordsearch

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class WordSearchTest {
    @Test
    fun themeWordsAreUsable() {
        assertTrue(Themes.all.size >= 100)
        assertEquals(Themes.all.size, Themes.all.map { it.name }.toSet().size)
        for (theme in Themes.all) {
            assertTrue(theme.name, theme.words.size >= Level.HARD.words + 4)
            assertEquals(theme.name, theme.words.size, theme.words.toSet().size)
            for (word in theme.words) {
                assertTrue(word, word.all { it in 'A'..'Z' })
                assertTrue(word, word.length in 3..Level.EASY.size)
                // A word hidden inside another (RAIN in RAINBOW) would show up twice in the grid.
                for (other in theme.words) {
                    if (other != word) assertFalse("${theme.name}: $word in $other", other.contains(word) || other.contains(word.reversed()))
                }
            }
        }
    }

    @Test
    fun everyThemeComesUpBeforeAnyRepeats() {
        val random = Random(7)
        val played = HashSet<String>()
        repeat(Themes.all.size) {
            val theme = Themes.next(played, random)
            assertTrue(theme.name, played.add(theme.name))
        }
        assertEquals(Themes.all.size, played.size)
        assertTrue(Themes.next(played, random).name in played)
        assertEquals(1, Themes.number(Themes.all.first().name))
        assertEquals(Themes.all.size, Themes.number(Themes.all.last().name))
    }

    @Test
    fun everyHiddenWordCanBeFoundExactlyOnce() {
        for (level in Level.entries) {
            for (theme in Themes.all) {
                val puzzle = WordSearch.make(level, Random(theme.name.hashCode()), theme)
                assertEquals(level.words, puzzle.words.size)
                assertTrue(puzzle.letters.all { it in 'A'..'Z' })
                for (word in puzzle.words) {
                    assertTrue(word.word in theme.words)
                    assertTrue(level.directions.contains(word.dRow to word.dColumn))
                    val read = word.cells(level.size).map { puzzle.letters[it] }.joinToString("")
                    assertEquals(word.word, read)
                    assertEquals(word.word, 1, puzzle.occurrences(word.word))
                }
            }
        }
    }

    @Test
    fun wordsCanBeSelectedFromEitherEnd() {
        val puzzle = WordSearch.make(Level.HARD, Random(5))
        val word = puzzle.words.first()
        assertEquals(word, puzzle.wordBetween(word.row, word.column, word.endRow, word.endColumn))
        assertEquals(word, puzzle.wordBetween(word.endRow, word.endColumn, word.row, word.column))
        assertNull(puzzle.wordBetween(word.row, word.column, word.row, word.column))
    }

    @Test
    fun dragsSnapToStraightLinesInsideTheGrid() {
        // Dragging right, a little off the line, from row 2 column 1.
        assertEquals(2 to 4, WordSearch.snap(10, 2, 1, 2.8f, 4.4f))
        // Dragging down and to the right at about 45 degrees.
        assertEquals(5 to 4, WordSearch.snap(10, 2, 1, 5.6f, 4.3f))
        // Dragging up past the top edge stops at row 0.
        assertEquals(0 to 1, WordSearch.snap(10, 2, 1, -3f, 1.5f))
        // Dragging up and to the left.
        assertEquals(0 to 0, WordSearch.snap(10, 2, 2, 0.4f, 0.6f))
    }
}
