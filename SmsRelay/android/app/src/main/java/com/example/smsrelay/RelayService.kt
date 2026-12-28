package com.example.smsrelay

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.database.ContentObserver
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Telephony
import android.telephony.SmsManager
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

/**
 * Runs while relaying: pushes new texts to the computer and long-polls it for
 * replies to send.
 */
class RelayService : Service() {
    companion object {
        private const val CHANNEL = "relay"
        private const val NOTIF_ID = 1
        private const val ACTION_SENT = "com.example.smsrelay.SENT"
    }

    private val exec = Executors.newSingleThreadScheduledExecutor()
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var running = false
    private var pollThread: Thread? = null
    private var pendingSync: ScheduledFuture<*>? = null
    private lateinit var api: Api
    private lateinit var reader: SmsReader

    private val observer = object : ContentObserver(main) {
        override fun onChange(selfChange: Boolean) = scheduleSync(800)
    }

    private val sentReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val id = intent.getStringExtra("id") ?: return
            val ok = resultCode == Activity.RESULT_OK
            val err = when (resultCode) {
                SmsManager.RESULT_ERROR_NO_SERVICE -> "no service"
                SmsManager.RESULT_ERROR_RADIO_OFF -> "airplane mode / radio off"
                SmsManager.RESULT_ERROR_NULL_PDU -> "bad message"
                SmsManager.RESULT_ERROR_GENERIC_FAILURE -> "send failed"
                else -> "error $resultCode"
            }
            exec.execute {
                try {
                    api.post("/phone/ack", JSONObject().put("id", id).put("ok", ok).put("error", if (ok) "" else err))
                } catch (_: Exception) { }
            }
            scheduleSync(1500)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        goForeground("Starting…")
        if (running) return START_STICKY
        val address = Prefs.address(this)
        val token = Prefs.token(this)
        if (address.isBlank() || token.isBlank()) {
            stopSelf()
            return START_NOT_STICKY
        }
        running = true
        api = Api(address, token)
        reader = SmsReader(this)

        contentResolver.registerContentObserver(Telephony.Sms.CONTENT_URI, true, observer)
        val filter = IntentFilter(ACTION_SENT)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(sentReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
        else @Suppress("UnspecifiedRegisterReceiverFlag") registerReceiver(sentReceiver, filter)

        exec.scheduleWithFixedDelay({ scheduleSync(0) }, 0, 5, TimeUnit.MINUTES)
        pollThread = Thread(::pollLoop, "relay-poll").also { it.start() }
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        pollThread?.interrupt()
        try { contentResolver.unregisterContentObserver(observer) } catch (_: Exception) { }
        try { unregisterReceiver(sentReceiver) } catch (_: Exception) { }
        exec.shutdownNow()
        Prefs.status = "Stopped"
        super.onDestroy()
    }

    private fun scheduleSync(delayMs: Long) {
        if (!running) return
        synchronized(this) {
            pendingSync?.cancel(false)
            pendingSync = exec.schedule({
                try {
                    reader.sync(api)
                } catch (e: SecurityException) {
                    setStatus("Missing SMS permission — open the app")
                } catch (e: Exception) {
                    // Will retry on the next change or the 5-minute timer.
                    setStatus("Can't reach computer: ${e.message}")
                }
            }, delayMs, TimeUnit.MILLISECONDS)
        }
    }

    /** Long-poll the computer for replies typed on the desktop. */
    private fun pollLoop() {
        var backoff = 2_000L
        var wasConnected = false
        while (running) {
            try {
                val res = api.get("/phone/outbox", readTimeoutMs = 40_000)
                if (!wasConnected) {
                    wasConnected = true
                    setStatus("Connected to ${Prefs.address(this)}")
                    scheduleSync(0) // catch up on anything missed while offline
                }
                backoff = 2_000L
                val items = res.optJSONArray("items") ?: continue
                for (i in 0 until items.length()) {
                    val o = items.getJSONObject(i)
                    main.post { sendSms(o.getString("id"), o.getString("address"), o.getString("body")) }
                }
            } catch (e: InterruptedException) {
                return
            } catch (e: Exception) {
                if (!running) return
                wasConnected = false
                setStatus("Can't reach computer (${e.message ?: e.javaClass.simpleName}). Retrying…")
                try { Thread.sleep(backoff) } catch (_: InterruptedException) { return }
                backoff = minOf(backoff * 2, 60_000L)
            }
        }
    }

    private fun sendSms(id: String, address: String, body: String) {
        try {
            val sms = if (Build.VERSION.SDK_INT >= 31) getSystemService(SmsManager::class.java)
                      else @Suppress("DEPRECATION") SmsManager.getDefault()
            val parts = sms.divideMessage(body)
            val sent = PendingIntent.getBroadcast(
                this, id.hashCode(),
                Intent(ACTION_SENT).setPackage(packageName).putExtra("id", id),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
            // Only the last part reports back; that's when the whole text is out.
            val intents = ArrayList<PendingIntent?>(parts.size).apply {
                repeat(parts.size - 1) { add(null) }
                add(sent)
            }
            sms.sendMultipartTextMessage(address, null, parts, intents, null)
        } catch (e: Exception) {
            exec.execute {
                try {
                    api.post("/phone/ack", JSONObject().put("id", id).put("ok", false).put("error", e.message ?: "send failed"))
                } catch (_: Exception) { }
            }
        }
    }

    private fun setStatus(s: String) {
        if (Prefs.status == s) return
        Prefs.status = s
        main.post { if (running) goForeground(s) }
    }

    private fun goForeground(text: String) {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Relay status", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val n = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_relay)
            .setContentTitle("SMS Relay")
            .setContentText(text)
            .setContentIntent(open)
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 34) startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(NOTIF_ID, n)
    }
}
