package io.github.ramzafftdk.games.common

import android.content.Context

/** A count kept on this phone, such as how many games you've won against the phone. */
class Tally(context: Context, private val key: String) {
    private val prefs = context.getSharedPreferences("tallies", Context.MODE_PRIVATE)

    val value: Int
        get() = prefs.getInt(key, 0)

    fun add() {
        prefs.edit().putInt(key, value + 1).apply()
    }
}
