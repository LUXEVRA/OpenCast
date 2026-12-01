package com.opencast.phone

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaCodecList
import android.media.MediaFormat
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.os.Looper
import android.os.Handler
import android.util.DisplayMetrics
import android.view.Surface
import android.view.WindowManager
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.ByteBuffer
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread
import kotlin.math.roundToInt

class MirrorService : Service() {
    companion object {
        const val EXTRA_RESULT_CODE = "capture_result_code"
        const val EXTRA_RESULT_DATA = "capture_result_data"
        const val EXTRA_PC_IP = "pc_ip"
        const val EXTRA_PROFILE = "profile"
        const val NOTIFICATION_CHANNEL = "opencast_mirror"
        private const val NOTIFICATION_ID = 731
        private const val PORT = 27183
    }

    private data class EncodedPacket(val bytes: ByteArray, val keyFrame: Boolean)
    private data class VideoChoice(val codecName: String, val width: Int, val height: Int, val fps: Int, val bitrateMode: Int)
    private data class ActiveEncoder(val codec: MediaCodec, val inputSurface: Surface, val choice: VideoChoice)

    private val stopping = AtomicBoolean(false)
    private val connected = AtomicBoolean(false)
    private val requestSyncFrame = AtomicBoolean(true)
    private val waitForKeyFrame = AtomicBoolean(true)
    private val latestCodecConfig = AtomicReference<ByteArray?>(null)
    private val packetQueue = ArrayBlockingQueue<EncodedPacket>(10)
    private val mainHandler = Handler(Looper.getMainLooper())

    @Volatile private var activeSocket: Socket? = null
    @Volatile private var captureCodec: MediaCodec? = null
    @Volatile private var projection: MediaProjection? = null
    @Volatile private var virtualDisplay: VirtualDisplay? = null
    @Volatile private var pcIp: String = ""
    @Volatile private var chosenProfile: String = "smooth"

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        pcIp = intent.getStringExtra(EXTRA_PC_IP) ?: ""
        chosenProfile = intent.getStringExtra(EXTRA_PROFILE) ?: "smooth"

        val notification = buildNotification("Preparing screen capture…")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }

        val resultCode = intent.getIntExtra(EXTRA_RESULT_CODE, 0)
        val resultData: Intent? = if (Build.VERSION.SDK_INT >= 33) {
            intent.getParcelableExtra(EXTRA_RESULT_DATA, Intent::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(EXTRA_RESULT_DATA)
        }

        if (resultCode == 0 || resultData == null || pcIp.isBlank()) {
            updateNotification("Missing screen permission or PC address")
            stopSelf()
            return START_NOT_STICKY
        }

        stopping.set(false)
        startWriterThread()
        thread(name = "OpenCast-Capture", isDaemon = true) {
            try {
                startCapture(resultCode, resultData)
            } catch (error: Exception) {
                updateNotification("Capture failed: ${error.message ?: "unknown error"}")
                stopStreaming()
                stopSelf()
            }
        }
        return START_NOT_STICKY
    }

    @Suppress("DEPRECATION")
    private fun startCapture(resultCode: Int, resultData: Intent) {
        val projectionManager = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        val mediaProjection = projectionManager.getMediaProjection(resultCode, resultData)
            ?: throw IllegalStateException("Android did not create a screen-capture session")
        projection = mediaProjection
        mediaProjection.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() {
                stopStreaming()
                stopSelf()
            }
        }, mainHandler)

        val displayMetrics = DisplayMetrics()
        val display = (getSystemService(Context.WINDOW_SERVICE) as WindowManager).defaultDisplay
        display.getRealMetrics(displayMetrics)

        val sourceWidth = even(displayMetrics.widthPixels.coerceAtLeast(2))
        val sourceHeight = even(displayMetrics.heightPixels.coerceAtLeast(2))
        val densityDpi = displayMetrics.densityDpi.coerceAtLeast(160)
        val active = createConfiguredEncoder(sourceWidth, sourceHeight)
        val choice = active.choice
        val encoder = active.codec
        val inputSurface = active.inputSurface
        captureCodec = encoder
        updateNotification("${choice.width}×${choice.height} @ ${choice.fps} · connecting by USB…")

        virtualDisplay = mediaProjection.createVirtualDisplay(
            "OpenCast Native Capture",
            choice.width,
            choice.height,
            densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            inputSurface,
            null,
            mainHandler
        ) ?: throw IllegalStateException("Could not create Android virtual display")

        updateNotification("Live engine running · ${choice.width}×${choice.height} @ ${choice.fps}")
        encodeLoop(encoder)

        try { virtualDisplay?.release() } catch (_: Exception) { }
        virtualDisplay = null
        try { inputSurface.release() } catch (_: Exception) { }
        try { encoder.stop() } catch (_: Exception) { }
        try { encoder.release() } catch (_: Exception) { }
        captureCodec = null
        try { mediaProjection.stop() } catch (_: Exception) { }
        projection = null
    }

    private fun createConfiguredEncoder(sourceWidth: Int, sourceHeight: Int): ActiveEncoder {
        val choices = findEncoderChoices(sourceWidth, sourceHeight)
        var lastError: Exception? = null
        for (choice in choices) {
            var encoder: MediaCodec? = null
            try {
                val format = MediaFormat.createVideoFormat(
                    MediaFormat.MIMETYPE_VIDEO_AVC,
                    choice.width,
                    choice.height
                )
                format.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
                val targetBitrate = if (choice.width * choice.height > 1920 * 1080) 10_000_000 else 4_500_000
                format.setInteger(MediaFormat.KEY_BIT_RATE, targetBitrate)
                format.setInteger(MediaFormat.KEY_FRAME_RATE, choice.fps)
                format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
                if (choice.bitrateMode >= 0) format.setInteger(MediaFormat.KEY_BITRATE_MODE, choice.bitrateMode)
                if (Build.VERSION.SDK_INT >= 23) format.setInteger(MediaFormat.KEY_PRIORITY, 0)
                if (Build.VERSION.SDK_INT >= 29) format.setInteger(MediaFormat.KEY_MAX_B_FRAMES, 0)

                encoder = MediaCodec.createByCodecName(choice.codecName)
                encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
                val inputSurface = encoder.createInputSurface()
                encoder.start()
                return ActiveEncoder(encoder, inputSurface, choice)
            } catch (error: Exception) {
                lastError = error
                try { encoder?.release() } catch (_: Exception) { }
            }
        }
        throw IllegalStateException(
            "No reported H.264 encoder mode could be configured${lastError?.message?.let { ": $it" } ?: ""}"
        )
    }

    private fun findEncoderChoices(sourceWidth: Int, sourceHeight: Int): List<VideoChoice> {
        val smoothSize = scaleToLongEdge(sourceWidth, sourceHeight, 1280)
        val nativeSize = Pair(sourceWidth, sourceHeight)
        val sizeCandidates = if (chosenProfile == "smooth") {
            listOf(smoothSize)
        } else {
            listOf(nativeSize, scaleToLongEdge(sourceWidth, sourceHeight, 1920), smoothSize)
        }.distinct()

        val codecInfos = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos
            .filter { it.isEncoder && it.supportedTypes.any { type -> type.equals(MediaFormat.MIMETYPE_VIDEO_AVC, true) } }
            .sortedByDescending { if (Build.VERSION.SDK_INT >= 29) it.isHardwareAccelerated else true }
        val choices = mutableListOf<VideoChoice>()

        for ((width, height) in sizeCandidates) {
            for (fps in listOf(60, 30)) {
                for (codecInfo in codecInfos) {
                    try {
                        val caps = codecInfo.getCapabilitiesForType(MediaFormat.MIMETYPE_VIDEO_AVC)
                        if (caps.colorFormats.none { it == MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface }) continue
                        if (!caps.videoCapabilities.areSizeAndRateSupported(width, height, fps.toDouble())) continue
                        val encoderCaps = caps.encoderCapabilities
                        val bitrateMode = when {
                            encoderCaps.isBitrateModeSupported(MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_CBR) ->
                                MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_CBR
                            encoderCaps.isBitrateModeSupported(MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR) ->
                                MediaCodecInfo.EncoderCapabilities.BITRATE_MODE_VBR
                            else -> -1
                        }
                        choices.add(VideoChoice(codecInfo.name, width, height, fps, bitrateMode))
                    } catch (_: Exception) {
                        // Some vendor codec capability tables throw on unusual dimensions.
                    }
                }
            }
        }
        return choices.distinctBy { "${it.codecName}:${it.width}x${it.height}:${it.fps}" }
    }

    private fun encodeLoop(encoder: MediaCodec) {
        val info = MediaCodec.BufferInfo()
        var lastSyncRequest = 0L
        while (!stopping.get()) {
            if (requestSyncFrame.get() && System.currentTimeMillis() - lastSyncRequest > 900) {
                try {
                    encoder.setParameters(Bundle().apply {
                        putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0)
                    })
                    requestSyncFrame.set(false)
                    lastSyncRequest = System.currentTimeMillis()
                } catch (_: Exception) {
                    requestSyncFrame.set(false)
                }
            }

            val outputIndex = encoder.dequeueOutputBuffer(info, 10_000)
            when {
                outputIndex == MediaCodec.INFO_TRY_AGAIN_LATER -> Unit
                outputIndex == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> {
                    val format = encoder.outputFormat
                    val csd0 = copyBuffer(format.getByteBuffer("csd-0"))
                    val csd1 = copyBuffer(format.getByteBuffer("csd-1"))
                    val config = joinNonNull(csd0?.let(::asAnnexB), csd1?.let(::asAnnexB))
                    if (config.isNotEmpty()) latestCodecConfig.set(config)
                }
                outputIndex >= 0 -> {
                    try {
                        val buffer = encoder.getOutputBuffer(outputIndex)
                        if (buffer != null && info.size > 0) {
                            val dup = buffer.duplicate()
                            dup.position(info.offset)
                            dup.limit(info.offset + info.size)
                            val bytes = ByteArray(dup.remaining())
                            dup.get(bytes)
                            if ((info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0) {
                                latestCodecConfig.set(asAnnexB(bytes))
                            } else if (bytes.isNotEmpty()) {
                                val isKeyFrame = (info.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0
                                enqueueEncodedFrame(bytes, isKeyFrame)
                            }
                        }
                    } finally {
                        encoder.releaseOutputBuffer(outputIndex, false)
                    }
                }
            }
        }
    }

    private fun enqueueEncodedFrame(bytes: ByteArray, isKeyFrame: Boolean) {
        if (!connected.get()) {
            waitForKeyFrame.set(true)
            return
        }

        if (isKeyFrame && waitForKeyFrame.compareAndSet(true, false)) {
            latestCodecConfig.get()?.let { config ->
                if (!packetQueue.offer(EncodedPacket(config, true))) {
                    packetQueue.clear()
                    waitForKeyFrame.set(true)
                    requestSyncFrame.set(true)
                    return
                }
            }
        }
        if (waitForKeyFrame.get()) return

        if (!packetQueue.offer(EncodedPacket(bytes, isKeyFrame))) {
            // Never let latency grow: clear stale access units and request a fresh IDR frame.
            packetQueue.clear()
            waitForKeyFrame.set(true)
            requestSyncFrame.set(true)
        }
    }

    private fun startWriterThread() {
        thread(name = "OpenCast-USB-TCP", isDaemon = true) {
            while (!stopping.get()) {
                var socket: Socket? = null
                try {
                    socket = Socket()
                    socket.tcpNoDelay = true
                    socket.keepAlive = true
                    socket.sendBufferSize = 256 * 1024
                    socket.connect(InetSocketAddress(pcIp, PORT), 2500)
                    activeSocket = socket
                    connected.set(true)
                    packetQueue.clear()
                    waitForKeyFrame.set(true)
                    requestSyncFrame.set(true)
                    updateNotification("USB link connected · sending H.264")

                    val output: OutputStream = socket.getOutputStream()
                    while (!stopping.get() && socket.isConnected && !socket.isOutputShutdown) {
                        val packet = packetQueue.poll(2, TimeUnit.SECONDS) ?: continue
                        output.write(packet.bytes)
                    }
                } catch (_: Exception) {
                    // Reconnect automatically. No backlog is preserved across disconnects.
                } finally {
                    connected.set(false)
                    waitForKeyFrame.set(true)
                    requestSyncFrame.set(true)
                    packetQueue.clear()
                    try { socket?.close() } catch (_: Exception) { }
                    if (activeSocket === socket) activeSocket = null
                }
                if (!stopping.get()) {
                    updateNotification("Waiting for Windows receiver · retrying…")
                    try { Thread.sleep(900) } catch (_: InterruptedException) { }
                }
            }
        }
    }

    private fun scaleToLongEdge(width: Int, height: Int, maxEdge: Int): Pair<Int, Int> {
        val scale = minOf(1.0, maxEdge.toDouble() / maxOf(width, height).toDouble())
        return Pair(even((width * scale).roundToInt()), even((height * scale).roundToInt()))
    }

    private fun even(value: Int): Int = if (value % 2 == 0) value else value - 1

    private fun copyBuffer(source: ByteBuffer?): ByteArray? {
        if (source == null) return null
        val duplicate = source.duplicate()
        val bytes = ByteArray(duplicate.remaining())
        duplicate.get(bytes)
        return bytes
    }

    private fun asAnnexB(bytes: ByteArray): ByteArray {
        if (bytes.size >= 4 && bytes[0] == 0.toByte() && bytes[1] == 0.toByte() &&
            (bytes[2] == 1.toByte() || (bytes[2] == 0.toByte() && bytes[3] == 1.toByte()))) {
            return bytes
        }
        return byteArrayOf(0, 0, 0, 1) + bytes
    }

    private fun joinNonNull(first: ByteArray?, second: ByteArray?): ByteArray {
        if (first == null && second == null) return ByteArray(0)
        if (first == null) return second!!
        if (second == null) return first
        return first + second
    }

    private fun buildNotification(message: String): Notification {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                NOTIFICATION_CHANNEL,
                "OpenCast screen mirroring",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, NOTIFICATION_CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("OpenCast Native is running")
            .setContentText(message)
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .build()
    }

    private fun updateNotification(message: String) {
        mainHandler.post {
            try {
                val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                manager.notify(NOTIFICATION_ID, buildNotification(message))
            } catch (_: Exception) { }
        }
    }

    private fun stopStreaming() {
        if (!stopping.compareAndSet(false, true)) return
        connected.set(false)
        packetQueue.clear()
        try { activeSocket?.close() } catch (_: Exception) { }
        try { virtualDisplay?.release() } catch (_: Exception) { }
        virtualDisplay = null
        try { captureCodec?.stop() } catch (_: Exception) { }
        try { captureCodec?.release() } catch (_: Exception) { }
        captureCodec = null
        try { projection?.stop() } catch (_: Exception) { }
        projection = null
    }

    override fun onDestroy() {
        stopStreaming()
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }
}
