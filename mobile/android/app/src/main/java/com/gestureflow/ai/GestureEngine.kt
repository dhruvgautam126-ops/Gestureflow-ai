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
import com.google.mediapipe.tasks.vision.core.ImageProcessingOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizerResult
import java.nio.ByteBuffer
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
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
    private val analysisExecutor: ExecutorService = Executors.newSingleThreadExecutor()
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
    private var wasPinching: Boolean = false
    private var pinchStartAt: Long = 0L
    private var pinchClickSent: Boolean = false
    private var dragStartX: Float = 0.5f
    private var dragStartY: Float = 0.5f
    private var lastRightClickAt: Long = 0L
    private var lastDoubleClickAt: Long = 0L
    private var lastThumbTapAt: Long = 0L
    private var lastExtraActionAt: Long = 0L
    private var lastPalmY: Float? = null
    private var pageScrollAccum: Float = 0f
    private var lastPageScrollAt: Long = 0L
    private var dwellAnchorX: Float = 0.5f
    private var dwellAnchorY: Float = 0.5f
    private var dwellStartedAt: Long = 0L
    private var dwellFired: Boolean = false
    private var smoothedLandmarks: MutableList<Pair<Float, Float>>? = null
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
        } catch (_: Exception) {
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

    fun isCameraRunning(): Boolean = cameraRunning
    fun isFrontCamera(): Boolean = lastSelectedIsFront
    fun currentCameraLabel(): String = currentCamera.label

    private fun ensureRecognizer(): Boolean {
        if (recognizer != null) return true
        return try {
            val baseOptions = BaseOptions.builder()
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
        } catch (exc: Exception) {
            listener.onCameraStateChanged(cameraRunning, currentCamera.label, "AI model load failed: ${exc.message}")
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
                if (aiEnabled) {
                    ensureRecognizer()
                }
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

                val selector = when (currentCamera.lensFacing) {
                    CameraCharacteristics.LENS_FACING_FRONT -> CameraSelector.DEFAULT_FRONT_CAMERA
                    else -> CameraSelector.DEFAULT_BACK_CAMERA
                }
                lastSelectedIsFront = (currentCamera.lensFacing == CameraCharacteristics.LENS_FACING_FRONT)

                provider.unbindAll()
                boundPreview = preview
                boundAnalysis = analysis
                provider.bindToLifecycle(lifecycleOwner, selector, preview, analysis)
                cameraRunning = true
                fpsFrameCount = 0
                fpsWindowStart = SystemClock.uptimeMillis()
                listener.onCameraStateChanged(true, currentCamera.label, null)
            } catch (exc: Exception) {
                cameraRunning = false
                listener.onCameraStateChanged(false, currentCamera.label, exc.message ?: "Camera start error")
            }
        }, ContextCompat.getMainExecutor(context))
    }

    fun stopCamera() {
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
        stopCamera()
        if (displayListenerRegistered) {
            try {
                displayManager?.unregisterDisplayListener(displayListener)
            } catch (_: Exception) {
            }
            displayListenerRegistered = false
        }
        try {
            recognizer?.close()
        } catch (_: Exception) {
        }
        recognizer = null
        analysisExecutor.shutdownNow()
    }

    private fun processCameraFrame(proxy: ImageProxy) {
        try {
            if (!cameraRunning || !aiEnabled) return
            val rec = recognizer ?: if (ensureRecognizer()) recognizer else null
            if (rec == null) return

            val raw = imageProxyToBitmap(proxy) ?: return
            // Physically rotate the bitmap upright before feeding MediaPipe so landmark coordinates
            // share the exact upright portrait/landscape coordinate frame as PreviewView.
            val upright = rotateBitmapUpright(raw, proxy.imageInfo.rotationDegrees)
            latestFrameWidth = upright.width
            latestFrameHeight = upright.height
            val mpImage = BitmapImageBuilder(upright).build()
            val opts = ImageProcessingOptions.builder()
                .setRotationDegrees(0)
                .build()
            rec.recognizeAsync(mpImage, opts, SystemClock.uptimeMillis())
        } catch (_: Exception) {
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
            lastPalmY = null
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
                val tipXRaw = smoothed[8].first
                val tipYRaw = smoothed[8].second
                val mirror = lastSelectedIsFront && mirrorPreview
                val rawX = if (mirror) 1f - tipXRaw else tipXRaw
                // Expand comfortable edge-to-edge full-screen reach outside camera crop
                val mappedX = (0.5f + (rawX - 0.5f) * (sensitivity * 1.45f)).coerceIn(0.008f, 0.992f)
                val mappedY = (0.5f + (tipYRaw - 0.45f) * (sensitivity * 1.55f)).coerceIn(0.008f, 0.992f)
                val alpha = (1f - smoothing).coerceIn(0.14f, 0.90f)
                if (gesture !in setOf("FIST", "OPEN_PALM", "FIVE", "THUMBS_UP", "THUMBS_DOWN", "ROCK", "CALL_ME")) {
                    smoothCursorX += (mappedX - smoothCursorX) * alpha
                    smoothCursorY += (mappedY - smoothCursorY) * alpha
                }

                if (mouseEnabled) {
                    if (isPinchingNow) {
                        if (!wasPinching) {
                            wasPinching = true
                            pinchStartAt = now
                            pinchClickSent = false
                            dragStartX = smoothCursorX
                            dragStartY = smoothCursorY
                        } else if (!pinchClickSent && (now - pinchStartAt) >= clickHoldMs) {
                            val moved = hypot(smoothCursorX - dragStartX, smoothCursorY - dragStartY)
                            if (moved < 0.035f) {
                                leftClick = true
                                pinchClickSent = true
                            }
                        }
                    } else if (wasPinching) {
                        val moved = hypot(smoothCursorX - dragStartX, smoothCursorY - dragStartY)
                        if (moved >= 0.045f && (now - pinchStartAt) >= clickHoldMs) {
                            dragEvent = floatArrayOf(dragStartX, dragStartY, smoothCursorX, smoothCursorY)
                        } else if (!pinchClickSent && (now - pinchStartAt) >= 70L) {
                            leftClick = true
                        }
                        wasPinching = false
                        pinchClickSent = false
                    }

                    if (gesture == "THUMB_TAP" && (now - lastThumbTapAt) > 620L) {
                        leftClick = true
                        lastThumbTapAt = now
                    }
                    if (gesture == "OK_SIGN" && (now - lastDoubleClickAt) > 650L) {
                        doubleClick = true
                        lastDoubleClickAt = now
                    }
                    if (dwellEnabled && gesture == "INDEX_POINT" && !isPinchingNow) {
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

                // Device & media gestures work seamlessly whenever AI detection is ON
                if ((gesture == "TWO_FINGER" || gesture == "PEACE") && (now - lastRightClickAt) > 650L) {
                    rightClick = true
                    lastRightClickAt = now
                }
                if (gesture == "OPEN_PALM" || gesture == "FIVE") {
                    val palmY = smoothed[9].second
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
                if ((now - lastExtraActionAt) > 750L) {
                    when (gesture) {
                        "THUMBS_UP" -> {
                            extraAction = "VOLUME_UP"
                            lastExtraActionAt = now
                        }
                        "THUMBS_DOWN" -> {
                            extraAction = "VOLUME_DOWN"
                            lastExtraActionAt = now
                        }
                        "ROCK" -> {
                            extraAction = "MEDIA_PLAY_PAUSE"
                            lastExtraActionAt = now + 250L
                        }
                        "THREE" -> {
                            extraAction = "SWIPE_PREV"
                            lastExtraActionAt = now
                        }
                        "FOUR" -> {
                            extraAction = "SWIPE_NEXT"
                            lastExtraActionAt = now
                        }
                        "CALL_ME" -> {
                            extraAction = "SWITCH_APP"
                            lastExtraActionAt = now + 350L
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
            return pts
        }
        val alpha = (1f - smoothing).coerceIn(0.18f, 0.92f)
        for (i in pts.indices) {
            val x = prev[i].first + (pts[i].first - prev[i].first) * alpha
            val y = prev[i].second + (pts[i].second - prev[i].second) * alpha
            prev[i] = x to y
        }
        return prev
    }

    private fun classifyGesture(
        lms: List<NormalizedLandmark>,
        cannedName: String,
    ): Triple<String, String, Float> {
        val indexUp = lms[8].y() < lms[6].y() - 0.02f
        val middleUp = lms[12].y() < lms[10].y() - 0.02f
        val ringUp = lms[16].y() < lms[14].y() - 0.02f
        val pinkyUp = lms[20].y() < lms[18].y() - 0.02f
        val thumbIndexDist = hypot(lms[4].x() - lms[8].x(), lms[4].y() - lms[8].y())
        val thumbIndexPipDist = hypot(lms[4].x() - lms[6].x(), lms[4].y() - lms[6].y())
        val palmScale = hypot(lms[0].x() - lms[9].x(), lms[0].y() - lms[9].y()).coerceAtLeast(0.08f)
        val normPinch = thumbIndexDist / (palmScale * 2.2f)
        val thumbTucked = hypot(lms[4].x() - lms[9].x(), lms[4].y() - lms[9].y()) < palmScale * 0.58f
        val countUp = listOf(indexUp, middleUp, ringUp, pinkyUp).count { it }

        // Check exact multi-finger & thumb geometries FIRST so generic canned labels never shadow THREE/FOUR/CALL_ME/ROCK/THUMB_TAP
        if (normPinch < 0.22f && middleUp && ringUp && pinkyUp) {
            return Triple("OK_SIGN", "Double Click / Open", normPinch)
        }
        if (normPinch < 0.23f && !ringUp) {
            return Triple("PINCH", "Left Click & Drag", normPinch)
        }
        if (indexUp && !middleUp && !ringUp && pinkyUp) {
            return Triple("ROCK", "Play / Pause Media", normPinch)
        }
        if (!indexUp && !middleUp && !ringUp && pinkyUp) {
            return Triple("CALL_ME", "Switch App", normPinch)
        }
        if (indexUp && middleUp && ringUp && !pinkyUp) {
            return Triple("THREE", "Swipe Prev / Back", normPinch)
        }
        if (indexUp && middleUp && ringUp && pinkyUp && thumbTucked) {
            return Triple("FOUR", "Swipe Next / Tab", normPinch)
        }
        if (indexUp && !middleUp && !ringUp && !pinkyUp && thumbIndexPipDist < palmScale * 0.45f) {
            return Triple("THUMB_TAP", "Left Click", normPinch)
        }
        if (countUp == 0 && lms[4].y() < lms[3].y() - 0.032f && lms[4].y() < lms[5].y() - 0.015f) {
            return Triple("THUMBS_UP", "Volume +", normPinch)
        }
        if (countUp == 0 && lms[4].y() > lms[3].y() + 0.032f && lms[4].y() > lms[5].y() + 0.015f) {
            return Triple("THUMBS_DOWN", "Volume -", normPinch)
        }

        val mappedCanned = when (cannedName) {
            "Closed_Fist" -> "FIST" to "Pause Cursor"
            "Open_Palm" -> "OPEN_PALM" to "Scroll Page"
            "Pointing_Up" -> "INDEX_POINT" to "Move Virtual Mouse"
            "Thumb_Up" -> "THUMBS_UP" to "Volume +"
            "Thumb_Down" -> "THUMBS_DOWN" to "Volume -"
            "Victory" -> "TWO_FINGER" to "Right Click / Back"
            "ILoveYou" -> "ROCK" to "Play / Pause Media"
            else -> null
        }
        if (mappedCanned != null) {
            return Triple(mappedCanned.first, mappedCanned.second, normPinch)
        }

        return when {
            indexUp && !middleUp && !ringUp && !pinkyUp -> Triple("INDEX_POINT", "Move Virtual Mouse", normPinch)
            indexUp && middleUp && !ringUp && !pinkyUp -> Triple("TWO_FINGER", "Right Click / Back", normPinch)
            indexUp && middleUp && ringUp && pinkyUp -> Triple("OPEN_PALM", "Scroll Page", normPinch)
            countUp == 0 -> Triple("FIST", "Pause Cursor", normPinch)
            else -> Triple("FIVE", "Open Hand Scroll", normPinch)
        }
    }
}
