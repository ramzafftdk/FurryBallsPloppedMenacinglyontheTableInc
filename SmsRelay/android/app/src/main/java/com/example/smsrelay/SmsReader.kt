package com.example.smsrelay

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.ContactsContract
import android.provider.Telephony
import org.json.JSONArray
import org.json.JSONObject

/** Reads the phone's SMS store and pushes new rows to the computer. */
class SmsReader(private val ctx: Context) {
    private val names = HashMap<String, String>()
    private val cols = arrayOf(
        Telephony.Sms._ID, Telephony.Sms.THREAD_ID, Telephony.Sms.ADDRESS,
        Telephony.Sms.BODY, Telephony.Sms.DATE, Telephony.Sms.TYPE,
    )

    companion object {
        const val HISTORY = 2000   // messages sent on first connect
        const val BATCH = 500
        const val RECHECK = 30     // recent messages re-sent each time, to pick up status changes
    }

    /** Sends everything newer than the last synced id. Safe to call repeatedly. */
    fun sync(api: Api) {
        var lastId = Prefs.lastId(ctx)
        if (lastId == 0L) lastId = historyStart()

        val batch = JSONArray()
        var maxId = lastId
        ctx.contentResolver.query(
            Telephony.Sms.CONTENT_URI, cols, "${Telephony.Sms._ID} > ?",
            arrayOf(lastId.toString()), "${Telephony.Sms._ID} ASC",
        )?.use { c ->
            while (c.moveToNext()) {
                batch.put(row(c))
                maxId = maxOf(maxId, c.getLong(0))
                if (batch.length() >= BATCH) {
                    push(api, batch)
                    Prefs.setLastId(ctx, maxId)
                    while (batch.length() > 0) batch.remove(0)
                }
            }
        }
        if (batch.length() > 0) push(api, batch)
        Prefs.setLastId(ctx, maxOf(maxId, 1))

        // Re-send the newest few so "sending" -> "sent"/"failed" changes reach the computer.
        val recent = JSONArray()
        ctx.contentResolver.query(
            Telephony.Sms.CONTENT_URI, cols, null, null, "${Telephony.Sms._ID} DESC",
        )?.use { c ->
            while (recent.length() < RECHECK && c.moveToNext()) recent.put(row(c))
        }
        if (recent.length() > 0) push(api, recent)
    }

    /** Id just below the oldest of the newest HISTORY messages. */
    private fun historyStart(): Long {
        var id = 0L
        var n = 0
        ctx.contentResolver.query(
            Telephony.Sms.CONTENT_URI, arrayOf(Telephony.Sms._ID), null, null, "${Telephony.Sms._ID} DESC",
        )?.use { c ->
            while (n < HISTORY && c.moveToNext()) { id = c.getLong(0); n++ }
        }
        return if (n == 0) 0 else id - 1
    }

    private fun push(api: Api, msgs: JSONArray) {
        api.post("/phone/sync", JSONObject().put("messages", msgs))
    }

    private fun row(c: android.database.Cursor): JSONObject {
        val address = c.getString(2) ?: ""
        return JSONObject()
            .put("id", c.getLong(0))
            .put("threadId", c.getLong(1))
            .put("address", address)
            .put("name", nameFor(address))
            .put("body", c.getString(3) ?: "")
            .put("date", c.getLong(4))
            .put("type", c.getInt(5))
    }

    private fun nameFor(address: String): String {
        if (address.isEmpty()) return ""
        names[address]?.let { return it }
        var name = ""
        if (ctx.checkSelfPermission(Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED) {
            val uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(address))
            try {
                ctx.contentResolver.query(uri, arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) name = it.getString(0) ?: "" }
            } catch (_: Exception) { /* short codes and odd addresses can throw */ }
        }
        names[address] = name
        return name
    }
}
