import AppKit
import Foundation

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    private let options: LaunchOptions
    private let supervisor = BackendSupervisor()
    private var windowController: StudioWindowController?
    private var projectRoot: URL?
    private var signalSources: [DispatchSourceSignal] = []
    private var allowTerminateImmediately = false
    private var bootGeneration: UInt64 = 0

    init(options: LaunchOptions) {
        self.options = options
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        installSignalHandlers()
        setupMainMenu()

        supervisor.onUnexpectedTermination = { [weak self] code, logTail in
            guard let self else { return }
            let detail = "本地工坊服务意外退出（退出码 \(code)）。\n\n\(logTail)"
            if self.options.smokeTest {
                self.finishSmokeTest(success: false, payload: ["error": detail])
            } else {
                self.windowController?.showError(title: "本地工坊服务已中断", detail: detail)
            }
        }

        let controller = StudioWindowController(
            onRetry: { [weak self] in self?.bootStudio() },
            onViewLogs: { [weak self] in self?.openBackendLog() },
            onChooseFolder: { [weak self] in self?.chooseProjectFolder() },
            projectRootProvider: { [weak self] in self?.projectRoot }
        )
        self.windowController = controller

        if options.smokeTest {
            controller.window?.orderBack(nil)
        } else {
            controller.showWindow(nil)
            NSApp.activate(ignoringOtherApps: true)
        }

        bootStudio()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag {
            windowController?.showWindow(nil)
        }
        windowController?.window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if allowTerminateImmediately || options.smokeTest || !supervisor.isRunning {
            return .terminateNow
        }

        Task { @MainActor [weak self] in
            guard let self else {
                NSApp.reply(toApplicationShouldTerminate: true)
                return
            }
            let activeJobs = await self.supervisor.fetchActiveJobsCount()
            if activeJobs > 0 {
                let alert = NSAlert()
                alert.alertStyle = .warning
                alert.messageText = "当前有 \(activeJobs) 个渲染任务正在进行"
                alert.informativeText = "退出「衢有礼内容工坊」会立即停止本地工坊后端并中断渲染。确定要退出吗？"
                alert.addButton(withTitle: "继续渲染")
                alert.addButton(withTitle: "仍要退出")
                let response = alert.runModal()
                let shouldQuit = (response == .alertSecondButtonReturn)
                self.allowTerminateImmediately = shouldQuit
                NSApp.reply(toApplicationShouldTerminate: shouldQuit)
            } else {
                self.allowTerminateImmediately = true
                NSApp.reply(toApplicationShouldTerminate: true)
            }
        }
        return .terminateLater
    }

    func applicationWillTerminate(_ notification: Notification) {
        windowController?.cleanup()
        supervisor.stop()
    }

    private func installSignalHandlers() {
        for sig in [SIGINT, SIGTERM] {
            signal(sig, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: sig, queue: .main)
            source.setEventHandler { [weak self] in
                self?.allowTerminateImmediately = true
                self?.supervisor.stop()
                NSApp.terminate(nil)
            }
            source.resume()
            signalSources.append(source)
        }
    }

    private func bootStudio() {
        guard let controller = windowController else { return }

        if projectRoot == nil {
            projectRoot = WorkspaceResolver.resolveProjectRoot(override: options.projectRootOverride)
        }
        if projectRoot == nil && !options.smokeTest {
            projectRoot = WorkspaceResolver.promptForProjectRoot()
        }

        guard let root = projectRoot else {
            let msg = "未找到「衢有礼」项目根目录（需要包含 pyproject.toml 与 src/quzhou_ip/studio_server.py）。"
            if options.smokeTest {
                finishSmokeTest(success: false, payload: ["error": msg])
            } else {
                controller.showError(title: "未定位到项目目录", detail: msg)
            }
            return
        }

        bootGeneration &+= 1
        let currentGeneration = bootGeneration

        controller.showLoading(
            title: "正在启动衢有礼内容工坊…",
            detail: "工作区：\(root.lastPathComponent) · 正在拉起本机工坊后端"
        )

        Task { @MainActor [weak self] in
            guard let self else { return }
            do {
                let url = try await self.supervisor.start(
                    projectRoot: root,
                    preferredPort: self.options.preferredPort ?? (self.options.smokeTest ? nil : 8765)
                )
                guard self.bootGeneration == currentGeneration else { return }
                if self.options.smokeTest {
                    controller.loadStudio(
                        url: url,
                        onFinish: { [weak self] in
                            self?.runSmokeTestAssertions(baseURL: url)
                        },
                        onFail: { [weak self] error in
                            self?.finishSmokeTest(success: false, payload: ["error": error.localizedDescription])
                        }
                    )
                } else {
                    controller.loadStudio(url: url)
                }
            } catch {
                guard self.bootGeneration == currentGeneration else { return }
                if self.options.smokeTest {
                    self.finishSmokeTest(success: false, payload: ["error": error.localizedDescription])
                } else {
                    controller.showError(title: "本地工坊启动失败", detail: error.localizedDescription)
                }
            }
        }
    }

    private func runSmokeTestAssertions(baseURL: URL) {
        guard let controller = windowController else {
            finishSmokeTest(success: false, payload: ["error": "missing windowController"])
            return
        }

        Task { @MainActor [weak self] in
            guard let self else { return }
            do {
                // Give React a brief moment to hydrate and fetch /api/overview.
                try await Task.sleep(nanoseconds: 600_000_000)
                let js = """
                const overviewResp = await fetch('/api/overview', { cache: 'no-store' });
                const overview = await overviewResp.json();
                const statusResp = await fetch('/local/chat/status', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: '{}'
                });
                const chatStatus = await statusResp.json();
                return {
                  title: document.title,
                  href: window.location.href,
                  isDesktopBridge: Boolean(window.quyouliDesktop && window.quyouliDesktop.isDesktop),
                  platform: window.quyouliDesktop ? window.quyouliDesktop.platform : null,
                  overviewOk: overviewResp.ok,
                  desktopCapability: Boolean(overview.capabilities && overview.capabilities.desktop_app),
                  chatWorkspace: Boolean(overview.capabilities && overview.capabilities.chat_workspace),
                  workspaceName: overview.capabilities ? overview.capabilities.workspace_name : '',
                  chatStatusOk: statusResp.ok,
                  chatStatusCode: statusResp.status,
                  claudeStatus: typeof chatStatus.claude === 'string' ? chatStatus.claude : '',
                  codexStatus: typeof chatStatus.codex === 'string' ? chatStatus.codex : '',
                  rootTextLength: (document.body.innerText || '').trim().length
                };
                """
                let raw = try await controller.evaluateJavaScript(js)
                var report = (raw as? [String: Any]) ?? [:]
                report["base_url"] = baseURL.absoluteString
                report["port"] = Int(self.supervisor.port)
                report["windowAutosaveName"] = controller.window?.frameAutosaveName ?? ""
                report["minWidth"] = Int(controller.window?.minSize.width ?? 0)
                report["minHeight"] = Int(controller.window?.minSize.height ?? 0)
                let ok = (report["overviewOk"] as? Bool ?? false)
                    && (report["chatStatusOk"] as? Bool ?? false)
                    && (report["isDesktopBridge"] as? Bool ?? false)
                    && (report["desktopCapability"] as? Bool ?? false)
                    && (report["chatWorkspace"] as? Bool ?? false)
                    && ((report["title"] as? String ?? "").contains("衢有礼"))
                    && ((report["rootTextLength"] as? Int ?? 0) > 20)
                self.finishSmokeTest(success: ok, payload: report)
            } catch {
                self.finishSmokeTest(success: false, payload: ["error": error.localizedDescription])
            }
        }
    }

    private func finishSmokeTest(success: Bool, payload: [String: Any]) {
        supervisor.stop()
        var output = payload
        output["ok"] = success
        output["backend_stopped"] = !supervisor.isRunning
        if let data = try? JSONSerialization.data(withJSONObject: output, options: [.prettyPrinted, .sortedKeys]),
           let text = String(data: data, encoding: .utf8)
        {
            print(text)
            fflush(stdout)
        }
        exit(success ? 0 : 1)
    }

    private func setupMainMenu() {
        let mainMenu = NSMenu()

        // App Menu
        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu(title: "衢有礼内容工坊")
        appMenu.addItem(withTitle: "关于衢有礼内容工坊", action: #selector(showAboutPanel), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "隐藏衢有礼内容工坊", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let hideOthers = appMenu.addItem(withTitle: "隐藏其他", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        hideOthers.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "全部显示", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "退出衢有礼内容工坊", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        // File Menu
        let fileMenuItem = NSMenuItem()
        mainMenu.addItem(fileMenuItem)
        let fileMenu = NSMenu(title: "文件")
        let openProject = fileMenu.addItem(withTitle: "在访达中打开项目目录", action: #selector(openProjectFolder), keyEquivalent: "o")
        openProject.keyEquivalentModifierMask = [.command, .shift]
        fileMenu.addItem(withTitle: "打开成片输出目录 (output)", action: #selector(openOutputFolder), keyEquivalent: "")
        fileMenu.addItem(withTitle: "更改项目目录…", action: #selector(chooseProjectFolder), keyEquivalent: "")
        fileMenu.addItem(.separator())
        let openBrowser = fileMenu.addItem(withTitle: "在默认浏览器中打开", action: #selector(openInBrowser), keyEquivalent: "b")
        openBrowser.keyEquivalentModifierMask = [.command, .shift]
        fileMenu.addItem(withTitle: "查看本地后端日志", action: #selector(openBackendLog), keyEquivalent: "")
        fileMenu.addItem(.separator())
        fileMenu.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        fileMenuItem.submenu = fileMenu

        // Edit Menu (essential for Cmd+C/V/X/A/Z inside WKWebView!)
        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = editMenu.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu

        // View Menu
        let viewMenuItem = NSMenuItem()
        mainMenu.addItem(viewMenuItem)
        let viewMenu = NSMenu(title: "视图")
        viewMenu.addItem(withTitle: "刷新页面", action: #selector(reloadPage), keyEquivalent: "r")
        let hardReload = viewMenu.addItem(withTitle: "强制刷新", action: #selector(hardReloadPage), keyEquivalent: "r")
        hardReload.keyEquivalentModifierMask = [.command, .shift]
        viewMenu.addItem(.separator())
        viewMenu.addItem(withTitle: "放大", action: #selector(zoomIn), keyEquivalent: "=")
        viewMenu.addItem(withTitle: "缩小", action: #selector(zoomOut), keyEquivalent: "-")
        viewMenu.addItem(withTitle: "实际大小", action: #selector(resetZoom), keyEquivalent: "0")
        viewMenu.addItem(.separator())
        viewMenu.addItem(withTitle: "重启本地工坊后端", action: #selector(restartBackend), keyEquivalent: "")
        viewMenu.addItem(.separator())
        let fullScreen = viewMenu.addItem(withTitle: "进入/退出全屏", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.control, .command]
        viewMenuItem.submenu = viewMenu

        // Window Menu
        let windowMenuItem = NSMenuItem()
        mainMenu.addItem(windowMenuItem)
        let windowMenu = NSMenu(title: "窗口")
        windowMenu.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        windowMenu.addItem(.separator())
        windowMenu.addItem(withTitle: "前置全部窗口", action: #selector(NSApplication.arrangeInFront(_:)), keyEquivalent: "")
        windowMenuItem.submenu = windowMenu
        NSApp.windowsMenu = windowMenu

        NSApp.mainMenu = mainMenu
    }

    @objc private func showAboutPanel() {
        let portInfo = supervisor.port > 0 ? "http://127.0.0.1:\(supervisor.port)" : "未启动"
        let rootInfo = projectRoot?.path ?? "未选择"
        let alert = NSAlert()
        alert.messageText = "衢有礼内容工坊（macOS 原生桌面端）"
        alert.informativeText = """
        南孔圣地·衢州有礼 AI 文旅数字人内容工坊
        支持本机 Claude Code / Codex 原生流式编排、工作区权限分级与多轮会话续接。

        本地服务：\(portInfo)
        项目目录：\(rootInfo)
        后端日志：\(supervisor.logFileURL.path)
        """
        alert.icon = NSApp.applicationIconImage
        alert.addButton(withTitle: "好")
        alert.runModal()
    }

    @objc private func openProjectFolder() {
        guard let root = projectRoot else { return }
        NSWorkspace.shared.open(root)
    }

    @objc private func openOutputFolder() {
        guard let root = projectRoot else { return }
        let outDir = root.appendingPathComponent("output", isDirectory: true)
        try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
        NSWorkspace.shared.open(outDir)
    }

    @objc private func chooseProjectFolder() {
        if let selected = WorkspaceResolver.promptForProjectRoot(initialDirectory: projectRoot) {
            projectRoot = selected
            bootStudio()
        }
    }

    @objc private func openInBrowser() {
        if let url = supervisor.baseURL {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func copyStudioURL() {
        guard let url = supervisor.baseURL else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(url.absoluteString, forType: .string)
        windowController?.showToast("已复制地址：\(url.absoluteString)")
    }

    @objc private func openBackendLog() {
        if FileManager.default.fileExists(atPath: supervisor.logFileURL.path) {
            NSWorkspace.shared.open(supervisor.logFileURL)
        } else {
            NSWorkspace.shared.open(supervisor.logFileURL.deletingLastPathComponent())
        }
    }

    @objc private func reloadPage() {
        windowController?.reloadPage(ignoringCache: false)
    }

    @objc private func hardReloadPage() {
        windowController?.reloadPage(ignoringCache: true)
    }

    @objc private func zoomIn() {
        windowController?.zoomIn()
    }

    @objc private func zoomOut() {
        windowController?.zoomOut()
    }

    @objc private func resetZoom() {
        windowController?.resetZoom()
    }

    @objc private func restartBackend() {
        bootStudio()
    }
}
