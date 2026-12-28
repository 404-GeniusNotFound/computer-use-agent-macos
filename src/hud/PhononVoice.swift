//
//  PhononVoice.swift
//  Speaks with Phonon 31M through src/voice/phonon_voice.py, on this Mac.
//  speak() returns false until the helper is ready, so the caller can use an Apple voice instead.
//

import Foundation
import AVFoundation

final class PhononVoice: @unchecked Sendable {
    static let shared = PhononVoice()
    static let names = ["Juniper", "Russell"]
    static let identifierPrefix = "phonon:"
    private static let defaultsKey = "AntigravityPhononVoice"
    private static let isSelfTest = CommandLine.arguments.contains("--test")

    /// The chosen Phonon voice. Empty means an Apple voice is in use.
    var choice: String {
        didSet { if !PhononVoice.isSelfTest { UserDefaults.standard.set(choice, forKey: PhononVoice.defaultsKey) } }
    }
    var onFinish: (() -> Void)?

    private let engine = AVAudioEngine()
    private let player = AVAudioPlayerNode()
    private let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24_000, channels: 1, interleaved: false)!
    private let lock = NSLock()
    private var process: Process?
    private var input: FileHandle?
    private var ready = false
    private var current = 0
    private var askedAt = Date()

    private init() {
        choice = PhononVoice.isSelfTest ? "" : (UserDefaults.standard.string(forKey: PhononVoice.defaultsKey) ?? PhononVoice.names[0])
    }

    /// Only the helper's thread calls this. The Mac's sound system can take long to answer, and the panel must not wait for it.
    private func connectPlayer() {
        guard player.engine == nil else { return }
        engine.attach(player)
        engine.connect(player, to: engine.mainMixerNode, format: format)
    }

    static func name(for query: String) -> String? {
        let plain = query.lowercased().replacingOccurrences(of: identifierPrefix, with: "")
        return names.first { $0.lowercased() == plain }
    }

    /// Start the helper early: loading takes a few seconds, and the first run downloads the model.
    func start() {
        lock.lock(); defer { lock.unlock() }
        guard !PhononVoice.isSelfTest, process == nil, !choice.isEmpty, let uv = PhononVoice.findUV() else { return }
        guard let script = PhononVoice.findScript("phonon_voice.py") else { return }

        let helper = Process(), toHelper = Pipe(), fromHelper = Pipe()
        helper.executableURL = uv
        helper.arguments = ["run", "--quiet", "--script", script.path]
        helper.standardInput = toHelper
        helper.standardOutput = fromHelper
        do { try helper.run() } catch {
            print("[HUD] Phonon did not start: \(error.localizedDescription)")
            return
        }
        // Writing to a helper that has died must fail quietly, not end the panel.
        _ = fcntl(toHelper.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1)
        process = helper
        input = toHelper.fileHandleForWriting
        let output = fromHelper.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in self?.listen(to: output) }
    }

    func speak(_ text: String) -> Bool {
        guard !choice.isEmpty else { return false }
        start()
        lock.lock()
        guard ready else { lock.unlock(); return false }
        current += 1
        askedAt = Date()
        let request: [String: Any] = ["id": current, "text": text, "voice": choice]
        lock.unlock()
        player.stop()
        do {
            if !engine.isRunning { try engine.start() }
        } catch {
            print("[HUD] Phonon audio did not start: \(error.localizedDescription)")
            return false
        }
        player.play()
        return send(request)
    }

    /// Called when the person begins to speak, so that the answer doesn't wait for the model.
    func warm() {
        lock.lock()
        let running = ready
        lock.unlock()
        if running { _ = send(["warm": true]) }
    }

    func stop() {
        lock.lock()
        let spoken = current
        current += 1  // audio still on its way for the old number is dropped
        let running = ready
        lock.unlock()
        guard running else { return }
        player.stop()
        _ = send(["stop": spoken])
    }

    private func send(_ message: [String: Any]) -> Bool {
        guard let input = input, var line = try? JSONSerialization.data(withJSONObject: message) else { return false }
        line.append(10)
        do { try input.write(contentsOf: line); return true } catch { return false }
    }

    private func listen(to output: FileHandle) {
        var buffer = Data()
        var firstOf = 0

        func fill(_ count: Int) -> Bool {
            while buffer.count < count {
                let more = output.availableData
                if more.isEmpty { return false }
                buffer.append(more)
            }
            return true
        }

        while true {
            while buffer.firstIndex(of: 10) == nil { if !fill(buffer.count + 1) { return closed() } }
            let end = buffer.firstIndex(of: 10)!
            let line = Data(buffer[buffer.startIndex..<end])
            buffer = Data(buffer[buffer.index(after: end)...])
            guard let head = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { continue }

            if head["ready"] != nil {
                connectPlayer()
                lock.lock(); ready = true; lock.unlock()
                print("[HUD] Phonon voice ready (\(choice))")
                continue
            }
            let number = head["id"] as? Int ?? 0
            if let count = head["bytes"] as? Int {
                guard fill(count) else { return closed() }
                let samples = Data(buffer.prefix(count))
                buffer = Data(buffer.dropFirst(count))
                if firstOf != number {
                    firstOf = number
                    print("[HUD] Phonon first sound after \(Int(Date().timeIntervalSince(askedAt) * 1000)) ms")
                }
                play(samples, number: number)
            } else {
                finish(number: number)
            }
        }
    }

    private func isCurrent(_ number: Int) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return number == current
    }

    private func play(_ samples: Data, number: Int) {
        let frames = AVAudioFrameCount(samples.count / MemoryLayout<Float>.size)
        guard isCurrent(number), frames > 0, let sound = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames) else { return }
        sound.frameLength = frames
        samples.withUnsafeBytes { raw in
            sound.floatChannelData![0].update(from: raw.bindMemory(to: Float.self).baseAddress!, count: Int(frames))
        }
        player.scheduleBuffer(sound, completionHandler: nil)
    }

    /// Everything has been sent; call back once the last of it has been heard.
    private func finish(number: Int) {
        guard isCurrent(number), let silence = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 240) else { return }
        silence.frameLength = 240
        player.scheduleBuffer(silence, completionCallbackType: .dataPlayedBack) { [weak self] _ in
            guard let self = self, self.isCurrent(number) else { return }
            print("[HUD] Phonon finished speaking")
            DispatchQueue.main.async { self.onFinish?() }
        }
    }

    private func closed() {
        lock.lock()
        ready = false; process = nil; input = nil
        lock.unlock()
        print("[HUD] Phonon stopped; using the Apple voice")
    }

    /// The panel may run as bin/AntigravityHUD or from inside the app, so look upwards. The app may also have been moved.
    static func findScript(_ name: String) -> URL? {
        var folder = (Bundle.main.executableURL ?? URL(fileURLWithPath: CommandLine.arguments[0])).resolvingSymlinksInPath()
        for _ in 0..<6 {
            folder.deleteLastPathComponent()
            let script = folder.appendingPathComponent("src/voice/\(name)")
            if FileManager.default.fileExists(atPath: script.path) { return script }
        }
        return AgentProcess.folder()?.appendingPathComponent("src/voice/\(name)")
    }

    static func findUV() -> URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let folders = (ProcessInfo.processInfo.environment["PATH"] ?? "").split(separator: ":").map(String.init)
            + ["\(home)/.local/bin", "/opt/homebrew/bin", "/usr/local/bin"]
        return folders.map { URL(fileURLWithPath: $0).appendingPathComponent("uv") }
            .first { FileManager.default.isExecutableFile(atPath: $0.path) }
    }
}
