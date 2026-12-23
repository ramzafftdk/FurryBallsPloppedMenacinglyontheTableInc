package io.github.ramzafftdk.games.common

import android.os.SystemClock

/** Counts playing time, and can be paused while the game is in the background. */
class Stopwatch {
    private var startedAt = -1L
    private var banked = 0L

    val running: Boolean
        get() = startedAt >= 0

    val seconds: Int
        get() = ((banked + if (running) SystemClock.elapsedRealtime() - startedAt else 0L) / 1000L).toInt()

    fun start() {
        if (!running) startedAt = SystemClock.elapsedRealtime()
    }

    fun pause() {
        if (running) {
            banked += SystemClock.elapsedRealtime() - startedAt
            startedAt = -1L
        }
    }

    fun reset() {
        startedAt = -1L
        banked = 0L
    }
}

/** 75 seconds -> "1:15". */
fun formatTime(seconds: Int): String = "${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}"
