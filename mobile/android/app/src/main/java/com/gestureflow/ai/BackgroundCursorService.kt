package com.gestureflow.ai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/**
 * 24/7 Android Foreground Service ("Shadow Sleep / Tray" + Floating Mini Bubble View)
 * mirroring Windows System Tray + Mini PiP residency.
 */
class BackgroundCursorService : Service() {

    private var wakeLock: PowerManager.WakeLock? = null
    private var wm: WindowManager? = null
    private var miniBubble: View? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                removeMiniBubble()
                stopSelfCleanly()
                return START_NOT_STICKY
            }
            ACTION_SHOW_MINI -> showMiniBubble()
            ACTION_HIDE_MINI -> removeMiniBubble()
        }

        ensureChannel()
        acquireWakeLock()

        val notification = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
        isRunning = true
        return START_STICKY
    }

    override fun onDestroy() {
        isRunning = false
        removeMiniBubble()
        releaseWakeLock()
        super.onDestroy()
    }

    private fun stopSelfCleanly() {
        isRunning = false
        releaseWakeLock()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun showMiniBubble() {
        if (miniBubble != null) return
        if (!Settings.canDrawOverlays(this)) return
        wm = getSystemService(Context.WINDOW_SERVICE) as? WindowManager ?: return

        val container = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(
                MonochromeTheme.dp(this@BackgroundCursorService, 14f),
                MonochromeTheme.dp(this@BackgroundCursorService, 10f),
                MonochromeTheme.dp(this@BackgroundCursorService, 14f),
                MonochromeTheme.dp(this@BackgroundCursorService, 10f),
            )
            background = MonochromeTheme.glassCardDrawable(
                this@BackgroundCursorService,
                bgColor = 0xEE0B1320.toInt(),
                borderColor = MonochromeTheme.CYAN_ACCENT,
                radiusDp = 999f,
                strokeDp = 1.4f,
            )
        }
        val title = TextView(this).apply {
            text = "● GestureFlow Mini  ·  Tap to Arise"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12.5f
            paint.isFakeBoldText = true
        }
        container.addView(title)

        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.END
            x = MonochromeTheme.dp(this@BackgroundCursorService, 18f)
            y = MonochromeTheme.dp(this@BackgroundCursorService, 90f)
        }

        var downX = 0f
        var downY = 0f
        var startX = 0
        var startY = 0
        var moved = false
        container.setOnTouchListener { _, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = ev.rawX; downY = ev.rawY
                    startX = lp.x; startY = lp.y
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - downX).toInt()
                    val dy = (ev.rawY - downY).toInt()
                    if (kotlin.math.abs(dx) > 10 || kotlin.math.abs(dy) > 10) moved = true
                    lp.x = startX - dx
                    lp.y = startY + dy
                    try { wm?.updateViewLayout(container, lp) } catch (_: Exception) {}
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) {
                        removeMiniBubble()
                        val open = Intent(this, MainActivity::class.java).apply {
                            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                            putExtra("arise", true)
                        }
                        startActivity(open)
                    }
                    true
                }
                else -> false
            }
        }

        try {
            wm?.addView(container, lp)
            miniBubble = container
        } catch (_: Exception) {
        }
    }

    private fun removeMiniBubble() {
        miniBubble?.let { v ->
            try { wm?.removeView(v) } catch (_: Exception) {}
        }
        miniBubble = null
    }

    private fun ensureChannel() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        if (manager.getNotificationChannel(CHANNEL_ID) != null) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "GestureFlow AI 24/7 Service",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Keeps offline voice commands, Share Drop receiver, and floating Mini View active."
        }
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        val arisePending = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                putExtra("arise", true)
            },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        val miniPending = PendingIntent.getService(
            this,
            2,
            Intent(this, BackgroundCursorService::class.java).apply { action = ACTION_SHOW_MINI },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        val stopPending = PendingIntent.getService(
            this,
            1,
            Intent(this, BackgroundCursorService::class.java).apply { action = ACTION_STOP },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        return Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("GestureFlow AI Active in Background")
            .setContentText("Shadow Sleep · Tap to Arise, Mini View, or Stop.")
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentIntent(arisePending)
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_view, "Arise", arisePending).build())
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_crop, "Mini", miniPending).build())
            .addAction(Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, "Stop", stopPending).build())
            .setOngoing(true)
            .build()
    }

    private fun acquireWakeLock() {
        if (wakeLock?.isHeld == true) return
        val pm = getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return
        wakeLock = pm.newWakeLock(
            PowerManager.PARTIAL_WAKE_LOCK,
            "GestureFlowAI::BackgroundWakeLock",
        ).apply {
            setReferenceCounted(false)
            acquire(6 * 60 * 60 * 1000L)
        }
    }

    private fun releaseWakeLock() {
        try {
            if (wakeLock?.isHeld == true) wakeLock?.release()
        } catch (_: Exception) {
        }
        wakeLock = null
    }

    companion object {
        const val CHANNEL_ID = "gestureflow_bg_channel"
        const val NOTIFICATION_ID = 2001
        const val ACTION_STOP = "com.gestureflow.ai.ACTION_STOP"
        const val ACTION_SHOW_MINI = "com.gestureflow.ai.ACTION_SHOW_MINI"
        const val ACTION_HIDE_MINI = "com.gestureflow.ai.ACTION_HIDE_MINI"

        @Volatile
        var isRunning: Boolean = false
            private set

        fun start(context: Context, showMini: Boolean = false) {
            val intent = Intent(context, BackgroundCursorService::class.java).apply {
                action = if (showMini) ACTION_SHOW_MINI else ACTION_HIDE_MINI
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.startService(
                Intent(context, BackgroundCursorService::class.java).apply {
                    action = ACTION_STOP
                },
            )
        }
    }
}
