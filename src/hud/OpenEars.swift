//
//  OpenEars.swift
//  Turns speech into text with an open model through src/voice/open_ears.py, on this Mac.
//  isReady is false until the model has loaded, so the caller can use Apple's recognizer instead.
//

import Foundation
import AVFoundation

final class OpenEars: @unchecked Sendable {
    static let shared = OpenEars()
    static let engineName = "open_on_device"

    /// The text so far, on the main queue. Called only when it changes.
    var onText: ((String) -> Void)?

    private let lock = NSLock()
    private let sender = DispatchQueue(label: "open-ears.send", qos: .userInitiated)  // writing may wait, so never do it on the audio thread
    private var process: Process?
    private var input: FileHandle?
    private var ready = false
    private var current = 0
    private var onEnd: ((String) -> Void)?

    var isReady: Bool { lock.lock(); defer { lock.unlock() }; return ready }

    /// Start the helper early: loading takes a few seconds, and the first run downloads the model.
    func start() {
        lock.lock(); defer { lock.unlock() }
        guard !CommandLine.arguments.contains("--test"), process == nil,
              let uv = PhononVoice.findUV(), let script = PhononVoice.findScript("open_ears.py") else { return }
        let helper = Process(), toHelper = Pipe(), fromHelper = Pipe()
        helper.executableURL = uv
        helper.arguments = ["run", "--quiet", "--script", script.path]
        helper.standardInput = toHelper
        helper.standardOutput = fromHelper
        do { try helper.run() } catch {
            print("[HUD] The open speech model did not start: \(error.localizedDescription)")
            return
        }
        // Writing to a helper that has died must fail quietly, not end the panel.
        _ = fcntl(toHelper.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1)
        process = helper
        input = toHelper.fileHandleForWriting
        let output = fromHelper.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in self?.listen(to: output) }
    }

    /// Begin a new recording. Text still on its way for the last one is dropped.
    func begin() {
        lock.lock(); defer { lock.unlock() }
        current += 1
        onEnd = nil
    }

    /// Called on the audio thread.
    func hear(_ buffer: AVAudioPCMBuffer) {
        guard let channel = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return }
        let sound = Data(bytes: channel, count: Int(buffer.frameLength) * MemoryLayout<Float>.size)
        send(["id": number(), "rate": Int(buffer.format.sampleRate), "bytes": sound.count], sound)
    }

    /// Ask for the complete text. Calls back once on the main queue, with nil if it does not come within two seconds.
    func end(_ completion: @escaping (String?) -> Void) {
        lock.lock()
        let asked = current
        onEnd = { completion($0) }
        lock.unlock()
        send(["id": asked, "end": true])
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self = self else { return }
            self.lock.lock()
            let late = self.current == asked && self.onEnd != nil
            if late { self.onEnd = nil }
            self.lock.unlock()
            if late { completion(nil) }
        }
    }

    func cancel() {
        lock.lock()
        let old = current
        current += 1
        onEnd = nil
        lock.unlock()
        send(["cancel": old])
    }

    private func number() -> Int { lock.lock(); defer { lock.unlock() }; return current }

    private func send(_ message: [String: Any], _ sound: Data = Data()) {
        guard var data = try? JSONSerialization.data(withJSONObject: message) else { return }
        data.append(10)
        data.append(sound)
        sender.async { [weak self] in
            guard let self = self else { return }
            self.lock.lock()
            let input = self.ready ? self.input : nil
            self.lock.unlock()
            try? input?.write(contentsOf: data)
        }
    }

    private func listen(to output: FileHandle) {
        var buffer = Data()
        while true {
            let more = output.availableData
            if more.isEmpty { return closed() }
            buffer.append(more)
            while let end = buffer.firstIndex(of: 10) {
                let line = Data(buffer[buffer.startIndex..<end])
                buffer = Data(buffer[buffer.index(after: end)...])
                if let reply = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] { take(reply) }
            }
        }
    }

    private func take(_ reply: [String: Any]) {
        if reply["ready"] != nil {
            lock.lock(); ready = true; lock.unlock()
            print("[HUD] Open speech model ready (\(reply["model"] as? String ?? ""))")
            return
        }
        guard let text = reply["text"] as? String, let number = reply["id"] as? Int else { return }
        let final = reply["final"] as? Bool ?? false
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.lock.lock()
            guard number == self.current else { self.lock.unlock(); return }
            let done = final ? self.onEnd : nil
            if final { self.onEnd = nil }
            self.lock.unlock()
            if final { done?(text) } else { self.onText?(text) }
        }
    }

    private func closed() {
        lock.lock()
        ready = false; process = nil; input = nil
        lock.unlock()
        print("[HUD] The open speech model stopped; using Apple's recognizer")
    }
}
