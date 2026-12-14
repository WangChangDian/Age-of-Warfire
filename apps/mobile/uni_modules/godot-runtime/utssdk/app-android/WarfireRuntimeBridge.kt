package uts.sdk.modules.godotRuntime

import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.WindowManager
import org.godotengine.godot.Godot
import org.godotengine.godot.GodotHost
import org.godotengine.godot.plugin.GodotPlugin
import org.godotengine.godot.plugin.SignalInfo
import org.godotengine.godot.plugin.UsedByGodot
import org.godotengine.godot.utils.ProcessPhoenix
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicInteger

class WarfireRuntimeBridge(godot: Godot) : GodotPlugin(godot) {
    companion object {
        const val PLUGIN_NAME = "WarfireRuntimeBridge"
        const val CONTRACT_VERSION = 1
        private const val PREFS_NAME = "warfire_runtime_bridge"
        private const val KEY_EVENTS = "pending_events"
        private const val KEY_NEXT_EVENT_ID = "next_event_id"
        private const val MAX_EVENTS = 32
        private const val MAX_CONFIG_BYTES = 16384
        private const val MAX_PAYLOAD_BYTES = 4096
        private const val LAUNCH_TIMEOUT_MS = 10_000L
        private const val CLOSE_TIMEOUT_MS = 3_000L
        private val APP_EVENT_WHITELIST = setOf(
            "APP_PAUSED",
            "APP_RESUMED",
            "MATCH_RESULT_ACK",
            "OPEN_REPLAY",
        )
        private val EVENT_TYPES = setOf("LAUNCHED", "MATCH_ENDED", "EXITED", "ERROR")
        private val callCount = AtomicInteger(0)
        private val lock = Any()
        private val mainHandler = Handler(Looper.getMainLooper())
        private val launchTimeoutRunnable = Runnable {
            var timedOut = false
            synchronized(lock) {
                if (state == "LAUNCHING" && !launchedSent) {
                    state = "IDLE"
                    launchRequested = false
                    launchTimedOut = true
                    timedOut = true
                    enqueueEvent(
                        "ERROR",
                        launchConfigMatchId(),
                        "LAUNCH_TIMEOUT",
                        0L,
                        JSONObject()
                            .put("code", "LAUNCH_TIMEOUT")
                            .put("messageKey", "runtime.LAUNCH_TIMEOUT")
                            .toString(),
                        synchronous = true,
                    )
                }
            }
            if (timedOut) {
                Log.w("WarfireRuntimeBridge", "Launch watchdog fired after ${LAUNCH_TIMEOUT_MS}ms")
                mainHandler.post { instance?.activity?.finish() }
            }
        }
        private val closeTimeoutRunnable = Runnable {
            var timedOut = false
            synchronized(lock) {
                if (state == "CLOSING") {
                    state = "IDLE"
                    pendingClose = false
                    timedOut = true
                }
            }
            if (timedOut) {
                Log.w("WarfireRuntimeBridge", "Close watchdog fired after ${CLOSE_TIMEOUT_MS}ms")
                mainHandler.post { instance?.activity?.finish() }
            }
        }

        @Volatile private var instance: WarfireRuntimeBridge? = null
        @Volatile private var appContext: Context? = null
        @Volatile private var state: String = "IDLE"
        @Volatile private var launchedSent: Boolean = false
        @Volatile private var launchRequested: Boolean = false
        @Volatile private var launchTimedOut: Boolean = false
        @Volatile private var exitedSent: Boolean = false
        @Volatile private var pendingClose: Boolean = false
        @Volatile private var closingReason: String = "USER_EXIT"
        @Volatile private var launchMode: String = "LOCAL"
        @Volatile private var launchConfigJson: String = ""
        @Volatile private var launchTicket: String = ""
        @Volatile private var returnActivityClassName: String = ""

        @JvmStatic
        fun initialize(context: Context) {
            appContext = context.applicationContext
        }

        @JvmStatic
        fun validateLaunch(mode: String, configJson: String, ticket: String): String {
            callCount.incrementAndGet()
            if (mode != "LOCAL" && mode != "ONLINE") return "CONFIG_INVALID"
            if (configJson.toByteArray(Charsets.UTF_8).size > MAX_CONFIG_BYTES) {
                return "CONFIG_INVALID"
            }
            val config = try {
                JSONObject(configJson)
            } catch (_: Exception) {
                return "CONFIG_INVALID"
            }
            if (config.optInt("schemaVersion", -1) != 1) return "CONFIG_INVALID"

            val matchId = config.optString("matchId", "").trim()
            val mapId = config.optString("mapId", "").trim()
            val catalogHash = config.optString("contentCatalogHash", "").trim()
            val serverHost = config.optString("serverHost", "").trim()
            val serverPort = config.optInt("serverPort", 0)
            if (mapId.isEmpty() || catalogHash.isEmpty()) return "CONFIG_INVALID"

            if (mode == "ONLINE") {
                if (matchId.isEmpty() || serverHost.isEmpty() || serverPort !in 1..65535) {
                    return "CONFIG_INVALID"
                }
                if (ticket.isBlank()) return "TICKET_MISSING"
            }
            return "OK"
        }

        @JvmStatic
        fun beginLaunch(mode: String): String = synchronized(lock) {
            callCount.set(1)
            when (state) {
                "IDLE" -> Unit
                "CLOSING" -> return "ALREADY_CLOSING"
                else -> return "ALREADY_RUNNING"
            }
            launchMode = if (mode == "ONLINE") "ONLINE" else "LOCAL"
            state = "LAUNCHING"
            launchedSent = false
            launchRequested = true
            launchTimedOut = false
            exitedSent = false
            pendingClose = false
            closingReason = "USER_EXIT"
            launchConfigJson = ""
            launchTicket = ""
            returnActivityClassName = ""
            mainHandler.removeCallbacks(launchTimeoutRunnable)
            mainHandler.removeCallbacks(closeTimeoutRunnable)
            mainHandler.postDelayed(launchTimeoutRunnable, LAUNCH_TIMEOUT_MS)
            "ACCEPTED"
        }

        @JvmStatic
        fun cancelLaunch() = synchronized(lock) {
            callCount.incrementAndGet()
            mainHandler.removeCallbacks(launchTimeoutRunnable)
            launchRequested = false
            if (state == "LAUNCHING") {
                state = "IDLE"
            }
        }

        @JvmStatic
        fun reportQaEvent(type: String, reason: String, tick: Long): Boolean {
            val bridge = instance ?: return false
            bridge.reportRuntimeEvent(type, launchConfigMatchId(), reason, tick, "{}")
            return true
        }

        @JvmStatic
        fun reportLaunchFailure(configJson: String, reason: String, payloadCode: String) {
            callCount.incrementAndGet()
            val matchId = try {
                JSONObject(configJson).optString("matchId", "")
            } catch (_: Exception) {
                ""
            }
            synchronized(lock) {
                mainHandler.removeCallbacks(launchTimeoutRunnable)
                launchRequested = false
                state = "IDLE"
                enqueueEvent(
                    "ERROR",
                    matchId,
                    reason,
                    0L,
                    JSONObject()
                        .put("code", payloadCode)
                        .put("messageKey", "runtime.$payloadCode")
                        .toString(),
                )
            }
        }

        @JvmStatic
        fun requestClose(reason: String): Boolean {
            callCount.incrementAndGet()
            val bridge = instance
            synchronized(lock) {
                if (state == "IDLE" || state == "CLOSING") return false
                state = "CLOSING"
                closingReason = reason.ifBlank { "USER_EXIT" }.take(64)
                mainHandler.removeCallbacks(closeTimeoutRunnable)
                mainHandler.postDelayed(closeTimeoutRunnable, CLOSE_TIMEOUT_MS)
                if (bridge == null) {
                    pendingClose = true
                    persistExitEvent()
                    return true
                }
            }
            mainHandler.post {
                persistExitEvent()
                bridge?.returnToHostOrFinish()
            }
            return true
        }

        @JvmStatic
        fun requestPause(): Boolean {
            callCount.incrementAndGet()
            val bridge = instance ?: return false
            synchronized(lock) {
                if (state != "RUNNING") return false
                state = "PAUSED"
            }
            bridge.pauseRuntime()
            return true
        }

        @JvmStatic
        fun requestResume(): Boolean {
            callCount.incrementAndGet()
            val bridge = instance ?: return false
            synchronized(lock) {
                if (state != "PAUSED") return false
                state = "RUNNING"
            }
            bridge.resumeRuntime()
            return true
        }

        @JvmStatic
        fun sendAppEvent(eventType: String): Boolean {
            callCount.incrementAndGet()
            if (eventType !in APP_EVENT_WHITELIST) return false
            val bridge = instance ?: return false
            bridge.runOnHostThread {
                bridge.emitSignal("app_event", eventType)
            }
            return true
        }

        @JvmStatic
        fun pollEventJson(): String = synchronized(lock) {
            callCount.incrementAndGet()
            val prefs = preferences() ?: return ""
            val events = readEvents(prefs)
            if (events.length() == 0) return ""
            val event = events.getJSONObject(0)
            val remaining = JSONArray()
            for (index in 1 until events.length()) {
                remaining.put(events.getJSONObject(index))
            }
            prefs.edit().putString(KEY_EVENTS, remaining.toString()).apply()
            event.toString()
        }

        @JvmStatic
        fun isIdle(): Boolean = synchronized(lock) { state == "IDLE" }

        @JvmStatic
        fun getRuntimeInfoJson(): String = JSONObject()
            .put("platform", "android")
            .put("engineVersion", "4.8.stable")
            .put("contractVersion", CONTRACT_VERSION)
            .put("state", state)
            .put("bridgeCallCount", callCount.incrementAndGet())
            .toString()

        private fun preferences(): SharedPreferences? {
            val context = appContext ?: return null
            return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        }

        private fun readEvents(prefs: SharedPreferences): JSONArray {
            return try {
                JSONArray(prefs.getString(KEY_EVENTS, "[]") ?: "[]")
            } catch (_: Exception) {
                JSONArray()
            }
        }

        private fun enqueueEvent(
            type: String,
            matchId: String,
            reason: String,
            tick: Long,
            payloadJson: String,
            synchronous: Boolean = false,
        ) {
            if (type !in EVENT_TYPES) return
            synchronized(lock) {
                val prefs = preferences() ?: return
                val safePayload = if (payloadJson.toByteArray(Charsets.UTF_8).size <= MAX_PAYLOAD_BYTES) payloadJson else "{}"
                val nextId = prefs.getLong(KEY_NEXT_EVENT_ID, 1L)
                val event = JSONObject()
                    .put("eventId", nextId.toString())
                    .put("type", type)
                    .put("matchId", matchId.take(128))
                    .put("reason", reason.take(128))
                    .put("tick", tick)
                    .put("payloadJson", safePayload)
                val events = readEvents(prefs)
                events.put(event)
                val trimmed = JSONArray()
                val start = maxOf(0, events.length() - MAX_EVENTS)
                for (index in start until events.length()) {
                    trimmed.put(events.getJSONObject(index))
                }
                val editor = prefs.edit()
                    .putString(KEY_EVENTS, trimmed.toString())
                    .putLong(KEY_NEXT_EVENT_ID, nextId + 1L)
                if (synchronous) {
                    editor.commit()
                } else {
                    editor.apply()
                }
            }
        }

        private fun persistExitEvent() {
            synchronized(lock) {
                if (exitedSent) return
                exitedSent = true
                enqueueEvent(
                    "EXITED",
                    launchConfigMatchId(),
                    closingReason,
                    0L,
                    "{}",
                    synchronous = true,
                )
            }
        }

        private fun finalizeExit() {
            persistExitEvent()
            mainHandler.removeCallbacks(launchTimeoutRunnable)
            mainHandler.removeCallbacks(closeTimeoutRunnable)
            synchronized(lock) {
                state = "IDLE"
                pendingClose = false
                launchRequested = false
                launchTimedOut = false
            }
            instance = null
        }

        private fun launchConfigMatchId(): String {
            if (launchConfigJson.isBlank()) return ""
            return try {
                JSONObject(launchConfigJson).optString("matchId", "")
            } catch (_: Exception) {
                ""
            }
        }
    }

    private fun syncLaunchIntent() {
        val intent = activity?.intent ?: return
        if (launchConfigJson.isBlank()) {
            launchConfigJson = intent.getStringExtra("warfire_match_config") ?: ""
        }
        if (launchTicket.isBlank()) {
            launchTicket = intent.getStringExtra("warfire_ticket") ?: ""
        }
        if (returnActivityClassName.isBlank()) {
            returnActivityClassName = intent.getStringExtra("warfire_return_activity") ?: ""
        }
        launchMode = intent.getStringExtra("warfire_mode") ?: launchMode
    }

    private fun returnToHostOrFinish() {
        val host = activity ?: return
        val hostClassName = returnActivityClassName
        if (hostClassName.isBlank()) {
            host.finish()
            return
        }
        val hostIntent = Intent()
            .setClassName(host, hostClassName)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        ProcessPhoenix.triggerRebirth(host, hostIntent)
    }

    private fun pauseRuntime() {
        godot.runOnHostThread {
            val host = activity as? GodotHost ?: return@runOnHostThread
            godot.onPause(host)
        }
    }

    private fun resumeRuntime() {
        godot.runOnHostThread {
            val host = activity as? GodotHost ?: return@runOnHostThread
            godot.onResume(host)
        }
    }

    override fun getPluginName(): String = PLUGIN_NAME

    override fun getPluginSignals(): Set<SignalInfo> {
        return setOf(SignalInfo("app_event", String::class.java))
    }

    override fun onGodotSetupCompleted() {
        instance = this
        syncLaunchIntent()
        mainHandler.post {
            activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            if (pendingClose) {
                activity?.finish()
            }
        }
    }

    override fun onMainPause() {
        val changed = synchronized(lock) {
            if (state == "RUNNING") {
                state = "PAUSED"
                true
            } else {
                false
            }
        }
        if (changed) {
            emitSignal("app_event", "APP_PAUSED")
        }
    }

    override fun onMainResume() {
        val changed = synchronized(lock) {
            if (state == "PAUSED" && launchedSent && !pendingClose) {
                state = "RUNNING"
                true
            } else {
                false
            }
        }
        if (changed) {
            emitSignal("app_event", "APP_RESUMED")
        }
    }

    override fun onGLDrawFrame(gl: javax.microedition.khronos.opengles.GL10?) {
        if (launchTimedOut) {
            return
        }
        syncLaunchIntent()
        if (launchRequested && !launchedSent) {
            synchronized(lock) {
                if (launchRequested && !launchTimedOut && !launchedSent) {
                    launchedSent = true
                    state = "RUNNING"
                    mainHandler.removeCallbacks(launchTimeoutRunnable)
                    enqueueEvent(
                        "LAUNCHED",
                        launchConfigMatchId(),
                        "FIRST_FRAME",
                        0L,
                        JSONObject()
                            .put("engineVersion", "4.8.stable")
                            .put("contractVersion", CONTRACT_VERSION)
                            .toString(),
                    )
                }
            }
        }
    }

    override fun onGodotTerminating() {
        finalizeExit()
    }

    override fun onMainDestroy() {
        finalizeExit()
    }

    @UsedByGodot
    fun closeRuntime(reason: String): Boolean = requestClose(reason)

    @UsedByGodot
    fun pauseRuntimeRequest(): Boolean = requestPause()

    @UsedByGodot
    fun resumeRuntimeRequest(): Boolean = requestResume()

    @UsedByGodot
    fun getRuntimeState(): String = state

    @UsedByGodot
    fun getLaunchMode(): String = launchMode

    @UsedByGodot
    fun getLaunchConfigJson(): String = launchConfigJson

    @UsedByGodot
    fun consumeTicket(): String {
        val ticket = launchTicket
        launchTicket = ""
        return ticket
    }

    @UsedByGodot
    fun reportRuntimeEvent(type: String, matchId: String, reason: String, tick: Long, payloadJson: String) {
        enqueueEvent(type, matchId, reason, tick, payloadJson)
    }
}
