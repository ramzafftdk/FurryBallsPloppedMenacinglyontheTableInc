package io.github.ramzafftdk.games.dodge

import kotlin.math.max
import kotlin.math.min
import kotlin.random.Random

/**
 * The game itself, without any drawing: blocks fall down a [width] × [height] area and the
 * player, a square near the bottom, moves left and right to stay out of their way.
 * Every block that falls past the bottom scores a point. It all speeds up over time.
 */
class DodgeWorld(val width: Float, val height: Float, private val random: Random) {

    class Block(val x: Float, var y: Float, val w: Float, val h: Float)

    private val _blocks = mutableListOf<Block>()
    val blocks: List<Block> get() = _blocks

    val playerSize = min(width, height) * 0.09f
    val playerY = height - playerSize * 1.6f
    var playerX = width / 2f
        private set

    var time = 0f
        private set
    var score = 0
        private set
    var over = false
        private set

    /** Tests turn this off to place blocks by hand. */
    internal var autoSpawn = true
    private var spawnIn = 0.6f

    /** How fast blocks fall, in the area's heights per second. */
    val fallSpeed: Float
        get() = height * min(0.35f + 0.025f * time, 1.1f)

    private val spawnEvery: Float
        get() = max(0.3f, 0.85f - 0.012f * time)

    fun moveTo(x: Float) {
        playerX = x.coerceIn(playerSize / 2f, width - playerSize / 2f)
    }

    fun step(seconds: Float) {
        if (over || seconds <= 0f) return
        time += seconds
        if (autoSpawn) {
            spawnIn -= seconds
            while (spawnIn <= 0f) {
                spawn()
                spawnIn += spawnEvery
            }
        }
        val fall = fallSpeed * seconds
        val iterator = _blocks.iterator()
        while (iterator.hasNext()) {
            val block = iterator.next()
            val before = block.y
            block.y += fall
            // Check the whole stretch the block fell through, so a fast block can't skip past the player.
            if (hits(block, before)) over = true
            if (block.y > height) {
                iterator.remove()
                if (!over) score++
            }
        }
    }

    private fun spawn() {
        val w = width * (0.12f + random.nextFloat() * 0.2f)
        val h = playerSize * 0.7f
        _blocks += Block(random.nextFloat() * (width - w), -h, w, h)
    }

    internal fun addBlock(x: Float, y: Float, w: Float, h: Float) {
        _blocks += Block(x, y, w, h)
    }

    private fun hits(block: Block, topBefore: Float): Boolean {
        val half = playerSize / 2f * 0.85f // a little forgiving at the edges
        return block.x < playerX + half && block.x + block.w > playerX - half &&
            topBefore < playerY + half && block.y + block.h > playerY - half
    }
}
