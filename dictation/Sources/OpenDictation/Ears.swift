import FluidAudio
import Foundation

/// Parakeet Ultra on this Mac, through FluidAudio. After the first download it works offline.
actor Ears {
    private var manager: AsrManager?
    private var queue: Task<String, Error>?

    func load(progress: @escaping @Sendable (Double) -> Void) async throws {
        guard manager == nil else { return }
        let models = try await AsrModels.downloadAndLoad(version: .ultra, progressHandler: { progress($0.fractionCompleted) })
        let manager = AsrManager(config: .default)
        try await manager.loadModels(models)
        // The first reading is slow, so do it now with a second of silence.
        var state = try TdtDecoderState(decoderLayers: await manager.decoderLayerCount)
        _ = try? await manager.transcribe([Float](repeating: 0, count: 16_000), decoderState: &state)
        self.manager = manager
    }

    /// One at a time, in the order asked.
    func read(_ samples: [Float]) async throws -> String {
        let before = queue
        let task = Task {
            _ = try? await before?.value
            return try await transcribe(samples)
        }
        queue = task
        return try await task.value
    }

    private func transcribe(_ samples: [Float]) async throws -> String {
        guard let manager else { return "" }
        var state = try TdtDecoderState(decoderLayers: await manager.decoderLayerCount)
        // Room after the last word, and enough length for a single short word.
        let quiet = [Float](repeating: 0, count: max(4_800, 24_000 - samples.count))
        return try await manager.transcribe(samples + quiet, decoderState: &state).text
    }
}
