package com.opencast.phone

import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import android.graphics.Color

class MainActivity : Activity() {
    private lateinit var pcIpInput: EditText
    private lateinit var qualitySpinner: Spinner
    private lateinit var statusText: TextView
    private val requestCapture = 4102

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        createNotificationChannel()
        buildScreen()
    }

    private fun buildScreen() {
        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 28, 24, 24)
            setBackgroundColor(Color.rgb(12, 17, 27))
        }

        val title = TextView(this).apply {
            text = "OPENCAST NATIVE"
            textSize = 25f
            setTextColor(Color.rgb(116, 181, 255))
            setTypeface(null, android.graphics.Typeface.BOLD)
        }
        page.addView(title, matchWrap())

        val subtitle = TextView(this).apply {
            text = "Independent USB screen-mirroring prototype"
            textSize = 14f
            setTextColor(Color.rgb(180, 195, 216))
            setPadding(0, 6, 0, 24)
        }
        page.addView(subtitle, matchWrap())

        page.addView(sectionLabel("1 · WINDOWS PC ADDRESS"), matchWrap())
        pcIpInput = EditText(this).apply {
            hint = "Example: 192.168.42.100"
            setSingleLine(true)
            inputType = android.text.InputType.TYPE_CLASS_TEXT
            textSize = 16f
            setTextColor(Color.WHITE)
            setHintTextColor(Color.rgb(110, 126, 149))
            setPadding(14, 12, 14, 12)
            setBackgroundColor(Color.rgb(27, 39, 57))
        }
        page.addView(pcIpInput, matchWrapWithTop(8))

        page.addView(sectionLabel("2 · STREAM PROFILE"), matchWrapWithTop(22))
        qualitySpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@MainActivity,
                android.R.layout.simple_spinner_dropdown_item,
                listOf(
                    "FREE · Smooth / 1280px long edge / 60 FPS",
                    "VIP · Native FHD+ / up to 60 FPS · FREE"
                )
            )
        }
        page.addView(qualitySpinner, matchWrapWithTop(8))

        val controlInfo = TextView(this).apply {
            text = "MOUSE CONTROL: Enable OpenCast Native Input in Android Accessibility settings. PC preview clicks become phone taps; drags become swipes. Back/Home and text entry are supported where Android exposes an accessible input field."
            textSize = 13f
            setTextColor(Color.rgb(180, 195, 216))
            setPadding(0, 18, 0, 6)
        }
        page.addView(controlInfo, matchWrap())

        val controlButton = Button(this).apply {
            text = "ENABLE MOUSE & TOUCH CONTROL"
            isAllCaps = false
            textSize = 14f
            setOnClickListener {
                val ip = pcIpInput.text.toString().trim()
                if (!isValidIpv4(ip)) {
                    updateStatus("Enter the Windows USB/RNDIS IPv4 address first.")
                } else {
                    getSharedPreferences("opencast", MODE_PRIVATE).edit().putString("pc_ip", ip).apply()
                    startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                }
            }
        }
        page.addView(controlButton, matchWrapWithTop(8))

        val info = TextView(this).apply {
            text = "USB cable mode uses Android USB tethering as a private local network. No Wi-Fi, ADB, scrcpy, or subscription is used."
            textSize = 13f
            setTextColor(Color.rgb(180, 195, 216))
            setPadding(0, 16, 0, 6)
        }
        page.addView(info, matchWrap())

        val startButton = Button(this).apply {
            text = "START SCREEN MIRROR"
            isAllCaps = false
            textSize = 15f
            setOnClickListener { requestScreenCapture() }
        }
        page.addView(startButton, matchWrapWithTop(22))

        val stopButton = Button(this).apply {
            text = "STOP MIRROR"
            isAllCaps = false
            setOnClickListener {
                stopService(Intent(this@MainActivity, MirrorService::class.java))
                updateStatus("Mirror stopped.")
            }
        }
        page.addView(stopButton, matchWrapWithTop(8))

        statusText = TextView(this).apply {
            text = "Ready. Start the Windows receiver first, then enter its USB/RNDIS IPv4 address."
            textSize = 13f
            setTextColor(Color.rgb(119, 215, 174))
            setPadding(0, 20, 0, 0)
        }
        page.addView(statusText, matchWrap())

        val steps = TextView(this).apply {
            text = "PC setup\n1. Connect a data-capable USB cable and enable USB tethering.\n2. Enter the Windows USB/RNDIS IPv4 address above.\n3. Enable OpenCast Native Input in Accessibility settings for mouse/touch control.\n4. Start mirroring and approve Android's screen-capture prompt.\n\nPC: Open the separate OpenCast Preview window in the Windows app. In OBS, use Window Capture and select OpenCast Preview | Android Screen."
            textSize = 12f
            setTextColor(Color.rgb(140, 157, 181))
            setPadding(0, 24, 0, 0)
        }
        page.addView(steps, matchWrap())

        val scroll = android.widget.ScrollView(this).apply {
            addView(page)
            isFillViewport = true
        }
        setContentView(scroll)
    }

    private fun sectionLabel(value: String): TextView = TextView(this).apply {
        text = value
        textSize = 12f
        setTextColor(Color.rgb(127, 145, 170))
        setTypeface(null, android.graphics.Typeface.BOLD)
    }

    private fun matchWrap(): LinearLayout.LayoutParams = LinearLayout.LayoutParams(
        ViewGroup.LayoutParams.MATCH_PARENT,
        ViewGroup.LayoutParams.WRAP_CONTENT
    )

    private fun matchWrapWithTop(top: Int): LinearLayout.LayoutParams = matchWrap().apply {
        topMargin = (top * resources.displayMetrics.density).toInt()
    }

    private fun requestScreenCapture() {
        val ip = pcIpInput.text.toString().trim()
        if (!isValidIpv4(ip)) {
            updateStatus("Enter the Windows USB/RNDIS IPv4 address from ipconfig.")
            return
        }
        getSharedPreferences("opencast", MODE_PRIVATE).edit().putString("pc_ip", ip).apply()
        val manager = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        startActivityForResult(manager.createScreenCaptureIntent(), requestCapture)
    }

    @Deprecated("Deprecated by Android, retained for broad device compatibility in this prototype")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != requestCapture) return
        if (resultCode != RESULT_OK || data == null) {
            updateStatus("Screen capture permission was not granted.")
            return
        }

        val ip = pcIpInput.text.toString().trim()
        val profile = if (qualitySpinner.selectedItemPosition == 0) "smooth" else "vip"
        val serviceIntent = Intent(this, MirrorService::class.java).apply {
            putExtra(MirrorService.EXTRA_RESULT_CODE, resultCode)
            putExtra(MirrorService.EXTRA_RESULT_DATA, data)
            putExtra(MirrorService.EXTRA_PC_IP, ip)
            putExtra(MirrorService.EXTRA_PROFILE, profile)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(serviceIntent)
        } else {
            startService(serviceIntent)
        }
        updateStatus("Starting native capture. Keep the USB cable connected.")
    }

    private fun updateStatus(value: String) {
        statusText.text = value
    }

    private fun isValidIpv4(value: String): Boolean {
        val parts = value.split(".")
        if (parts.size != 4) return false
        return parts.all { part ->
            val number = part.toIntOrNull()
            number != null && number in 0..255 && part.isNotEmpty()
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                MirrorService.NOTIFICATION_CHANNEL,
                "OpenCast screen mirroring",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Shows when OpenCast is capturing and sending the screen."
            }
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(channel)
        }
    }
}
