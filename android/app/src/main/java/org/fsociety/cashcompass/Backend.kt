package org.fsociety.cashcompass

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Talks to the CashCompass backend. Only bank / card SMS ever leave the phone. */
object Backend {
    private const val PREFS = "cashcompass"
    const val DEFAULT_URL = "http://127.0.0.1:8765"

    // Indian commercial SMS headers look like "VM-HDFCBK", "AX-ICICIT", "JD-SBIUPI-S".
    private val BANK_SENDER = Regex("^[A-Z]{2}-[A-Z0-9]{3,9}(-[A-Z])?$")
    private val MONEY = Regex("(rs\\.?|inr|₹)\\s*[\\d,]+|debited by\\s*[\\d,]+", RegexOption.IGNORE_CASE)
    private val ACTION = Regex("debited|credited|spent|withdrawn|paid", RegexOption.IGNORE_CASE)

    fun isBankSms(sender: String?, body: String): Boolean =
        sender != null && BANK_SENDER.matches(sender.uppercase()) && MONEY.containsMatchIn(body) &&
            ACTION.containsMatchIn(body)

    fun url(ctx: Context): String =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("url", DEFAULT_URL)!!.trimEnd('/')

    fun setUrl(ctx: Context, value: String) =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("url", value.trim()).apply()

    /** POST one SMS. Returns "stored", "duplicate", "ignored" or an error message. Call off the main thread. */
    fun sendSms(ctx: Context, sender: String, body: String, at: Long): String {
        val iso = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US).format(Date(at))
        val json = JSONObject().put("sender", sender).put("body", body).put("received_at", iso)
        return try {
            val res = JSONObject(post("${url(ctx)}/api/sms", json.toString()))
            when {
                res.optBoolean("stored") -> "stored"
                res.optString("reason") == "duplicate" -> "duplicate"
                else -> "ignored"
            }
        } catch (e: Exception) {
            "error: ${e.message}"
        }
    }

    fun clearAll(ctx: Context) = post("${url(ctx)}/api/clear", "{}")

    private fun post(address: String, body: String): String {
        val c = URL(address).openConnection() as HttpURLConnection
        c.requestMethod = "POST"
        c.connectTimeout = 5000
        c.readTimeout = 15000
        c.doOutput = true
        c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        val code = c.responseCode
        val text = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.readText() ?: ""
        c.disconnect()
        if (code >= 400) throw RuntimeException("HTTP $code $text")
        return text
    }
}
