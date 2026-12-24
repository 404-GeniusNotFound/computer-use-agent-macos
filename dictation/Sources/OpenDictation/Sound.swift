import AVFoundation

/// 16 kHz mono, which is what the speech model reads.
protocol SoundSource: AnyObject {
    /// `level` is 0 to 1 and arrives on any thread. `lost` means that the sound stopped by itself, such as an unplugged headset.
    func start(level: @escaping (Float) -> Void, lost: @escaping () -> Void) throws
    func stop() -> [Float]
    /// Everything since start, while it goes on.
    func soFar() -> [Float]
}

struct NoMicrophone: Error {}

/// Makes buffers of any rate and channel count into one 16 kHz recording.
final class Recording {
    static let rate = 16_000.0
    private let lock = NSLock()
    private var samples: [Float] = []
    private var converter: AVAudioConverter?
    private let target = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: Recording.rate, channels: 1, interleaved: false)!

    /// Returns how loud this buffer was, 0 to 1.
    func add(_ buffer: AVAudioPCMBuffer) -> Float {
        let count = Int(buffer.frameLength), channels = Int(buffer.format.channelCount)
        guard count > 0, let data = buffer.floatChannelData,
              let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: buffer.format.sampleRate, channels: 1, interleaved: false),
              let mono = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: buffer.frameLength), let out = mono.floatChannelData?[0] else { return 0 }
        mono.frameLength = buffer.frameLength
        let step = buffer.stride
        var energy: Float = 0
        for i in 0..<count {
            var sum: Float = 0
            for channel in 0..<channels { sum += data[channel][i * step] }
            out[i] = sum / Float(channels)
            energy += out[i] * out[i]
        }
        lock.lock(); defer { lock.unlock() }
        if converter?.inputFormat != format { converter = AVAudioConverter(from: format, to: target) }
        let room = AVAudioFrameCount(Double(count) * Recording.rate / format.sampleRate) + 64
        if let converter, let converted = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: room) {
            var given = false
            converter.convert(to: converted, error: nil) { _, status in
                status.pointee = given ? .noDataNow : .haveData
                defer { given = true }
                return given ? nil : mono
            }
            if let result = converted.floatChannelData?[0] {
                samples.append(contentsOf: UnsafeBufferPointer(start: result, count: Int(converted.frameLength)))
            }
        }
        return min(1, (energy / Float(count)).squareRoot() * 8)
    }

    func copy() -> [Float] { lock.lock(); defer { lock.unlock() }; return samples }

    func take() -> [Float] {
        lock.lock(); defer { lock.unlock() }
        defer { samples = []; converter = nil }
        return samples
    }
}

/// The microphone is on only between start and stop.
final class Microphone: SoundSource {
    private var engine: AVAudioEngine?
    private var watcher: NSObjectProtocol?
    private let recording = Recording()

    func start(level: @escaping (Float) -> Void, lost: @escaping () -> Void) throws {
        _ = stop()
        let engine = AVAudioEngine()  // a new one follows a change of microphone
        let format = engine.inputNode.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { throw NoMicrophone() }
        engine.inputNode.installTap(onBus: 0, bufferSize: 1024, format: format) { [recording] buffer, _ in level(recording.add(buffer)) }
        engine.prepare()
        do { try engine.start() } catch {
            engine.inputNode.removeTap(onBus: 0)
            throw error
        }
        watcher = NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { [weak engine] _ in
            if engine?.isRunning == false { lost() }
        }
        self.engine = engine
    }

    func soFar() -> [Float] { recording.copy() }

    func stop() -> [Float] {
        if let watcher { NotificationCenter.default.removeObserver(watcher) }
        watcher = nil
        engine?.inputNode.removeTap(onBus: 0)
        engine?.stop()
        engine = nil
        return recording.take()
    }
}

/// Stands in for the microphone in tests: it "hears" a sound file.
final class SoundFile: SoundSource {
    private let url: URL
    init(_ path: String) { url = URL(fileURLWithPath: path) }

    func start(level: @escaping (Float) -> Void, lost: @escaping () -> Void) throws { level(0.6) }

    func stop() -> [Float] { soFar() }
    func soFar() -> [Float] { (try? SoundFile.read(url)) ?? [] }

    static func read(_ url: URL) throws -> [Float] {
        let file = try AVAudioFile(forReading: url)
        let recording = Recording()
        while file.framePosition < file.length {
            guard let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: 4096) else { break }
            try file.read(into: buffer)
            if buffer.frameLength == 0 { break }
            _ = recording.add(buffer)
        }
        return recording.take()
    }
}
