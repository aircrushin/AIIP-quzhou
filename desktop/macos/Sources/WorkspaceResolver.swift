import AppKit
import Foundation

struct LaunchOptions {
    var projectRootOverride: URL?
    var preferredPort: UInt16?
    var smokeTest: Bool = false

    static func parse(arguments: [String] = CommandLine.arguments) -> LaunchOptions {
        var options = LaunchOptions()
        var index = 1
        while index < arguments.count {
            let arg = arguments[index]
            switch arg {
            case "--project-root":
                if index + 1 < arguments.count {
                    options.projectRootOverride = URL(fileURLWithPath: arguments[index + 1]).standardizedFileURL
                    index += 1
                }
            case "--port":
                if index + 1 < arguments.count, let port = UInt16(arguments[index + 1]), port > 0 {
                    options.preferredPort = port
                    index += 1
                }
            case "--smoke-test":
                options.smokeTest = true
            default:
                break
            }
            index += 1
        }
        return options
    }
}

enum WorkspaceResolver {
    private static let defaultsKey = "QuYouliProjectRoot"

    static func isValidProjectRoot(_ url: URL) -> Bool {
        let fm = FileManager.default
        let pyproject = url.appendingPathComponent("pyproject.toml").path
        let serverFile = url.appendingPathComponent("src/quzhou_ip/studio_server.py").path
        return fm.fileExists(atPath: pyproject) && fm.fileExists(atPath: serverFile)
    }

    static func saveProjectRoot(_ url: URL) {
        UserDefaults.standard.set(url.standardizedFileURL.path, forKey: defaultsKey)
    }

    static func resolveProjectRoot(override: URL? = nil) -> URL? {
        var candidates: [URL] = []

        if let override {
            candidates.append(override.standardizedFileURL)
        }
        if let envPath = ProcessInfo.processInfo.environment["QUZHOU_PROJECT_ROOT"], !envPath.isEmpty {
            candidates.append(URL(fileURLWithPath: envPath).standardizedFileURL)
        }
        if let savedPath = UserDefaults.standard.string(forKey: defaultsKey), !savedPath.isEmpty {
            candidates.append(URL(fileURLWithPath: savedPath).standardizedFileURL)
        }

        // Check parent folders relative to the .app bundle (project root or dist/).
        let bundleDir = Bundle.main.bundleURL.deletingLastPathComponent().standardizedFileURL
        candidates.append(bundleDir)
        candidates.append(bundleDir.deletingLastPathComponent().standardizedFileURL)

        // Check embedded build-time path in Info.plist so dragging the .app to /Applications still works.
        if let plistPath = Bundle.main.object(forInfoDictionaryKey: "QuYouliProjectRoot") as? String, !plistPath.isEmpty {
            candidates.append(URL(fileURLWithPath: plistPath).standardizedFileURL)
        }

        // Also check current working directory when launched from terminal.
        candidates.append(URL(fileURLWithPath: FileManager.default.currentDirectoryPath).standardizedFileURL)

        var seen = Set<String>()
        for candidate in candidates {
            let path = candidate.path
            if seen.insert(path).inserted, isValidProjectRoot(candidate) {
                return candidate
            }
        }
        return nil
    }

    @MainActor
    static func promptForProjectRoot(initialDirectory: URL? = nil) -> URL? {
        let panel = NSOpenPanel()
        panel.title = "选择「衢有礼内容工坊」项目目录"
        panel.message = "请选择包含 pyproject.toml 与 src/quzhou_ip/studio_server.py 的项目根目录（例如 AIIP-quzhou）。"
        panel.prompt = "选择此目录"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.directoryURL = initialDirectory ?? FileManager.default.homeDirectoryForCurrentUser

        guard panel.runModal() == .OK, let selected = panel.url else {
            return nil
        }
        guard isValidProjectRoot(selected) else {
            let alert = NSAlert()
            alert.alertStyle = .warning
            alert.messageText = "该目录不是有效的衢有礼项目目录"
            alert.informativeText = "未在所选目录中找到 pyproject.toml 或 src/quzhou_ip/studio_server.py，请重新选择。"
            alert.addButton(withTitle: "知道了")
            alert.runModal()
            return nil
        }
        saveProjectRoot(selected)
        return selected
    }

    /// Resolves the CLI executable & base arguments inside the project's virtual environment.
    static func studioExecutable(in projectRoot: URL) -> (executable: URL, baseArgs: [String])? {
        let fm = FileManager.default
        let venvCli = projectRoot.appendingPathComponent(".venv/bin/quzhou-ip")
        if fm.isExecutableFile(atPath: venvCli.path) {
            return (venvCli, [])
        }
        let venvPython = projectRoot.appendingPathComponent(".venv/bin/python")
        if fm.isExecutableFile(atPath: venvPython.path) {
            return (venvPython, ["-m", "quzhou_ip.cli"])
        }
        return nil
    }

    /// Builds a comprehensive macOS PATH so Finder/Dock-launched apps still locate
    /// Homebrew (ffmpeg/ffprobe), ~/.local/bin (claude/uv), nvm Node (codex/pnpm), and Cargo.
    static func buildDesktopPath(existingPath: String? = ProcessInfo.processInfo.environment["PATH"]) -> String {
        let fm = FileManager.default
        let home = fm.homeDirectoryForCurrentUser.path
        var ordered: [String] = [
            "/opt/homebrew/bin",
            "/opt/homebrew/sbin",
            "/usr/local/bin",
            "\(home)/.local/bin",
            "\(home)/Library/pnpm",
            "\(home)/.cargo/bin",
            "\(home)/.pyenv/shims",
        ]

        // Discover nvm Node versions (prefer alias/default, then newest semver first).
        let nvmDir = "\(home)/.nvm"
        let nvmVersionsDir = "\(nvmDir)/versions/node"
        if let defaultAlias = try? String(contentsOfFile: "\(nvmDir)/alias/default", encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines),
           !defaultAlias.isEmpty
        {
            let normalized = defaultAlias.hasPrefix("v") ? defaultAlias : "v\(defaultAlias)"
            let exactBin = "\(nvmVersionsDir)/\(normalized)/bin"
            if fm.fileExists(atPath: exactBin) {
                ordered.append(exactBin)
            }
        }
        if let entries = try? fm.contentsOfDirectory(atPath: nvmVersionsDir) {
            let sorted = entries.sorted { lhs, rhs in
                lhs.compare(rhs, options: .numeric) == .orderedDescending
            }
            for entry in sorted {
                let binDir = "\(nvmVersionsDir)/\(entry)/bin"
                if fm.fileExists(atPath: binDir) {
                    ordered.append(binDir)
                }
            }
        }

        ordered.append(contentsOf: [
            "/opt/anaconda3/bin",
            "/opt/anaconda3/condabin",
        ])

        if let existingPath, !existingPath.isEmpty {
            ordered.append(contentsOf: existingPath.split(separator: ":").map(String.init))
        }
        ordered.append(contentsOf: ["/usr/bin", "/bin", "/usr/sbin", "/sbin"])

        var seen = Set<String>()
        var result: [String] = []
        for dir in ordered where !dir.isEmpty {
            if seen.insert(dir).inserted {
                result.append(dir)
            }
        }
        return result.joined(separator: ":")
    }
}
