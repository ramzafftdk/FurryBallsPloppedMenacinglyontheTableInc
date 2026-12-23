package io.github.ramzafftdk.games.dodge

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class DodgeWorldTest {
    private fun world() = DodgeWorld(1000f, 2000f, Random(7)).apply { autoSpawn = false }

    @Test
    fun playerStaysOnScreen() {
        val world = world()
        world.moveTo(-500f)
        assertEquals(world.playerSize / 2f, world.playerX, 0.001f)
        world.moveTo(5000f)
        assertEquals(1000f - world.playerSize / 2f, world.playerX, 0.001f)
    }

    @Test
    fun aBlockThatFallsPastScoresAPoint() {
        val world = world()
        world.moveTo(900f)
        world.addBlock(0f, 0f, 200f, 50f)
        repeat(400) { world.step(0.02f) }
        assertFalse(world.over)
        assertEquals(1, world.score)
        assertTrue(world.blocks.isEmpty())
    }

    @Test
    fun aBlockThatLandsOnThePlayerEndsTheGame() {
        val world = world()
        world.moveTo(500f)
        world.addBlock(450f, 0f, 100f, 50f)
        repeat(400) { world.step(0.02f) }
        assertTrue(world.over)
        assertEquals(0, world.score)
    }

    @Test
    fun aFastBlockCannotSkipOverThePlayer() {
        val world = world()
        world.moveTo(500f)
        // Just above the player; one long step carries it far past.
        world.addBlock(450f, world.playerY - world.playerSize - 60f, 100f, 50f)
        world.step(0.5f)
        assertTrue(world.over)
    }

    @Test
    fun nothingHappensAfterGameOver() {
        val world = world()
        world.moveTo(500f)
        world.addBlock(450f, world.playerY - 10f, 100f, 50f)
        world.step(0.01f)
        assertTrue(world.over)
        val time = world.time
        world.step(1f)
        assertEquals(time, world.time, 0f)
    }

    @Test
    fun itSpeedsUpOverTime() {
        val world = DodgeWorld(1000f, 2000f, Random(1))
        val start = world.fallSpeed
        world.moveTo(0f)
        repeat(50) { if (!world.over) world.step(0.02f) }
        assertTrue(world.fallSpeed > start)
    }
}
