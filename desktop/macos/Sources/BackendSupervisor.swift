import CFNetwork
import Darwin
import Foundation

enum BackendError: LocalizedError {
    case missingVenv(URL)
    case missingWebBuild(URL)
    case failedToAllocatePort
    case launchFailed(String)
    case exitedEarly(Int32, String)
    case startupTimeout(String)

    var errorDescription: String? {
        switch self {
        case .missingVenv(let root):
            return "未在项目目录 \(root.path) 中找到 .venv 虚拟环境。请先双击运行一次「启动衢有礼.command」或在终端创建 .venv 后重试。"
        case .missingWebBuild(let root):
            return "未找到前端构建产物 \(root.appendingPathComponent("web/dist/index.html").path)。请先执行 pnpm --dir web build。"
        case .failedToAllocatePort:
            return "无法在 127.0.0.1 分配可用本地端口。"
        case .launchFailed(let message):
            return "无法启动本地后端进程：\(message)"
        case .exitedEarly(let code, let tail):
            return "本地后端启动后异常退出（退出码 \(code)）。\n\n\(tail)"
        case .startupTimeout(let tail):
            return "等待本地工坊后端就绪超时。\n\n\(tail)"
        }
    }
}

final class BackendSupervisor {
    private let lock = NSLock()
    private var process: Process?
    private var processGroupID: pid_t?
    private var logLines: [String] = []
    private var logHandle: FileHandle?
    private var stoppingIntentionally = false
    private var hasStartedHealthy = false
    private(set) var port: UInt16 = 0
    private(set) var baseURL: URL?
    let logFileURL: URL
    var onUnexpectedTermination: (@MainActor (Int32, String) -> Void)?

    init() {
        let logsDir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/QuYouliStudio", isDirectory: true)
        try? FileManager.default.createDirectory(at: logsDir, withIntermediateDirectories: true)
        self.logFileURL = logsDir.appendingPathComponent("backend.log")
    }

    var isRunning: Bool {
        lock.lock()
        defer { lock.unlock() }
        return process?.isRunning ?? false
    }

    func recentLogs(maxLines: Int = 40) -> String {
        lock.lock()
        defer { lock.unlock() }
        return logLines.suffix(maxLines).joined(separator: "\n")
    }

    private func appendLog(_ text: String) {
        let normalized = text.replacingOccurrences(of: "\r\n", with: "\n")
        let lines = normalized.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        lock.lock()
        for line in lines where !line.isEmpty {
            logLines.append(line)
        }
        if logLines.count > 300 {
            logLines.removeFirst(logLines.count - 300)
        }
        if let data = normalized.data(using: .utf8) {
            try? logHandle?.write(contentsOf: data)
        }
        lock.unlock()
    }

    private func resetLogFile(projectRoot: URL, port: UInt16) {
        let fm = FileManager.default
        if !fm.fileExists(atPath: logFileURL.path) {
            fm.createFile(atPath: logFileURL.path, contents: nil)
        }
        lock.lock()
        try? logHandle?.close()
        logLines.removeAll()
        if let handle = try? FileHandle(forWritingTo: logFileURL) {
            _ = try? handle.truncate(atOffset: 0)
            let banner = "=== 衢有礼内容工坊 Desktop Backend (\(ISO8601DateFormatter().string(from: Date()))) ===\nproject_root=\(projectRoot.path)\nport=\(port)\n\n"
            if let data = banner.data(using: .utf8) {
                try? handle.write(contentsOf: data)
            }
            logHandle = handle
        }
        lock.unlock()
    }

    static func isPortAvailable(_ port: UInt16) -> Bool {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return false }
        defer { close(fd) }

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        addr.sin_addr = in_addr(s_addr: inet_addr("127.0.0.1"))

        let result = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        return result == 0
    }

    static func allocateLoopbackPort(preferred: UInt16? = 8765) -> UInt16? {
        if let preferred {
            if isPortAvailable(preferred) {
                return preferred
            }
            for offset: UInt16 in 1...20 {
                let candidate = preferred &+ offset
                if candidate > 1024 && isPortAvailable(candidate) {
                    return candidate
                }
            }
        }

        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        defer { close(fd) }

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = 0
        addr.sin_addr = in_addr(s_addr: inet_addr("127.0.0.1"))

        let bindResult = withUnsafePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        guard bindResult == 0 else { return nil }

        var boundAddr = sockaddr_in()
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let nameResult = withUnsafeMutablePointer(to: &boundAddr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                getsockname(fd, $0, &len)
            }
        }
        guard nameResult == 0 else { return nil }
        return UInt16(bigEndian: boundAddr.sin_port)
    }

    /// Propagate macOS system HTTP(S) proxy settings before adding loopback NO_PROXY.
    /// Setting NO_PROXY alone without HTTP_PROXY/HTTPS_PROXY causes Python's
    /// urllib.request.getproxies() to short-circuit and ignore macOS system proxies.
    static func applySystemProxyEnvironment(to env: inout [String: String]) {
        if let settings = CFNetworkCopySystemProxySettings()?.takeRetainedValue() as? [String: Any] {
            let hasHttpEnv = !(env["HTTP_PROXY"] ?? env["http_proxy"] ?? "").isEmpty
            if !hasHttpEnv,
               let enabled = settings[kCFNetworkProxiesHTTPEnable as String] as? NSNumber,
               enabled.intValue != 0,
               let host = (settings[kCFNetworkProxiesHTTPProxy as String] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines),
               !host.isEmpty,
               let port = settings[kCFNetworkProxiesHTTPPort as String] as? NSNumber,
               port.intValue > 0
            {
                let formattedHost = host.contains(":") ? "[\(host)]" : host
                let url = "http://\(formattedHost):\(port.intValue)"
                env["HTTP_PROXY"] = url
                env["http_proxy"] = url
            }

            let hasHttpsEnv = !(env["HTTPS_PROXY"] ?? env["https_proxy"] ?? "").isEmpty
            if !hasHttpsEnv,
               let enabled = settings[kCFNetworkProxiesHTTPSEnable as String] as? NSNumber,
               enabled.intValue != 0,
               let host = (settings[kCFNetworkProxiesHTTPSProxy as String] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines),
               !host.isEmpty,
               let port = settings[kCFNetworkProxiesHTTPSPort as String] as? NSNumber,
               port.intValue > 0
            {
                let formattedHost = host.contains(":") ? "[\(host)]" : host
                let url = "http://\(formattedHost):\(port.intValue)"
                env["HTTPS_PROXY"] = url
                env["https_proxy"] = url
            }
        }

        let hasAnyProxy = ["HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"]
            .contains { !(env[$0] ?? "").isEmpty }
        let existingNoProxy = env["NO_PROXY"] ?? env["no_proxy"] ?? ""
        if hasAnyProxy || !existingNoProxy.isEmpty {
            let loopbackNoProxy = "127.0.0.1,localhost"
            env["NO_PROXY"] = existingNoProxy.isEmpty ? loopbackNoProxy : "\(existingNoProxy),\(loopbackNoProxy)"
            env["no_proxy"] = env["NO_PROXY"]
        }
    }

    func start(projectRoot: URL, preferredPort: UInt16? = 8765) async throws -> URL {
        stop()

        guard let launcher = WorkspaceResolver.studioExecutable(in: projectRoot) else {
            throw BackendError.missingVenv(projectRoot)
        }
        let webIndex = projectRoot.appendingPathComponent("web/dist/index.html")
        guard FileManager.default.fileExists(atPath: webIndex.path) else {
            throw BackendError.missingWebBuild(projectRoot)
        }
        guard let selectedPort = Self.allocateLoopbackPort(preferred: preferredPort) else {
            throw BackendError.failedToAllocatePort
        }

        resetLogFile(projectRoot: projectRoot, port: selectedPort)

        let proc = Process()
        proc.executableURL = launcher.executable
        proc.arguments = launcher.baseArgs + [
            "studio",
            "--host", "127.0.0.1",
            "--port", String(selectedPort),
        ]
        proc.currentDirectoryURL = projectRoot

        var env = ProcessInfo.processInfo.environment
        env["PATH"] = WorkspaceResolver.buildDesktopPath(existingPath: env["PATH"])
        env["PYTHONUNBUFFERED"] = "1"
        env["QUZHOU_DESKTOP_APP"] = "1"
        Self.applySystemProxyEnvironment(to: &env)
        proc.environment = env

        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty {
                handle.readabilityHandler = nil
                return
            }
            if let text = String(data: data, encoding: .utf8) {
                self?.appendLog(text)
            }
        }

        do {
            try proc.run()
        } catch {
            pipe.fileHandleForReading.readabilityHandler = nil
            throw BackendError.launchFailed(error.localizedDescription)
        }

        let pid = proc.processIdentifier
        let isolatedGroupID: pid_t? = (pid > 0 && setpgid(pid, pid) == 0) ? pid : nil

        let url = URL(string: "http://127.0.0.1:\(selectedPort)")!
        lock.withLock {
            self.process = proc
            self.processGroupID = isolatedGroupID
            self.stoppingIntentionally = false
            self.hasStartedHealthy = false
            self.port = selectedPort
            self.baseURL = url
        }

        proc.terminationHandler = { [weak self] terminatedProc in
            guard let self else { return }
            let shouldNotify: Bool = self.lock.withLock {
                guard self.process === terminatedProc else { return false }
                let intentional = self.stoppingIntentionally
                let wasHealthy = self.hasStartedHealthy
                self.process = nil
                self.processGroupID = nil
                self.hasStartedHealthy = false
                self.port = 0
                self.baseURL = nil
                return !intentional && wasHealthy
            }
            if shouldNotify, let callback = self.onUnexpectedTermination {
                let code = terminatedProc.terminationStatus
                let tail = self.recentLogs(maxLines: 25)
                Task { @MainActor in
                    callback(code, tail)
                }
            }
        }

        do {
            try await waitUntilHealthy(baseURL: url, process: proc, timeoutSeconds: 18.0)
        } catch {
            stop()
            throw error
        }
        lock.withLock {
            if self.process === proc {
                self.hasStartedHealthy = true
            }
        }
        return url
    }

    private func waitUntilHealthy(baseURL: URL, process: Process, timeoutSeconds: TimeInterval) async throws {
        let healthURL = baseURL.appendingPathComponent("api/health")
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 1.0
        config.timeoutIntervalForResource = 1.0
        config.connectionProxyDictionary = [:]
        let session = URLSession(configuration: config)
        defer { session.invalidateAndCancel() }

        let deadline = Date().addingTimeInterval(timeoutSeconds)
        while Date() < deadline {
            if !process.isRunning {
                let tail = recentLogs(maxLines: 20)
                throw BackendError.exitedEarly(process.terminationStatus, tail)
            }
            do {
                var request = URLRequest(url: healthURL)
                request.cachePolicy = .reloadIgnoringLocalAndRemoteCacheData
                let (data, response) = try await session.data(for: request)
                if let http = response as? HTTPURLResponse, http.statusCode == 200,
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   (json["status"] as? String) == "ok"
                {
                    return
                }
            } catch {
                // Server is still starting up; retry shortly.
            }
            try await Task.sleep(nanoseconds: 150_000_000)
        }
        throw BackendError.startupTimeout(recentLogs(maxLines: 20))
    }

    func fetchActiveJobsCount() async -> Int {
        guard let baseURL else { return 0 }
        let healthURL = baseURL.appendingPathComponent("api/health")
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 0.8
        config.timeoutIntervalForResource = 0.8
        config.connectionProxyDictionary = [:]
        let session = URLSession(configuration: config)
        defer { session.invalidateAndCancel() }

        do {
            let (data, response) = try await session.data(from: healthURL)
            if let http = response as? HTTPURLResponse, http.statusCode == 200,
               let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let count = json["active_jobs"] as? Int
            {
                return count
            }
        } catch {
            return 0
        }
        return 0
    }

    func stop() {
        lock.lock()
        stoppingIntentionally = true
        hasStartedHealthy = false
        let proc = process
        let pgid = processGroupID
        process = nil
        processGroupID = nil
        port = 0
        baseURL = nil
        let handle = logHandle
        logHandle = nil
        lock.unlock()

        if let proc {
            proc.terminationHandler = nil
            if proc.isRunning {
                if let pgid, pgid > 0 {
                    killpg(pgid, SIGTERM)
                } else {
                    proc.terminate()
                }
                let deadline = Date().addingTimeInterval(2.5)
                while proc.isRunning && Date() < deadline {
                    usleep(50_000)
                }
                if proc.isRunning {
                    if let pgid, pgid > 0 {
                        killpg(pgid, SIGKILL)
                    } else {
                        kill(proc.processIdentifier, SIGKILL)
                    }
                    proc.waitUntilExit()
                }
            }
            if let pipe = proc.standardOutput as? Pipe {
                pipe.fileHandleForReading.readabilityHandler = nil
            }
        }
        try? handle?.close()
    }
}
