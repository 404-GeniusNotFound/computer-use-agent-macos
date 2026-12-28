import AppKit

setvbuf(stdout, nil, _IOLBF, 0)
let arguments = CommandLine.arguments
if let flag = arguments.firstIndex(of: "--tidy") {
    // For tests: what would be typed for each of these.
    MainActor.assumeIsolated { arguments[(flag + 1)...].forEach { print(App.tidy($0)) } }
} else if let flag = arguments.firstIndex(of: "--transcribe"), arguments.count > flag + 1 {
    // For tests: write down sound files, one line each, and quit.
    let files = arguments[(flag + 1)...].map { URL(fileURLWithPath: $0) }
    Task {
        do {
            let ears = Ears()
            try await ears.load { _ in }
            for file in files {
                let samples = try SoundFile.read(file)
                let started = Date()
                let text = try await ears.read(samples)
                FileHandle.standardError.write(Data(String(format: "%.1f s of sound in %.2f s\n", Double(samples.count) / Recording.rate, Date().timeIntervalSince(started)).utf8))
                print(text)
            }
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
