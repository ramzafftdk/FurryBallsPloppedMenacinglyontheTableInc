package io.github.ramzafftdk.games.slide

import kotlin.random.Random

/**
 * A sliding-tile puzzle: numbered tiles on a [size] × [size] grid with one gap.
 * [tiles] lists the grid row by row; 0 is the gap.
 */
class SlideBoard(val size: Int) {
    val tiles = IntArray(size * size) { if (it == size * size - 1) 0 else it + 1 }

    var moves = 0
        private set

    val gap: Int
        get() = tiles.indexOf(0)

    fun row(index: Int) = index / size
    fun col(index: Int) = index % size

    fun isSolved(): Boolean = (0 until tiles.size - 1).all { tiles[it] == it + 1 }

    /** A tile can move if it is in the same row or column as the gap. */
    fun canMove(index: Int): Boolean {
        if (index !in tiles.indices || index == gap) return false
        return row(index) == row(gap) || col(index) == col(gap)
    }

    /**
     * Slides the tile at [index] towards the gap, pushing any tiles in between along with it.
     * Returns how many tiles moved (0 if it couldn't move). Each tile moved counts as a move.
     */
    fun move(index: Int): Int {
        if (!canMove(index)) return 0
        var moved = 0
        while (gap != index) {
            val from = gap
            val step = if (row(index) == row(from)) {
                if (col(index) > col(from)) 1 else -1
            } else {
                if (row(index) > row(from)) size else -size
            }
            swap(from, from + step)
            moved++
        }
        moves += moved
        return moved
    }

    /** Mixes the tiles by moving the gap around at random, so the puzzle can always be solved. */
    fun shuffle(random: Random, steps: Int = size * size * 25) {
        do {
            var previous = -1
            repeat(steps) {
                val from = gap
                val options = neighbours(from).filter { it != previous }
                swap(from, options[random.nextInt(options.size)])
                previous = from
            }
        } while (isSolved())
        moves = 0
    }

    private fun neighbours(index: Int): List<Int> {
        val result = ArrayList<Int>(4)
        if (row(index) > 0) result.add(index - size)
        if (row(index) < size - 1) result.add(index + size)
        if (col(index) > 0) result.add(index - 1)
        if (col(index) < size - 1) result.add(index + 1)
        return result
    }

    private fun swap(a: Int, b: Int) {
        val t = tiles[a]
        tiles[a] = tiles[b]
        tiles[b] = t
    }

    /** Whether the current arrangement can be solved at all (the standard parity rule). */
    internal fun isSolvable(): Boolean {
        val values = tiles.filter { it != 0 }
        var inversions = 0
        for (i in values.indices) for (j in i + 1 until values.size) if (values[i] > values[j]) inversions++
        return if (size % 2 == 1) inversions % 2 == 0 else (inversions + (size - row(gap))) % 2 == 1
    }
}
