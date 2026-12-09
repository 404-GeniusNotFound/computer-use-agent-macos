import Foundation
import ScreenCaptureKit
import CoreMedia
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers
import Darwin
import Metal
import IOSurface

/// Antigravity-OS Native Low-Latency ScreenCaptureKit Video Daemon
/// Captures display frames with zero-copy POSIX shared memory streaming,
/// hardware cursor tracking, and 64-point sampling dirty rect detection.

/// 56-byte zero-copy header matching Python struct format '<IIIIIQQIIIII'
public struct AntigravityFrameHeader {
    public var magic: UInt32 = 0x41475953      // 'AGYS' (0x41475953)
    public var version: UInt32 = 2
    public var width: UInt32 = 1280
    public var height: UInt32 = 800
    public var bytesPerRow: UInt32 = 1280 * 4
    public var _frameIndexLow: UInt32 = 0
    public var _frameIndexHigh: UInt32 = 0
    public var _timestampNsLow: UInt32 = 0
    public var _timestampNsHigh: UInt32 = 0
    public var isDirty: UInt32 = 0
    public var minX: UInt32 = 0
    public var minY: UInt32 = 0
    public var maxX: UInt32 = 0
    public var maxY: UInt32 = 0

    public var frameIndex: UInt64 {
        get { UInt64(_frameIndexLow) | (UInt64(_frameIndexHigh) << 32) }
        set {
            _frameIndexLow = UInt32(newValue & 0xFFFFFFFF)
            _frameIndexHigh = UInt32((newValue >> 32) & 0xFFFFFFFF)
        }
    }

    public var timestampNs: UInt64 {
        get { UInt64(_timestampNsLow) | (UInt64(_timestampNsHigh) << 32) }
        set {
            _timestampNsLow = UInt32(newValue & 0xFFFFFFFF)
            _timestampNsHigh = UInt32((newValue >> 32) & 0xFFFFFFFF)
        }
    }

    public init(
        width: UInt32 = 1280,
        height: UInt32 = 800,
        bytesPerRow: UInt32 = 1280 * 4,
        frameIndex: UInt64 = 0,
        timestampNs: UInt64 = 0,
        isDirty: UInt32 = 0,
        minX: UInt32 = 0,
        minY: UInt32 = 0,
        maxX: UInt32 = 0,
        maxY: UInt32 = 0
    ) {
        self.width = width
        self.height = height
        self.bytesPerRow = bytesPerRow
        self.isDirty = isDirty
        self.minX = minX
        self.minY = minY
        self.maxX = maxX
        self.maxY = maxY
        self.frameIndex = frameIndex
        self.timestampNs = timestampNs
    }
}

final class ScreenStreamDaemon: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    private var stream: SCStream?
    private let outputPath: String?
    private let targetFPS: Int
    private let isOneShot: Bool
    private let shmName: String
    private var frameCount: UInt64 = 0
    private var continuation: CheckedContinuation<Void, Never>?

    // Dynamic POSIX SHM resolution
    private typealias ShmOpenFunc = @convention(c) (UnsafePointer<CChar>, CInt, mode_t) -> CInt
    private typealias AtomicFenceFunc = @convention(c) (CInt) -> Void

    private var shmFd: CInt = -1
    private var shmBasePtr: UnsafeMutableRawPointer?
    private var totalBufferSize: Int = 0
    private var atomicFence: AtomicFenceFunc?

    // Metal zero-copy hardware texture binding
    private let metalDevice: MTLDevice? = MTLCreateSystemDefaultDevice()
    public private(set) var currentMetalTexture: MTLTexture?

    // 64-point sampling state for dirty delta calculation
    private var prevSamples = [UInt32](repeating: 0, count: 64)
    private var hasPrevFrame = false

    init(shmName: String = "/antigravity_frame_shm", outputPath: String? = nil, fps: Int = 2, oneShot: Bool = false) {
        self.shmName = shmName
        self.outputPath = outputPath
        self.targetFPS = max(1, min(fps, 60))
        self.isOneShot = oneShot
        super.init()
    }

    private func setupSharedMemory(width: UInt32, height: UInt32) throws {
        guard let handle = dlopen(nil, RTLD_NOW) else {
            throw NSError(domain: "ScreenStreamDaemon", code: 2, userInfo: [NSLocalizedDescriptionKey: "dlopen failed"])
        }
        guard let sym = dlsym(handle, "shm_open") else {
            throw NSError(domain: "ScreenStreamDaemon", code: 2, userInfo: [NSLocalizedDescriptionKey: "Failed to dynamically resolve shm_open"])
        }
        let shm_open_fn = unsafeBitCast(sym, to: ShmOpenFunc.self)

        if let fenceSym = dlsym(handle, "atomic_thread_fence") {
            self.atomicFence = unsafeBitCast(fenceSym, to: AtomicFenceFunc.self)
        }

        let headerStride = MemoryLayout<AntigravityFrameHeader>.stride
        let rawFrameSize = Int(width * height * 4)
        self.totalBufferSize = headerStride + rawFrameSize

        let oldMask = umask(0)
        let fd = shm_open_fn(shmName, O_RDWR | O_CREAT | O_TRUNC, 0o666)
        umask(oldMask)

        guard fd >= 0 else {
            throw NSError(domain: "ScreenStreamDaemon", code: 3, userInfo: [NSLocalizedDescriptionKey: "shm_open failed with errno \(errno)"])
        }
        self.shmFd = fd

        guard ftruncate(fd, off_t(totalBufferSize)) == 0 else {
            throw NSError(domain: "ScreenStreamDaemon", code: 4, userInfo: [NSLocalizedDescriptionKey: "ftruncate failed with errno \(errno)"])
        }

        let ptr = mmap(nil, totalBufferSize, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0)
        guard let mappedPtr = ptr, mappedPtr != MAP_FAILED else {
            throw NSError(domain: "ScreenStreamDaemon", code: 5, userInfo: [NSLocalizedDescriptionKey: "mmap failed with errno \(errno)"])
        }
        self.shmBasePtr = mappedPtr

        // Initialize header
        let initialHeader = AntigravityFrameHeader(
            width: width,
            height: height,
            bytesPerRow: width * 4,
            frameIndex: 0,
            timestampNs: clock_gettime_nsec_np(CLOCK_UPTIME_RAW),
            isDirty: 0,
            minX: 0,
            minY: 0,
            maxX: 0,
            maxY: 0
        )
        mappedPtr.storeBytes(of: initialHeader, as: AntigravityFrameHeader.self)
    }

    func start() async throws {
        // 1. Query available display content
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first else {
            throw NSError(domain: "ScreenStreamDaemon", code: 1, userInfo: [NSLocalizedDescriptionKey: "No active display found"])
        }

        // 2. Setup POSIX Shared Memory
        let targetWidth: UInt32 = 1280
        let targetHeight: UInt32 = 800
        try setupSharedMemory(width: targetWidth, height: targetHeight)

        // 3. Configure low-overhead stream
        let filter = SCContentFilter(display: display, excludingApplications: [], exceptingWindows: [])
        let config = SCStreamConfiguration()
        
        config.width = Int(targetWidth)
        config.height = Int(targetHeight)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(targetFPS))
        config.showsCursor = true

        // 4. Initialize Stream
        let stream = SCStream(filter: filter, configuration: config, delegate: self)
        try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: DispatchQueue(label: "com.antigravity.screenstream", qos: .userInteractive))
        
        self.stream = stream
        try await stream.startCapture()
        
        if isOneShot {
            await withCheckedContinuation { cont in
                self.continuation = cont
            }
            try await stream.stopCapture()
        } else {
            // Keep running until SIGINT or task cancellation
            while !Task.isCancelled {
                try await Task.sleep(nanoseconds: 1_000_000_000)
            }
        }
    }

    // SCStreamOutput callback - called every frame
    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, sampleBuffer.isValid else { return }
        guard let pixelBuffer = sampleBuffer.imageBuffer else { return }
        guard let shmBase = self.shmBasePtr else { return }

        CVPixelBufferLockBaseAddress(pixelBuffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(pixelBuffer, .readOnly) }

        guard let baseAddress = CVPixelBufferGetBaseAddress(pixelBuffer) else { return }

        let width = UInt32(CVPixelBufferGetWidth(pixelBuffer))
        let height = UInt32(CVPixelBufferGetHeight(pixelBuffer))
        let srcBytesPerRow = CVPixelBufferGetBytesPerRow(pixelBuffer)
        let dstBytesPerRow = Int(width * 4)

        // Zero-copy Metal hardware texture binding from IOSurface
        if let device = self.metalDevice,
           let surfaceRef = CVPixelBufferGetIOSurface(pixelBuffer) {
            let ioSurface = surfaceRef.takeUnretainedValue()
            let descriptor = MTLTextureDescriptor.texture2DDescriptor(
                pixelFormat: .bgra8Unorm,
                width: Int(width),
                height: Int(height),
                mipmapped: false
            )
            descriptor.storageMode = .shared
            descriptor.usage = [.shaderRead, .shaderWrite]
            self.currentMetalTexture = device.makeTexture(descriptor: descriptor, iosurface: ioSurface, plane: 0)
        }

        let headerStride = MemoryLayout<AntigravityFrameHeader>.stride
        let shmPixelPtr = shmBase.advanced(by: headerStride)

        if srcBytesPerRow == dstBytesPerRow {
            memcpy(shmPixelPtr, baseAddress, Int(width * height * 4))
        } else {
            for row in 0..<Int(height) {
                let srcRow = baseAddress.advanced(by: row * srcBytesPerRow)
                let dstRow = shmPixelPtr.advanced(by: row * dstBytesPerRow)
                memcpy(dstRow, srcRow, dstBytesPerRow)
            }
        }

        // 64-point sampling delta calculation against previous frame
        var changedCount = 0
        var minXSample = Int(width)
        var minYSample = Int(height)
        var maxXSample = 0
        var maxYSample = 0

        for r in 0..<8 {
            let y = Int((UInt32(r) * height) / 8 + height / 16)
            for c in 0..<8 {
                let x = Int((UInt32(c) * width) / 8 + width / 16)
                let idx = r * 8 + c
                let pixel = shmPixelPtr.load(fromByteOffset: (y * Int(width) + x) * 4, as: UInt32.self)
                if !hasPrevFrame || pixel != prevSamples[idx] {
                    changedCount += 1
                    if x < minXSample { minXSample = x }
                    if y < minYSample { minYSample = y }
                    if x > maxXSample { maxXSample = x }
                    if y > maxYSample { maxYSample = y }
                }
                prevSamples[idx] = pixel
            }
        }

        let delta = Double(changedCount) / 64.0
        var isDirty: UInt32 = 0
        var dirtyRect = (minX: UInt32(0), minY: UInt32(0), maxX: UInt32(0), maxY: UInt32(0))

        if !hasPrevFrame {
            hasPrevFrame = true
            isDirty = 1
            dirtyRect = (minX: 0, minY: 0, maxX: width, maxY: height)
        } else if delta >= 0.005 {
            isDirty = 1
            let padX = Int(width / 16)
            let padY = Int(height / 16)
            dirtyRect = (
                minX: UInt32(max(0, minXSample - padX)),
                minY: UInt32(max(0, minYSample - padY)),
                maxX: UInt32(min(Int(width), maxXSample + padX)),
                maxY: UInt32(min(Int(height), maxYSample + padY))
            )
        } else {
            isDirty = 0
            dirtyRect = (minX: 0, minY: 0, maxX: 0, maxY: 0)
        }

        // Memory barrier before header update
        atomicFence?(3) // memory_order_release
        OSMemoryBarrier()

        frameCount += 1
        let nowNs = clock_gettime_nsec_np(CLOCK_UPTIME_RAW)
        let header = AntigravityFrameHeader(
            width: width,
            height: height,
            bytesPerRow: UInt32(dstBytesPerRow),
            frameIndex: frameCount,
            timestampNs: nowNs,
            isDirty: isDirty,
            minX: dirtyRect.minX,
            minY: dirtyRect.minY,
            maxX: dirtyRect.maxX,
            maxY: dirtyRect.maxY
        )
        shmBase.storeBytes(of: header, as: AntigravityFrameHeader.self)

        // Memory barrier after header update
        atomicFence?(3)
        OSMemoryBarrier()

        // Backwards compatibility: output JPEG if outputPath is specified
        if let outPath = outputPath, !outPath.isEmpty {
            let outURL = URL(fileURLWithPath: outPath)
            let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
            let context = CIContext(options: [.useSoftwareRenderer: false])
            if let cgImage = context.createCGImage(ciImage, from: ciImage.extent) {
                let tempURL = outURL.appendingPathExtension("tmp")
                if let destination = CGImageDestinationCreateWithURL(tempURL as CFURL, UTType.jpeg.identifier as CFString, 1, nil) {
                    let options: [CFString: Any] = [kCGImageDestinationLossyCompressionQuality: 0.75]
                    CGImageDestinationAddImage(destination, cgImage, options as CFDictionary)
                    if CGImageDestinationFinalize(destination) {
                        _ = try? FileManager.default.removeItem(at: outURL)
                        _ = try? FileManager.default.moveItem(at: tempURL, to: outURL)
                    }
                }
            }
        }

        if isOneShot {
            var jsonDict: [String: Any] = [
                "ok": true,
                "frame": frameCount,
                "shm": shmName,
                "is_dirty": isDirty == 1
            ]
            if let outPath = outputPath, !outPath.isEmpty {
                jsonDict["path"] = outPath
            }
            if let jsonData = try? JSONSerialization.data(withJSONObject: jsonDict),
               let jsonStr = String(data: jsonData, encoding: .utf8) {
                print(jsonStr)
            }
            continuation?.resume()
            continuation = nil
        } else if frameCount % 10 == 0 {
            let jsonDict: [String: Any] = [
                "stream": "active",
                "frames_emitted": frameCount,
                "shm": shmName
            ]
            if let jsonData = try? JSONSerialization.data(withJSONObject: jsonDict),
               let jsonStr = String(data: jsonData, encoding: .utf8) {
                print(jsonStr)
            }
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        let msg = "Stream stopped with error: " + error.localizedDescription + "\n"
        fputs(msg, stderr)
        if isOneShot {
            continuation?.resume()
            continuation = nil
        }
    }

    deinit {
        if let ptr = shmBasePtr, totalBufferSize > 0 {
            munmap(ptr, totalBufferSize)
        }
        if shmFd >= 0 {
            close(shmFd)
        }
    }
}

// CLI Entrypoint
@main
struct ScreenStreamMain {
    static func main() async {
        let args = ProcessInfo.processInfo.arguments
        var shmName = "/antigravity_frame_shm"
        var outputPath: String? = nil
        var fps = 2
        var oneShot = false

        var i = 1
        while i < args.count {
            if args[i] == "--shm" && i + 1 < args.count {
                shmName = args[i + 1]
                i += 2
            } else if args[i] == "--out" && i + 1 < args.count {
                outputPath = args[i + 1]
                i += 2
            } else if args[i] == "--fps" && i + 1 < args.count {
                fps = Int(args[i + 1]) ?? 2
                i += 2
            } else if args[i] == "--oneshot" {
                oneShot = true
                i += 1
            } else {
                i += 1
            }
        }

        let daemon = ScreenStreamDaemon(shmName: shmName, outputPath: outputPath, fps: fps, oneShot: oneShot)
        do {
            try await daemon.start()
        } catch {
            let msg = "Error starting ScreenStreamDaemon: " + error.localizedDescription + "\n"
            fputs(msg, stderr)
            exit(1)
        }
    }
}
