package com.example.smsrelay

import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Tiny HTTP client for the desktop relay. */
class Api(address: String, private val token: String) {
    private val base = (if (address.startsWith("http")) address else "http://$address").trimEnd('/')

    fun get(path: String, readTimeoutMs: Int = 30_000): JSONObject = call("GET", path, null, readTimeoutMs)
    fun post(path: String, body: JSONObject): JSONObject = call("POST", path, body, 30_000)

    private fun call(method: String, path: String, body: JSONObject?, readTimeoutMs: Int): JSONObject {
        val conn = URL(base + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = 5_000
            conn.readTimeout = readTimeoutMs
            conn.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(body.toString().toByteArray()) }
            }
            val code = conn.responseCode
            if (code == 401) throw IOException("Wrong token")
            if (code !in 200..299) throw IOException("Computer replied HTTP $code")
            val text = conn.inputStream.bufferedReader().use { it.readText() }
            return JSONObject(text)
        } finally {
            conn.disconnect()
        }
    }
}
