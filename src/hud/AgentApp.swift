import AppKit
import ApplicationServices
import AVFoundation
import Speech

/// Starts the agent when the app is opened by itself, and ends it with the app. No Terminal is needed.
///
/// The agent runs as a child of this app, so macOS asks about this app when the agent wants to control others.
final class AgentProcess {
    static let shared = AgentProcess()

    /// False when bin/start opened the panel: that one runs the agent itself.
    static let needed = getenv("BRIDGE_PORT") == nil && Bundle.main.bundleURL.pathExtension == "app"

    var onNews: (([String: Any]) -> Void)?
    private var process: Process?
    private var input: Pipe?

    /// Before anything reads the settings: the same ones that bin/start uses.
    static func prepareEnvironment() {
        if needed && getenv("HUD_CONFIG") == nil { setenv("HUD_CONFIG", "~/.antigravity/config-v2.json", 1) }
    }

    /// The agent's files: around this app, or where the app was built if it has been moved, for example to Applications.
    static func folder() -> URL? {
        var folder = Bundle.main.bundleURL
        var candidates: [URL] = []
        for _ in 0..<4 {
            folder.deleteLastPathComponent()
            candidates.append(folder)
        }
        if let built = Bundle.main.object(forInfoDictionaryKey: "AgentFolder") as? String { candidates.append(URL(fileURLWithPath: built)) }
        return candidates.first { FileManager.default.fileExists(atPath: $0.appendingPathComponent("bin/start.py").path) }
    }

    func start() {
        guard let folder = Self.folder() else {
            return tell(["trouble": "I can't find the agent's folder. If you moved it, build the app again with ./bin/start --app."])
        }
        guard let uv = PhononVoice.findUV() else {
            return tell(["trouble": "One tool is missing: uv, which brings Python and the voice models.", "link": "https://docs.astral.sh/uv/getting-started/installation/"])
        }
        let process = Process(), input = Pipe(), output = Pipe()
        process.executableURL = uv
        process.arguments = ["run", "--quiet", "--no-project", "--python", "3.12", "bin/start.py", "--serve"]
        process.currentDirectoryURL = folder
        var environment = ProcessInfo.processInfo.environment
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        // An app gets a short PATH, without the places where agy and uv are
        environment["PATH"] = "\(home)/.local/bin:/opt/homebrew/bin:/usr/local/bin:" + (environment["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin")
        for key in ["GEMINI_API_KEY", "GOOGLE_API_KEY"] { environment.removeValue(forKey: key) }  // it works on the subscription
        process.environment = environment
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.standardError
        var rest = Data()
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            rest.append(data)
            while let end = rest.firstIndex(of: 10) {
                let line = Data(rest[rest.startIndex..<end])
                rest = Data(rest[rest.index(after: end)...])
                if let news = try? JSONSerialization.jsonObject(with: line) as? [String: Any] { self?.tell(news) }
            }
        }
        process.terminationHandler = { [weak self] ended in
            DispatchQueue.main.async {
                guard let self = self, self.process === ended else { return }  // not when it was ended on purpose
                print("[Agent] ended with \(ended.terminationStatus)")
                self.process = nil
                self.onNews?(["ended": true])
            }
        }
        do {
            try process.run()
            self.process = process
            self.input = input
        } catch {
            tell(["trouble": "The agent did not start: \(error.localizedDescription)"])
        }
    }

    private func tell(_ news: [String: Any]) {
        print("[Agent] \(news)")
        DispatchQueue.main.async { self.onNews?(news) }
    }

    /// Closing its input is the sign to end. That also happens by itself if this app crashes.
    func stop() {
        process = nil
        try? input?.fileHandleForWriting.close()
        input = nil
    }

    func restart() {
        let old = process
        stop()
        DispatchQueue.global().async {
            old?.waitUntilExit()
            DispatchQueue.main.async { self.start() }
        }
    }

    /// Send what the app and the agent print to a file that only this person can read.
    static func log() {
        guard needed else { return }
        let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".antigravity/run-v2")
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        let file = open(folder.appendingPathComponent("panel.log").path, O_WRONLY | O_CREAT | O_TRUNC, 0o600)
        guard file >= 0 else { return }
        dup2(file, STDOUT_FILENO)
        dup2(file, STDERR_FILENO)
        close(file)
    }
}

/// What macOS has to allow, asked for in one go.
enum Permissions {
    static var control: Bool { AXIsProcessTrusted() }
    static var microphone: Bool { AVCaptureDevice.authorizationStatus(for: .audio) == .authorized }
    static var speech: Bool { SFSpeechRecognizer.authorizationStatus() == .authorized }
    /// macOS has not asked yet, so asking brings up its question. Once refused, only System Settings helps.
    static var voiceCanBeAsked: Bool {
        AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined || SFSpeechRecognizer.authorizationStatus() == .notDetermined
    }

    static func askForVoice(then done: @escaping () -> Void) {
        AVCaptureDevice.requestAccess(for: .audio) { _ in
            SFSpeechRecognizer.requestAuthorization { _ in DispatchQueue.main.async(execute: done) }
        }
    }

    /// macOS shows its own question with a button to System Settings, and puts this app in the list there.
    static func askForControl() {
        _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
    }

    static func openSettings(_ page: String) {
        if let link = URL(string: "x-apple.systempreferences:com.apple.preference.security?\(page)") { NSWorkspace.shared.open(link) }
    }
}
