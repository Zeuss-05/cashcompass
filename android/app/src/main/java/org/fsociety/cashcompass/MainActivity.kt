package org.fsociety.cashcompass

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.pm.PackageManager
import android.os.Bundle
import android.provider.Telephony
import android.os.Build
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.Toast

private const val NIGHT = 0xFF0A0A0B.toInt()

class MainActivity : Activity() {
    private lateinit var web: WebView
    private val smsPerms = arrayOf(Manifest.permission.RECEIVE_SMS, Manifest.permission.READ_SMS)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.setBackgroundColor(NIGHT)
        web = WebView(this)
        web.setBackgroundColor(NIGHT)  // no white flash before the page paints
        web.settings.javaScriptEnabled = true
        web.settings.cacheMode = android.webkit.WebSettings.LOAD_NO_CACHE  // always the laptop's current version
        // keep the page clear of the status bar and the gesture bar (the app draws edge to edge)
        web.setOnApplyWindowInsetsListener { v, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val b = insets.getInsets(android.view.WindowInsets.Type.systemBars())
                v.setPadding(0, b.top, 0, b.bottom)
            } else {
                @Suppress("DEPRECATION") v.setPadding(0, insets.systemWindowInsetTop, 0, insets.systemWindowInsetBottom)
            }
            insets
        }
        web.addJavascriptInterface(Bridge(), "CashCompassApp")
        web.webViewClient = object : WebViewClient() {
            // the bridge must only ever serve our own dashboard, so stay on the server's origin
            override fun shouldOverrideUrlLoading(v: WebView, req: WebResourceRequest) =
                !req.url.toString().startsWith(Backend.url(this@MainActivity))

            override fun onReceivedError(v: WebView, req: android.webkit.WebResourceRequest,
                                         err: android.webkit.WebResourceError) {
                if (req.isForMainFrame) v.loadDataWithBaseURL(Backend.url(this@MainActivity), offlinePage(), "text/html", "utf-8", null)
            }
        }
        setContentView(web)
        web.loadUrl(Backend.url(this))
        if (!hasSmsPermission()) requestPermissions(smsPerms, 1)
    }

    private fun hasSmsPermission() = smsPerms.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun offlinePage() = """<body style="font-family:sans-serif;padding:24px;background:#0A0A0B;color:#F2F2F4">
        <h2>Can't reach CashCompass</h2>
        <p style="color:#9A9AA2">Server: ${Backend.url(this)}</p>
        <p style="color:#9A9AA2">Start the backend on the laptop, connect the phone by USB and run:<br>
        <code>adb reverse tcp:8765 tcp:8765</code></p>
        <p style="color:#9A9AA2">Retrying every few seconds…</p>
        <script>setTimeout(function(){location.href="${Backend.url(this)}"},3000)</script></body>"""

    /** Actions the dashboard can ask for. Only reachable from our own server's page (see shouldOverrideUrlLoading). */
    inner class Bridge {
        @JavascriptInterface fun importSms() = runOnUiThread { if (fromOurPage()) confirmImport() }
        @JavascriptInterface fun editServer() = runOnUiThread { if (fromOurPage()) editServerDialog() }
    }

    private fun fromOurPage() = web.url?.startsWith(Backend.url(this)) == true

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
        val ok = results.isNotEmpty() && results.all { it == PackageManager.PERMISSION_GRANTED }
        toast(if (ok) "New bank SMS will be tracked automatically" else "Without SMS access, use the Add data screen")
    }

    private fun editServerDialog() {
        val input = EditText(this).apply { setText(Backend.url(this@MainActivity)) }
        AlertDialog.Builder(this).setTitle("Server address").setView(input)
            .setPositiveButton("Save") { _, _ -> Backend.setUrl(this, input.text.toString()); web.loadUrl(Backend.url(this)) }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmImport() {
        if (!hasSmsPermission()) { requestPermissions(smsPerms, 1); return }
        AlertDialog.Builder(this)
            .setTitle("Use your own SMS?")
            .setMessage("This clears the demo data and sends your bank and card SMS from the last 6 months to " +
                Backend.url(this) + ". Personal messages and OTPs stay on the phone.")
            .setPositiveButton("Import") { _, _ -> importInbox() }
            .setNegativeButton("Cancel", null).show()
    }

    private fun importInbox() {
        toast("Reading SMS…")
        Thread {
            val since = System.currentTimeMillis() - 180L * 24 * 3600 * 1000
            var stored = 0; var skipped = 0; var error: String? = null
            try {
                Backend.clearAll(this)
                contentResolver.query(
                    Telephony.Sms.Inbox.CONTENT_URI,
                    arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.BODY, Telephony.Sms.DATE),
                    "${Telephony.Sms.DATE} >= ?", arrayOf(since.toString()), "${Telephony.Sms.DATE} ASC"
                )?.use { c ->
                    while (c.moveToNext()) {
                        val sender = c.getString(0); val body = c.getString(1) ?: continue
                        if (!Backend.isBankSms(sender, body)) continue
                        val r = Backend.sendSms(this, sender, body, c.getLong(2))
                        if (r == "stored") stored++ else if (r.startsWith("error")) { error = r; break } else skipped++
                    }
                }
            } catch (e: Exception) {
                error = e.message
            }
            runOnUiThread {
                toast(error?.let { "Import stopped: $it" } ?: "Imported $stored payments ($skipped not payments or repeats)")
                web.loadUrl(Backend.url(this))
            }
        }.start()
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_LONG).show()

    @Deprecated("Activity API")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else super.onBackPressed()
    }
}
