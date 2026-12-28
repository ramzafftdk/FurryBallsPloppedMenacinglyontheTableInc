package com.example.smsrelay

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

class MainActivity : Activity() {
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var status: TextView

    private val needed: Array<String>
        get() = buildList {
            add(Manifest.permission.READ_SMS)
            add(Manifest.permission.SEND_SMS)
            add(Manifest.permission.READ_CONTACTS)
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }.toTypedArray()

    private val tick = object : Runnable {
        override fun run() { showStatus(); ui.postDelayed(this, 1000) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        val address = findViewById<EditText>(R.id.address)
        val token = findViewById<EditText>(R.id.token)
        status = findViewById(R.id.status)
        address.setText(Prefs.address(this))
        token.setText(Prefs.token(this))

        findViewById<Button>(R.id.start).setOnClickListener {
            Prefs.save(this, address.text.toString().trim(), token.text.toString().trim())
            if (Prefs.address(this).isEmpty() || Prefs.token(this).isEmpty()) {
                status.text = "Enter the address and token shown in the desktop app."
                return@setOnClickListener
            }
            val missing = needed.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
            if (missing.isEmpty()) start() else requestPermissions(missing.toTypedArray(), 1)
        }
        findViewById<Button>(R.id.stop).setOnClickListener {
            Prefs.setEnabled(this, false)
            stopService(Intent(this, RelayService::class.java))
        }
        findViewById<Button>(R.id.battery).setOnClickListener {
            val pm = getSystemService(PowerManager::class.java)
            if (pm.isIgnoringBatteryOptimizations(packageName)) {
                status.text = "Already allowed to run in the background."
            } else {
                startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
            }
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        val smsOk = listOf(Manifest.permission.READ_SMS, Manifest.permission.SEND_SMS)
            .all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }
        if (smsOk) start()
        else status.text = "SMS permission is required.\n\nIf Android says it's a restricted setting: open Settings → Apps → SMS Relay, tap ⋮ (top right) → Allow restricted settings, then try again."
    }

    private fun start() {
        Prefs.setEnabled(this, true)
        startForegroundService(Intent(this, RelayService::class.java))
    }

    override fun onResume() { super.onResume(); ui.post(tick) }
    override fun onPause() { super.onPause(); ui.removeCallbacks(tick) }

    private fun showStatus() {
        val pm = getSystemService(PowerManager::class.java)
        val battery = if (pm.isIgnoringBatteryOptimizations(packageName)) "" else
            "\n\nTip: tap “Keep running in background” so Android doesn't cut the connection while the screen is off."
        status.text = "Status: ${Prefs.status}$battery"
    }
}
