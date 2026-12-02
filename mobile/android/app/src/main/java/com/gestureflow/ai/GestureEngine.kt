package com.gestureflow.ai

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.os.SystemClock
import android.view.Surface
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
            scrollDeltaY: Float,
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

    private var cameraProvider: ProcessCameraProvider? = null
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
    private var lastRightClickAt: Long = 0L
    private var lastDoubleClickAt: Long = 0L
    private var lastPalmY: Float? = null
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

    fun startCamera(lifecycleOwner: LifecycleOwner, previewView: PreviewView) {
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            try {
                val provider = future.get()
                cameraProvider = provider
                if (aiEnabled) {
                    ensureRecognizer()
                }
                @Suppress("DEPRECATION")
                val targetRot = previewView.display?.rotation ?: Surface.ROTATION_0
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
                scrollDeltaY = 0f,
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
        var scrollY = 0f

        for (hIdx in allHands.indices) {
            val lms = allHands[hIdx]
            if (lms.size < 21) continue
            val canned = allCats.getOrNull(hIdx)?.firstOrNull()?.categoryName() ?: "None"
            val pts = lms.map { it.x() to it.y() }
            val (gesture, actionText, pinchRatio) = classifyGesture(lms, canned)
            if (hIdx == 0) {
                primaryGesture = gesture
                primaryLabel = actionText
                isPinchingNow = (gesture == "PINCH" || pinchRatio < 0.052f)

                val smoothed = applySmoothing(pts)
                val tipXRaw = smoothed[8].first
                val tipYRaw = smoothed[8].second
                val mirror = lastSelectedIsFront && mirrorPreview
                val rawX = if (mirror) 1f - tipXRaw else tipXRaw
                val mappedX = (0.5f + (rawX - 0.5f) * sensitivity).coerceIn(0.02f, 0.98f)
                val mappedY = (0.5f + (tipYRaw - 0.5f) * sensitivity).coerceIn(0.02f, 0.98f)
                val alpha = (1f - smoothing).coerceIn(0.12f, 0.90f)
                smoothCursorX += (mappedX - smoothCursorX) * alpha
                smoothCursorY += (mappedY - smoothCursorY) * alpha

                if (mouseEnabled) {
                    if (isPinchingNow) {
                        if (!wasPinching) {
                            wasPinching = true
                            pinchStartAt = now
                            pinchClickSent = false
                        } else if (!pinchClickSent && (now - pinchStartAt) >= clickHoldMs) {
                            leftClick = true
                            pinchClickSent = true
                        }
                    } else {
                        wasPinching = false
                        pinchClickSent = false
                    }

                    if ((gesture == "TWO_FINGER" || gesture == "PEACE") && (now - lastRightClickAt) > 550L) {
                        rightClick = true
                        lastRightClickAt = now
                    }
                    if (gesture == "OK_SIGN" && (now - lastDoubleClickAt) > 650L) {
                        doubleClick = true
                        lastDoubleClickAt = now
                    }
                    if (gesture == "OPEN_PALM" || gesture == "FIVE") {
                        val palmY = smoothed[9].second
                        lastPalmY?.let { prev ->
                            val dy = (palmY - prev)
                            if (abs(dy) > 0.012f) {
                                scrollY = dy * scrollSpeed * 1200f
                            }
                        }
                        lastPalmY = palmY
                    } else {
                        lastPalmY = null
                    }
                } else {
                    lastPalmY = null
                    wasPinching = false
                }
            }
            renderHands.add(
                CameraOverlayView.HandRenderState(
                    points = if (hIdx == 0 && smoothedLandmarks != null) smoothedLandmarks!! else pts,
                    gesture = gesture,
                    actionLabel = actionText,
                    isPinching = pinchRatio < 0.052f,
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
            scrollDeltaY = scrollY,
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
        val palmScale = hypot(lms[0].x() - lms[9].x(), lms[0].y() - lms[9].y()).coerceAtLeast(0.08f)
        val normPinch = thumbIndexDist / (palmScale * 2.2f)

        if (normPinch < 0.22f && middleUp && ringUp && pinkyUp) {
            return Triple("OK_SIGN", "Double Click / Open", normPinch)
        }
        if (normPinch < 0.23f && !ringUp) {
            return Triple("PINCH", "Left Click & Drag", normPinch)
        }
        val mappedCanned = when (cannedName) {
            "Closed_Fist" -> "FIST" to "Pause Tracking"
            "Open_Palm" -> "OPEN_PALM" to "Scroll Page"
            "Pointing_Up" -> "INDEX_POINT" to "Move Cursor"
            "Thumb_Up" -> "THUMBS_UP" to "Approve / Volume +"
            "Thumb_Down" -> "THUMBS_DOWN" to "Back / Volume -"
            "Victory" -> "TWO_FINGER" to "Right Click / Back"
            "ILoveYou" -> "ROCK" to "Play / Pause"
            else -> null
        }
        if (mappedCanned != null) {
            return Triple(mappedCanned.first, mappedCanned.second, normPinch)
        }

        val countUp = listOf(indexUp, middleUp, ringUp, pinkyUp).count { it }
        return when {
            indexUp && !middleUp && !ringUp && !pinkyUp -> Triple("INDEX_POINT", "Move Cursor", normPinch)
            indexUp && middleUp && !ringUp && !pinkyUp -> Triple("TWO_FINGER", "Right Click / Back", normPinch)
            indexUp && middleUp && ringUp && !pinkyUp -> Triple("THREE", "Swipe / Backspace", normPinch)
            indexUp && middleUp && ringUp && pinkyUp -> Triple("OPEN_PALM", "Scroll Page", normPinch)
            countUp == 0 && lms[4].y() < lms[3].y() -> Triple("THUMBS_UP", "Approve / Volume +", normPinch)
            countUp == 0 -> Triple("FIST", "Pause Tracking", normPinch)
            !indexUp && !middleUp && !ringUp && pinkyUp -> Triple("CALL_ME", "Switch App", normPinch)
            else -> Triple("FIVE", "Open Hand", normPinch)
        }
    }
}
