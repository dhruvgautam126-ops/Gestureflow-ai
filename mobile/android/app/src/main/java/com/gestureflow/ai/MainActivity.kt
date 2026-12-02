package com.gestureflow.ai

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import org.json.JSONObject

/**
 * Fullscreen Android container for the GestureFlow AI web/mobile experience.
 * Exposes a JavaScript bridge so toggling "Allow Background Cursor & Service"
 * in Settings starts/stops [BackgroundCursorService], plus native Android
 * SpeechRecognizer voice command & OpenWhispr dictation forwarding.
 */
class MainActivity : Activity() {

    private lateinit var webView: WebView
    private var pendingWebPermission: PermissionRequest? = null
    private var speechRecognizer: SpeechRecognizer? = null
    private var voiceLoopActive: Boolean = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        webView = WebView(this).apply {
            setLayerType(View.LAYER_TYPE_HARDWARE, null)
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                mediaPlaybackRequiresUserGesture = false
                allowFileAccess = false
                mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
            }
            addJavascriptInterface(AndroidBridge(), "GestureFlowAndroid")
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(
                    view: WebView?,
                    request: WebResourceRequest?,
                ): Boolean {
                    val uri = request?.url ?: return false
                    val host = uri.host.orEmpty()
                    if (host == "dhruvgautam126-ops.github.io" || host == "localhost" || host == "127.0.0.1") {
                        return false
                    }
                    startActivity(Intent(Intent.ACTION_VIEW, uri))
                    return true
                }

                override fun onReceivedError(
                    view: WebView?,
                    request: WebResourceRequest?,
                    error: WebResourceError?,
                ) {
                    if (request?.isForMainFrame == true) {
                        val offlineHtml = """
                            <!doctype html><html><body style="margin:0;background:#070d18;color:#f8fafc;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;text-align:center;padding:24px;">
                            <div>
                              <h2 style="margin:0 0 10px;">GestureFlow AI</h2>
                              <p style="color:#94a3b8;font-size:14px;">Connect to Wi-Fi / internet on first launch to cache the GestureFlow AI mobile workspace.</p>
                              <button onclick="location.replace('$APP_URL')" style="margin-top:14px;padding:10px 18px;border-radius:999px;border:0;background:#ffffff;color:#070d18;font-weight:700;">Retry</button>
                            </div></body></html>
                        """.trimIndent()
                        view?.loadDataWithBaseURL(APP_URL, offlineHtml, "text/html", "UTF-8", null)
                    }
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest?) {
                    if (request == null) return
                    runOnUiThread {
                        if (hasMediaPermissions()) {
                            request.grant(request.resources)
                        } else {
                            pendingWebPermission?.deny()
                            pendingWebPermission = request
                            requestRuntimePermissions()
                        }
                    }
                }
            }
        }

        setContentView(webView)
        requestRuntimePermissions()

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        } else {
            webView.loadUrl(APP_URL)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    override fun onBackPressed() {
        if (this::webView.isInitialized && webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        stopNativeVoice()
        pendingWebPermission?.deny()
        pendingWebPermission = null
        if (this::webView.isInitialized) {
            webView.destroy()
        }
        super.onDestroy()
    }

    private fun startNativeVoice() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestRuntimePermissions()
            return
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            Toast.makeText(this, "Speech recognition service unavailable", Toast.LENGTH_SHORT).show()
            return
        }
        voiceLoopActive = true
        if (speechRecognizer == null) {
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this).apply {
                setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) {}
                    override fun onBeginningOfSpeech() {}
                    override fun onRmsChanged(rmsdB: Float) {}
                    override fun onBufferReceived(buffer: ByteArray?) {}
                    override fun onEndOfSpeech() {}
                    override fun onError(error: Int) {
                        if (voiceLoopActive && error != SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                            val delayMs = if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT) 600L else 350L
                            webView.postDelayed({ if (voiceLoopActive) beginListeningPass() }, delayMs)
                        }
                    }
                    override fun onResults(results: Bundle?) {
                        val list = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = list?.firstOrNull().orEmpty()
                        if (text.isNotBlank()) forwardTranscript(text, true)
                        if (voiceLoopActive) webView.postDelayed({ if (voiceLoopActive) beginListeningPass() }, 180L)
                    }
                    override fun onPartialResults(partialResults: Bundle?) {
                        val list = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val text = list?.firstOrNull().orEmpty()
                        if (text.isNotBlank()) forwardTranscript(text, false)
                    }
                    override fun onEvent(eventType: Int, params: Bundle?) {}
                })
            }
        }
        beginListeningPass()
    }

    private fun beginListeningPass() {
        if (!voiceLoopActive) return
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-US")
        }
        try {
            speechRecognizer?.startListening(intent)
        } catch (_: Throwable) {}
    }

    private fun stopNativeVoice() {
        voiceLoopActive = false
        try {
            speechRecognizer?.stopListening()
            speechRecognizer?.destroy()
        } catch (_: Throwable) {
        } finally {
            speechRecognizer = null
        }
    }

    private fun forwardTranscript(text: String, isFinal: Boolean) {
        if (!this::webView.isInitialized) return
        val quoted = JSONObject.quote(text)
        webView.post {
            webView.evaluateJavascript(
                "window.gestureFlowVoice && window.gestureFlowVoice.handleTranscript($quoted, $isFinal);",
                null,
            )
        }
    }

    private fun hasMediaPermissions(): Boolean {
        val cam = checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
        val mic = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        return cam && mic
    }

    private fun requestRuntimePermissions() {
        val needed = mutableListOf(
            Manifest.permission.CAMERA,
            Manifest.permission.RECORD_AUDIO,
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = needed.filter {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            requestPermissions(missing.toTypedArray(), REQUEST_PERMISSIONS_CODE)
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQUEST_PERMISSIONS_CODE) {
            val req = pendingWebPermission
            pendingWebPermission = null
            if (req != null) {
                if (hasMediaPermissions()) {
                    req.grant(req.resources)
                } else {
                    req.deny()
                }
            }
        }
    }

    inner class AndroidBridge {
        @JavascriptInterface
        fun setBackgroundEnabled(enabled: Boolean) {
            runOnUiThread {
                if (enabled) {
                    window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    BackgroundCursorService.start(applicationContext)
                    Toast.makeText(
                        this@MainActivity,
                        "GestureFlow background cursor started",
                        Toast.LENGTH_SHORT,
                    ).show()
                } else {
                    window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    BackgroundCursorService.stop(applicationContext)
                }
            }
        }

        @JavascriptInterface
        fun isBackgroundEnabled(): Boolean = BackgroundCursorService.isRunning

        @JavascriptInterface
        fun openExternalUrl(url: String) {
            runOnUiThread {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
            }
        }

        @JavascriptInterface
        fun startVoice() {
            runOnUiThread { startNativeVoice() }
        }

        @JavascriptInterface
        fun stopVoice() {
            runOnUiThread { stopNativeVoice() }
        }
    }

    companion object {
        private const val APP_URL = "https://dhruvgautam126-ops.github.io/Gestureflow-ai/"
        private const val REQUEST_PERMISSIONS_CODE = 2048
    }
}
