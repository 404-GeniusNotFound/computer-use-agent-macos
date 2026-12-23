import AppKit

setvbuf(stdout, nil, _IOLBF, 0)
let arguments = CommandLine.arguments
if let flag = arguments.firstIndex(of: "--transcribe"), arguments.count > flag + 1 {
    // For tests: write down one sound file and quit.
    let url = URL(fileURLWithPath: arguments[flag + 1])
    Task {
        do {
            let ears = Ears()
            try await ears.load { _ in }
            let samples = try SoundFile.read(url)
            let started = Date()
            let text = try await ears.read(samples)
            FileHandle.standardError.write(Data(String(format: "%.1f s of sound in %.2f s\n", Double(samples.count) / Recording.rate, Date().timeIntervalSince(started)).utf8))
            print(text)
            exit(0)
        } catch {
            FileHandle.standardError.write(Data("failed: \(error)\n".utf8))
            exit(1)
        }
    }
    RunLoop.main.run()
} else {
    let app = MainActor.assumeIsolated { App() }
    NSApplication.shared.delegate = app
    NSApplication.shared.setActivationPolicy(.accessory)
    NSApplication.shared.run()
}
