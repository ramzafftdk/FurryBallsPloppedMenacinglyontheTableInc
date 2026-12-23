package io.github.ramzafftdk.games.sudoku

import kotlin.random.Random

/** Cells are numbered 0 to 80, row by row. 0 means empty. */
object Cells {
    fun row(cell: Int) = cell / 9
    fun column(cell: Int) = cell % 9
    fun box(cell: Int) = (cell / 27) * 3 + (cell % 9) / 3

    /** The 20 other cells in the same row, column or box. */
    val peers: Array<IntArray> = Array(81) { cell ->
        (0 until 81).filter { it != cell && (row(it) == row(cell) || column(it) == column(cell) || box(it) == box(cell)) }.toIntArray()
    }
}

/** Solves and counts the solutions of a grid, trying the most constrained cell first. */
class Solver(grid: IntArray, private val random: Random? = null) {
    private val cells = grid.copyOf()
    private val rows = IntArray(9)
    private val columns = IntArray(9)
    private val boxes = IntArray(9)
    private var valid = true
    var firstSolution: IntArray? = null
        private set

    init {
        for (cell in 0 until 81) {
            val digit = cells[cell]
            if (digit == 0) continue
            val bit = 1 shl digit
            val r = Cells.row(cell)
            val c = Cells.column(cell)
            val b = Cells.box(cell)
            if ((rows[r] or columns[c] or boxes[b]) and bit != 0) valid = false
            rows[r] = rows[r] or bit
            columns[c] = columns[c] or bit
            boxes[b] = boxes[b] or bit
        }
    }

    /** Counts solutions, stopping once it reaches [limit]. */
    fun count(limit: Int = 2): Int = if (valid) search(limit) else 0

    private fun search(limit: Int): Int {
        var best = -1
        var bestOptions = 0
        var bestCount = 10
        for (cell in 0 until 81) {
            if (cells[cell] != 0) continue
            val options = ALL and (rows[Cells.row(cell)] or columns[Cells.column(cell)] or boxes[Cells.box(cell)]).inv()
            val count = Integer.bitCount(options)
            if (count == 0) return 0
            if (count < bestCount) {
                best = cell
                bestOptions = options
                bestCount = count
                if (count == 1) break
            }
        }
        if (best < 0) {
            if (firstSolution == null) firstSolution = cells.copyOf()
            return 1
        }
        val digits = (1..9).filter { bestOptions and (1 shl it) != 0 }.let { if (random != null) it.shuffled(random) else it }
        val r = Cells.row(best)
        val c = Cells.column(best)
        val b = Cells.box(best)
        var total = 0
        for (digit in digits) {
            val bit = 1 shl digit
            cells[best] = digit
            rows[r] = rows[r] or bit
            columns[c] = columns[c] or bit
            boxes[b] = boxes[b] or bit
            total += search(limit - total)
            rows[r] = rows[r] and bit.inv()
            columns[c] = columns[c] and bit.inv()
            boxes[b] = boxes[b] and bit.inv()
            cells[best] = 0
            if (total >= limit) break
        }
        return total
    }

    private companion object {
        const val ALL = 0x3FE // bits 1 to 9
    }
}

enum class Difficulty(val clues: Int) { EASY(38), MEDIUM(31), HARD(25) }

class Puzzle(val givens: IntArray, val solution: IntArray)

object PuzzleMaker {
    /**
     * Fills a grid at random, then empties cells in mirror-image pairs for as long as the puzzle
     * still has exactly one solution, down to about [Difficulty.clues] cells left showing.
     */
    fun make(difficulty: Difficulty, random: Random): Puzzle {
        val solver = Solver(IntArray(81), random)
        solver.count(1)
        val solution = solver.firstSolution!!
        val givens = solution.copyOf()
        var showing = 81
        for (cell in (0..40).shuffled(random)) {
            if (showing <= difficulty.clues) break
            val mirror = 80 - cell
            val keep = givens[cell]
            val keepMirror = givens[mirror]
            givens[cell] = 0
            givens[mirror] = 0
            if (Solver(givens).count(2) == 1) {
                showing -= if (cell == mirror) 1 else 2
            } else {
                givens[cell] = keep
                givens[mirror] = keepMirror
            }
        }
        return Puzzle(givens, solution)
    }
}

/** A puzzle being filled in, with pencil notes and undo. */
class SudokuGame(val puzzle: Puzzle) {
    val values: IntArray = puzzle.givens.copyOf()
    /** Pencil notes for each cell: bit d set means d is noted. */
    val notes = IntArray(81)
    private val history = ArrayList<Pair<IntArray, IntArray>>()

    fun isGiven(cell: Int) = puzzle.givens[cell] != 0

    val isSolved: Boolean
        get() = values.contentEquals(puzzle.solution)

    val canUndo: Boolean
        get() = history.isNotEmpty()

    /** Puts [digit] in [cell], and rubs that digit out of the notes in the same row, column and box. */
    fun place(cell: Int, digit: Int): Boolean {
        if (isGiven(cell) || isSolved || values[cell] == digit) return false
        save()
        values[cell] = digit
        notes[cell] = 0
        for (peer in Cells.peers[cell]) notes[peer] = notes[peer] and (1 shl digit).inv()
        return true
    }

    fun toggleNote(cell: Int, digit: Int): Boolean {
        if (isGiven(cell) || isSolved || values[cell] != 0) return false
        save()
        notes[cell] = notes[cell] xor (1 shl digit)
        return true
    }

    fun erase(cell: Int): Boolean {
        if (isGiven(cell) || isSolved || (values[cell] == 0 && notes[cell] == 0)) return false
        save()
        values[cell] = 0
        notes[cell] = 0
        return true
    }

    fun undo(): Boolean {
        val last = history.removeLastOrNull() ?: return false
        last.first.copyInto(values)
        last.second.copyInto(notes)
        return true
    }

    /** The digit in [cell] is also somewhere else in its row, column or box. */
    fun clashes(cell: Int): Boolean {
        val digit = values[cell]
        return digit != 0 && Cells.peers[cell].any { values[it] == digit }
    }

    fun placed(digit: Int): Int = values.count { it == digit }

    private fun save() {
        history.add(values.copyOf() to notes.copyOf())
    }
}
