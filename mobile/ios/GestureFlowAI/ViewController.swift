import AVFoundation
import Network
import Speech
import UIKit
import WebKit

/// Minimal loopback static server so bundled offline WebApp assets load under
/// `http://127.0.0.1:<port>/` (guaranteed secure context for iOS camera & mic).
final class LocalWebAppServer {
    private let rootURL: URL
    private let queue = DispatchQueue(label: "com.gestureflow.localweb", qos: .userInitiated)
    private var listener: NWListener?
    private(set) var port: UInt16 = 0

    init?(bundleSubdirectory: String = "WebApp") {
        guard let url = Bundle.main.resourceURL?.appendingPathComponent(bundleSubdirectory),
              FileManager.default.fileExists(atPath: url.appendingPathComponent("index.html").path) else {
            return nil
        }
        self.rootURL = url
    }

    func start(preferredPort: UInt16 = 48765, allowAnyFallback: Bool = true, completion: @escaping (URL?) -> Void) {
        do {
            let params = NWParameters.tcp
            params.requiredInterfaceType = .loopback
            let nwPort = NWEndpoint.Port(rawValue: preferredPort) ?? .any
            let l = try NWListener(using: params, on: nwPort)
            self.listener = l
            var didNotify = false
            l.stateUpdateHandler = { [weak self] state in
                guard let self, !didNotify else { return }
                switch state {
                case .ready:
                    if let assigned = l.port?.rawValue, assigned > 0 {
                        didNotify = true
                        self.port = assigned
                        completion(URL(string: "http://127.0.0.1:\(assigned)/index.html"))
                    }
                case .failed:
                    didNotify = true
                    if allowAnyFallback && preferredPort != 0 {
                        self.listener?.cancel()
                        self.listener = nil
                        self.start(preferredPort: 0, allowAnyFallback: false, completion: completion)
                    } else {
                        completion(nil)
                    }
                default:
                    break
                }
            }
            l.newConnectionHandler = { [weak self] conn in
                self?.handle(connection: conn)
            }
            l.start(queue: queue)
        } catch {
            if allowAnyFallback && preferredPort != 0 {
                start(preferredPort: 0, allowAnyFallback: false, completion: completion)
            } else {
                completion(nil)
            }
        }
    }

    func stop() {
        listener?.cancel()
        listener = nil
    }

    private func handle(connection: NWConnection) {
        connection.start(queue: queue)
        connection.receive(minimumIncompleteLength: 1, maximumLength: 16384) { [weak self] data, _, _, _ in
            guard let self else {
                connection.cancel()
                return
            }
            let reqText = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
            let firstLine = reqText.split(separator: "\r\n").first ?? ""
            let parts = firstLine.split(separator: " ")
            let method = parts.first.map { String($0).uppercased() } ?? "GET"
            var rawPath = parts.count >= 2 ? String(parts[1]) : "/index.html"
            if let qIdx = rawPath.firstIndex(of: "?") {
                rawPath = String(rawPath[..<qIdx])
            }
            if rawPath == "/" || rawPath.isEmpty {
                rawPath = "/index.html"
            }
            let relPath = rawPath.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            let resolved = self.rootURL.appendingPathComponent(relPath).standardizedFileURL
            let baseStd = self.rootURL.standardizedFileURL.path
            guard resolved.path.hasPrefix(baseStd),
                  let body = try? Data(contentsOf: resolved) else {
                let notFound = Data("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".utf8)
                connection.send(content: notFound, completion: .contentProcessed { _ in connection.cancel() })
                return
            }
            let mime = Self.mimeType(for: resolved.pathExtension.lowercased())
            let header = "HTTP/1.1 200 OK\r\nContent-Type: \(mime)\r\nContent-Length: \(body.count)\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n"
            var payload = Data(header.utf8)
            if method != "HEAD" {
                payload.append(body)
            }
            connection.send(content: payload, completion: .contentProcessed { _ in connection.cancel() })
        }
    }

    private static func mimeType(for ext: String) -> String {
        switch ext {
        case "html": return "text/html; charset=utf-8"
        case "js": return "application/javascript; charset=utf-8"
        case "css": return "text/css; charset=utf-8"
        case "png": return "image/png"
        case "jpg", "jpeg": return "image/jpeg"
        case "svg": return "image/svg+xml"
        case "webmanifest", "json": return "application/json; charset=utf-8"
        case "wasm": return "application/wasm"
        default: return "application/octet-stream"
        }
    }
}

private final class WeakScriptMessageProxy: NSObject, WKScriptMessageHandler {
    private weak var target: WKScriptMessageHandler?
    init(target: WKScriptMessageHandler) {
        self.target = target
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.userContentController(userContentController, didReceive: message)
    }
}

/// Fullscreen iOS WKWebView host for GestureFlow AI with:
/// - Offline bundled WebApp served over localhost loopback (works without internet or public GitHub Pages)
/// - Virtual Mouse Arrow Pointer & all 12+ hand gestures
/// - Camera & microphone WebView capture permissions (iOS 15+)
/// - Native Speech framework voice commands ("Find", "Camera", "AI", "Mouse", "Open Wispr", etc.)
/// - Background keep-awake & audio session support when permitted in Settings
final class ViewController: UIViewController, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {

    private var webView: WKWebView!
    private var localServer: LocalWebAppServer?
    private let appURL = URL(string: "https://dhruvgautam126-ops.github.io/Gestureflow-ai/")!

    private var speechLocaleId: String = "en-IN"
    private var speechRecognizer: SFSpeechRecognizer? = SFSpeechRecognizer(locale: Locale(identifier: "en-IN"))
    private let audioEngine = AVAudioEngine()
    private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
    private var recognitionTask: SFSpeechRecognitionTask?
    private var voiceLoopActive = false
    private var voicePassToken: UInt64 = 0

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 7 / 255, green: 13 / 255, blue: 24 / 255, alpha: 1)

        let userContent = WKUserContentController()
        userContent.add(WeakScriptMessageProxy(target: self), name: "gestureFlowiOS")

        let config = WKWebViewConfiguration()
        config.userContentController = userContent
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []

        webView = WKWebView(frame: view.bounds, configuration: config)
        webView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        webView.isOpaque = false
        webView.backgroundColor = view.backgroundColor
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.navigationDelegate = self
        webView.uiDelegate = self
        view.addSubview(webView)

        if let srv = LocalWebAppServer(bundleSubdirectory: "WebApp") {
            self.localServer = srv
            srv.start { [weak self] url in
                DispatchQueue.main.async {
                    guard let self else { return }
                    let target = url ?? self.appURL
                    self.webView.load(URLRequest(url: target))
                }
            }
        } else {
            webView.load(URLRequest(url: appURL))
        }

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleDidEnterBackground),
            name: UIApplication.didEnterBackgroundNotification,
            object: nil
        )
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleAudioInterruption(_:)),
            name: AVAudioSession.interruptionNotification,
            object: nil
        )
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleAudioRouteChange),
            name: AVAudioSession.routeChangeNotification,
            object: nil
        )
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
        stopNativeVoice()
        localServer?.stop()
        webView?.configuration.userContentController.removeScriptMessageHandler(forName: "gestureFlowiOS")
    }

    @objc private func handleAudioInterruption(_ notification: Notification) {
        guard voiceLoopActive else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self, self.voiceLoopActive else { return }
            let typeVal = notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt
            if typeVal == AVAudioSession.InterruptionType.ended.rawValue {
                self.restartVoicePass(expectedToken: self.voicePassToken)
            }
        }
    }

    @objc private func handleAudioRouteChange() {
        guard voiceLoopActive else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self, self.voiceLoopActive else { return }
            self.restartVoicePass(expectedToken: self.voicePassToken)
        }
    }

    @objc private func handleDidEnterBackground() {
        webView?.evaluateJavaScript("window.gestureFlowPauseCameraBackground && window.gestureFlowPauseCameraBackground();", completionHandler: nil)
    }

    // MARK: - WKScriptMessageHandler
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "gestureFlowiOS",
              let body = message.body as? [String: Any],
              let action = body["action"] as? String else { return }

        switch action {
        case "setBackgroundEnabled":
            let enabled = (body["enabled"] as? Bool) ?? false
            setBackgroundMode(enabled)
        case "openExternalUrl":
            if let raw = body["url"] as? String, let target = URL(string: raw) {
                UIApplication.shared.open(target)
            }
        case "startVoice":
            if let lang = body["lang"] as? String {
                applySpeechLocale(for: lang, restartIfActive: false)
            }
            startNativeVoice()
        case "setVoiceLanguage":
            if let lang = body["lang"] as? String {
                applySpeechLocale(for: lang, restartIfActive: true)
            }
        case "stopVoice":
            stopNativeVoice()
        default:
            break
        }
    }

    private func applySpeechLocale(for mode: String, restartIfActive: Bool) {
        let lower = mode.lowercased()
        let nextId: String
        if lower == "hi" || lower == "hi-in" || lower == "hindi" || lower == "hinglish" {
            nextId = "hi-IN"
        } else {
            nextId = "en-IN"
        }
        guard nextId != speechLocaleId || speechRecognizer == nil else { return }
        speechLocaleId = nextId
        speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: nextId)) ?? SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
        if restartIfActive && voiceLoopActive {
            restartVoicePass()
        }
    }

    // MARK: - WKNavigationDelegate & WKUIDelegate
    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        if let url = navigationAction.request.url {
            let scheme = (url.scheme ?? "").lowercased()
            let host = (url.host ?? "").lowercased()
            if scheme != "http" && scheme != "https" {
                decisionHandler(.cancel)
                return
            }
            if host == "dhruvgautam126-ops.github.io" || host == "localhost" || host == "127.0.0.1" {
                decisionHandler(.allow)
                return
            }
            if navigationAction.navigationType == .linkActivated {
                UIApplication.shared.open(url)
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.cancel)
    }

    func webView(
        _ webView: WKWebView,
        requestMediaCapturePermissionFor origin: WKSecurityOrigin,
        initiatedByFrame frame: WKFrameInfo,
        type: WKMediaCaptureType,
        decisionHandler: @escaping (WKPermissionDecision) -> Void
    ) {
        let host = origin.host.lowercased()
        if host == "127.0.0.1" || host == "localhost" || host == "dhruvgautam126-ops.github.io" {
            decisionHandler(.grant)
        } else {
            decisionHandler(.deny)
        }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let offlineHTML = """
        <!doctype html><html><body style="margin:0;background:#070d18;color:#f8fafc;font-family:-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;text-align:center;padding:24px;">
        <div>
          <h2 style="margin:0 0 10px;">GestureFlow AI</h2>
          <p style="color:#94a3b8;font-size:14px;">Connect to Wi-Fi / internet on first launch to cache the GestureFlow AI iOS workspace.</p>
          <button onclick="window.location.replace('\(appURL.absoluteString)')" style="margin-top:14px;padding:10px 18px;border-radius:999px;border:0;background:#ffffff;color:#070d18;font-weight:700;">Retry</button>
        </div></body></html>
        """
        webView.loadHTMLString(offlineHTML, baseURL: appURL)
    }

    // MARK: - Background Mode & Speech
    private func setBackgroundMode(_ enabled: Bool) {
        DispatchQueue.main.async {
            UIApplication.shared.isIdleTimerDisabled = enabled
            let session = AVAudioSession.sharedInstance()
            if enabled {
                try? session.setCategory(.playAndRecord, mode: .default, options: [.mixWithOthers, .defaultToSpeaker, .allowBluetooth])
                try? session.setActive(true)
            } else if !self.voiceLoopActive {
                try? session.setActive(false, options: .notifyOthersOnDeactivation)
            }
        }
    }

    private func startNativeVoice() {
        SFSpeechRecognizer.requestAuthorization { [weak self] authStatus in
            guard authStatus == .authorized else {
                self?.notifyVoiceStatus("Allow Speech Recognition in iOS Settings", listening: false)
                return
            }
            AVAudioSession.sharedInstance().requestRecordPermission { [weak self] allowed in
                guard allowed else {
                    self?.notifyVoiceStatus("Allow Microphone in iOS Settings", listening: false)
                    return
                }
                DispatchQueue.main.async {
                    self?.voiceLoopActive = true
                    self?.beginRecognitionPass()
                }
            }
        }
    }

    private func notifyVoiceStatus(_ message: String, listening: Bool) {
        guard let data = try? JSONSerialization.data(withJSONObject: ["msg": message]),
              let json = String(data: data, encoding: .utf8) else { return }
        let script = "if (window.gestureFlowVoice) { window.gestureFlowVoice.listening = \(listening ? "true" : "false"); window.gestureFlowVoice.handlers?.onStatus?.((\(json)).msg, \(listening ? "true" : "false")); }"
        DispatchQueue.main.async { [weak self] in
            self?.webView?.evaluateJavaScript(script, completionHandler: nil)
        }
    }

    private func beginRecognitionPass() {
        if !Thread.isMainThread {
            DispatchQueue.main.async { [weak self] in self?.beginRecognitionPass() }
            return
        }
        guard voiceLoopActive else { return }
        voicePassToken &+= 1
        let passToken = voicePassToken

        recognitionTask?.cancel()
        recognitionTask = nil
        if audioEngine.isRunning {
            audioEngine.stop()
        }
        audioEngine.inputNode.removeTap(onBus: 0)
        recognitionRequest?.endAudio()
        recognitionRequest = nil

        guard let recognizer = speechRecognizer, recognizer.isAvailable else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { [weak self] in
                guard let self, self.voiceLoopActive, self.voicePassToken == passToken else { return }
                self.beginRecognitionPass()
            }
            return
        }

        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playAndRecord, mode: .measurement, options: [.mixWithOthers, .defaultToSpeaker, .allowBluetooth, .duckOthers])
        try? session.setActive(true, options: .notifyOthersOnDeactivation)

        let req = SFSpeechAudioBufferRecognitionRequest()
        req.shouldReportPartialResults = true
        recognitionRequest = req

        let inputNode = audioEngine.inputNode
        let format = inputNode.outputFormat(forBus: 0)
        guard format.sampleRate > 0 && format.channelCount > 0 else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
                guard let self, self.voiceLoopActive, self.voicePassToken == passToken else { return }
                self.beginRecognitionPass()
            }
            return
        }

        inputNode.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
            req.append(buffer)
        }

        audioEngine.prepare()
        do {
            try audioEngine.start()
        } catch {
            inputNode.removeTap(onBus: 0)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
                guard let self, self.voiceLoopActive, self.voicePassToken == passToken else { return }
                self.beginRecognitionPass()
            }
            return
        }

        recognitionTask = recognizer.recognitionTask(with: req) { [weak self] result, error in
            DispatchQueue.main.async {
                guard let self, self.voiceLoopActive, self.voicePassToken == passToken else { return }
                if let result {
                    let spoken = result.bestTranscription.formattedString
                    let isFinal = result.isFinal
                    let segs = result.bestTranscription.segments
                    let confScores = segs.map { Double($0.confidence) }.filter { $0 > 0.0 }
                    let avgConf = confScores.isEmpty ? (isFinal ? 0.65 : 0.85) : (confScores.reduce(0.0, +) / Double(confScores.count))
                    self.forwardTranscript(spoken, isFinal: isFinal, confidence: avgConf)
                    if isFinal {
                        self.restartVoicePass(expectedToken: passToken)
                        return
                    }
                }
                if error != nil {
                    self.restartVoicePass(expectedToken: passToken)
                }
            }
        }
    }

    private func restartVoicePass(expectedToken: UInt64) {
        if !Thread.isMainThread {
            DispatchQueue.main.async { [weak self] in
                self?.restartVoicePass(expectedToken: expectedToken)
            }
            return
        }
        guard voiceLoopActive, voicePassToken == expectedToken else { return }
        voicePassToken &+= 1
        let scheduledToken = voicePassToken
        if audioEngine.isRunning {
            audioEngine.stop()
        }
        audioEngine.inputNode.removeTap(onBus: 0)
        recognitionRequest?.endAudio()
        recognitionRequest = nil
        recognitionTask?.cancel()
        recognitionTask = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [weak self] in
            guard let self, self.voiceLoopActive, self.voicePassToken == scheduledToken else { return }
            self.beginRecognitionPass()
        }
    }

    private func stopNativeVoice() {
        voiceLoopActive = false
        voicePassToken &+= 1
        if audioEngine.isRunning {
            audioEngine.stop()
        }
        audioEngine.inputNode.removeTap(onBus: 0)
        recognitionRequest?.endAudio()
        recognitionRequest = nil
        recognitionTask?.cancel()
        recognitionTask = nil
    }

    private func forwardTranscript(_ text: String, isFinal: Bool, confidence: Double = 0.85) {
        guard let data = try? JSONSerialization.data(withJSONObject: ["text": text]),
              let json = String(data: data, encoding: .utf8) else { return }
        let confLiteral = String(format: "%.3f", confidence)
        let script = "window.gestureFlowVoice && window.gestureFlowVoice.handleTranscript((\(json)).text, \(isFinal ? "true" : "false"), \(confLiteral));"
        DispatchQueue.main.async { [weak self] in
            self?.webView?.evaluateJavaScript(script, completionHandler: nil)
        }
    }
}
