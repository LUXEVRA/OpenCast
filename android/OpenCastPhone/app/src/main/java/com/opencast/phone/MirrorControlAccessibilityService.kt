package com.opencast.phone

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.os.Build
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.InetSocketAddress
import java.net.Socket
import kotlin.concurrent.thread

/**
 * Receives user-approved remote touch commands from the OpenCast Windows preview.
 * Uses Android's public AccessibilityService gesture API; it does not inject
 * privileged Linux input events or bypass Android's accessibility consent.
 */
class MirrorControlAccessibilityService : AccessibilityService() {
    @Volatile private var running = false
    @Volatile private var controlSocket: Socket? = null

    override fun onServiceConnected() {
        super.onServiceConnected()
        running = true
        thread(name = "OpenCast-Remote-Control", isDaemon = true) {
            connectLoop()
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit
    override fun onInterrupt() = Unit

    override fun onDestroy() {
        running = false
        try { controlSocket?.close() } catch (_: Exception) { }
        controlSocket = null
        super.onDestroy()
    }

    private fun connectLoop() {
        while (running) {
            val host = getSharedPreferences("opencast", MODE_PRIVATE)
                .getString("pc_ip", "")?.trim().orEmpty()
            if (host.isBlank()) {
                SystemClock.sleep(1200)
                continue
            }
            var socket: Socket? = null
            try {
                socket = Socket()
                socket.tcpNoDelay = true
                socket.keepAlive = true
                socket.connect(InetSocketAddress(host, 27184), 2500)
                controlSocket = socket
                socket.getOutputStream().apply {
                    write("READY\n".toByteArray(Charsets.UTF_8))
                    flush()
                }
                val reader = BufferedReader(InputStreamReader(socket.getInputStream(), Charsets.UTF_8))
                while (running && !socket.isClosed) {
                    val line = reader.readLine() ?: break
                    if (line.length <= 8192) handleCommand(JSONObject(line))
                }
            } catch (_: Exception) {
                // Receiver may be closed while the PC app is restarted; retry below.
            } finally {
                try { socket?.close() } catch (_: Exception) { }
                if (controlSocket === socket) controlSocket = null
            }
            if (running) SystemClock.sleep(900)
        }
    }

    private fun handleCommand(command: JSONObject) {
        when (command.optString("action")) {
            "tap" -> {
                val p = point(command.optDouble("x", -1.0), command.optDouble("y", -1.0)) ?: return
                dispatchPath(p.first, p.second, p.first, p.second, 55L)
            }
            "swipe", "scroll" -> {
                val x1 = command.optDouble("x1", command.optDouble("x", -1.0))
                val y1 = command.optDouble("y1", command.optDouble("y", -1.0))
                val direction = command.optInt("direction", 1)
                val x2 = command.optDouble("x2", x1)
                val y2 = command.optDouble("y2", if (command.has("y2")) y1 else (y1 + direction * 0.20))
                val a = point(x1, y1) ?: return
                val b = point(x2, y2) ?: return
                val duration = command.optLong("duration", 260L).coerceIn(120L, 1000L)
                dispatchPath(a.first, a.second, b.first, b.second, duration)
            }
            "back" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "delete" -> deleteLastCharacter()
            "home" -> performGlobalAction(GLOBAL_ACTION_HOME)
            "enter" -> {
                val node = rootInActiveWindow?.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
                node?.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                node?.recycle()
            }
            "text" -> insertText(command.optString("value", ""))
        }
    }

    private fun point(nx: Double, ny: Double): Pair<Float, Float>? {
        if (!nx.isFinite() || !ny.isFinite() || nx !in -0.25..1.25 || ny !in -0.25..1.25) return null
        val metrics = resources.displayMetrics
        val maxX = (metrics.widthPixels - 1).coerceAtLeast(1)
        val maxY = (metrics.heightPixels - 1).coerceAtLeast(1)
        return Pair((nx.coerceIn(0.0, 1.0) * maxX).toFloat(), (ny.coerceIn(0.0, 1.0) * maxY).toFloat())
    }

    private fun dispatchPath(x1: Float, y1: Float, x2: Float, y2: Float, duration: Long) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) return
        val path = Path().apply {
            moveTo(x1, y1)
            lineTo(x2, y2)
        }
        val stroke = GestureDescription.StrokeDescription(path, 0L, duration)
        val gesture = GestureDescription.Builder().addStroke(stroke).build()
        dispatchGesture(gesture, null, null)
    }

    private fun deleteLastCharacter() {
        val root = rootInActiveWindow ?: return
        val node = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
        if (node == null) {
            root.recycle()
            return
        }
        try {
            val current = node.text?.toString().orEmpty()
            if (current.isNotEmpty()) {
                val args = android.os.Bundle().apply {
                    putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, current.dropLast(1))
                }
                node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
            }
        } finally {
            node.recycle()
            root.recycle()
        }
    }

    private fun insertText(value: String) {
        if (value.isEmpty()) return
        val root = rootInActiveWindow ?: return
        val node = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
        if (node == null) {
            root.recycle()
            return
        }
        try {
            val current = node.text?.toString().orEmpty()
            val updated = (current + value).take(4096)
            val args = android.os.Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, updated)
            }
            node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        } finally {
            node.recycle()
            root.recycle()
        }
    }
}
