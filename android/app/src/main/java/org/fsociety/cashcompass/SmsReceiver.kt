package org.fsociety.cashcompass

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import android.util.Log

/** Fires for every incoming SMS; forwards only bank / card payment messages. */
class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        val parts = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        // A long SMS arrives in parts; join them per sender.
        val bySender = parts.groupBy { it.originatingAddress ?: "" }
        val pending = goAsync()
        Thread {
            try {
                for ((sender, msgs) in bySender) {
                    val body = msgs.joinToString("") { it.messageBody ?: "" }
                    if (!Backend.isBankSms(sender, body)) continue
                    val result = Backend.sendSms(context, sender, body, msgs.first().timestampMillis)
                    Log.i("CashCompass", "SMS from $sender -> $result")
                }
            } finally {
                pending.finish()
            }
        }.start()
    }
}
