package com.gestureflow.ai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.hardware.display.DisplayManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Surface
import android.view.WindowManager
import androidx.camera.core.AspectRatio
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.components.containers.NormalizedLandmark
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
import com.google.mediapipe.tasks.vision.core.ImageProcessingOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizerResult
import java.nio.ByteBuffer
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.hypot

/**
 * Full on-device CameraX + MediaPipe GestureRecognizer engine matching Laptop Desktop features:
 * - Camera enumeration & selection (Front / Back / External USB camera)
 * - Real-time 21-landmark hand tracking + 12+ gesture pose classification
 * - Tunable Sensitivity, Smoothing, Click Hold, and Scroll Speed
 */
class GestureEngine(
    private val context: Context,
    private val listener: Listener,
) {

    interface Listener {
        fun onCameraStateChanged(active: Boolean, label: String, error: String? = null)
        fun onGestureFrame(
            hands: List<CameraOverlayView.HandRenderState>,
            primaryGesture: String,
            actionLabel: String,
            cursorNormX: Float,
            cursorNormY: Float,
            isPinching: Boolean,
            leftClickEvent: Boolean,
            rightClickEvent: Boolean,
            doubleClickEvent: Boolean,
            dragEvent: FloatArray?,
            scrollDeltaY: Float,
            extraAction: String?,
            aiLatencyMs: Int,
            fps: Float,
            frameWidth: Int,
            frameHeight: Int,
        )
    }

    data class CameraChoice(
        val id: String,
        val lensFacing: Int,
        val label: String,
    )

    @Volatile var aiEnabled: Boolean = true
    @Volatile var mouseEnabled: Boolean = false
    @Volatile var mirrorPreview: Boolean = true
    @Volatile var targetFps: Int = 30            // 15, 30, 60, or 0 (Max)
    @Volatile var virtualHandEnabled: Boolean = false
        private set
    @Volatile var latestVirtualBitmap: Bitmap? = null
        private set
    @Volatile private var lastFrameSubmittedAt: Long = 0L

    @Volatile var sensitivity: Float = 1.35f     // 0.7 .. 2.5
    @Volatile var smoothing: Float = 0.55f       // 0.15 .. 0.85 (higher = smoother)
    @Volatile var clickHoldMs: Long = 160L       // 60 .. 380 ms
    @Volatile var scrollSpeed: Float = 1.25f     // 0.5 .. 3.0
    @Volatile var scrollMode: String = "page"    // "page" (1-Slide step) or "smooth"
    @Volatile var dwellEnabled: Boolean = true   // 1.1s steady hold click on INDEX_POINT

    private var cameraProvider: ProcessCameraProvider? = null
    private var boundPreview: Preview? = null
    private var boundAnalysis: ImageAnalysis? = null
    private var lastPreviewRef: java.lang.ref.WeakReference<PreviewView>? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var displayManager: DisplayManager? = null
    private var displayListenerRegistered: Boolean = false
    private val displayListener = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(displayId: Int) {}
        override fun onDisplayRemoved(displayId: Int) {}
        override fun onDisplayChanged(displayId: Int) {
            if (cameraRunning) {
                mainHandler.post { updateTargetRotation() }
            }
        }
    }
    private var recognizer: GestureRecognizer? = null
    private val recognizerLock = Any()
    private val analysisExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private val virtualSimulator = VirtualHandSimulator()
    private var virtualScheduler: ScheduledExecutorService? = null
    private var virtualFuture: ScheduledFuture<*>? = null
    @Volatile private var virtualStageLabel: String = "Virtual Hand (Demo)"
    @Volatile private var closedEngine: Boolean = false
    @Volatile private var lastLiveTimestampMs: Long = 0L
    private var reusableBitmap: Bitmap? = null
    private var rotatedScratchBitmap: Bitmap? = null
    private val rotateMatrix = Matrix()
    private var rgbaScratch: ByteArray = ByteArray(0)
    @Volatile private var latestFrameWidth: Int = 480
    @Volatile private var latestFrameHeight: Int = 640

    @Volatile private var cameraRunning: Boolean = false
    @Volatile private var currentCamera: CameraChoice = CameraChoice("front", CameraCharacteristics.LENS_FACING_FRONT, "Front Camera")
    @Volatile private var lastSelectedIsFront: Boolean = true

    // Pointer & gesture state
    private var smoothCursorX: Float = 0.5f
    private var smoothCursorY: Float = 0.5f
    private var targetCursorX: Float = 0.5f
    private var targetCursorY: Float = 0.5f
    private var hasPalmAnchor: Boolean = false
    private var lastAnchorPalmX: Float = 0.5f
    private var lastAnchorPalmY: Float = 0.5f
    private var lastAnchorAt: Long = 0L
    private var prevPinchRatio: Float = Float.POSITIVE_INFINITY
    private var wasPinching: Boolean = false
    private var pinchStartAt: Long = 0L
    private var pinchClickSent: Boolean = false
    private var dragUnlocked: Boolean = false
    private var grabOriginPalmX: Float = 0.5f
    private var grabOriginPalmY: Float = 0.5f
    private var grabOriginCursorX: Float = 0.5f
    private var grabOriginCursorY: Float = 0.5f
    private var dragStartX: Float = 0.5f
    private var dragStartY: Float = 0.5f
    private var lastRightClickAt: Long = 0L
    private var lastDoubleClickAt: Long = 0L
    private var lastThumbTapAt: Long = 0L
    private var lastThumbsUpAt: Long = 0L
    private var lastExtraActionAt: Long = 0L
    private var appSwitchHits: Int = 0
    private var appSwitchAnchorX: Float? = null
    private var lastAppSwitchAt: Long = 0L
    private var lastPalmY: Float? = null
    private var pageScrollAccum: Float = 0f
    private var lastPageScrollAt: Long = 0L
    private var dwellAnchorX: Float = 0.5f
    private var dwellAnchorY: Float = 0.5f
    private var dwellStartedAt: Long = 0L
    private var dwellFired: Boolean = false
    private var smoothedLandmarks: MutableList<Pair<Float, Float>>? = null
    private val gestureVoteHistory = ArrayDeque<String>()
    private var stableGestureLabel: String = "UNKNOWN"
    private var fpsFrameCount: Int = 0
    private var fpsWindowStart: Long = SystemClock.uptimeMillis()
    private var currentFps: Float = 0f

    fun discoverCameras(): List<CameraChoice> {
        val cm = context.getSystemService(Context.CAMERA_SERVICE) as? CameraManager ?: return listOf(currentCamera)
        val out = mutableListOf<CameraChoice>()
        try {
            for (cid in cm.cameraIdList) {
                val chars = cm.getCameraCharacteristics(cid)
                val facing = chars.get(CameraCharacteristics.LENS_FACING) ?: CameraCharacteristics.LENS_FACING_BACK
                val tag = when (facing) {
                    CameraCharacteristics.LENS_FACING_FRONT -> "Front Camera"
                    CameraCharacteristics.LENS_FACING_BACK -> "Back Camera"
                    else -> "External USB Camera"
                }
                val existingSame = out.count { it.lensFacing == facing }
                val label = if (existingSame == 0) "$tag ($cid)" else "$tag #$cid"
                out.add(CameraChoice(cid, facing, label))
            }
        } catch (_: Throwable) {
        }
        if (out.isEmpty()) {
            out.add(CameraChoice("front", CameraCharacteristics.LENS_FACING_FRONT, "Front Camera"))
            out.add(CameraChoice("back", CameraCharacteristics.LENS_FACING_BACK, "Back Camera"))
        }
        return out
    }

    fun selectCamera(choice: CameraChoice, lifecycleOwner: LifecycleOwner, previewView: PreviewView) {
        currentCamera = choice
        lastSelectedIsFront = (choice.lensFacing == CameraCharacteristics.LENS_FACING_FRONT)
        if (cameraRunning) {
            startCamera(lifecycleOwner, previewView)
        }
    }

    fun isClosedEngine(): Boolean = closedEngine
    fun isCameraRunning(): Boolean = cameraRunning || virtualHandEnabled
    fun isFrontCamera(): Boolean = if (virtualHandEnabled) false else lastSelectedIsFront
    fun currentCameraLabel(): String = if (virtualHandEnabled) virtualStageLabel else currentCamera.label

    fun setVirtualHandEnabled(enabled: Boolean) {
        if (closedEngine) return
        if (enabled == virtualHandEnabled) return
        virtualHandEnabled = enabled
        if (enabled) {
            stopPhysicalCameraOnly()
            aiEnabled = true
            mouseEnabled = true
            hasPalmAnchor = false
            virtualSimulator.reset(SystemClock.uptimeMillis())
            val sched = virtualScheduler ?: Executors.newSingleThreadScheduledExecutor().also { virtualScheduler = it }
            virtualFuture?.cancel(false)
            listener.onCameraStateChanged(true, "Virtual Hand (Demo)", null)
            virtualFuture = sched.scheduleAtFixedRate({
                if (closedEngine || !virtualHandEnabled) return@scheduleAtFixedRate
                try {
                    submitVirtualHandFrame()
                } catch (_: Throwable) {
                }
            }, 0L, 45L, TimeUnit.MILLISECONDS)
        } else {
            virtualFuture?.cancel(false)
            virtualFuture = null
            latestVirtualBitmap = null
            hasPalmAnchor = false
            listener.onCameraStateChanged(cameraRunning, currentCamera.label, null)
        }
    }

    private fun stopPhysicalCameraOnly() {
        cameraRunning = false
        boundPreview = null
        boundAnalysis = null
        try {
            cameraProvider?.unbindAll()
        } catch (_: Exception) {
        }
    }

    private fun submitVirtualHandFrame() {
        if (closedEngine || !virtualHandEnabled || !aiEnabled) return
        val now = SystemClock.uptimeMillis()
        val fpsCap = targetFps
        if (fpsCap > 0) {
            val minIntervalMs = (1000L / fpsCap).coerceAtLeast(33L)
            if (now - lastFrameSubmittedAt < minIntervalMs) return
            lastFrameSubmittedAt = now
        }
        val (bmp, stage) = virtualSimulator.renderFrame(now)
        virtualStageLabel = stage
        latestFrameWidth = bmp.width
        latestFrameHeight = bmp.height
        val snapshot = bmp.copy(Bitmap.Config.ARGB_8888, false)
        latestVirtualBitmap = snapshot
        val mpImage = BitmapImageBuilder(snapshot).build()
        val opts = ImageProcessingOptions.builder().setRotationDegrees(0).build()
        synchronized(recognizerLock) {
            if (closedEngine || !virtualHandEnabled) return
            val rec = recognizer ?: if (ensureRecognizer()) recognizer else null
            if (rec == null) return
            val rawNow = SystemClock.uptimeMillis()
            val monoTs = if (rawNow <= lastLiveTimestampMs) lastLiveTimestampMs + 1L else rawNow
            lastLiveTimestampMs = monoTs
            rec.recognizeAsync(mpImage, opts, monoTs)
        }
    }

    fun cycleTargetFps(): Int {
        targetFps = when (targetFps) {
            30 -> 60
            60 -> 15
            else -> 30
        }
        return targetFps
    }

    private fun ensureRecognizer(): Boolean {
        if (recognizer != null) return true
        return try {
            val baseOptions = BaseOptions.builder()
                .setDelegate(Delegate.CPU)
                .setModelAssetPath("gesture_recognizer.task")
                .build()
            val options = GestureRecognizer.GestureRecognizerOptions.builder()
                .setBaseOptions(baseOptions)
                .setRunningMode(RunningMode.LIVE_STREAM)
                .setNumHands(2)
                .setMinHandDetectionConfidence(0.48f)
                .setMinHandPresenceConfidence(0.48f)
                .setMinTrackingConfidence(0.48f)
                .setResultListener { result, _ -> handleRecognizerResult(result) }
                .setErrorListener { err ->
                    listener.onCameraStateChanged(cameraRunning, currentCamera.label, "AI: ${err.message}")
                }
                .build()
            recognizer = GestureRecognizer.createFromOptions(context, options)
            true
        } catch (exc: Throwable) {
            val detail = buildString {
                append(exc::class.java.simpleName)
                val msg = exc.message
                if (!msg.isNullOrBlank()) append(": ").append(msg)
                val cause = exc.cause
                if (cause != null) {
                    append(" [cause=").append(cause::class.java.simpleName)
                    if (!cause.message.isNullOrBlank()) append(": ").append(cause.message)
                    append("]")
                }
            }
            listener.onCameraStateChanged(cameraRunning, currentCamera.label, "AI model load failed: $detail")
            false
        }
    }

    @Suppress("DEPRECATION")
    private fun resolveDisplayRotation(previewView: PreviewView?): Int {
        previewView?.display?.rotation?.let { return it }
        val wm = context.getSystemService(Context.WINDOW_SERVICE) as? WindowManager
        return wm?.defaultDisplay?.rotation ?: Surface.ROTATION_0
    }

    fun updateTargetRotation(explicitRotation: Int? = null) {
        val rot = explicitRotation ?: resolveDisplayRotation(lastPreviewRef?.get())
        try {
            boundPreview?.targetRotation = rot
            boundAnalysis?.targetRotation = rot
        } catch (_: Exception) {
        }
    }

    fun startCamera(lifecycleOwner: LifecycleOwner, previewView: PreviewView) {
        if (closedEngine || analysisExecutor.isShutdown) return
        if (virtualHandEnabled) {
            virtualHandEnabled = false
            virtualFuture?.cancel(false)
            virtualFuture = null
            latestVirtualBitmap = null
        }
        lastPreviewRef = java.lang.ref.WeakReference(previewView)
        if (!displayListenerRegistered) {
            displayManager = context.getSystemService(Context.DISPLAY_SERVICE) as? DisplayManager
            try {
                displayManager?.registerDisplayListener(displayListener, mainHandler)
                displayListenerRegistered = true
            } catch (_: Exception) {
            }
        }
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            try {
                val provider = future.get()
                cameraProvider = provider
                val aiReady = if (aiEnabled) ensureRecognizer() else true
                val targetRot = resolveDisplayRotation(previewView)
                @Suppress("DEPRECATION")
                val preview = Preview.Builder()
                    .setTargetAspectRatio(AspectRatio.RATIO_4_3)
                    .setTargetRotation(targetRot)
                    .build()
                    .apply {
                        setSurfaceProvider(previewView.surfaceProvider)
                    }
                @Suppress("DEPRECATION")
                val analysis = ImageAnalysis.Builder()
                    .setTargetAspectRatio(AspectRatio.RATIO_4_3)
                    .setTargetRotation(targetRot)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                    .build()
                    .apply {
                        setAnalyzer(analysisExecutor) { proxy ->
                            processCameraFrame(proxy)
                        }
                    }

                val preferredSelector = when (currentCamera.lensFacing) {
                    CameraCharacteristics.LENS_FACING_FRONT -> CameraSelector.DEFAULT_FRONT_CAMERA
                    else -> CameraSelector.DEFAULT_BACK_CAMERA
                }
                val selector = when {
                    provider.hasCamera(preferredSelector) -> preferredSelector
                    provider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA) -> CameraSelector.DEFAULT_BACK_CAMERA
                    else -> CameraSelector.DEFAULT_FRONT_CAMERA
                }
                lastSelectedIsFront = (selector == CameraSelector.DEFAULT_FRONT_CAMERA)

                provider.unbindAll()
                boundPreview = preview
                boundAnalysis = analysis
                provider.bindToLifecycle(lifecycleOwner, selector, preview, analysis)
                cameraRunning = true
                fpsFrameCount = 0
                fpsWindowStart = SystemClock.uptimeMillis()
                if (aiReady) {
                    listener.onCameraStateChanged(true, currentCamera.label, null)
                }
            } catch (exc: Throwable) {
                cameraRunning = false
                listener.onCameraStateChanged(false, currentCamera.label, exc.message ?: "Camera start error")
            }
        }, ContextCompat.getMainExecutor(context))
    }

    fun stopCamera() {
        virtualHandEnabled = false
        virtualFuture?.cancel(false)
        virtualFuture = null
        latestVirtualBitmap = null
        cameraRunning = false
        boundPreview = null
        boundAnalysis = null
        try {
            cameraProvider?.unbindAll()
        } catch (_: Exception) {
        }
        wasPinching = false
        pinchClickSent = false
        lastPalmY = null
        listener.onCameraStateChanged(false, currentCamera.label, null)
    }

    fun close() {
        closedEngine = true
        stopCamera()
        virtualScheduler?.shutdownNow()
        virtualScheduler = null
        if (displayListenerRegistered) {
            try {
                displayManager?.unregisterDisplayListener(displayListener)
            } catch (_: Exception) {
            }
            displayListenerRegistered = false
        }
        synchronized(recognizerLock) {
            try {
                recognizer?.close()
            } catch (_: Exception) {
            }
            recognizer = null
        }
        analysisExecutor.shutdownNow()
    }

    private fun processCameraFrame(proxy: ImageProxy) {
        try {
            if (closedEngine || !cameraRunning || !aiEnabled) return
            val fpsCap = targetFps
            if (fpsCap > 0) {
                val now = SystemClock.uptimeMillis()
                val minIntervalMs = (1000L / fpsCap).coerceAtLeast(1L)
                if (now - lastFrameSubmittedAt < minIntervalMs) return
                lastFrameSubmittedAt = now
            }

            val raw = imageProxyToBitmap(proxy) ?: return
            // Physically rotate the bitmap upright and pass an isolated snapshot copy so
            // MediaPipe async inference never reads pixels being overwritten by the next frame.
            val upright = rotateBitmapUpright(raw, proxy.imageInfo.rotationDegrees)
            latestFrameWidth = upright.width
            latestFrameHeight = upright.height
            val snapshot = upright.copy(Bitmap.Config.ARGB_8888, false)
            val mpImage = BitmapImageBuilder(snapshot).build()
            val opts = ImageProcessingOptions.builder()
                .setRotationDegrees(0)
                .build()
            synchronized(recognizerLock) {
                if (closedEngine) return
                val rec = recognizer ?: if (ensureRecognizer()) recognizer else null
                if (rec == null) return
                val rawNow = SystemClock.uptimeMillis()
                val monoTs = if (rawNow <= lastLiveTimestampMs) lastLiveTimestampMs + 1L else rawNow
                lastLiveTimestampMs = monoTs
                rec.recognizeAsync(mpImage, opts, monoTs)
            }
        } catch (_: Throwable) {
        } finally {
            proxy.close()
        }
    }

    private fun rotateBitmapUpright(src: Bitmap, degrees: Int): Bitmap {
        val normDeg = ((degrees % 360) + 360) % 360
        if (normDeg == 0) return src
        val outW = if (normDeg == 90 || normDeg == 270) src.height else src.width
        val outH = if (normDeg == 90 || normDeg == 270) src.width else src.height
        val dst = rotatedScratchBitmap?.takeIf { it.width == outW && it.height == outH }
            ?: Bitmap.createBitmap(outW, outH, Bitmap.Config.ARGB_8888).also { rotatedScratchBitmap = it }
        val m = rotateMatrix
        m.reset()
        m.postTranslate(-src.width * 0.5f, -src.height * 0.5f)
        m.postRotate(normDeg.toFloat())
        m.postTranslate(outW * 0.5f, outH * 0.5f)
        Canvas(dst).drawBitmap(src, m, null)
        return dst
    }

    private fun imageProxyToBitmap(proxy: ImageProxy): Bitmap? {
        val plane = proxy.planes.firstOrNull() ?: return null
        val w = proxy.width
        val h = proxy.height
        val rowStride = plane.rowStride
        val pixelStride = plane.pixelStride
        if (w <= 0 || h <= 0 || pixelStride != 4) return null

        val bmp = reusableBitmap?.takeIf { it.width == w && it.height == h }
            ?: Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888).also { reusableBitmap = it }
        val buf = plane.buffer
        buf.rewind()
        val tightStride = w * 4
        if (rowStride == tightStride) {
            bmp.copyPixelsFromBuffer(buf)
        } else {
            val needed = tightStride * h
            if (rgbaScratch.size < needed) rgbaScratch = ByteArray(needed)
            for (row in 0 until h) {
                buf.position(row * rowStride)
                buf.get(rgbaScratch, row * tightStride, tightStride)
            }
            bmp.copyPixelsFromBuffer(ByteBuffer.wrap(rgbaScratch, 0, needed))
        }
        return bmp
    }

    private fun handleRecognizerResult(result: GestureRecognizerResult) {
        val now = SystemClock.uptimeMillis()
        fpsFrameCount += 1
        val elapsed = now - fpsWindowStart
        if (elapsed >= 800L) {
            currentFps = (fpsFrameCount * 1000f) / elapsed.coerceAtLeast(1L)
            fpsFrameCount = 0
            fpsWindowStart = now
        }
        val latencyMs = (now - result.timestampMs()).toInt().coerceIn(0, 999)

        val allHands = result.landmarks()
        val allCats = result.gestures()
        if (allHands.isEmpty()) {
            wasPinching = false
            pinchClickSent = false
            dragUnlocked = false
            hasPalmAnchor = false
            prevPinchRatio = Float.POSITIVE_INFINITY
            lastPalmY = null
            appSwitchHits = 0
            appSwitchAnchorX = null
            gestureVoteHistory.clear()
            stableGestureLabel = "UNKNOWN"
            listener.onGestureFrame(
                hands = emptyList(),
                primaryGesture = "UNKNOWN",
                actionLabel = if (aiEnabled) "Searching for hand…" else "AI Paused",
                cursorNormX = smoothCursorX,
                cursorNormY = smoothCursorY,
                isPinching = false,
                leftClickEvent = false,
                rightClickEvent = false,
                doubleClickEvent = false,
                dragEvent = null,
                scrollDeltaY = 0f,
                extraAction = null,
                aiLatencyMs = latencyMs,
                fps = currentFps,
                frameWidth = latestFrameWidth,
                frameHeight = latestFrameHeight,
            )
            return
        }

        val renderHands = mutableListOf<CameraOverlayView.HandRenderState>()
        var primaryGesture = "UNKNOWN"
        var primaryLabel = "Tracking"
        var isPinchingNow = false
        var leftClick = false
        var rightClick = false
        var doubleClick = false
        var dragEvent: FloatArray? = null
        var scrollY = 0f
        var extraAction: String? = null

        for (hIdx in allHands.indices) {
            val lms = allHands[hIdx]
            if (lms.size < 21) continue
            val canned = allCats.getOrNull(hIdx)?.firstOrNull()?.categoryName() ?: "None"
            val pts = lms.map { it.x() to it.y() }
            val (gesture, actionText, pinchRatio) = classifyGesture(lms, canned)
            if (hIdx == 0) {
                primaryGesture = gesture
                primaryLabel = actionText
                isPinchingNow = (gesture == "PINCH")

                val smoothed = applySmoothing(pts)
                // Palm-center anchor (0, 5, 9, 13, 17) matches Desktop so finger clicks/gestures never pull aim
                val palmXRaw = (smoothed[0].first + smoothed[5].first + smoothed[9].first + smoothed[13].first + smoothed[17].first) / 5f
                val palmYRaw = (smoothed[0].second + smoothed[5].second + smoothed[9].second + smoothed[13].second + smoothed[17].second) / 5f
                val mirror = isFrontCamera() && mirrorPreview
                val rawX = if (mirror) 1f - palmXRaw else palmXRaw
                val canMovePointing = (!isPinchingNow && (gesture == "POINTING" || gesture == "UNKNOWN"))
                val alpha = (1f - smoothing).coerceIn(0.26f, 0.90f)

                if (!hasPalmAnchor || (now - lastAnchorAt) > 1500L) {
                    lastAnchorPalmX = rawX
                    lastAnchorPalmY = palmYRaw
                    lastAnchorAt = now
                    hasPalmAnchor = true
                    targetCursorX = smoothCursorX
                    targetCursorY = smoothCursorY
                } else {
                    val dtSec = ((now - lastAnchorAt).coerceIn(12L, 180L)) / 1000f
                    val rawDx = rawX - lastAnchorPalmX
                    val rawDy = palmYRaw - lastAnchorPalmY
                    lastAnchorPalmX = rawX
                    lastAnchorPalmY = palmYRaw
                    lastAnchorAt = now

                    if (canMovePointing) {
                        val mag = hypot(rawDx, rawDy)
                        val deadzone = 0.0009f
                        if (mag > deadzone) {
                            val scale = (mag - deadzone) / mag
                            val effDx = rawDx * scale
                            val effDy = rawDy * scale
                            val speedNorm = hypot(effDx, effDy) / dtSec
                            var curve = when {
                                speedNorm <= 0.14f -> 0.72f + 0.28f * (speedNorm / 0.14f)
                                speedNorm <= 0.65f -> 1.0f + 0.28f * ((speedNorm - 0.14f) / 0.51f)
                                else -> (1.28f + 0.42f * ((speedNorm - 0.65f) / 0.70f).coerceAtMost(1.0f)).coerceAtMost(1.70f)
                            }
                            if (pinchRatio <= 0.56f && prevPinchRatio.isFinite() && pinchRatio < prevPinchRatio - 0.015f) {
                                curve *= 0.28f
                            }
                            targetCursorX = (targetCursorX + effDx * sensitivity * 1.85f * curve).coerceIn(0.008f, 0.992f)
                            targetCursorY = (targetCursorY + effDy * sensitivity * 1.95f * curve).coerceIn(0.008f, 0.992f)
                        }
                        smoothCursorX += (targetCursorX - smoothCursorX) * alpha
                        smoothCursorY += (targetCursorY - smoothCursorY) * alpha
                    } else if (!isPinchingNow) {
                        // Lock pointer rock-steady at resting spot during click/media/scroll/fist poses
                        targetCursorX = smoothCursorX
                        targetCursorY = smoothCursorY
                    }
                }
                prevPinchRatio = pinchRatio

                if (mouseEnabled) {
                    if (isPinchingNow) {
                        if (!wasPinching) {
                            wasPinching = true
                            pinchStartAt = now
                            pinchClickSent = false
                            dragUnlocked = false
                            grabOriginPalmX = rawX
                            grabOriginPalmY = palmYRaw
                            grabOriginCursorX = smoothCursorX
                            grabOriginCursorY = smoothCursorY
                            dragStartX = smoothCursorX
                            dragStartY = smoothCursorY
                        } else {
                            val dxPalm = rawX - grabOriginPalmX
                            val dyPalm = palmYRaw - grabOriginPalmY
                            val distPalm = hypot(dxPalm, dyPalm)
                            val dragDeadzone = 0.012f
                            if (!dragUnlocked && distPalm >= dragDeadzone) {
                                dragUnlocked = true
                                val effScale = (distPalm - dragDeadzone) / distPalm
                                grabOriginPalmX += dxPalm * (1f - effScale)
                                grabOriginPalmY += dyPalm * (1f - effScale)
                            }
                            if (dragUnlocked) {
                                val ddx = rawX - grabOriginPalmX
                                val ddy = palmYRaw - grabOriginPalmY
                                targetCursorX = (grabOriginCursorX + ddx * sensitivity * 1.45f).coerceIn(0.008f, 0.992f)
                                targetCursorY = (grabOriginCursorY + ddy * sensitivity * 1.55f).coerceIn(0.008f, 0.992f)
                                smoothCursorX += (targetCursorX - smoothCursorX) * alpha
                                smoothCursorY += (targetCursorY - smoothCursorY) * alpha
                            } else if (!pinchClickSent && (now - pinchStartAt) >= clickHoldMs) {
                                leftClick = true
                                pinchClickSent = true
                            }
                        }
                    } else if (wasPinching) {
                        val moved = hypot(smoothCursorX - dragStartX, smoothCursorY - dragStartY)
                        if (dragUnlocked && moved >= 0.025f && (now - pinchStartAt) >= clickHoldMs) {
                            dragEvent = floatArrayOf(dragStartX, dragStartY, smoothCursorX, smoothCursorY)
                        } else if (!pinchClickSent && (now - pinchStartAt) >= 60L) {
                            leftClick = true
                        }
                        wasPinching = false
                        pinchClickSent = false
                        dragUnlocked = false
                    }

                    if (gesture == "THUMB TAP" && (now - lastThumbTapAt) > 620L) {
                        leftClick = true
                        lastThumbTapAt = now
                    }
                    if (gesture == "THUMBS UP" && (now - lastThumbsUpAt) > 650L) {
                        leftClick = true
                        lastThumbsUpAt = now
                    }
                    if (gesture == "ROCK ON" && (now - lastDoubleClickAt) > 650L) {
                        doubleClick = true
                        lastDoubleClickAt = now
                    }
                    if (dwellEnabled && gesture == "POINTING" && !isPinchingNow) {
                        val moved = hypot(smoothCursorX - dwellAnchorX, smoothCursorY - dwellAnchorY)
                        if (moved > 0.022f || dwellStartedAt == 0L) {
                            dwellAnchorX = smoothCursorX
                            dwellAnchorY = smoothCursorY
                            dwellStartedAt = now
                            dwellFired = false
                        } else if (!dwellFired && (now - dwellStartedAt) >= 1100L) {
                            leftClick = true
                            dwellFired = true
                        }
                    } else {
                        dwellStartedAt = 0L
                        dwellFired = false
                    }
                } else {
                    wasPinching = false
                    pinchClickSent = false
                    dwellStartedAt = 0L
                    dwellFired = false
                }

                // Desktop 12-gesture action mappings
                if (gesture == "PEACE" && (now - lastRightClickAt) > 650L) {
                    rightClick = true
                    lastRightClickAt = now
                }
                if (gesture == "OPEN HAND") {
                    val palmY = palmYRaw
                    lastPalmY?.let { prev ->
                        val dy = (palmY - prev)
                        if (scrollMode == "page") {
                            if (abs(dy) > 0.004f) {
                                pageScrollAccum += dy
                                if (abs(pageScrollAccum) >= (0.055f / scrollSpeed) && (now - lastPageScrollAt) >= 480L) {
                                    scrollY = if (pageScrollAccum > 0f) 460f else -460f
                                    pageScrollAccum = 0f
                                    lastPageScrollAt = now
                                }
                            }
                        } else if (abs(dy) > 0.011f) {
                            scrollY = dy * scrollSpeed * 1250f
                        }
                    }
                    lastPalmY = palmY
                } else {
                    lastPalmY = null
                    pageScrollAccum = 0f
                }

                if (gesture == "APP SWITCH" && !isPinchingNow) {
                    appSwitchHits += 1
                    if (appSwitchHits >= 2) {
                        if (appSwitchAnchorX == null) {
                            appSwitchAnchorX = rawX
                        } else {
                            val dx = rawX - appSwitchAnchorX!!
                            if (abs(dx) >= 0.068f && (now - lastAppSwitchAt) >= 450L) {
                                extraAction = if (dx > 0f) "APP_SWITCH_NEXT" else "APP_SWITCH_PREV"
                                appSwitchAnchorX = rawX
                                lastAppSwitchAt = now
                            }
                        }
                    }
                } else {
                    appSwitchHits = 0
                    appSwitchAnchorX = null
                }

                if (extraAction == null && (now - lastExtraActionAt) > 750L) {
                    when (gesture) {
                        "THREE FINGERS" -> {
                            extraAction = "MIDDLE_CLICK"
                            lastExtraActionAt = now
                        }
                        "SHAKA" -> {
                            extraAction = "MEDIA_PLAY_PAUSE"
                            lastExtraActionAt = now + 250L
                        }
                        "OK SIGN" -> {
                            extraAction = "MUTE_AUDIO"
                            lastExtraActionAt = now + 250L
                        }
                    }
                }
            }
            renderHands.add(
                CameraOverlayView.HandRenderState(
                    points = if (hIdx == 0 && smoothedLandmarks != null) smoothedLandmarks!! else pts,
                    gesture = gesture,
                    actionLabel = actionText,
                    isPinching = pinchRatio < 0.23f,
                )
            )
        }

        listener.onGestureFrame(
            hands = renderHands,
            primaryGesture = primaryGesture,
            actionLabel = primaryLabel,
            cursorNormX = smoothCursorX,
            cursorNormY = smoothCursorY,
            isPinching = isPinchingNow,
            leftClickEvent = leftClick,
            rightClickEvent = rightClick,
            doubleClickEvent = doubleClick,
            dragEvent = dragEvent,
            scrollDeltaY = scrollY,
            extraAction = extraAction,
            aiLatencyMs = latencyMs,
            fps = currentFps,
            frameWidth = latestFrameWidth,
            frameHeight = latestFrameHeight,
        )
    }

    private fun applySmoothing(pts: List<Pair<Float, Float>>): List<Pair<Float, Float>> {
        val prev = smoothedLandmarks
        if (prev == null || prev.size != pts.size) {
            smoothedLandmarks = pts.toMutableList()
            return pts.toList()
        }
        val alpha = (1f - smoothing).coerceIn(0.18f, 0.92f)
        for (i in pts.indices) {
            val x = prev[i].first + (pts[i].first - prev[i].first) * alpha
            val y = prev[i].second + (pts[i].second - prev[i].second) * alpha
            prev[i] = x to y
        }
        return prev.toList()
    }

    private fun isFingerExtended3D(
        lms: List<NormalizedLandmark>,
        mcpIdx: Int,
        pipIdx: Int,
        dipIdx: Int,
        tipIdx: Int,
        minCos: Float = 0.28f,
        minTipFactor: Float = 1.04f,
    ): Boolean {
        val wrist = lms[0]
        val mcp = lms[mcpIdx]
        val pip = lms[pipIdx]
        val tip = lms[tipIdx]

        val v1x = pip.x() - mcp.x()
        val v1y = pip.y() - mcp.y()
        val v1z = pip.z() - mcp.z()
        val v2x = tip.x() - pip.x()
        val v2y = tip.y() - pip.y()
        val v2z = tip.z() - pip.z()
        val m1 = kotlin.math.sqrt(v1x * v1x + v1y * v1y + v1z * v1z).coerceAtLeast(1e-5f)
        val m2 = kotlin.math.sqrt(v2x * v2x + v2y * v2y + v2z * v2z).coerceAtLeast(1e-5f)
        val cosStraight = (v1x * v2x + v1y * v2y + v1z * v2z) / (m1 * m2)

        val dTip = kotlin.math.sqrt(
            (tip.x() - wrist.x()) * (tip.x() - wrist.x()) +
                (tip.y() - wrist.y()) * (tip.y() - wrist.y()) +
                (tip.z() - wrist.z()) * (tip.z() - wrist.z())
        )
        val dPip = kotlin.math.sqrt(
            (pip.x() - wrist.x()) * (pip.x() - wrist.x()) +
                (pip.y() - wrist.y()) * (pip.y() - wrist.y()) +
                (pip.z() - wrist.z()) * (pip.z() - wrist.z())
        )
        return dTip > dPip * minTipFactor && cosStraight > minCos
    }

    private fun pointSegDist2D(
        px: Float, py: Float,
        ax: Float, ay: Float,
        bx: Float, by: Float,
    ): Pair<Float, Float> {
        val sx = bx - ax
        val sy = by - ay
        val lenSq = sx * sx + sy * sy
        if (lenSq < 1e-8f) return hypot(px - ax, py - ay) to 0f
        val t = (((px - ax) * sx + (py - ay) * sy) / lenSq).coerceIn(0f, 1f)
        return hypot(px - (ax + t * sx), py - (ay + t * sy)) to t
    }

    private fun stabilizeGesture(rawGesture: String): String {
        gestureVoteHistory.addLast(rawGesture)
        while (gestureVoteHistory.size > 4) gestureVoteHistory.removeFirst()
        if (rawGesture == "POINTING" || rawGesture == "PINCH" || rawGesture == "THUMB TAP" || rawGesture == "APP SWITCH") {
            stableGestureLabel = rawGesture
            return rawGesture
        }
        val counts = HashMap<String, Int>()
        for (g in gestureVoteHistory) {
            counts[g] = (counts[g] ?: 0) + 1
        }
        val best = counts.maxByOrNull { it.value }
        if (best != null && best.value >= 2) {
            stableGestureLabel = best.key
        }
        return if (stableGestureLabel != "UNKNOWN") stableGestureLabel else rawGesture
    }

    private fun classifyGesture(
        lms: List<NormalizedLandmark>,
        cannedName: String,
    ): Triple<String, String, Float> {
        val indexUp = isFingerExtended3D(lms, 5, 6, 7, 8, minCos = 0.24f, minTipFactor = 1.03f)
        val middleUp = isFingerExtended3D(lms, 9, 10, 11, 12, minCos = 0.38f, minTipFactor = 1.08f)
        val ringUp = isFingerExtended3D(lms, 13, 14, 15, 16, minCos = 0.38f, minTipFactor = 1.08f)
        val pinkyUp = isFingerExtended3D(lms, 17, 18, 19, 20, minCos = 0.36f, minTipFactor = 1.07f)
        val palmWidth3d = kotlin.math.sqrt(
            (lms[5].x() - lms[17].x()) * (lms[5].x() - lms[17].x()) +
                (lms[5].y() - lms[17].y()) * (lms[5].y() - lms[17].y()) +
                (lms[5].z() - lms[17].z()) * (lms[5].z() - lms[17].z())
        ).coerceAtLeast(0.05f)
        val thumbIndexDist = kotlin.math.sqrt(
            (lms[4].x() - lms[8].x()) * (lms[4].x() - lms[8].x()) +
                (lms[4].y() - lms[8].y()) * (lms[4].y() - lms[8].y()) +
                (lms[4].z() - lms[8].z()) * (lms[4].z() - lms[8].z())
        )
        val thumbIndexPipDist = hypot(lms[4].x() - lms[6].x(), lms[4].y() - lms[6].y())
        val palmScale = hypot(lms[0].x() - lms[9].x(), lms[0].y() - lms[9].y()).coerceAtLeast(0.08f)
        val palm2d = hypot(lms[5].x() - lms[17].x(), lms[5].y() - lms[17].y()).coerceAtLeast(0.04f)
        val normPinch = thumbIndexDist / (palmWidth3d * 2.25f)
        val (segDist, segT) = pointSegDist2D(
            lms[4].x(), lms[4].y(),
            lms[6].x(), lms[6].y(),
            lms[8].x(), lms[8].y(),
        )
        val closerShaft = hypot(lms[4].x() - lms[7].x(), lms[4].y() - lms[7].y()) <=
            hypot(lms[4].x() - lms[9].x(), lms[4].y() - lms[9].y()) * 1.15f
        val thumbOnShaft = indexUp && (
            (segDist / palm2d <= 0.34f && segT >= 0.12f && segT <= 0.88f && closerShaft) ||
                thumbIndexPipDist < palmScale * 0.44f
            )
        val thumbOut = hypot(lms[4].x() - lms[17].x(), lms[4].y() - lms[17].y()) > palmWidth3d * 0.95f &&
            hypot(lms[4].x() - lms[5].x(), lms[4].y() - lms[5].y()) > palmWidth3d * 0.46f
        val countUp = listOf(indexUp, middleUp, ringUp, pinkyUp).count { it }

        val actionLabels = mapOf(
            "OK SIGN" to "Mute Audio",
            "PINCH" to "Drag / Tip Click",
            "APP SWITCH" to "Switch Apps (L/R)",
            "OPEN HAND" to "1-Slide / Scroll",
            "THREE FINGERS" to "Middle Click",
            "PEACE" to "Right Click (V)",
            "ROCK ON" to "Double Click",
            "SHAKA" to "Play / Pause",
            "THUMB TAP" to "Left Click (Tap 1st)",
            "POINTING" to "Aim (Palm Anchor)",
            "THUMBS UP" to "Left Click (Alt)",
            "CLOSED FIST" to "Lock Cursor",
            "UNKNOWN" to "Form Clear Gesture",
        )

        var raw = "UNKNOWN"
        // Exact Desktop 12-gesture classification (orientation-invariant 3D joint geometry)
        if (normPinch < 0.24f && middleUp && ringUp && pinkyUp) {
            raw = "OK SIGN"
        } else if (normPinch < 0.23f && !middleUp && !ringUp && !pinkyUp && !thumbOnShaft) {
            raw = "PINCH"
        } else if (indexUp && middleUp && ringUp && pinkyUp && thumbOut) {
            val thumbBladeUp = lms[4].y() <= lms[2].y() - 0.035f && lms[4].y() <= lms[5].y() - 0.035f
            val knuckleDy = lms[17].y() - lms[5].y()
            val knuckleDx = abs(lms[17].x() - lms[5].x())
            val knucklesVertical = knuckleDy >= maxOf(0.045f, knuckleDx * 1.12f)
            raw = if (thumbBladeUp && knucklesVertical) "APP SWITCH" else "OPEN HAND"
        } else if (indexUp && middleUp && ringUp && pinkyUp) {
            raw = "OPEN HAND"
        } else if (indexUp && middleUp && ringUp && !pinkyUp) {
            raw = "THREE FINGERS"
        } else if (indexUp && middleUp && !ringUp && !pinkyUp) {
            raw = "PEACE"
        } else if (indexUp && !middleUp && !ringUp && pinkyUp) {
            raw = "ROCK ON"
        } else if (!indexUp && !middleUp && !ringUp && pinkyUp && thumbOut) {
            raw = "SHAKA"
        } else if (indexUp && !middleUp && !ringUp && !pinkyUp && thumbOnShaft) {
            raw = "THUMB TAP"
        } else if (indexUp && !middleUp && !ringUp && !pinkyUp) {
            raw = "POINTING"
        } else if (countUp == 0 && thumbOut && lms[4].y() < lms[3].y() - 0.030f && lms[4].y() < lms[5].y() - 0.015f) {
            raw = "THUMBS UP"
        } else {
            val mappedCanned = when (cannedName) {
                "Closed_Fist" -> "CLOSED FIST"
                "Open_Palm" -> "OPEN HAND"
                "Pointing_Up" -> "POINTING"
                "Thumb_Up" -> "THUMBS UP"
                "Victory" -> "PEACE"
                "ILoveYou" -> "ROCK ON"
                else -> null
            }
            if (mappedCanned != null) {
                raw = mappedCanned
            } else if (countUp == 0) {
                raw = "CLOSED FIST"
            }
        }

        val finalGesture = stabilizeGesture(raw)
        return Triple(finalGesture, actionLabels[finalGesture] ?: "Form Clear Gesture", normPinch)
    }
}
