package uts.sdk.modules.godotRuntime

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.util.Log

/**
 * Debug-only, shell-permission QA entry for lifecycle verification.
 * Release builds are non-debuggable, so this receiver becomes a no-op.
 */
class WarfireRuntimeQaReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if ((context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) == 0) {
            return
        }
        WarfireRuntimeBridge.initialize(context.applicationContext)
        val command = intent.getStringExtra("command") ?: ""
        val result = when (command) {
            "pause" -> WarfireRuntimeBridge.requestPause()
            "resume" -> WarfireRuntimeBridge.requestResume()
            "close" -> WarfireRuntimeBridge.requestClose("QA_CLOSE")
            "match_end" -> WarfireRuntimeBridge.reportQaEvent("MATCH_ENDED", "QA_MATCH_END", 42L)
            "begin_timeout" -> WarfireRuntimeBridge.beginLaunch("LOCAL") == "ACCEPTED"
            "begin_twice" -> {
                val first = WarfireRuntimeBridge.beginLaunch("LOCAL")
                val second = WarfireRuntimeBridge.beginLaunch("LOCAL")
                Log.i(
                    "WarfireRuntimeBridge",
                    "QA beginLaunch first=$first second=$second",
                )
                WarfireRuntimeBridge.cancelLaunch()
                first == "ACCEPTED" && second == "ALREADY_RUNNING"
            }
            "info" -> true
            else -> false
        }
        Log.i(
            "WarfireRuntimeBridge",
            "QA command=$command result=$result info=${WarfireRuntimeBridge.getRuntimeInfoJson()}",
        )
    }
}
