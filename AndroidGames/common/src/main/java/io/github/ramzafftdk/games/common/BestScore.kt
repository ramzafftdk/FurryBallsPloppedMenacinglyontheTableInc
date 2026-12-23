package io.github.ramzafftdk.games.common

import android.content.Context

/** Remembers the best result for a game on this phone. */
class BestScore(context: Context, private val key: String, private val lowerIsBetter: Boolean) {
    private val prefs = context.getSharedPreferences("best_scores", Context.MODE_PRIVATE)

    val value: Int?
        get() = if (prefs.contains(key)) prefs.getInt(key, 0) else null

    /** Records [result] if it beats the best so far, and says whether it did. */
    fun submit(result: Int): Boolean {
        val old = value
        val better = old == null || if (lowerIsBetter) result < old else result > old
        if (better) prefs.edit().putInt(key, result).apply()
        return better
    }
}
