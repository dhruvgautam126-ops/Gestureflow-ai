package com.gestureflow.ai

import android.Manifest
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.database.Cursor
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.OpenableColumns
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.view.PreviewView
import java.io.File
import java.util.Locale

/**
 * Full Native Monochrome Liquid Glass GestureFlow AI Application for Android Phones & Tablets.
 * Uses GestureFlowRuntime shared controller across MainActivity, Floating Interactive Mini PiP,
 * Full-Screen Virtual Mouse Arrow Pointer, Desktop-Style Live Captions, All 12+ Hand Gestures,
 * Offline Vosk + Multilingual OpenWhispr, and LAN Air-Grab Share Drop.
 */
class MainActivity : AppCompatActivity(), GestureFlowRuntime.Client, LanAirGrabManager.Listener {

    private lateinit var gestureEngine: GestureEngine
    private lateinit var voiceManager: VoiceCommandManager
    private lateinit var airGrabManager: LanAirGrabManager

    private lateinit var previewView: PreviewView
    private lateinit var overlayView: CameraOverlayView
    private lateinit var appMouseCursor: VirtualMouseCursorView
    private lateinit var liveCaptionPill: TextView
    private lateinit var cameraSpinner: Spinner
    private lateinit var noticeText: TextView
    private lateinit var voiceChip: TextView
    private lateinit var camBtn: Button
    private lateinit var aiBtn: Button
    private lateinit var mouseBtn: Button
    private lateinit var mirrorBtn: Button
    private lateinit var voiceToggleBtn: Button
    private lateinit var bgToggleBtn: Button
    private lateinit var startAllBtn: Button
    private lateinit var wisprMainBtn: Button
    private lateinit var fpsOptionBtn: Button
    private lateinit var camSwitchBtn: Button
    private lateinit var quickCamPill: Button
    private lateinit var quickAiPill: Button
    private lateinit var quickMousePill: Button
    private lateinit var quickFpsPill: Button
    private lateinit var headerVoiceChip: TextView
    private lateinit var settingsBtn: ImageButton
    private lateinit var settingsOverlay: FrameLayout
    private var mainScrollView: ScrollView? = null
    private var settingsOpen: Boolean = false
    private var lastFpsLabelUpdateAt: Long = 0L

    // OpenWhispr HUD widgets
    private lateinit var wisprCard: LinearLayout
    private lateinit var wisprLiveText: TextView
    private lateinit var wisprWaveformBar: View
    private lateinit var wisprInputBox: EditText
    private lateinit var wisprLangSearchEdit: EditText
    private lateinit var wisprLangActiveLabel: TextView
    private lateinit var wisprLangCountLabel: TextView
    private lateinit var wisprLangGrid: LinearLayout
    private lateinit var wisprLangEmptyLabel: TextView
    private val wisprLangButtons = LinkedHashMap<String, Button>()

    // Tabs & Detail Panels
    private val tabPanels = LinkedHashMap<String, View>()
    private val tabButtons = LinkedHashMap<String, Button>()
    private var activeTabKey: String = "tune"
    private var isFullscreenMode: Boolean = false
    private var rightColumnCard: View? = null

    // Specs labels
    private var specsStatusLabel: TextView? = null
    private var accessStatusBtn: Button? = null
    private var overlayStatusBtn: Button? = null
    private var virtualHandBtn: Button? = null

    // Share Drop UI widgets
    private var shareStartBtn: Button? = null
    private var shareInfoLabel: TextView? = null
    private var sharePeersContainer: LinearLayout? = null
    private var shareHostEdit: EditText? = null
    private var sharePortEdit: EditText? = null
    private var shareCodeEdit: EditText? = null
    private var shareLogLabel: TextView? = null
    private var bridgeBtn: Button? = null

    private var cameraChoices: List<GestureEngine.CameraChoice> = emptyList()
    private var suppressSpinnerEvent: Boolean = false
    private var latestLatencyMs: Int = 0
    private var latestFps: Float = 0f
    private var currentVoiceStatus: String = "Initializing Voice…"
    private var lastIsTabletWide: Boolean = false
    private val mainHandler = Handler(Looper.getMainLooper())

    private val prefs by lazy { getSharedPreferences("gestureflow_prefs", Context.MODE_PRIVATE) }

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        val camOk = grants[Manifest.permission.CAMERA] == true || hasPerm(Manifest.permission.CAMERA)
        val micOk = grants[Manifest.permission.RECORD_AUDIO] == true || hasPerm(Manifest.permission.RECORD_AUDIO)
        if (micOk) {
            voiceManager.start()
        }
        if (camOk && pendingStartAllAfterPerm) {
            pendingStartAllAfterPerm = false
            refreshCameraSpinner()
            startAllThree()
        } else if (camOk) {
            refreshCameraSpinner()
        }
    }

    private val filePickerLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            sendPickedFile(uri)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        GestureFlowRuntime.installCrashRecorder(this)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        val (ge, vm) = GestureFlowRuntime.ensureInitialized(this)
        gestureEngine = ge
        voiceManager = vm
        airGrabManager = LanAirGrabManager(this, this)
        GestureFlowRuntime.registerClient(this)

        setContentView(buildRootWorkspace())
        lastIsTabletWide = resources.configuration.screenWidthDp >= 680
        refreshCameraSpinner()
        selectTab("tune")
        updateButtonStates()
        requestNeededPermissions(startSessionAfterGrant = false)

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (::settingsOverlay.isInitialized && settingsOverlay.visibility == View.VISIBLE) {
                    closeSettingsModal()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        gestureEngine.updateTargetRotation()
        val nowWide = newConfig.screenWidthDp >= 680
        if (nowWide != lastIsTabletWide) {
            lastIsTabletWide = nowWide
            val prevTab = activeTabKey
            val wasSettingsOpen = settingsOpen
            setContentView(buildRootWorkspace())
            refreshCameraSpinner()
            selectTab(prevTab)
            if (wasSettingsOpen) openSettingsModal()
            updateButtonStates()
            updateSpecsAndBadges()
            if (hasPerm(Manifest.permission.CAMERA) && gestureEngine.isCameraRunning()) {
                gestureEngine.startCamera(this, previewView)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra("arise", false)) {
            GestureFlowRuntime.miniModeActive = false
            setNotice("GestureFlow AI Arisen.")
        }
        val tabReq = intent.getStringExtra("openTab")
        if (!tabReq.isNullOrBlank()) {
            openSettingsModal()
            selectTab(tabReq)
        }
        if (intent.getBooleanExtra("openGuide", false)) {
            showDisplayGuideDialog()
        }
    }

    override fun onResume() {
        super.onResume()
        isForegroundActive = true
        GestureFlowRuntime.miniModeActive = false
        if (BackgroundCursorService.isRunning) {
            BackgroundCursorService.start(this, showMini = false)
        }
        updateSpecsAndBadges()
        if (hasPerm(Manifest.permission.CAMERA) &&
            (gestureEngine.isCameraRunning() || GestureFlowRuntime.resumeCameraOnForeground)
        ) {
            GestureFlowRuntime.resumeCameraOnForeground = false
            gestureEngine.startCamera(this, previewView)
        }
        if (hasPerm(Manifest.permission.RECORD_AUDIO) && voiceManager.voiceEnabled) {
            voiceManager.start()
        }
    }

    override fun onPause() {
        isForegroundActive = false
        if (::appMouseCursor.isInitialized) {
            appMouseCursor.updatePointer(0.5f, 0.5f, false, false)
        }
        super.onPause()
    }

    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations && !GestureFlowRuntime.miniModeActive && !GestureFlowRuntime.allowBackgroundCamera) {
            GestureFlowRuntime.lockCameraForBackground()
        }
    }

    override fun onDestroy() {
        GestureFlowRuntime.unregisterClient(this)
        airGrabManager.stopReceiver()
        if (!BackgroundCursorService.isRunning && isFinishing) {
            voiceManager.stop()
            gestureEngine.close()
        }
        super.onDestroy()
    }

    private fun hasPerm(perm: String): Boolean =
        checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED

    private var pendingStartAllAfterPerm: Boolean = false

    private fun requestNeededPermissions(startSessionAfterGrant: Boolean = false) {
        pendingStartAllAfterPerm = startSessionAfterGrant
        val needed = mutableListOf<String>()
        if (!hasPerm(Manifest.permission.CAMERA)) needed.add(Manifest.permission.CAMERA)
        if (!hasPerm(Manifest.permission.RECORD_AUDIO)) needed.add(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33 && !hasPerm("android.permission.POST_NOTIFICATIONS")) {
            needed.add("android.permission.POST_NOTIFICATIONS")
        }
        if (needed.isNotEmpty()) {
            permissionLauncher.launch(needed.toTypedArray())
        } else {
            voiceManager.start()
            if (startSessionAfterGrant) {
                startAllThree()
            }
        }
    }

    private fun dp(v: Float): Int = MonochromeTheme.dp(this, v)

    private fun buildRootWorkspace(): View {
        val rootFrame = FrameLayout(this).apply {
            setBackgroundColor(MonochromeTheme.BG_OBSIDIAN)
        }

        // Main screen: ONLY Header (Title + Top-Right Settings Icon), Camera Preview, and 3 Core Controls (Start, FPS, Camera Switch)
        val outer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(MonochromeTheme.BG_OBSIDIAN)
            setPadding(dp(12f), dp(8f), dp(12f), dp(18f))
        }

        outer.addView(buildHeaderBar(), LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        outer.addView(buildVisionAndControlColumn(), LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        rootFrame.addView(outer, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ))

        // Settings overlay holds all other options, Voice/OpenWhispr, Tune, Gestures, Share Drop, Specs & Expo
        settingsOverlay = buildSettingsOverlay()
        settingsOverlay.visibility = View.GONE
        rootFrame.addView(settingsOverlay, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ))

        // Full-window Virtual Mouse Arrow Overlay (moves freely outside video over entire app)
        appMouseCursor = VirtualMouseCursorView(this).apply {
            visibility = View.GONE
            elevation = MonochromeTheme.dpF(this@MainActivity, 24f)
        }
        rootFrame.addView(appMouseCursor, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ))

        return rootFrame
    }

    private fun buildHeaderBar(): View {
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14f), dp(10f), dp(12f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        header.addView(TextView(this).apply {
            text = "GestureFlow AI · v2.0.36"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 17f
            paint.isFakeBoldText = true
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        headerVoiceChip = TextView(this).apply {
            text = "● Voice"
            setTextColor(MonochromeTheme.EMERALD)
            textSize = 11f
            paint.isFakeBoldText = true
            setPadding(dp(10f), dp(5f), dp(10f), dp(5f))
            background = MonochromeTheme.pillDrawable(this@MainActivity, fillColor = MonochromeTheme.BG_CARD_ALT)
            setOnClickListener {
                val next = !voiceManager.voiceEnabled
                voiceManager.setVoiceWakeEnabled(next)
                setNotice(if (next) "Offline Voice Wake ON" else "Offline Voice Wake Paused")
                updateButtonStates()
            }
        }
        header.addView(headerVoiceChip, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { rightMargin = dp(8f) })

        settingsBtn = ImageButton(this).apply {
            contentDescription = "Settings"
            setImageDrawable(MonochromeTheme.settingsGearDrawable(this@MainActivity, MonochromeTheme.INK_PRIMARY, 20f))
            scaleType = ImageView.ScaleType.CENTER
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setPadding(dp(8f), dp(8f), dp(8f), dp(8f))
            setOnClickListener { openSettingsModal() }
        }
        header.addView(settingsBtn, LinearLayout.LayoutParams(dp(40f), dp(40f)))

        return header
    }

    private fun buildVisionAndControlColumn(): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10f), dp(10f), dp(10f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        // Camera Preview + Skeleton Overlay
        val previewBox = FrameLayout(this).apply {
            background = MonochromeTheme.glassCardDrawable(
                this@MainActivity,
                bgColor = 0xFF04070D.toInt(),
                radiusDp = 16f,
            )
            clipToOutline = true
        }
        previewView = PreviewView(this).apply {
            implementationMode = PreviewView.ImplementationMode.COMPATIBLE
            scaleType = PreviewView.ScaleType.FILL_CENTER
        }
        overlayView = CameraOverlayView(this)
        previewBox.addView(previewView, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        previewBox.addView(overlayView, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))

        card.addView(previewBox, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ).apply {
            bottomMargin = dp(8f)
        })

        // Subsystem Quick Controls Strip (Cam | AI | Mouse | FPS) — individually toggleable + live status
        val quickStrip = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        quickCamPill = makePillButton("Cam OFF") { toggleCamera(!gestureEngine.isCameraRunning()) }.apply {
            textSize = 11f
            setPadding(dp(4f), dp(2f), dp(4f), dp(2f))
        }
        quickAiPill = makePillButton("AI ON") { toggleAi(!gestureEngine.aiEnabled) }.apply {
            textSize = 11f
            setPadding(dp(4f), dp(2f), dp(4f), dp(2f))
        }
        quickMousePill = makePillButton("Mouse OFF") { toggleMouse(!gestureEngine.mouseEnabled) }.apply {
            textSize = 11f
            setPadding(dp(4f), dp(2f), dp(4f), dp(2f))
        }
        quickFpsPill = makePillButton("${gestureEngine.targetFps} FPS") { cycleFpsOption() }.apply {
            textSize = 11f
            setPadding(dp(4f), dp(2f), dp(4f), dp(2f))
        }
        quickStrip.addView(quickCamPill, LinearLayout.LayoutParams(0, dp(34f), 1f).apply { rightMargin = dp(6f) })
        quickStrip.addView(quickAiPill, LinearLayout.LayoutParams(0, dp(34f), 0.9f).apply { rightMargin = dp(6f) })
        quickStrip.addView(quickMousePill, LinearLayout.LayoutParams(0, dp(34f), 1.05f).apply { rightMargin = dp(6f) })
        quickStrip.addView(quickFpsPill, LinearLayout.LayoutParams(0, dp(34f), 0.95f))
        card.addView(quickStrip, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
            bottomMargin = dp(8f)
        })

        // Primary Action Row (Start All | OpenWhispr | Switch Cam)
        val mainCtrlRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }

        startAllBtn = makePillButton("Start All") { toggleStartAll() }.apply {
            paint.isFakeBoldText = true
            textSize = 13.5f
        }
        wisprMainBtn = makePillButton("OpenWhispr") {
            if (!voiceManager.voiceEnabled) {
                voiceManager.setVoiceWakeEnabled(true)
            }
            voiceManager.toggleWispr()
            updateButtonStates()
        }.apply {
            textSize = 12f
            setOnLongClickListener {
                openSettingsModal()
                true
            }
        }
        camSwitchBtn = makePillButton("Find Cam") {
            refreshCameraSpinner()
            switchToNextCamera()
        }.apply {
            textSize = 12f
        }

        mainCtrlRow.addView(startAllBtn, LinearLayout.LayoutParams(0, dp(38f), 1.15f).apply { rightMargin = dp(8f) })
        mainCtrlRow.addView(wisprMainBtn, LinearLayout.LayoutParams(0, dp(38f), 1.1f).apply { rightMargin = dp(8f) })
        mainCtrlRow.addView(camSwitchBtn, LinearLayout.LayoutParams(0, dp(38f), 1.0f))

        card.addView(mainCtrlRow, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))

        return card
    }

    private fun buildSettingsOverlay(): FrameLayout {
        val backdrop = FrameLayout(this).apply {
            setBackgroundColor(0xEB050912.toInt())
            isClickable = true
            isFocusable = true
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
        }

        val sheet = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
            background = MonochromeTheme.glassCardDrawable(
                this@MainActivity,
                bgColor = MonochromeTheme.BG_CARD,
                borderColor = MonochromeTheme.BORDER_BRIGHT,
                radiusDp = 20f,
            )
        }

        // Settings Header
        val hdr = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val hdrText = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        hdrText.addView(TextView(this).apply {
            text = "Settings & All Options"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 17f
            paint.isFakeBoldText = true
        })
        voiceChip = TextView(this).apply {
            text = "● Initializing Offline Voice AI…"
            setTextColor(MonochromeTheme.CYAN_ACCENT)
            textSize = 11.5f
        }
        hdrText.addView(voiceChip)
        hdr.addView(hdrText, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        hdr.addView(makePillButton("Close") { closeSettingsModal() }, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)
        ))
        sheet.addView(hdr, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(10f) })

        val scroll = ScrollView(this).apply { isFillViewport = true }
        mainScrollView = scroll
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

        // Status & Live Caption (transferred from main screen)
        liveCaptionPill = TextView(this).apply {
            text = "● STANDBY  |  Hold hand in camera · Say 'open wispr' or 'mini'"
            setTextColor(MonochromeTheme.CYAN_ACCENT)
            textSize = 11.5f
            paint.isFakeBoldText = true
            isSingleLine = true
            ellipsize = android.text.TextUtils.TruncateAt.END
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(12f), dp(6f), dp(12f), dp(6f))
            background = MonochromeTheme.pillDrawable(this@MainActivity, fillColor = 0xE60B1320.toInt(), borderColor = MonochromeTheme.BORDER_BRIGHT)
        }
        content.addView(liveCaptionPill, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(6f) })

        noticeText = TextView(this).apply {
            text = "Ready · GestureFlow AI Offline Mobile & Tablet Edition"
            setTextColor(MonochromeTheme.INK_SECONDARY)
            textSize = 11.5f
            setPadding(dp(12f), dp(6f), dp(12f), dp(6f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 12f)
        }
        content.addView(noticeText, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(10f) })

        // Quick Module & Window Controls (transferred from main header & main screen)
        val quickRow1 = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        camBtn = makePillButton("Camera OFF") { toggleCamera(!gestureEngine.isCameraRunning()) }
        aiBtn = makePillButton("AI ON") { toggleAi(!gestureEngine.aiEnabled) }
        mouseBtn = makePillButton("Mouse OFF") { toggleMouse(!gestureEngine.mouseEnabled) }
        quickRow1.addView(camBtn, LinearLayout.LayoutParams(0, dp(36f), 1f).apply { rightMargin = dp(6f) })
        quickRow1.addView(aiBtn, LinearLayout.LayoutParams(0, dp(36f), 1f).apply { rightMargin = dp(6f) })
        quickRow1.addView(mouseBtn, LinearLayout.LayoutParams(0, dp(36f), 1f))
        content.addView(quickRow1, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        // Camera Find, Spinner, Mirror
        val camRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        camRow.addView(makePillButton("Find") {
            refreshCameraSpinner()
            setNotice("Found ${cameraChoices.size} camera inputs.")
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)).apply { rightMargin = dp(6f) })

        cameraSpinner = Spinner(this).apply {
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setPadding(dp(10f), 0, dp(10f), 0)
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(parent: AdapterView<*>?, view: View?, pos: Int, id: Long) {
                    if (suppressSpinnerEvent) return
                    cameraChoices.getOrNull(pos)?.let { choice ->
                        gestureEngine.selectCamera(choice, this@MainActivity, previewView)
                        setNotice("Selected ${choice.label}")
                    }
                }
                override fun onNothingSelected(parent: AdapterView<*>?) {}
            }
        }
        camRow.addView(cameraSpinner, LinearLayout.LayoutParams(0, dp(36f), 1f).apply { rightMargin = dp(6f) })

        mirrorBtn = makePillButton("Mirror ON") {
            gestureEngine.mirrorPreview = !gestureEngine.mirrorPreview
            updateButtonStates()
        }
        camRow.addView(mirrorBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)))
        content.addView(camRow, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        // Voice, Wispr & App Mode Actions
        val actionScroll = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
        val actionsRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        voiceToggleBtn = makePillButton("Voice ON") {
            val next = !voiceManager.voiceEnabled
            voiceManager.setVoiceWakeEnabled(next)
            setNotice(if (next) "Offline Voice Wake ON" else "Offline Voice Wake Paused")
            updateButtonStates()
        }
        actionsRow.addView(voiceToggleBtn, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(34f)
        ).apply { rightMargin = dp(6f) })
        fun addSettingsAction(label: String, onClick: () -> Unit) {
            actionsRow.addView(makePillButton(label, onClick), LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(34f)
            ).apply { rightMargin = dp(6f) })
        }
        fpsOptionBtn = makePillButton("${gestureEngine.targetFps} FPS") { cycleFpsOption() }
        actionsRow.addView(fpsOptionBtn, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(34f)
        ).apply { rightMargin = dp(6f) })
        addSettingsAction("Privacy & Terms") { selectTab("privacy") }
        addSettingsAction("Wispr") { voiceManager.toggleWispr() }
        addSettingsAction("Shadow Sleep") { enterShadowSleep() }
        addSettingsAction("Mini View") { enterMiniMode() }
        addSettingsAction("Fullscreen") { setFullscreen(!isFullscreenMode) }
        addSettingsAction("Display Guide") { showDisplayGuideDialog() }
        addSettingsAction("GitHub") { openRepoPage() }
        addSettingsAction("Exit") { shutdownApp() }
        actionScroll.addView(actionsRow)
        content.addView(actionScroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(10f) })

        // OpenWhispr Language Search & All 101 Whisper Languages (English default)
        val langPickerCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10f), dp(10f), dp(10f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(
                this@MainActivity,
                bgColor = MonochromeTheme.BG_CARD_ALT,
                radiusDp = 14f,
            )
        }
        val langHdrRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        wisprLangActiveLabel = TextView(this).apply {
            text = "Language: ${VoiceCommandManager.languageDisplayName(voiceManager.dictationLanguageMode)}"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12f
            paint.isFakeBoldText = true
            isSingleLine = true
            ellipsize = android.text.TextUtils.TruncateAt.END
        }
        wisprLangCountLabel = TextView(this).apply {
            text = "${VoiceCommandManager.WISPR_LANGUAGES.size}"
            setTextColor(MonochromeTheme.CYAN_ACCENT)
            textSize = 11.5f
            paint.isFakeBoldText = true
        }
        langHdrRow.addView(wisprLangActiveLabel, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            rightMargin = dp(8f)
        })
        langHdrRow.addView(wisprLangCountLabel)
        langPickerCard.addView(langHdrRow, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(6f) })

        val langSearchRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val langSearchIcon = ImageView(this).apply {
            setImageDrawable(MonochromeTheme.searchIconDrawable(this@MainActivity, MonochromeTheme.CYAN_ACCENT))
            scaleType = ImageView.ScaleType.FIT_CENTER
            contentDescription = "Search Languages"
            background = MonochromeTheme.pillDrawable(this@MainActivity, fillColor = MonochromeTheme.BG_CARD)
            setPadding(dp(7f), dp(7f), dp(7f), dp(7f))
        }
        langSearchRow.addView(langSearchIcon, LinearLayout.LayoutParams(dp(36f), dp(36f)).apply {
            rightMargin = dp(6f)
        })
        wisprLangSearchEdit = makeInputField("Search ${VoiceCommandManager.WISPR_LANGUAGES.size} languages (English default)…").apply {
            imeOptions = EditorInfo.IME_ACTION_SEARCH
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
                override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {
                    renderWisprLanguageMenu(s?.toString().orEmpty())
                }
                override fun afterTextChanged(s: Editable?) {}
            })
            setOnEditorActionListener { _, actionId, _ ->
                if (actionId == EditorInfo.IME_ACTION_SEARCH || actionId == EditorInfo.IME_ACTION_DONE) {
                    val top = VoiceCommandManager.searchLanguages(text?.toString().orEmpty()).firstOrNull()
                    if (top != null) {
                        selectWisprLanguage(top.code)
                        true
                    } else {
                        false
                    }
                } else {
                    false
                }
            }
        }
        langSearchRow.addView(wisprLangSearchEdit, LinearLayout.LayoutParams(0, dp(36f), 1f).apply {
            rightMargin = dp(6f)
        })
        langSearchRow.addView(makePillButton("All") {
            wisprLangSearchEdit.setText("")
            renderWisprLanguageMenu("")
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)))
        langPickerCard.addView(langSearchRow, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        val langMenuScroll = ScrollView(this).apply {
            isNestedScrollingEnabled = true
        }
        wisprLangGrid = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        wisprLangEmptyLabel = TextView(this).apply {
            text = "No matching language — tap 'All' to view all languages."
            setTextColor(MonochromeTheme.INK_MUTED)
            textSize = 11.5f
            visibility = View.GONE
        }
        wisprLangGrid.addView(wisprLangEmptyLabel)
        langMenuScroll.addView(wisprLangGrid)
        langPickerCard.addView(langMenuScroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(156f)
        ))
        renderWisprLanguageMenu("")

        content.addView(langPickerCard, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        wisprCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, borderColor = MonochromeTheme.CYAN_ACCENT, radiusDp = 14f)
            visibility = View.GONE
        }
        wisprLiveText = TextView(this).apply {
            text = "OpenWhispr listening… say 'close wispr' when done"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 13f
            paint.isFakeBoldText = true
        }
        wisprCard.addView(wisprLiveText)
        wisprWaveformBar = View(this).apply {
            setBackgroundColor(MonochromeTheme.CYAN_ACCENT)
        }
        wisprCard.addView(wisprWaveformBar, LinearLayout.LayoutParams(dp(40f), dp(4f)).apply { topMargin = dp(6f) })
        content.addView(wisprCard, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(8f) })

        wisprInputBox = EditText(this).apply {
            hint = "OpenWhispr output (${VoiceCommandManager.languageDisplayName(voiceManager.dictationLanguageMode)}) — say 'open wispr'…"
            setHintTextColor(MonochromeTheme.INK_MUTED)
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12.5f
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setPadding(dp(14f), dp(8f), dp(14f), dp(8f))
            isSingleLine = true
        }
        content.addView(wisprInputBox, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(10f) })

        // All 5 Workspace Tabs (Tune & Live, Gestures, Share Drop, System & Specs, CBSE Expo)
        val rightCol = buildRightWorkspaceCard().also { rightColumnCard = it }
        content.addView(rightCol, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))

        scroll.addView(content)
        sheet.addView(scroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        backdrop.addView(sheet, FrameLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT
        ))
        return backdrop
    }

    private fun openSettingsModal() {
        settingsOpen = true
        if (::settingsOverlay.isInitialized) {
            settingsOverlay.visibility = View.VISIBLE
        }
        updateSpecsAndBadges()
        updateButtonStates()
    }

    private fun closeSettingsModal() {
        settingsOpen = false
        if (::settingsOverlay.isInitialized) {
            settingsOverlay.visibility = View.GONE
        }
    }

    private fun toggleStartAll() {
        val allActive = gestureEngine.isCameraRunning() && gestureEngine.aiEnabled && gestureEngine.mouseEnabled
        if (allActive) {
            toggleMouse(false)
            toggleAi(false)
            toggleCamera(false)
            setNotice("Stopped Camera, AI & Mouse.")
        } else {
            if (!hasPerm(Manifest.permission.CAMERA)) {
                requestNeededPermissions(startSessionAfterGrant = true)
                return
            }
            startAllThree()
        }
        updateButtonStates()
    }

    private fun startAllThree() {
        gestureEngine.aiEnabled = true
        gestureEngine.mouseEnabled = true
        prefs.edit().putBoolean("mouseEnabled", true).apply()
        if (!gestureEngine.isCameraRunning()) {
            gestureEngine.startCamera(this, previewView)
        }
        if (Settings.canDrawOverlays(this)) {
            BackgroundCursorService.start(this, showMini = false)
        }
        setNotice("Started Camera ON, AI ON & Mouse ON.")
        updateButtonStates()
    }

    private fun cycleFpsOption() {
        val next = gestureEngine.cycleTargetFps()
        updateButtonStates()
        setNotice("Target FPS set to $next FPS")
    }

    private fun switchToNextCamera() {
        if (cameraChoices.size <= 1) {
            refreshCameraSpinner()
        }
        if (cameraChoices.isEmpty()) {
            setNotice("No cameras detected.")
            return
        }
        val currentIdx = cameraSpinner.selectedItemPosition.takeIf { it in cameraChoices.indices } ?: 0
        val nextIdx = (currentIdx + 1) % cameraChoices.size
        suppressSpinnerEvent = true
        cameraSpinner.setSelection(nextIdx)
        suppressSpinnerEvent = false
        val choice = cameraChoices[nextIdx]
        gestureEngine.selectCamera(choice, this, previewView)
        updateButtonStates()
        setNotice("Switched camera: ${choice.label}")
    }

    private fun buildRightWorkspaceCard(): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10f), dp(10f), dp(10f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        val tabScroll = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
        val tabBar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val tabs = listOf(
            "tune" to "Tune & Live",
            "gestures" to "Gestures",
            "share" to "Share Drop",
            "specs" to "System & Specs",
            "privacy" to "Privacy & Terms",
            "expo" to "CBSE Expo",
        )
        for ((key, title) in tabs) {
            val btn = makePillButton(title) { selectTab(key) }
            tabButtons[key] = btn
            tabBar.addView(btn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(34f)).apply {
                rightMargin = dp(6f)
            })
        }
        tabScroll.addView(tabBar)
        card.addView(tabScroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(10f)
        })

        val panelHolder = FrameLayout(this)
        tabPanels["tune"] = buildTuneTab()
        tabPanels["gestures"] = buildGesturesTab()
        tabPanels["share"] = buildShareDropTab()
        tabPanels["specs"] = buildSpecsTab()
        tabPanels["privacy"] = buildPrivacyTab()
        tabPanels["expo"] = buildExpoTab()

        for (v in tabPanels.values) {
            panelHolder.addView(v, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }
        card.addView(panelHolder, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        return card
    }

    private fun buildTuneTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

        fun addSlider(label: String, initialPct: Int, minPct: Int, maxPct: Int, formatter: (Int) -> String, onUpdate: (Int) -> Unit) {
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            val title = TextView(this).apply {
                text = label
                setTextColor(MonochromeTheme.INK_PRIMARY)
                textSize = 13f
                paint.isFakeBoldText = true
            }
            val valLbl = TextView(this).apply {
                text = formatter(initialPct)
                setTextColor(MonochromeTheme.CYAN_ACCENT)
                textSize = 12.5f
            }
            row.addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            row.addView(valLbl)
            col.addView(row, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6f) })

            val bar = SeekBar(this).apply {
                max = maxPct - minPct
                progress = (initialPct - minPct).coerceIn(0, max)
                setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                    override fun onProgressChanged(sb: SeekBar?, p: Int, fromUser: Boolean) {
                        val actual = minPct + p
                        valLbl.text = formatter(actual)
                        onUpdate(actual)
                    }
                    override fun onStartTrackingTouch(sb: SeekBar?) {}
                    override fun onStopTrackingTouch(sb: SeekBar?) {}
                })
            }
            col.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(6f) })
        }

        addSlider("Pointer Sensitivity", (gestureEngine.sensitivity * 100).toInt(), 70, 250, { v -> "${String.format(Locale.US, "%.2f", v / 100f)}x" }) { v ->
            gestureEngine.sensitivity = v / 100f
            prefs.edit().putFloat("sensitivity", gestureEngine.sensitivity).apply()
        }
        addSlider("Landmark Smoothing", (gestureEngine.smoothing * 100).toInt(), 15, 85, { v -> "$v%" }) { v ->
            gestureEngine.smoothing = v / 100f
            prefs.edit().putFloat("smoothing", gestureEngine.smoothing).apply()
        }
        addSlider("Pinch Click Hold", gestureEngine.clickHoldMs.toInt(), 60, 380, { v -> "${v} ms" }) { v ->
            gestureEngine.clickHoldMs = v.toLong()
            prefs.edit().putLong("clickHoldMs", gestureEngine.clickHoldMs).apply()
        }
        addSlider("Palm Scroll Speed", (gestureEngine.scrollSpeed * 100).toInt(), 50, 300, { v -> "${String.format(Locale.US, "%.2f", v / 100f)}x" }) { v ->
            gestureEngine.scrollSpeed = v / 100f
            prefs.edit().putFloat("scrollSpeed", gestureEngine.scrollSpeed).apply()
        }

        lateinit var scrollModeBtn: Button
        scrollModeBtn = makePillButton(
            if (gestureEngine.scrollMode == "page") "Palm Scroll Mode: 1-Slide Page" else "Palm Scroll Mode: Smooth",
        ) {
            gestureEngine.scrollMode = if (gestureEngine.scrollMode == "page") "smooth" else "page"
            prefs.edit().putString("scrollMode", gestureEngine.scrollMode).apply()
            scrollModeBtn.text = if (gestureEngine.scrollMode == "page") {
                "Palm Scroll Mode: 1-Slide Page"
            } else {
                "Palm Scroll Mode: Smooth"
            }
            setNotice(scrollModeBtn.text.toString())
        }
        col.addView(scrollModeBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(6f) })

        lateinit var dwellBtn: Button
        dwellBtn = makePillButton(
            if (gestureEngine.dwellEnabled) "Dwell Auto-Click (1.1s): ON" else "Dwell Auto-Click (1.1s): OFF",
        ) {
            gestureEngine.dwellEnabled = !gestureEngine.dwellEnabled
            prefs.edit().putBoolean("dwellEnabled", gestureEngine.dwellEnabled).apply()
            dwellBtn.text = if (gestureEngine.dwellEnabled) "Dwell Auto-Click (1.1s): ON" else "Dwell Auto-Click (1.1s): OFF"
            setNotice(dwellBtn.text.toString())
        }
        col.addView(dwellBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(8f) })

        virtualHandBtn = makePillButton(
            if (gestureEngine.virtualHandEnabled) "Virtual Hand Simulator: ON" else "Virtual Hand Simulator (Test/Demo): OFF",
        ) {
            val next = !gestureEngine.virtualHandEnabled
            gestureEngine.setVirtualHandEnabled(next)
            setNotice(if (next) "Virtual Hand Demo ON · Testing real MediaPipe + Cursor!" else "Virtual Hand Demo OFF")
            updateButtonStates()
            updateSpecsAndBadges()
        }
        col.addView(virtualHandBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(8f) })

        accessStatusBtn = makePillButton("Enable System-Wide Virtual Mouse (Accessibility)") {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        col.addView(accessStatusBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(8f) })

        overlayStatusBtn = makePillButton("Enable Floating Mini Bubble Overlay") {
            if (!Settings.canDrawOverlays(this)) {
                startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            } else {
                enterMiniMode()
            }
        }
        col.addView(overlayStatusBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(8f) })

        bgToggleBtn = makePillButton("Start 24/7 Background Service") {
            if (BackgroundCursorService.isRunning) {
                BackgroundCursorService.stop(this)
            } else {
                BackgroundCursorService.start(this, showMini = false)
            }
            bgToggleBtn?.postDelayed({ updateSpecsAndBadges() }, 200L)
        }
        col.addView(bgToggleBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { topMargin = dp(8f) })

        scroll.addView(col)
        return scroll
    }

    private fun buildGesturesTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val items = listOf(
            "POINTING" to "Aim (palm anchor) — moves Virtual Mouse Arrow freely",
            "THUMB TAP" to "Left click (tap thumb onto 1st index finger)",
            "PINCH" to "Grab / Drag & tip left click",
            "PEACE" to "Right click (V) / Back navigation",
            "THREE FINGERS" to "Middle click",
            "ROCK ON" to "Double click",
            "OPEN HAND" to "1-Slide / Smooth vertical scroll (move palm up/down)",
            "CLOSED FIST" to "Lock cursor safely",
            "APP SWITCH" to "Switch apps (vertical sideways blade palm swipe L/R)",
            "SHAKA" to "Play / pause media",
            "OK SIGN" to "Mute / unmute audio",
            "THUMBS UP" to "Left click (alt)",
            "VOICE WAKE ('arise', 'open')" to "Bring GestureFlow AI to front from Shadow Sleep",
            "VOICE SLEEP ('shadow sleep', 'close')" to "Hide to 24/7 Background Service (voice stays ON)",
            "VOICE CONTROLS" to "'find', 'camera 0/1', 'activate camera', 'mouse on/off', 'ai on/off', 'mirror on/off', 'voice on/off', 'full screen', 'exit full screen', 'expand', 'mini', 'open wispr', 'english / hindi / hinglish / spanish mode', 'close wispr'",
        )
        for ((title, desc) in items) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(12f), dp(9f), dp(12f), dp(9f))
                background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 12f)
            }
            row.addView(TextView(this).apply {
                text = title
                setTextColor(MonochromeTheme.CYAN_ACCENT)
                textSize = 12.5f
                paint.isFakeBoldText = true
            })
            row.addView(TextView(this).apply {
                text = desc
                setTextColor(MonochromeTheme.INK_SECONDARY)
                textSize = 12f
            })
            col.addView(row, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                bottomMargin = dp(6f)
            })
        }
        scroll.addView(col)
        return scroll
    }

    private fun buildShareDropTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

        shareStartBtn = makePillButton("Start LAN Receiver (Air-Grab)") {
            if (airGrabManager.running) airGrabManager.stopReceiver() else airGrabManager.startReceiver()
        }
        col.addView(shareStartBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { bottomMargin = dp(8f) })

        shareInfoLabel = TextView(this).apply {
            text = "Receiver OFF · Local IP: ${airGrabManager.localWifiIp()}"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12.5f
            setPadding(dp(10f), dp(8f), dp(10f), dp(8f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 12f)
        }
        col.addView(shareInfoLabel, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8f) })

        col.addView(makePillButton("Scan Wi-Fi Laptops & Tablets") {
            airGrabManager.scanLanPeers()
            shareLogLabel?.text = "Scanning Wi-Fi for GestureFlow AI peers…"
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(38f)).apply { bottomMargin = dp(8f) })

        sharePeersContainer = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(sharePeersContainer)

        shareHostEdit = makeInputField("Target Laptop / Tablet IP (e.g. 192.168.1.5)")
        sharePortEdit = makeInputField("Port (8765)").apply { setText("8765") }
        shareCodeEdit = makeInputField("8-Digit Pairing Code or Bridge Token")
        col.addView(shareHostEdit, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(6f) })
        col.addView(sharePortEdit, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(6f) })
        col.addView(shareCodeEdit, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8f) })

        col.addView(makePillButton("Pick File & Send via Share Drop") {
            val host = shareHostEdit?.text?.toString()?.trim().orEmpty()
            if (host.isBlank()) {
                setNotice("Enter or tap a discovered peer IP first.")
            } else {
                filePickerLauncher.launch(arrayOf("*/*"))
            }
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { bottomMargin = dp(8f) })

        bridgeBtn = makePillButton("Connect Laptop Cursor Bridge (8765)") {
            if (airGrabManager.bridgeConnected) {
                airGrabManager.disconnectDesktopBridge { connected, msg ->
                    bridgeBtn?.text = if (connected) "Disconnect Laptop Bridge" else "Connect Laptop Cursor Bridge (8765)"
                    shareLogLabel?.text = msg
                    setNotice(msg)
                }
            } else {
                val host = shareHostEdit?.text?.toString()?.trim().orEmpty()
                val rawPort = sharePortEdit?.text?.toString()?.toIntOrNull() ?: 8765
                val bridgePort = if (rawPort == LanAirGrabManager.SHARE_PORT) 8765 else rawPort
                val token = shareCodeEdit?.text?.toString()?.trim().orEmpty()
                airGrabManager.connectDesktopBridge(host, bridgePort, token) { connected, msg ->
                    bridgeBtn?.text = if (connected) "Disconnect Laptop Bridge" else "Connect Laptop Cursor Bridge (8765)"
                    shareLogLabel?.text = msg
                    setNotice(msg)
                }
            }
        }
        col.addView(bridgeBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(40f)).apply { bottomMargin = dp(8f) })

        shareLogLabel = TextView(this).apply {
            text = "Files received on Android are stored safely in Downloads/GestureFlowAI."
            setTextColor(MonochromeTheme.INK_SECONDARY)
            textSize = 12f
        }
        col.addView(shareLogLabel)

        scroll.addView(col)
        return scroll
    }

    private fun buildSpecsTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        specsStatusLabel = TextView(this).apply {
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 13f
            setLineSpacing(dp(4f).toFloat(), 1f)
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 14f)
        }
        col.addView(specsStatusLabel)
        scroll.addView(col)
        updateSpecsAndBadges()
        return scroll
    }

    private fun buildPrivacyTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val card = TextView(this).apply {
            text = """
                PRIVACY & TERMS AND CONDITIONS
                • 100% Offline On-Device Application: Camera AI, hand tracking, virtual cursor, and OpenWhispr run completely offline on your own mobile or desktop device — including when running in the background.
                • Full On/Off Control Anytime: Turn GestureFlow AI, background mode, camera, or voice ON or OFF at any moment with a single tap or voice command.
                • Zero Data Sharing: GestureFlow AI never uploads, sells, logs, or shares any data with anyone or any cloud server. All settings and activity stay securely on your own device.
                • No Face Recording or Tracking: Camera frames stay temporarily in volatile local memory solely for hand-gesture mouse control and are discarded immediately — no face recognition, storage, or tracking occurs.
                • Terms & Conditions: Provided for touchless hands-free accessibility and productivity; optional permissions (Camera, Mic, Overlay, Accessibility, LAN) are used strictly locally under your control.
            """.trimIndent()
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 13f
            setLineSpacing(dp(4f).toFloat(), 1f)
            setPadding(dp(14f), dp(14f), dp(14f), dp(14f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 14f)
        }
        col.addView(card)
        scroll.addView(col)
        return scroll
    }

    private fun buildExpoTab(): View {
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val card = TextView(this).apply {
            text = """
                GESTUREFLOW AI · CBSE EXPO, MEERUT FLAGSHIP
                Co-Creators & Team Contributors:
                • Dhruv Gautam (@dhruvgautam126-ops)
                • Vansh Chaudhary (@VANSH-MONSTER) — Classmate, Team Contributor & Presentation Co-Lead who helped build GestureFlow AI and present Dhruv Gautam & GestureFlow AI at the CBSE Expo, Meerut.
                
                Most Successful Project — Built as a unified, privacy-first touchless Human-Computer Interaction suite running natively across Windows, macOS, Android Phones & Tablets, iOS, and Web.
                
                • 100% On-Device Vision: Bundles Google MediaPipe gesture_recognizer.task right inside this APK (no internet required).
                • Offline Voice + OpenWhispr: Understands full desktop wake, window, camera, AI, mouse, fullscreen, and OpenWhispr dictation commands natively.
                • Virtual Mouse Arrow Pointer: Full-screen Android Virtual Mouse arrow moves freely outside the video box across apps (auto-hidden when a physical mouse is attached).
                • Cross-Device Air-Grab Share Drop: Transfers files between your Android Phone/Tablet and Windows/Mac laptop directly over Wi-Fi.
            """.trimIndent()
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 13f
            setLineSpacing(dp(4f).toFloat(), 1f)
            setPadding(dp(14f), dp(14f), dp(14f), dp(14f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, bgColor = MonochromeTheme.BG_CARD_ALT, radiusDp = 14f)
        }
        col.addView(card)
        scroll.addView(col)
        return scroll
    }

    private fun makePillButton(label: String, onClick: () -> Unit): Button =
        Button(this).apply {
            text = label
            isAllCaps = false
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12f
            setPadding(dp(12f), dp(4f), dp(12f), dp(4f))
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setOnClickListener { onClick() }
        }

    private fun makeInputField(hintText: String): EditText =
        EditText(this).apply {
            hint = hintText
            setHintTextColor(MonochromeTheme.INK_MUTED)
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12.5f
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setPadding(dp(12f), dp(8f), dp(12f), dp(8f))
            isSingleLine = true
        }

    private fun selectTab(key: String) {
        activeTabKey = key
        for ((k, v) in tabPanels) {
            v.visibility = if (k == key) View.VISIBLE else View.GONE
        }
        for ((k, b) in tabButtons) {
            val active = (k == key)
            b.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (active) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
                borderColor = if (active) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BORDER_GLASS,
            )
            b.setTextColor(if (active) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
    }

    private fun refreshCameraSpinner() {
        cameraChoices = gestureEngine.discoverCameras()
        val names = cameraChoices.map { it.label }
        suppressSpinnerEvent = true
        cameraSpinner.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, names)
        suppressSpinnerEvent = false
    }

    private fun toggleCamera(enable: Boolean) {
        if (enable) {
            if (!hasPerm(Manifest.permission.CAMERA)) {
                requestNeededPermissions()
                return
            }
            gestureEngine.startCamera(this, previewView)
        } else {
            gestureEngine.stopCamera()
        }
        updateButtonStates()
    }

    private fun toggleAi(enable: Boolean) {
        gestureEngine.aiEnabled = enable
        setNotice(if (enable) "Hand AI detection ON" else "Hand AI detection PAUSED")
        if (!enable) {
            overlayView.updateFrame(emptyList(), "AI Paused", MonochromeTheme.INK_MUTED, false)
            if (::liveCaptionPill.isInitialized) {
                liveCaptionPill.text = "○ AI PAUSED  |  Tap AI or say 'switch on the ai'"
                liveCaptionPill.setTextColor(MonochromeTheme.INK_MUTED)
            }
            if (::appMouseCursor.isInitialized) appMouseCursor.updatePointer(0.5f, 0.5f, false, false)
            GestureFlowAccessibilityService.updatePointer(0.5f, 0.5f, false, false)
        }
        updateButtonStates()
    }

    private fun toggleMouse(enable: Boolean) {
        if (enable && !gestureEngine.isCameraRunning()) {
            if (hasPerm(Manifest.permission.CAMERA)) {
                gestureEngine.startCamera(this, previewView)
            } else {
                setNotice("Allow Camera permission first to use Virtual Mouse.")
                requestNeededPermissions()
                return
            }
        }
        gestureEngine.mouseEnabled = enable
        prefs.edit().putBoolean("mouseEnabled", enable).apply()
        if (enable) {
            if (Settings.canDrawOverlays(this)) {
                BackgroundCursorService.start(this, showMini = false)
                setNotice("Virtual Mouse ON (System-Wide over all apps)")
            } else {
                setNotice("Virtual Mouse ON (In-App · Enable Overlay in Tune for all apps)")
            }
        } else {
            setNotice("Virtual Mouse OFF")
            if (::appMouseCursor.isInitialized) appMouseCursor.updatePointer(0.5f, 0.5f, false, false)
            GestureFlowAccessibilityService.updatePointer(0.5f, 0.5f, false, false)
        }
        updateButtonStates()
    }

    private fun enterShadowSleep() {
        GestureFlowRuntime.miniModeActive = false
        GestureFlowRuntime.lockCameraForBackground()
        BackgroundCursorService.start(this, showMini = false)
        moveTaskToBack(true)
        setNotice("Shadow Sleep: camera stopped & locked; offline voice wake ('arise') ready.")
        updateButtonStates()
    }

    private fun enterMiniMode() {
        if (Settings.canDrawOverlays(this)) {
            GestureFlowRuntime.miniModeActive = true
            BackgroundCursorService.start(this, showMini = true)
            setNotice("Floating Mini Video + OpenWhispr + Captions active over other apps.")
            mainHandler.postDelayed({
                if (!isFinishing && !isDestroyed && GestureFlowRuntime.miniModeActive) {
                    moveTaskToBack(true)
                }
            }, 90L)
        } else {
            AlertDialog.Builder(this)
                .setTitle("Enable Floating Over-App Overlay")
                .setMessage(
                    "To hover the Mini Video window, OpenWhispr mini bar, live captions, and Virtual Mouse pointer over every app on your phone, allow 'Display over other apps' once.",
                )
                .setPositiveButton("Allow Now") { _, _ ->
                    startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                }
                .setNegativeButton("Cancel", null)
                .show()
        }
    }

    private fun setFullscreen(enabled: Boolean) {
        isFullscreenMode = enabled
        if (enabled) {
            window.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN)
        } else {
            window.clearFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN)
        }
        setNotice(if (enabled) "Fullscreen ON (say 'exit full screen' to exit)" else "Exited fullscreen")
    }

    private fun showDisplayGuideDialog() {
        AlertDialog.Builder(this)
            .setTitle("GestureFlow AI · Quick Control Guide")
            .setMessage(
                "1. Voice Wake: Say 'arise' / 'open' to show, 'shadow sleep' / 'close' to background, 'mini' for Mini Floating View, 'exit' to close.\n\n" +
                    "2. Voice Controls: 'find', 'camera 0/1', 'activate camera', 'switch on/off the ai', 'enable/close the mouse', 'full screen', 'exit full screen', 'expand', 'open repositories'.\n\n" +
                    "3. OpenWhispr Dictation: Say 'open wispr' / 'open whisper hindi' / 'hindi english mode', speak naturally, then say 'close wispr'.\n\n" +
                    "4. Virtual Mouse Cursor & Desktop 12 Gestures: POINTING = Aim (palm anchor); THUMB TAP = Left click; PINCH = Drag / Tip click; PEACE = Right click (V) / Back; THREE FINGERS = Middle click; ROCK ON = Double click; OPEN HAND = 1-Slide / Scroll; CLOSED FIST = Lock cursor; APP SWITCH = Vertical blade palm swipe L/R; SHAKA = Play / pause; OK SIGN = Mute audio; THUMBS UP = Left click (alt).",
            )
            .setPositiveButton("Got it", null)
            .show()
    }

    private fun openRepoPage() {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/dhruvgautam126-ops/Gestureflow-ai")))
    }

    private fun shutdownApp() {
        GestureFlowRuntime.miniModeActive = false
        BackgroundCursorService.stop(this)
        voiceManager.stop()
        gestureEngine.close()
        finishAffinity()
    }

    private fun sendPickedFile(uri: Uri) {
        val host = shareHostEdit?.text?.toString()?.trim().orEmpty()
        val pPort = sharePortEdit?.text?.toString()?.toIntOrNull() ?: LanAirGrabManager.SHARE_PORT
        val code = shareCodeEdit?.text?.toString()?.trim().orEmpty()
        val (name, size) = queryUriMeta(uri)
        airGrabManager.sendFile(host, pPort, code, name, size) {
            contentResolver.openInputStream(uri)
        }
    }

    private fun queryUriMeta(uri: Uri): Pair<String, Long> {
        var name = "shared-file"
        var size = -1L
        val cursor: Cursor? = contentResolver.query(uri, null, null, null, null)
        cursor?.use {
            if (it.moveToFirst()) {
                val nIdx = it.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                val sIdx = it.getColumnIndex(OpenableColumns.SIZE)
                if (nIdx >= 0) name = it.getString(nIdx) ?: name
                if (sIdx >= 0) size = it.getLong(sIdx)
            }
        }
        return name to size
    }

    private fun updateButtonStates() {
        val camOn = gestureEngine.isCameraRunning()
        val aiOn = gestureEngine.aiEnabled
        val mouseOn = gestureEngine.mouseEnabled

        camBtn.text = if (camOn) "Camera ON" else "Camera OFF"
        camBtn.background = MonochromeTheme.pillDrawable(
            this,
            fillColor = if (camOn) MonochromeTheme.EMERALD else MonochromeTheme.BG_CARD_ALT,
        )
        camBtn.setTextColor(if (camOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)

        aiBtn.text = if (aiOn) "AI ON" else "AI Paused"
        aiBtn.background = MonochromeTheme.pillDrawable(
            this,
            fillColor = if (aiOn) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
        )
        aiBtn.setTextColor(if (aiOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)

        mouseBtn.text = if (mouseOn) "Mouse ON" else "Mouse OFF"
        mouseBtn.background = MonochromeTheme.pillDrawable(
            this,
            fillColor = if (mouseOn) MonochromeTheme.WHITE else MonochromeTheme.BG_CARD_ALT,
        )
        mouseBtn.setTextColor(if (mouseOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)

        mirrorBtn.text = if (gestureEngine.mirrorPreview) "Mirror ON" else "Mirror OFF"
        voiceToggleBtn.text = if (voiceManager.voiceEnabled) "Voice ON" else "Voice OFF"

        if (::startAllBtn.isInitialized) {
            val allActive = camOn && aiOn && mouseOn
            startAllBtn.text = if (allActive) "Stop All" else "Start All"
            startAllBtn.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (allActive) MonochromeTheme.EMERALD else MonochromeTheme.CYAN_ACCENT,
                borderColor = if (allActive) MonochromeTheme.EMERALD else MonochromeTheme.CYAN_ACCENT,
            )
            startAllBtn.setTextColor(MonochromeTheme.BG_OBSIDIAN)
        }
        if (::quickCamPill.isInitialized) {
            quickCamPill.text = if (camOn) "Cam ON" else "Cam OFF"
            quickCamPill.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (camOn) MonochromeTheme.EMERALD else MonochromeTheme.BG_CARD_ALT,
            )
            quickCamPill.setTextColor(if (camOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        if (::quickAiPill.isInitialized) {
            quickAiPill.text = if (aiOn) "AI ON" else "AI OFF"
            quickAiPill.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (aiOn) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
            )
            quickAiPill.setTextColor(if (aiOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        if (::quickMousePill.isInitialized) {
            quickMousePill.text = if (mouseOn) "Mouse ON" else "Mouse OFF"
            quickMousePill.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (mouseOn) MonochromeTheme.WHITE else MonochromeTheme.BG_CARD_ALT,
            )
            quickMousePill.setTextColor(if (mouseOn) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        if (::quickFpsPill.isInitialized) {
            val liveStr = if (camOn && latestFps > 0f) " · ${latestFps.toInt()}" else ""
            quickFpsPill.text = "${gestureEngine.targetFps} FPS$liveStr"
        }
        if (::headerVoiceChip.isInitialized) {
            headerVoiceChip.text = if (voiceManager.voiceEnabled) "● Voice" else "○ Muted"
            headerVoiceChip.setTextColor(
                if (voiceManager.voiceEnabled) MonochromeTheme.EMERALD else MonochromeTheme.INK_MUTED
            )
        }
        if (::wisprMainBtn.isInitialized) {
            val wOpen = voiceManager.dictationActive
            wisprMainBtn.text = if (wOpen) "Wispr ON" else "OpenWhispr"
            wisprMainBtn.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (wOpen) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
                borderColor = if (wOpen) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BORDER_GLASS,
            )
            wisprMainBtn.setTextColor(if (wOpen) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        if (::fpsOptionBtn.isInitialized) {
            val liveStr = if (camOn && latestFps > 0f) " · ${latestFps.toInt()}" else ""
            fpsOptionBtn.text = "${gestureEngine.targetFps} FPS$liveStr"
        }
        if (::camSwitchBtn.isInitialized) {
            val shortCam = when {
                gestureEngine.virtualHandEnabled -> "Virtual Hand"
                gestureEngine.isFrontCamera() -> "Front Cam"
                gestureEngine.currentCameraLabel().contains("External", ignoreCase = true) -> "USB Cam"
                else -> "Back Cam"
            }
            camSwitchBtn.text = shortCam
        }
        virtualHandBtn?.text = if (gestureEngine.virtualHandEnabled) {
            "Virtual Hand Simulator: ON"
        } else {
            "Virtual Hand Simulator (Test/Demo): OFF"
        }

        refreshWisprLangButtons()
    }

    private fun selectWisprLanguage(code: String) {
        val resolved = VoiceCommandManager.normalizeLanguageMode(code)
        voiceManager.setDictationLanguageMode(resolved)
        prefs.edit().putString("wisprLanguageMode", resolved).apply()
        refreshWisprLangButtons()
        setNotice("OpenWhispr mode: ${VoiceCommandManager.languageDisplayName(resolved)}")
    }

    private fun renderWisprLanguageMenu(query: String) {
        if (!::wisprLangGrid.isInitialized) return
        val items = VoiceCommandManager.searchLanguages(query)
        val total = VoiceCommandManager.WISPR_LANGUAGES.size
        if (::wisprLangCountLabel.isInitialized) {
            wisprLangCountLabel.text = if (query.isBlank()) "$total" else "${items.size}/$total"
        }
        wisprLangGrid.removeAllViews()
        wisprLangButtons.clear()
        if (items.isEmpty()) {
            wisprLangEmptyLabel.visibility = View.VISIBLE
            wisprLangGrid.addView(wisprLangEmptyLabel)
            return
        }
        wisprLangEmptyLabel.visibility = View.GONE
        for (i in items.indices step 2) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
            }
            val leftOpt = items[i]
            val leftBtn = makePillButton(leftOpt.label) { selectWisprLanguage(leftOpt.code) }.apply {
                textSize = 10.5f
                isSingleLine = true
                ellipsize = android.text.TextUtils.TruncateAt.END
                setPadding(dp(8f), dp(2f), dp(8f), dp(2f))
            }
            wisprLangButtons[leftOpt.code] = leftBtn
            row.addView(leftBtn, LinearLayout.LayoutParams(0, dp(32f), 1f).apply {
                rightMargin = dp(6f)
            })

            if (i + 1 < items.size) {
                val rightOpt = items[i + 1]
                val rightBtn = makePillButton(rightOpt.label) { selectWisprLanguage(rightOpt.code) }.apply {
                    textSize = 10.5f
                    isSingleLine = true
                    ellipsize = android.text.TextUtils.TruncateAt.END
                    setPadding(dp(8f), dp(2f), dp(8f), dp(2f))
                }
                wisprLangButtons[rightOpt.code] = rightBtn
                row.addView(rightBtn, LinearLayout.LayoutParams(0, dp(32f), 1f))
            } else {
                row.addView(View(this), LinearLayout.LayoutParams(0, dp(32f), 1f))
            }
            wisprLangGrid.addView(row, LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = dp(5f) })
        }
        refreshWisprLangButtons()
    }

    private fun refreshWisprLangButtons() {
        val current = voiceManager.dictationLanguageMode
        if (::wisprLangActiveLabel.isInitialized) {
            wisprLangActiveLabel.text = "Language: ${VoiceCommandManager.languageDisplayName(current)}"
        }
        for ((code, btn) in wisprLangButtons) {
            val active = code == current
            btn.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (active) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD,
            )
            btn.setTextColor(if (active) MonochromeTheme.BG_OBSIDIAN else MonochromeTheme.INK_PRIMARY)
        }
        if (::wisprInputBox.isInitialized) {
            wisprInputBox.hint = "OpenWhispr output (${VoiceCommandManager.languageDisplayName(current)}) — say 'open wispr'…"
        }
    }

    private fun updateSpecsAndBadges() {
        val hwMouse = MonochromeTheme.hasHardwareMouse(this)
        val accessOn = GestureFlowAccessibilityService.isEnabled()
        val overlayOn = Settings.canDrawOverlays(this)
        val bgOn = BackgroundCursorService.isRunning

        accessStatusBtn?.text = if (accessOn) "Accessibility System Cursor: ON" else "Enable System-Wide Virtual Mouse (Accessibility)"
        overlayStatusBtn?.text = if (overlayOn) "Floating Mini Bubble Overlay: ON" else "Enable Floating Mini Bubble Overlay"
        bgToggleBtn?.text = if (bgOn) "Stop 24/7 Background Service" else "Start 24/7 Background Service"

        specsStatusLabel?.text = """
            RUNTIME & HARDWARE DIAGNOSTICS · v2.0.36
            • App Release: GestureFlow AI v2.0.36 (Build 36)
            • Camera Input: ${gestureEngine.currentCameraLabel()} (${if (gestureEngine.isCameraRunning()) "Streaming" else "Off"})
            • Camera FPS: ${String.format(Locale.US, "%.1f", latestFps)} FPS  ·  AI Latency: ${latestLatencyMs} ms
            • Voice AI Engine: $currentVoiceStatus
            • Hardware Mouse Connected: ${if (hwMouse) "YES (Virtual Hand Cursor Forced Active)" else "NO (Virtual Hand Cursor Active)"}
            • Virtual Hand Simulator: ${if (gestureEngine.virtualHandEnabled) "ACTIVE (MediaPipe Live)" else "Off"}
            • System Accessibility Control: ${if (accessOn) "CONNECTED (Whole-phone tap/scroll active)" else "Off (Tap button in Tune & Live to enable)"}
            • Floating Mini Bubble: ${if (overlayOn) "PERMITTED" else "Off"}
            • LAN Wi-Fi IP: ${airGrabManager.localWifiIp()}:${LanAirGrabManager.SHARE_PORT}
            • AI Vision Model: Bundled MediaPipe gesture_recognizer.task (Offline)
        """.trimIndent()
    }

    private fun setNotice(msg: String) {
        runOnUiThread { noticeText.text = msg }
    }

    private fun dispatchInAppTap(normX: Float, normY: Float) {
        val decor = window?.decorView ?: return
        val x = normX.coerceIn(0.02f, 0.98f) * decor.width
        val y = normY.coerceIn(0.01f, 0.99f) * decor.height
        val now = SystemClock.uptimeMillis()
        val down = MotionEvent.obtain(now, now, MotionEvent.ACTION_DOWN, x, y, 0)
        val up = MotionEvent.obtain(now, now + 40L, MotionEvent.ACTION_UP, x, y, 0)
        decor.dispatchTouchEvent(down)
        decor.dispatchTouchEvent(up)
        down.recycle()
        up.recycle()
    }

    private fun dispatchInAppDrag(x1Norm: Float, y1Norm: Float, x2Norm: Float, y2Norm: Float) {
        val decor = window?.decorView ?: return
        val x1 = x1Norm.coerceIn(0.01f, 0.99f) * decor.width
        val y1 = y1Norm.coerceIn(0.01f, 0.99f) * decor.height
        val x2 = x2Norm.coerceIn(0.01f, 0.99f) * decor.width
        val y2 = y2Norm.coerceIn(0.01f, 0.99f) * decor.height
        val now = SystemClock.uptimeMillis()
        val down = MotionEvent.obtain(now, now, MotionEvent.ACTION_DOWN, x1, y1, 0)
        val move = MotionEvent.obtain(now, now + 60L, MotionEvent.ACTION_MOVE, x2, y2, 0)
        val up = MotionEvent.obtain(now, now + 110L, MotionEvent.ACTION_UP, x2, y2, 0)
        decor.dispatchTouchEvent(down)
        decor.dispatchTouchEvent(move)
        decor.dispatchTouchEvent(up)
        down.recycle()
        move.recycle()
        up.recycle()
    }

    // --- GestureFlowRuntime.Client ---
    override fun onRuntimeCameraState(active: Boolean, label: String, error: String?) {
        runOnUiThread {
            updateButtonStates()
            updateSpecsAndBadges()
            if (error != null) {
                setNotice(error)
            } else {
                setNotice(if (active) "$label active · Hold hand in frame" else "Camera stopped")
            }
        }
    }

    override fun onRuntimeGestureFrame(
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
    ) {
        latestLatencyMs = aiLatencyMs
        latestFps = fps
        if (!isForegroundActive) return

        val nowMs = SystemClock.uptimeMillis()
        if (nowMs - lastFpsLabelUpdateAt >= 350L) {
            lastFpsLabelUpdateAt = nowMs
            val liveStr = if (fps > 0f) " · ${fps.toInt()}" else ""
            if (::fpsOptionBtn.isInitialized) fpsOptionBtn.text = "${gestureEngine.targetFps} FPS$liveStr"
            if (::quickFpsPill.isInitialized) quickFpsPill.text = "${gestureEngine.targetFps} FPS$liveStr"
        }

        val showVirtualMouse = gestureEngine.mouseEnabled
        val badge = if (hands.isEmpty()) actionLabel else "$primaryGesture · $actionLabel"
        val badgeColor = if (hands.isEmpty()) MonochromeTheme.INK_MUTED else MonochromeTheme.CYAN_ACCENT
        val mirrorHoriz = gestureEngine.isFrontCamera() && gestureEngine.mirrorPreview
        val wantScaleX = if (gestureEngine.isFrontCamera() && !gestureEngine.mirrorPreview) -1f else 1f
        if (previewView.scaleX != wantScaleX) {
            previewView.scaleX = wantScaleX
        }

        overlayView.updateFrame(hands, badge, badgeColor, mirrorHoriz, frameWidth, frameHeight, gestureEngine.latestVirtualBitmap)

        if (airGrabManager.bridgeConnected && hands.isNotEmpty()) {
            airGrabManager.sendBridgeLandmarks(hands[0].points, primaryGesture, mirrorHoriz)
        }

        // Update Desktop-style Live Caption Bar at bottom
        if (::liveCaptionPill.isInitialized) {
            if (hands.isEmpty()) {
                liveCaptionPill.text = "○ STANDBY  |  $actionLabel"
                liveCaptionPill.setTextColor(MonochromeTheme.INK_MUTED)
            } else {
                val picked = leftClickEvent || rightClickEvent || doubleClickEvent || dragEvent != null || extraAction != null
                liveCaptionPill.text = "● $primaryGesture  |  $actionLabel"
                liveCaptionPill.setTextColor(if (picked) MonochromeTheme.EMERALD else MonochromeTheme.CYAN_ACCENT)
            }
        }

        // Draw in-app full-screen Virtual Mouse Arrow unless system overlay already draws above app
        val systemOverlayCursorActive = Settings.canDrawOverlays(this) && BackgroundCursorService.isRunning
        if (::appMouseCursor.isInitialized) {
            val showInAppArrow = showVirtualMouse && hands.isNotEmpty() && !systemOverlayCursorActive
            appMouseCursor.updatePointer(cursorNormX, cursorNormY, showInAppArrow, isPinching)
        }
        GestureFlowAccessibilityService.updatePointer(cursorNormX, cursorNormY, showVirtualMouse && hands.isNotEmpty(), isPinching)

        if (leftClickEvent) {
            if (!GestureFlowAccessibilityService.tapCurrent()) {
                dispatchInAppTap(cursorNormX, cursorNormY)
            }
        }
        if (dragEvent != null && dragEvent.size >= 4) {
            if (!GestureFlowAccessibilityService.dragBetween(dragEvent[0], dragEvent[1], dragEvent[2], dragEvent[3])) {
                dispatchInAppDrag(dragEvent[0], dragEvent[1], dragEvent[2], dragEvent[3])
            }
        }
        if (doubleClickEvent) {
            if (!GestureFlowAccessibilityService.doubleTapCurrent()) {
                dispatchInAppTap(cursorNormX, cursorNormY)
                appMouseCursor.postDelayed({ dispatchInAppTap(cursorNormX, cursorNormY) }, 80L)
            }
        }
        if (rightClickEvent) {
            if (!GestureFlowAccessibilityService.performBack()) {
                onBackPressedDispatcher.onBackPressed()
            }
        }
        if (kotlin.math.abs(scrollDeltaY) > 12f) {
            if (!GestureFlowAccessibilityService.scrollBy(scrollDeltaY)) {
                val dyPx = -scrollDeltaY.toInt() / 3
                mainScrollView?.smoothScrollBy(0, dyPx)
                (tabPanels[activeTabKey] as? ScrollView)?.smoothScrollBy(0, dyPx)
            }
        }
        when (extraAction) {
            "MIDDLE_CLICK" -> {
                if (!GestureFlowAccessibilityService.tapCurrent()) {
                    dispatchInAppTap(cursorNormX, cursorNormY)
                }
                setNotice("Gesture THREE FINGERS -> Middle click")
            }
            "MEDIA_PLAY_PAUSE" -> {
                GestureFlowAccessibilityService.mediaPlayPause(this)
                setNotice("Gesture SHAKA -> Play / Pause")
            }
            "MUTE_AUDIO" -> {
                GestureFlowAccessibilityService.toggleMute(this)
                setNotice("Gesture OK SIGN -> Mute toggled")
            }
            "APP_SWITCH_PREV" -> {
                if (!GestureFlowAccessibilityService.swipeHorizontal(false)) {
                    val keys = listOf("tune", "gestures", "share", "specs", "expo")
                    val idx = (keys.indexOf(activeTabKey) - 1 + keys.size) % keys.size
                    selectTab(keys[idx])
                }
                setNotice("Gesture APP SWITCH -> <- Prev")
            }
            "APP_SWITCH_NEXT" -> {
                if (!GestureFlowAccessibilityService.swipeHorizontal(true)) {
                    val keys = listOf("tune", "gestures", "share", "specs", "expo")
                    val idx = (keys.indexOf(activeTabKey) + 1) % keys.size
                    selectTab(keys[idx])
                }
                setNotice("Gesture APP SWITCH -> Next ->")
            }
        }
        if (activeTabKey == "specs") {
            updateSpecsAndBadges()
        }
    }

    override fun onRuntimeVoiceStatus(engineLabel: String, listening: Boolean) {
        currentVoiceStatus = engineLabel
        voiceChip.text = if (listening) "● $engineLabel" else "○ $engineLabel"
        voiceChip.setTextColor(if (listening) MonochromeTheme.EMERALD else MonochromeTheme.INK_MUTED)
        if (listening && engineLabel.contains("Heard") && ::liveCaptionPill.isInitialized) {
            liveCaptionPill.text = "● VOICE  |  $engineLabel"
            liveCaptionPill.setTextColor(MonochromeTheme.EMERALD)
        }
        updateButtonStates()
        updateSpecsAndBadges()
    }

    override fun onRuntimeVoiceCommand(action: String, spokenPhrase: String) {
        setNotice("Voice '$spokenPhrase' -> $action")
        if (::liveCaptionPill.isInitialized) {
            liveCaptionPill.text = "● VOICE  |  \"$spokenPhrase\" -> $action"
            liveCaptionPill.setTextColor(MonochromeTheme.EMERALD)
        }
        if (!isForegroundActive) return
        when {
            action == "show" -> {
                GestureFlowRuntime.miniModeActive = false
                BackgroundCursorService.start(this, showMini = false)
                val wake = Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    putExtra("arise", true)
                }
                startActivity(wake)
            }
            action == "hide" -> enterShadowSleep()
            action == "mini" -> enterMiniMode()
            action == "exit" -> shutdownApp()
            action == "camera_find" -> {
                refreshCameraSpinner()
                cameraSpinner.performClick()
            }
            action.startsWith("camera_select:") -> {
                val idx = action.substringAfter(":").toIntOrNull() ?: 0
                if (idx in cameraChoices.indices) {
                    cameraSpinner.setSelection(idx)
                    gestureEngine.selectCamera(cameraChoices[idx], this, previewView)
                    if (!gestureEngine.isCameraRunning()) toggleCamera(true)
                }
            }
            action == "camera_on" -> toggleCamera(true)
            action == "camera_off" -> toggleCamera(false)
            action == "voice_on" -> {
                voiceManager.setVoiceWakeEnabled(true)
                updateButtonStates()
            }
            action == "voice_off" -> {
                voiceManager.setVoiceWakeEnabled(false)
                updateButtonStates()
            }
            action == "mirror_on" -> {
                gestureEngine.mirrorPreview = true
                updateButtonStates()
            }
            action == "mirror_off" -> {
                gestureEngine.mirrorPreview = false
                updateButtonStates()
            }
            action == "mirror_toggle" -> {
                gestureEngine.mirrorPreview = !gestureEngine.mirrorPreview
                updateButtonStates()
            }
            action == "ai_on" -> toggleAi(true)
            action == "ai_off" -> toggleAi(false)
            action == "ai_toggle" -> toggleAi(!gestureEngine.aiEnabled)
            action == "mouse_on" -> toggleMouse(true)
            action == "mouse_off" -> toggleMouse(false)
            action == "mouse_toggle" -> toggleMouse(!gestureEngine.mouseEnabled)
            action == "start_all" -> {
                if (!hasPerm(Manifest.permission.CAMERA)) requestNeededPermissions(startSessionAfterGrant = true)
                else startAllThree()
            }
            action == "stop_all" -> {
                toggleMouse(false)
                toggleAi(false)
                toggleCamera(false)
                setNotice("Stopped Camera, AI & Mouse.")
            }
            action == "fullscreen_on" -> setFullscreen(true)
            action == "fullscreen_off" -> setFullscreen(false)
            action == "expand" -> setFullscreen(false)
            action == "virtual_hand_on" -> {
                gestureEngine.setVirtualHandEnabled(true)
                updateButtonStates()
                updateSpecsAndBadges()
                setNotice("Virtual Hand Simulator ON")
            }
            action == "virtual_hand_off" -> {
                gestureEngine.setVirtualHandEnabled(false)
                updateButtonStates()
                updateSpecsAndBadges()
                setNotice("Virtual Hand Simulator OFF")
            }
            action == "guide_open" -> showDisplayGuideDialog()
            action == "repo_open" -> openRepoPage()
            action == "tab_gestures" -> {
                openSettingsModal()
                selectTab("gestures")
            }
            action == "tab_share" -> {
                openSettingsModal()
                selectTab("share")
            }
            action == "tab_tune" -> {
                openSettingsModal()
                selectTab("tune")
            }
            action == "tab_specs" -> {
                openSettingsModal()
                selectTab("specs")
            }
            action == "tab_privacy" -> {
                openSettingsModal()
                selectTab("privacy")
            }
            action == "wispr_open" -> {
                openSettingsModal()
                onRuntimeWisprState(true, "OpenWhispr listening…", 0f)
            }
            action.startsWith("wispr_open:") -> {
                val mode = action.substringAfter(":")
                prefs.edit().putString("wisprLanguageMode", mode).apply()
                refreshWisprLangButtons()
                onRuntimeWisprState(true, "OpenWhispr (${VoiceCommandManager.languageDisplayName(mode)})…", 0f)
            }
            action.startsWith("wispr_lang:") -> {
                val mode = action.substringAfter(":")
                prefs.edit().putString("wisprLanguageMode", mode).apply()
                refreshWisprLangButtons()
                setNotice("OpenWhispr switched to ${VoiceCommandManager.languageDisplayName(mode)}")
            }
        }
    }

    override fun onRuntimeWisprState(open: Boolean, partialText: String, rmsLevel: Float) {
        wisprCard.visibility = if (open) View.VISIBLE else View.GONE
        if (open) {
            if (partialText.isNotBlank()) wisprLiveText.text = partialText
            val lp = wisprWaveformBar.layoutParams
            lp.width = dp(24f + rmsLevel * 220f)
            wisprWaveformBar.layoutParams = lp
            if (::liveCaptionPill.isInitialized && partialText.isNotBlank()) {
                liveCaptionPill.text = "● WISPR  |  $partialText"
                liveCaptionPill.setTextColor(MonochromeTheme.CYAN_ACCENT)
            }
        }
    }

    override fun onRuntimeWisprCommit(cleanedText: String, stoppedByCommand: Boolean) {
        wisprCard.visibility = View.GONE
        if (cleanedText.isNotBlank()) {
            val prev = wisprInputBox.text?.toString().orEmpty().trim()
            wisprInputBox.setText(if (prev.isBlank()) cleanedText else "$prev $cleanedText")
            val clip = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
            clip?.setPrimaryClip(ClipData.newPlainText("OpenWhispr", cleanedText))
            GestureFlowAccessibilityService.typeOrCopyText(cleanedText)
            setNotice("OpenWhispr typed & copied: \"$cleanedText\"")
            if (::liveCaptionPill.isInitialized) {
                liveCaptionPill.text = "● TYPED  |  $cleanedText"
                liveCaptionPill.setTextColor(MonochromeTheme.EMERALD)
            }
        } else {
            setNotice(if (stoppedByCommand) "OpenWhispr closed." else "OpenWhispr stopped (silence).")
        }
    }

    companion object {
        @Volatile
        var isForegroundActive: Boolean = false
    }

    // --- LanAirGrabManager.Listener ---
    override fun onReceiverStateChanged(running: Boolean, ip: String, port: Int, code: String, error: String?) {
        shareStartBtn?.text = if (running) "Stop LAN Receiver" else "Start LAN Receiver (Air-Grab)"
        shareInfoLabel?.text = if (running) {
            "Receiver READY · IP $ip:$port · Pairing Code: $code"
        } else {
            error ?: "Receiver OFF · Local IP: $ip"
        }
        updateSpecsAndBadges()
    }

    override fun onPeersDiscovered(peers: List<LanAirGrabManager.PeerDevice>) {
        val box = sharePeersContainer ?: return
        box.removeAllViews()
        if (peers.isEmpty()) {
            shareLogLabel?.text = "No Wi-Fi GestureFlow AI devices answered yet. Ensure same Wi-Fi & Receiver ON."
            return
        }
        shareLogLabel?.text = "Found ${peers.size} device(s) on Wi-Fi — tap one to fill target."
        for (peer in peers) {
            val rowBtn = makePillButton("${peer.name} · ${peer.host}:${peer.port}") {
                shareHostEdit?.setText(peer.host)
                sharePortEdit?.setText(peer.port.toString())
                if (peer.pairingCode.isNotBlank()) shareCodeEdit?.setText(peer.pairingCode)
                setNotice("Selected LAN peer: ${peer.name} (${peer.host})")
            }
            box.addView(rowBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(38f)).apply {
                bottomMargin = dp(6f)
            })
        }
    }

    override fun onIncomingTransfer(senderIp: String, filename: String, sizeBytes: Long, savedFile: File) {
        if (isFinishing || isDestroyed) return
        val kb = (sizeBytes / 1024L).coerceAtLeast(1L)
        AlertDialog.Builder(this)
            .setTitle("Incoming Share Drop")
            .setMessage("Keep '$filename' ($kb KB) from $senderIp?")
            .setPositiveButton("Keep") { _, _ ->
                shareLogLabel?.text = "Saved: ${savedFile.absolutePath}"
                setNotice("Saved incoming file: $filename")
            }
            .setNegativeButton("Delete") { _, _ ->
                savedFile.delete()
                shareLogLabel?.text = "Declined & deleted '$filename'."
            }
            .show()
    }

    override fun onTransferStatus(message: String) {
        shareLogLabel?.text = message
        setNotice(message)
    }
}
