package com.example.smsrelay

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Restarts relaying after a reboot or app update, if it was on. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (Prefs.enabled(context)) {
            context.startForegroundService(Intent(context, RelayService::class.java))
        }
    }
}
