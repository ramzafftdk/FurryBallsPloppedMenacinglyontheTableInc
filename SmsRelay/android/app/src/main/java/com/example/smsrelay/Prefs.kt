package com.example.smsrelay

import android.content.Context

/** Saved settings plus the live status line shown in the app. */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("relay", Context.MODE_PRIVATE)

    fun address(c: Context): String = sp(c).getString("address", "") ?: ""
    fun token(c: Context): String = sp(c).getString("token", "") ?: ""
    fun enabled(c: Context): Boolean = sp(c).getBoolean("enabled", false)
    fun lastId(c: Context): Long = sp(c).getLong("lastId", 0)

    fun setLastId(c: Context, id: Long) = sp(c).edit().putLong("lastId", id).apply()
    fun setEnabled(c: Context, on: Boolean) = sp(c).edit().putBoolean("enabled", on).apply()

    fun save(c: Context, address: String, token: String) {
        val changed = address != address(c) || token != token(c)
        sp(c).edit().apply {
            putString("address", address)
            putString("token", token)
            // A different computer needs the history sent again.
            if (changed) putLong("lastId", 0)
        }.apply()
    }

    @Volatile var status: String = "Stopped"
}
