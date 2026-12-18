import AppKit
import Foundation
import WebKit

private final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?

    init(delegate: WKScriptMessageHandler) {
        self.delegate = delegate
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}

@MainActor
final class StudioWindowController: NSWindowController {
    static let frameAutosaveName = "QuYouliStudioMainWindow"
    static let minimumWindowSize = NSSize(width: 1020, height: 680)
    private static let maxWebContentRecoveryAttempts = 3

    private let webView: WKWebView
    private let overlayView: NSVisualEffectView
    private let statusIconView: NSImageView
    private let statusTitleLabel: NSTextField
    private let statusDetailLabel: NSTextField
    private let spinner: NSProgressIndicator
    private let actionStack: NSStackView
    private let retryButton: NSButton
    private let logButton: NSButton
    private let folderButton: NSButton
    private let toastLabel: NSTextField

    private var downloadDestinations: [ObjectIdentifier: URL] = [:]
    private var currentStudioURL: URL?
    private var toastDismissWorkItem: DispatchWorkItem?
    private var webContentCrashCount = 0
    private var onRetry: (() -> Void)?
    private var onViewLogs: (() -> Void)?
    private var onChooseFolder: (() -> Void)?
    private var onPageDidFinish: (() -> Void)?
    private var onPageDidFail: ((Error) -> Void)?
    private var projectRootProvider: (() -> URL?)?

    init(
        onRetry: @escaping () -> Void,
        onViewLogs: @escaping () -> Void,
        onChooseFolder: @escaping () -> Void,
        projectRootProvider: @escaping () -> URL?
    ) {
        self.onRetry = onRetry
        self.onViewLogs = onViewLogs
        self.onChooseFolder = onChooseFolder
        self.projectRootProvider = projectRootProvider

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.mediaTypesRequiringUserActionForPlayback = []
        config.preferences.isElementFullscreenEnabled = true

        let bridgeScript = WKUserScript(
            source: """
            window.quyouliDesktop = Object.freeze({
              isDesktop: true,
              platform: 'macos',
              revealInFinder(path) {
                window.webkit?.messageHandlers?.quyouliDesktop?.postMessage({ action: 'revealInFinder', path: String(path || '') });
              },
              openExternal(url) {
                window.webkit?.messageHandlers?.quyouliDesktop?.postMessage({ action: 'openExternal', url: String(url || '') });
              },
              copyText(text) {
                window.webkit?.messageHandlers?.quyouliDesktop?.postMessage({ action: 'copyText', text: String(text || '') });
              }
            });
            """,
            injectionTime: .atDocumentStart,
            forMainFrameOnly: false
        )
        config.userContentController.addUserScript(bridgeScript)

        self.webView = WKWebView(frame: .zero, configuration: config)
        self.overlayView = NSVisualEffectView()
        self.statusIconView = NSImageView()
        self.statusTitleLabel = NSTextField(labelWithString: "正在启动衢有礼内容工坊…")
        self.statusDetailLabel = NSTextField(wrappingLabelWithString: "正在拉起本机工坊服务并加载 24 处衢州实景素材库")
        self.spinner = NSProgressIndicator()
        self.actionStack = NSStackView()
        self.retryButton = NSButton(title: "重试启动", target: nil, action: nil)
        self.logButton = NSButton(title: "查看后端日志", target: nil, action: nil)
        self.folderButton = NSButton(title: "选择项目目录…", target: nil, action: nil)
        self.toastLabel = NSTextField(labelWithString: "")

        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1440, height: 920),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "衢有礼内容工坊"
        window.minSize = Self.minimumWindowSize
        window.center()
        window.setFrameAutosaveName(Self.frameAutosaveName)
        window.isReleasedWhenClosed = false
        window.tabbingMode = .disallowed
        window.collectionBehavior = [.fullScreenPrimary]

        super.init(window: window)

        self.shouldCascadeWindows = false
        self.windowFrameAutosaveName = Self.frameAutosaveName
        ensureWindowVisibleOnScreen()

        config.userContentController.add(WeakScriptMessageHandler(delegate: self), name: "quyouliDesktop")
        webView.uiDelegate = self
        webView.navigationDelegate = self
        webView.allowsBackForwardNavigationGestures = false
        if #available(macOS 13.3, *) {
            webView.isInspectable = true
        }

        setupLayout()
    }

    func cleanup() {
        toastDismissWorkItem?.cancel()
        toastDismissWorkItem = nil
        webView.configuration.userContentController.removeScriptMessageHandler(forName: "quyouliDesktop")
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func setupLayout() {
        guard let contentView = window?.contentView else { return }

        webView.translatesAutoresizingMaskIntoConstraints = false
        contentView.addSubview(webView)

        overlayView.translatesAutoresizingMaskIntoConstraints = false
        overlayView.material = .windowBackground
        overlayView.blendingMode = .withinWindow
        overlayView.state = .active
        contentView.addSubview(overlayView)

        statusIconView.translatesAutoresizingMaskIntoConstraints = false
        statusIconView.image = NSApp.applicationIconImage
        statusIconView.imageScaling = .scaleProportionallyUpOrDown

        statusTitleLabel.font = NSFont.systemFont(ofSize: 20, weight: .semibold)
        statusTitleLabel.alignment = .center
        statusTitleLabel.textColor = .labelColor

        statusDetailLabel.font = NSFont.systemFont(ofSize: 13)
        statusDetailLabel.alignment = .center
        statusDetailLabel.textColor = .secondaryLabelColor
        statusDetailLabel.maximumNumberOfLines = 10
        statusDetailLabel.preferredMaxLayoutWidth = 540

        spinner.style = .spinning
        spinner.controlSize = .regular
        spinner.isDisplayedWhenStopped = false

        retryButton.bezelStyle = .rounded
        retryButton.keyEquivalent = "\r"
        retryButton.target = self
        retryButton.action = #selector(handleRetryClick)

        logButton.bezelStyle = .rounded
        logButton.target = self
        logButton.action = #selector(handleLogClick)

        folderButton.bezelStyle = .rounded
        folderButton.target = self
        folderButton.action = #selector(handleFolderClick)

        actionStack.orientation = .horizontal
        actionStack.spacing = 10
        actionStack.addArrangedSubview(retryButton)
        actionStack.addArrangedSubview(logButton)
        actionStack.addArrangedSubview(folderButton)
        actionStack.isHidden = true

        let cardStack = NSStackView(views: [statusIconView, statusTitleLabel, statusDetailLabel, spinner, actionStack])
        cardStack.orientation = .vertical
        cardStack.alignment = .centerX
        cardStack.spacing = 14
        cardStack.translatesAutoresizingMaskIntoConstraints = false
        overlayView.addSubview(cardStack)

        toastLabel.translatesAutoresizingMaskIntoConstraints = false
        toastLabel.wantsLayer = true
        toastLabel.layer?.backgroundColor = NSColor.windowBackgroundColor.withAlphaComponent(0.94).cgColor
        toastLabel.layer?.cornerRadius = 10
        toastLabel.layer?.borderWidth = 1
        toastLabel.layer?.borderColor = NSColor.separatorColor.cgColor
        toastLabel.font = NSFont.systemFont(ofSize: 12, weight: .medium)
        toastLabel.textColor = .labelColor
        toastLabel.alignment = .center
        toastLabel.isHidden = true
        toastLabel.alphaValue = 0
        contentView.addSubview(toastLabel)

        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: contentView.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: contentView.trailingAnchor),
            webView.topAnchor.constraint(equalTo: contentView.topAnchor),
            webView.bottomAnchor.constraint(equalTo: contentView.bottomAnchor),

            overlayView.leadingAnchor.constraint(equalTo: contentView.leadingAnchor),
            overlayView.trailingAnchor.constraint(equalTo: contentView.trailingAnchor),
            overlayView.topAnchor.constraint(equalTo: contentView.topAnchor),
            overlayView.bottomAnchor.constraint(equalTo: contentView.bottomAnchor),

            statusIconView.widthAnchor.constraint(equalToConstant: 84),
            statusIconView.heightAnchor.constraint(equalToConstant: 84),

            cardStack.centerXAnchor.constraint(equalTo: overlayView.centerXAnchor),
            cardStack.centerYAnchor.constraint(equalTo: overlayView.centerYAnchor),
            cardStack.widthAnchor.constraint(lessThanOrEqualToConstant: 580),

            toastLabel.centerXAnchor.constraint(equalTo: contentView.centerXAnchor),
            toastLabel.bottomAnchor.constraint(equalTo: contentView.bottomAnchor, constant: -24),
            toastLabel.heightAnchor.constraint(greaterThanOrEqualToConstant: 32),
            toastLabel.widthAnchor.constraint(greaterThanOrEqualToConstant: 240),
        ])
    }

    func showLoading(title: String = "正在启动衢有礼内容工坊…", detail: String) {
        statusTitleLabel.stringValue = title
        statusDetailLabel.stringValue = detail
        actionStack.isHidden = true
        spinner.startAnimation(nil)
        overlayView.alphaValue = 1
        overlayView.isHidden = false
    }

    func showError(title: String = "启动失败", detail: String) {
        statusTitleLabel.stringValue = title
        statusDetailLabel.stringValue = detail
        spinner.stopAnimation(nil)
        actionStack.isHidden = false
        overlayView.alphaValue = 1
        overlayView.isHidden = false
    }

    func loadStudio(
        url: URL,
        onFinish: (() -> Void)? = nil,
        onFail: ((Error) -> Void)? = nil
    ) {
        self.currentStudioURL = url
        self.onPageDidFinish = onFinish
        self.onPageDidFail = onFail
        var request = URLRequest(url: url)
        request.cachePolicy = .reloadIgnoringLocalCacheData
        webView.load(request)
    }

    func reloadPage(ignoringCache: Bool = false) {
        if ignoringCache {
            webView.reloadFromOrigin()
        } else {
            webView.reload()
        }
    }

    func zoomIn() {
        webView.pageZoom = min(2.0, webView.pageZoom + 0.1)
    }

    func zoomOut() {
        webView.pageZoom = max(0.6, webView.pageZoom - 0.1)
    }

    func resetZoom() {
        webView.pageZoom = 1.0
    }

    func evaluateJavaScript(_ script: String) async throws -> Any? {
        try await webView.callAsyncJavaScript(
            script,
            arguments: [:],
            in: nil,
            contentWorld: .page
        )
    }

    func currentPageTitle() -> String {
        webView.title ?? ""
    }

    func showToast(_ message: String) {
        toastDismissWorkItem?.cancel()
        toastLabel.stringValue = "  \(message)  "
        toastLabel.isHidden = false
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.18
            toastLabel.animator().alphaValue = 1
        }
        let workItem = DispatchWorkItem { [weak self] in
            guard let self else { return }
            NSAnimationContext.runAnimationGroup({ ctx in
                ctx.duration = 0.25
                self.toastLabel.animator().alphaValue = 0
            }, completionHandler: { [weak self] in
                Task { @MainActor in
                    self?.toastLabel.isHidden = true
                }
            })
        }
        toastDismissWorkItem = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.6, execute: workItem)
    }

    private func ensureWindowVisibleOnScreen() {
        guard let window else { return }
        let screens = NSScreen.screens
        guard !screens.isEmpty else { return }
        let frame = window.frame
        let intersectsAnyScreen = screens.contains { screen in
            let visible = screen.visibleFrame
            let overlap = frame.intersection(visible)
            return !overlap.isNull && overlap.width >= 200 && overlap.height >= 150
        }
        if !intersectsAnyScreen, let mainVisible = NSScreen.main?.visibleFrame {
            let clampedWidth = min(max(frame.width, Self.minimumWindowSize.width), mainVisible.width)
            let clampedHeight = min(max(frame.height, Self.minimumWindowSize.height), mainVisible.height)
            let originX = mainVisible.midX - clampedWidth / 2
            let originY = mainVisible.midY - clampedHeight / 2
            window.setFrame(NSRect(x: originX, y: originY, width: clampedWidth, height: clampedHeight), display: false)
        }
    }

    private func hideOverlaySmoothly() {
        spinner.stopAnimation(nil)
        guard !overlayView.isHidden else { return }
        NSAnimationContext.runAnimationGroup({ ctx in
            ctx.duration = 0.22
            overlayView.animator().alphaValue = 0
        }, completionHandler: { [weak self] in
            Task { @MainActor in
                self?.overlayView.isHidden = true
            }
        })
    }

    private func isLocalStudioURL(_ url: URL) -> Bool {
        guard let scheme = url.scheme?.lowercased(), scheme == "http" || scheme == "https" else {
            return false
        }
        guard let host = url.host?.lowercased() else { return false }
        return host == "127.0.0.1" || host == "localhost" || host == "::1"
    }

    private func isExternalOpenableURL(_ url: URL) -> Bool {
        guard let scheme = url.scheme?.lowercased() else { return false }
        if scheme == "mailto" {
            return true
        }
        return (scheme == "http" || scheme == "https") && !isLocalStudioURL(url)
    }

    @objc private func handleRetryClick() {
        onRetry?()
    }

    @objc private func handleLogClick() {
        onViewLogs?()
    }

    @objc private func handleFolderClick() {
        onChooseFolder?()
    }
}

extension StudioWindowController: WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String
        else { return }

        switch action {
        case "revealInFinder":
            let rawPath = (body["path"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard let root = projectRootProvider?() else { return }
            let canonicalRoot = root.resolvingSymlinksInPath().standardizedFileURL
            let candidate: URL
            if rawPath.isEmpty {
                candidate = canonicalRoot
            } else if rawPath.hasPrefix("/") {
                candidate = URL(fileURLWithPath: rawPath).resolvingSymlinksInPath().standardizedFileURL
            } else {
                candidate = canonicalRoot.appendingPathComponent(rawPath).resolvingSymlinksInPath().standardizedFileURL
            }
            let rootPath = canonicalRoot.path
            let rootPrefix = rootPath.hasSuffix("/") ? rootPath : rootPath + "/"
            let targetPath = candidate.path
            let isInsideRoot = (targetPath == rootPath) || targetPath.hasPrefix(rootPrefix)
            if isInsideRoot, FileManager.default.fileExists(atPath: targetPath) {
                NSWorkspace.shared.activateFileViewerSelecting([candidate])
            }
        case "openExternal":
            if let raw = body["url"] as? String,
               let url = URL(string: raw),
               let scheme = url.scheme?.lowercased(),
               scheme == "http" || scheme == "https" || scheme == "mailto"
            {
                NSWorkspace.shared.open(url)
            }
        case "copyText":
            if let text = body["text"] as? String {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(text, forType: .string)
            }
        default:
            break
        }
    }
}

extension StudioWindowController: WKNavigationDelegate {
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        webContentCrashCount = 0
        hideOverlaySmoothly()
        if let title = webView.title, !title.isEmpty {
            window?.title = title
        }
        onPageDidFinish?()
        onPageDidFinish = nil
        onPageDidFail = nil
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webContentCrashCount += 1
        if webContentCrashCount <= Self.maxWebContentRecoveryAttempts {
            showToast("界面渲染进程已自动恢复（第 \(webContentCrashCount) 次）")
            if let url = currentStudioURL {
                var request = URLRequest(url: url)
                request.cachePolicy = .reloadIgnoringLocalCacheData
                webView.load(request)
            } else {
                webView.reload()
            }
        } else {
            showError(
                title: "界面渲染进程异常终止",
                detail: "WebKit 渲染进程多次中断，请点击「重试启动」重新连接本地工坊服务。"
            )
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        handleNavigationError(error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        handleNavigationError(error)
    }

    private func handleNavigationError(_ error: Error) {
        let nsError = error as NSError
        if nsError.domain == NSURLErrorDomain && nsError.code == NSURLErrorCancelled {
            return
        }
        showError(title: "页面加载失败", detail: error.localizedDescription)
        onPageDidFail?(error)
        onPageDidFinish = nil
        onPageDidFail = nil
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        preferences: WKWebpagePreferences,
        decisionHandler: @escaping @MainActor (WKNavigationActionPolicy, WKWebpagePreferences) -> Void
    ) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download, preferences)
            return
        }
        if let url = navigationAction.request.url {
            if isExternalOpenableURL(url),
               (navigationAction.navigationType == .linkActivated || navigationAction.targetFrame == nil)
            {
                NSWorkspace.shared.open(url)
                decisionHandler(.cancel, preferences)
                return
            }
            if navigationAction.targetFrame == nil, isLocalStudioURL(url) {
                webView.load(navigationAction.request)
                decisionHandler(.cancel, preferences)
                return
            }
        }
        decisionHandler(.allow, preferences)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void
    ) {
        if !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }
}

extension StudioWindowController: WKUIDelegate {
    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        guard let url = navigationAction.request.url else { return nil }
        if isLocalStudioURL(url) {
            webView.load(navigationAction.request)
        } else {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor () -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = "衢有礼内容工坊"
        alert.informativeText = message
        alert.addButton(withTitle: "好")
        if let window {
            alert.beginSheetModal(for: window) { _ in completionHandler() }
        } else {
            alert.runModal()
            completionHandler()
        }
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor (Bool) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = "请确认"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        if let window {
            alert.beginSheetModal(for: window) { response in
                completionHandler(response == .alertFirstButtonReturn)
            }
        } else {
            completionHandler(alert.runModal() == .alertFirstButtonReturn)
        }
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptTextInputPanelWithPrompt prompt: String,
        defaultText: String?,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor (String?) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = prompt
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        let input = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24))
        input.stringValue = defaultText ?? ""
        alert.accessoryView = input
        if let window {
            alert.beginSheetModal(for: window) { response in
                completionHandler(response == .alertFirstButtonReturn ? input.stringValue : nil)
            }
        } else {
            let response = alert.runModal()
            completionHandler(response == .alertFirstButtonReturn ? input.stringValue : nil)
        }
    }

    func webView(
        _ webView: WKWebView,
        requestMediaCapturePermissionFor origin: WKSecurityOrigin,
        initiatedByFrame frame: WKFrameInfo,
        type: WKMediaCaptureType,
        decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void
    ) {
        if let studioHost = currentStudioURL?.host?.lowercased(),
           origin.host.lowercased() == studioHost,
           origin.port == Int(currentStudioURL?.port ?? 0)
        {
            decisionHandler(.grant)
        } else {
            decisionHandler(.prompt)
        }
    }

    func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = true
        if let window {
            panel.beginSheetModal(for: window) { response in
                completionHandler(response == .OK ? panel.urls : nil)
            }
        } else {
            completionHandler(panel.runModal() == .OK ? panel.urls : nil)
        }
    }
}

extension StudioWindowController: WKDownloadDelegate {
    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping @MainActor (URL?) -> Void
    ) {
        let savePanel = NSSavePanel()
        savePanel.title = "保存成片或素材"
        savePanel.nameFieldStringValue = suggestedFilename.isEmpty ? "quyouli_export.mp4" : suggestedFilename
        savePanel.directoryURL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        savePanel.canCreateDirectories = true

        let finish: @MainActor (NSApplication.ModalResponse) -> Void = { [weak self] result in
            if result == .OK, let dest = savePanel.url {
                self?.downloadDestinations[ObjectIdentifier(download)] = dest
                completionHandler(dest)
            } else {
                completionHandler(nil)
            }
        }

        if let window {
            savePanel.beginSheetModal(for: window, completionHandler: finish)
        } else {
            finish(savePanel.runModal())
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        let key = ObjectIdentifier(download)
        if let dest = downloadDestinations.removeValue(forKey: key) {
            showToast("已保存：\(dest.lastPathComponent)")
            NSWorkspace.shared.activateFileViewerSelecting([dest])
        } else {
            showToast("下载完成")
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloadDestinations.removeValue(forKey: ObjectIdentifier(download))
        showToast("下载失败：\(error.localizedDescription)")
    }
}
