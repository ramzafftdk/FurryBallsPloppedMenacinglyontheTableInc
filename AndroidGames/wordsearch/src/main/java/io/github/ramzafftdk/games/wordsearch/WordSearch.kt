package io.github.ramzafftdk.games.wordsearch

import kotlin.math.abs
import kotlin.math.max
import kotlin.random.Random

/** A word hidden in the grid: where it starts and which way it runs. */
class PlacedWord(val word: String, val row: Int, val column: Int, val dRow: Int, val dColumn: Int) {
    val endRow: Int
        get() = row + dRow * (word.length - 1)
    val endColumn: Int
        get() = column + dColumn * (word.length - 1)

    fun cells(size: Int): List<Int> = word.indices.map { (row + dRow * it) * size + column + dColumn * it }
}

enum class Level(val size: Int, val words: Int, val directions: List<Pair<Int, Int>>) {
    /** Across, down and diagonally down to the right, always read forwards. */
    EASY(10, 8, listOf(0 to 1, 1 to 0, 1 to 1)),

    /** Any of the eight directions, backwards included. */
    HARD(12, 12, listOf(0 to 1, 1 to 0, 1 to 1, -1 to 1, 0 to -1, -1 to 0, -1 to -1, 1 to -1)),
}

class WordSearch(val size: Int, val letters: CharArray, val words: List<PlacedWord>, val theme: String) {
    operator fun get(row: Int, column: Int): Char = letters[row * size + column]

    /**
     * The hidden word whose letters run from one cell to the other, in either direction, or null.
     * Cells are given as row and column.
     */
    fun wordBetween(startRow: Int, startColumn: Int, endRow: Int, endColumn: Int): PlacedWord? = words.firstOrNull {
        (it.row == startRow && it.column == startColumn && it.endRow == endRow && it.endColumn == endColumn) ||
            (it.row == endRow && it.column == endColumn && it.endRow == startRow && it.endColumn == startColumn)
    }

    /** How many times [word] can be read in the grid, in any direction. */
    fun occurrences(word: String): Int {
        val found = HashSet<List<Int>>()
        for (row in 0 until size) for (column in 0 until size) for ((dr, dc) in Level.HARD.directions) {
            val endRow = row + dr * (word.length - 1)
            val endColumn = column + dc * (word.length - 1)
            if (endRow !in 0 until size || endColumn !in 0 until size) continue
            if (word.indices.all { this[row + dr * it, column + dc * it] == word[it] }) {
                // A word that reads the same both ways is still only one word.
                found.add(word.indices.map { (row + dr * it) * size + column + dc * it }.sorted())
            }
        }
        return found.size
    }

    companion object {
        fun make(level: Level, random: Random, theme: Theme = Themes.all.random(random)): WordSearch {
            while (true) {
                attempt(level, theme, random)?.let { return it }
            }
        }

        private fun attempt(level: Level, theme: Theme, random: Random): WordSearch? {
            val size = level.size
            val letters = CharArray(size * size)
            val placed = ArrayList<PlacedWord>()
            val choices = theme.words.filter { it.length <= size }.shuffled(random)
            // Long words first: they are hardest to fit.
            for (word in choices.take(level.words + 4).sortedByDescending { it.length }) {
                if (placed.size == level.words) break
                if (placed.any { it.word.contains(word) || word.contains(it.word) }) continue
                tryPlace(word, level, letters, random)?.let { placed.add(it) }
            }
            if (placed.size < level.words) return null
            repeat(20) {
                for (i in letters.indices) if (placed.none { word -> i in word.cells(size) }) letters[i] = 'A' + random.nextInt(26)
                val puzzle = WordSearch(size, letters.copyOf(), placed.sortedBy { it.word }, theme.name)
                if (placed.all { puzzle.occurrences(it.word) == 1 }) return puzzle
            }
            return null
        }

        private fun tryPlace(word: String, level: Level, letters: CharArray, random: Random): PlacedWord? {
            val size = level.size
            repeat(300) {
                val (dr, dc) = level.directions.random(random)
                val row = random.nextInt(size)
                val column = random.nextInt(size)
                val endRow = row + dr * (word.length - 1)
                val endColumn = column + dc * (word.length - 1)
                if (endRow !in 0 until size || endColumn !in 0 until size) return@repeat
                val fits = word.indices.all {
                    val existing = letters[(row + dr * it) * size + column + dc * it]
                    existing == '\u0000' || existing == word[it]
                }
                if (!fits) return@repeat
                val candidate = PlacedWord(word, row, column, dr, dc)
                for ((i, cell) in candidate.cells(size).withIndex()) letters[cell] = word[i]
                return candidate
            }
            return null
        }

        /**
         * Snaps a drag from one cell towards a point to the nearest straight line of cells
         * (across, down or diagonal), kept inside the grid. Positions are in cells, so
         * (2.5, 3.5) is the middle of row 2, column 3. Returns the end cell's row and column.
         */
        fun snap(size: Int, startRow: Int, startColumn: Int, toRow: Float, toColumn: Float): Pair<Int, Int> {
            val dy = toRow - (startRow + 0.5f)
            val dx = toColumn - (startColumn + 0.5f)
            val angle = Math.toDegrees(kotlin.math.atan2(dy.toDouble(), dx.toDouble()))
            val octant = ((Math.round(angle / 45.0) % 8 + 8) % 8).toInt()
            val (dr, dc) = OCTANTS[octant]
            var steps = Math.round(if (dr != 0 && dc != 0) (abs(dx) + abs(dy)) / 2f else max(abs(dx), abs(dy)))
            while (steps > 0 && (startRow + dr * steps !in 0 until size || startColumn + dc * steps !in 0 until size)) steps--
            return (startRow + dr * steps) to (startColumn + dc * steps)
        }

        /** Directions for each 45° slice, starting from pointing right and going clockwise on screen. */
        private val OCTANTS = listOf(0 to 1, 1 to 1, 1 to 0, 1 to -1, 0 to -1, -1 to -1, -1 to 0, -1 to 1)
    }
}
