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
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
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
    private var mainScrollView: ScrollView? = null

    // OpenWhispr HUD widgets
    private lateinit var wisprCard: LinearLayout
    private lateinit var wisprLiveText: TextView
    private lateinit var wisprWaveformBar: View
    private lateinit var wisprInputBox: EditText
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
        if (camOk && !gestureEngine.isCameraRunning()) {
            refreshCameraSpinner()
            gestureEngine.startCamera(this, previewView)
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
        requestNeededPermissions()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        gestureEngine.updateTargetRotation()
        val nowWide = newConfig.screenWidthDp >= 680
        if (nowWide != lastIsTabletWide) {
            lastIsTabletWide = nowWide
            val prevTab = activeTabKey
            setContentView(buildRootWorkspace())
            refreshCameraSpinner()
            selectTab(prevTab)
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
        if (hasPerm(Manifest.permission.CAMERA)) {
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

    private fun requestNeededPermissions() {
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
            gestureEngine.startCamera(this, previewView)
        }
    }

    private fun dp(v: Float): Int = MonochromeTheme.dp(this, v)

    private fun buildRootWorkspace(): View {
        val rootFrame = FrameLayout(this).apply {
            setBackgroundColor(MonochromeTheme.BG_OBSIDIAN)
        }

        val outer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(MonochromeTheme.BG_OBSIDIAN)
            setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
        }

        outer.addView(buildHeaderBar(), LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { bottomMargin = dp(10f) })

        val isTabletWide = resources.configuration.screenWidthDp >= 680
        if (isTabletWide) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
            }
            val leftCol = buildVisionAndControlColumn()
            val rightCol = buildRightWorkspaceCard().also { rightColumnCard = it }
            row.addView(leftCol, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.18f).apply {
                rightMargin = dp(10f)
            })
            row.addView(rightCol, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 0.92f))
            outer.addView(row, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        } else {
            val scroll = ScrollView(this).apply { isFillViewport = false }
            mainScrollView = scroll
            val stack = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            stack.addView(buildVisionAndControlColumn(), LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = dp(10f) })
            val rightCol = buildRightWorkspaceCard().also { rightColumnCard = it }
            stack.addView(rightCol, LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
            ))
            scroll.addView(stack)
            outer.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        }

        // Desktop-style Bottom-Center Live Gesture & Voice Caption Bar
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
        outer.addView(liveCaptionPill, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { topMargin = dp(6f) })

        noticeText = TextView(this).apply {
            text = "Ready · GestureFlow AI Offline Mobile & Tablet Edition"
            setTextColor(MonochromeTheme.INK_SECONDARY)
            textSize = 11.5f
            setPadding(dp(12f), dp(6f), dp(12f), dp(6f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 12f)
        }
        outer.addView(noticeText, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply { topMargin = dp(5f) })

        rootFrame.addView(outer, FrameLayout.LayoutParams(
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
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        val topRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val titleCol = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        titleCol.addView(TextView(this).apply {
            text = "GestureFlow AI"
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 18f
            paint.isFakeBoldText = true
        })
        voiceChip = TextView(this).apply {
            text = "● Initializing Offline Voice AI…"
            setTextColor(MonochromeTheme.CYAN_ACCENT)
            textSize = 11.5f
        }
        titleCol.addView(voiceChip)
        topRow.addView(titleCol, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        voiceToggleBtn = makePillButton("Voice ON") {
            val next = !voiceManager.voiceEnabled
            voiceManager.setVoiceWakeEnabled(next)
            setNotice(if (next) "Offline Voice Wake ON" else "Offline Voice Wake Paused")
            updateButtonStates()
        }
        topRow.addView(voiceToggleBtn, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)).apply {
            rightMargin = dp(6f)
        })

        topRow.addView(makePillButton("Wispr") {
            voiceManager.toggleWispr()
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36f)))

        header.addView(topRow)

        val actionScroll = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
        }
        val actionsRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(8f), 0, 0)
        }
        fun addHeadBtn(label: String, onClick: () -> Unit) {
            actionsRow.addView(makePillButton(label, onClick), LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(34f)
            ).apply { rightMargin = dp(6f) })
        }
        addHeadBtn("Shadow Sleep") { enterShadowSleep() }
        addHeadBtn("Mini View") { enterMiniMode() }
        addHeadBtn("Fullscreen") { setFullscreen(!isFullscreenMode) }
        addHeadBtn("Display Guide") { showDisplayGuideDialog() }
        addHeadBtn("GitHub") { openRepoPage() }
        addHeadBtn("Exit") { shutdownApp() }

        actionScroll.addView(actionsRow)
        header.addView(actionScroll)
        return header
    }

    private fun buildVisionAndControlColumn(): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        // Row 1: Find + Camera Spinner + Mirror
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
        card.addView(camRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(8f)
        })

        // Row 2: Camera Toggle + AI Toggle + Mouse Toggle
        val ctrlRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        camBtn = makePillButton("Camera ON") { toggleCamera(!gestureEngine.isCameraRunning()) }
        aiBtn = makePillButton("AI ON") { toggleAi(!gestureEngine.aiEnabled) }
        mouseBtn = makePillButton("Mouse OFF") { toggleMouse(!gestureEngine.mouseEnabled) }

        ctrlRow.addView(camBtn, LinearLayout.LayoutParams(0, dp(38f), 1f).apply { rightMargin = dp(6f) })
        ctrlRow.addView(aiBtn, LinearLayout.LayoutParams(0, dp(38f), 1f).apply { rightMargin = dp(6f) })
        ctrlRow.addView(mouseBtn, LinearLayout.LayoutParams(0, dp(38f), 1f))
        card.addView(ctrlRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(8f)
        })

        // Camera Preview + Skeleton + Floating Cursor Overlay
        val frameHeight = if (resources.configuration.screenWidthDp >= 680) dp(420f) else dp(330f)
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

        card.addView(previewBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, frameHeight).apply {
            bottomMargin = dp(8f)
        })

        // OpenWhispr Voice Keyboard HUD + 3-Language Selector (Hinglish / English (IN) / Proper Hindi Devanagari)
        val langRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val langChoices = listOf(
            "hinglish" to "Hinglish",
            "en" to "English (IN)",
            "hi" to "हिन्दी",
        )
        for ((idx, pair) in langChoices.withIndex()) {
            val (code, label) = pair
            val pill = makePillButton(label) {
                voiceManager.setDictationLanguageMode(code)
                prefs.edit().putString("wisprLanguageMode", code).apply()
                refreshWisprLangButtons()
                setNotice("OpenWhispr mode: ${VoiceCommandManager.languageDisplayName(code)}")
            }.apply {
                textSize = 11f
                setPadding(dp(8f), dp(2f), dp(8f), dp(2f))
            }
            wisprLangButtons[code] = pill
            langRow.addView(
                pill,
                LinearLayout.LayoutParams(0, dp(30f), 1f).apply {
                    if (idx < langChoices.lastIndex) rightMargin = dp(6f)
                },
            )
        }
        card.addView(langRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(6f)
        })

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
        card.addView(wisprCard, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(8f)
        })

        // Quick Voice Scratchpad (shows & collects OpenWhispr typed output)
        wisprInputBox = EditText(this).apply {
            hint = "OpenWhispr output (${VoiceCommandManager.languageDisplayName(voiceManager.dictationLanguageMode)}) — say 'open wispr'…"
            setHintTextColor(MonochromeTheme.INK_MUTED)
            setTextColor(MonochromeTheme.INK_PRIMARY)
            textSize = 12.5f
            background = MonochromeTheme.pillDrawable(this@MainActivity)
            setPadding(dp(14f), dp(8f), dp(14f), dp(8f))
            isSingleLine = true
        }
        card.addView(wisprInputBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        return card
    }

    private fun buildRightWorkspaceCard(): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12f), dp(12f), dp(12f), dp(12f))
            background = MonochromeTheme.glassCardDrawable(this@MainActivity, radiusDp = 18f)
        }

        val tabScroll = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
        val tabBar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val tabs = listOf(
            "tune" to "Tune & Live",
            "gestures" to "Gestures",
            "share" to "Share Drop",
            "specs" to "System & Specs",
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
            "INDEX_POINT (1 Finger)" to "Move the Virtual Mouse Arrow pointer freely across the screen",
            "PINCH / THUMB_TAP" to "Left Click & Hold Drag anywhere on screen",
            "TWO_FINGER / PEACE (2 Fingers)" to "Right Click / Android System Back navigation",
            "OK_SIGN (Circle + 3 Fingers)" to "Double-Click / Open item",
            "OPEN_PALM (5 Fingers)" to "Move palm smoothly Up/Down to Scroll pages",
            "FIST (Closed Hand)" to "Pause cursor movement immediately",
            "THUMBS_UP / THUMBS_DOWN" to "Volume + / Volume -",
            "THREE / FOUR / CALL_ME / ROCK" to "Swipe Prev / Swipe Next / Switch App / Play-Pause Media",
            "VOICE WAKE ('arise', 'open')" to "Bring GestureFlow AI to front from Shadow Sleep",
            "VOICE SLEEP ('shadow sleep', 'close')" to "Hide to 24/7 Background Service (voice stays ON)",
            "VOICE CONTROLS" to "'find', 'camera 0/1', 'activate camera', 'mouse on/off', 'ai on/off', 'mirror on/off', 'voice on/off', 'full screen', 'exit full screen', 'expand', 'mini', 'open wispr', 'hinglish / hindi / english mode', 'close wispr'",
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
        BackgroundCursorService.start(this, showMini = false)
        moveTaskToBack(true)
        setNotice("GestureFlow AI running 24/7 in background notification.")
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
        rightColumnCard?.visibility = if (enabled) View.GONE else View.VISIBLE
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
                    "4. Virtual Mouse Cursor & All 12+ Gestures: Index Point moves Virtual Mouse anywhere on screen; Pinch Click & Drag; Two Fingers = Back; OK = Double Click; Open Palm = Scroll; Fist = Pause Cursor; Thumbs Up/Down = Volume; Rock = Play/Pause; Call Me = Switch Apps.",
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
        refreshWisprLangButtons()
    }

    private fun refreshWisprLangButtons() {
        val current = voiceManager.dictationLanguageMode
        for ((code, btn) in wisprLangButtons) {
            val active = code == current
            btn.background = MonochromeTheme.pillDrawable(
                this,
                fillColor = if (active) MonochromeTheme.CYAN_ACCENT else MonochromeTheme.BG_CARD_ALT,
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
            RUNTIME & HARDWARE DIAGNOSTICS
            • Camera Input: ${gestureEngine.currentCameraLabel()} (${if (gestureEngine.isCameraRunning()) "Streaming" else "Off"})
            • Camera FPS: ${String.format(Locale.US, "%.1f", latestFps)} FPS  ·  AI Latency: ${latestLatencyMs} ms
            • Voice AI Engine: $currentVoiceStatus
            • Hardware Mouse Connected: ${if (hwMouse) "YES (Virtual cursor auto-hidden)" else "NO (Touchscreen -> Virtual Mouse Arrow active)"}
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

        val showVirtualMouse = gestureEngine.mouseEnabled && !MonochromeTheme.hasHardwareMouse(this)
        val badge = if (hands.isEmpty()) actionLabel else "$primaryGesture · $actionLabel"
        val badgeColor = if (hands.isEmpty()) MonochromeTheme.INK_MUTED else MonochromeTheme.CYAN_ACCENT
        val mirrorHoriz = gestureEngine.isFrontCamera() && gestureEngine.mirrorPreview
        val wantScaleX = if (gestureEngine.isFrontCamera() && !gestureEngine.mirrorPreview) -1f else 1f
        if (previewView.scaleX != wantScaleX) {
            previewView.scaleX = wantScaleX
        }

        overlayView.updateFrame(hands, badge, badgeColor, mirrorHoriz, frameWidth, frameHeight)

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
            "VOLUME_UP" -> {
                GestureFlowAccessibilityService.adjustVolume(this, true)
                setNotice("Gesture THUMBS_UP -> Volume +")
            }
            "VOLUME_DOWN" -> {
                GestureFlowAccessibilityService.adjustVolume(this, false)
                setNotice("Gesture THUMBS_DOWN -> Volume -")
            }
            "MEDIA_PLAY_PAUSE" -> {
                GestureFlowAccessibilityService.mediaPlayPause(this)
                setNotice("Gesture ROCK -> Media Play/Pause")
            }
            "SWIPE_PREV" -> {
                if (!GestureFlowAccessibilityService.swipeHorizontal(false)) {
                    val keys = listOf("tune", "gestures", "share", "specs", "expo")
                    val idx = (keys.indexOf(activeTabKey) - 1 + keys.size) % keys.size
                    selectTab(keys[idx])
                }
            }
            "SWIPE_NEXT" -> {
                if (!GestureFlowAccessibilityService.swipeHorizontal(true)) {
                    val keys = listOf("tune", "gestures", "share", "specs", "expo")
                    val idx = (keys.indexOf(activeTabKey) + 1) % keys.size
                    selectTab(keys[idx])
                }
            }
            "SWITCH_APP" -> GestureFlowAccessibilityService.performSwitchApps()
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
            action == "fullscreen_on" -> setFullscreen(true)
            action == "fullscreen_off" -> setFullscreen(false)
            action == "expand" -> setFullscreen(false)
            action == "guide_open" -> showDisplayGuideDialog()
            action == "repo_open" -> openRepoPage()
            action == "tab_gestures" -> selectTab("gestures")
            action == "tab_share" -> selectTab("share")
            action == "tab_tune" -> selectTab("tune")
            action == "tab_specs" -> selectTab("specs")
            action == "wispr_open" -> onRuntimeWisprState(true, "OpenWhispr listening…", 0f)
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
