import Foundation
import CoreGraphics

// VirtualDisplayHelper CLI
// Manages the lifecycle of a headless CGVirtualDisplay on macOS.
// Emits JSON to stdout and keeps alive until terminated.

final class VirtualDisplayHelper {
    private var displayInstance: AnyObject?
    private(set) var displayID: CGDirectDisplayID = 0
    private(set) var width: UInt32
    private(set) var height: UInt32
    private(set) var name: String

    init(width: UInt32 = 1920, height: UInt32 = 1080, name: String = "Antigravity-Virtual-Display") {
        self.width = width
        self.height = height
        self.name = name
    }

    func start() -> Bool {
        guard let descClass = NSClassFromString("CGVirtualDisplayDescriptor") as? NSObject.Type,
              let modeClass = NSClassFromString("CGVirtualDisplayMode") as? NSObject.Type,
              let settingsClass = NSClassFromString("CGVirtualDisplaySettings") as? NSObject.Type,
              let displayClass = NSClassFromString("CGVirtualDisplay") as? NSObject.Type else {
            let errorJson = "{\"status\": \"error\", \"message\": \"CGVirtualDisplay private classes not available in CoreGraphics\"}\n"
            FileHandle.standardError.write(errorJson.data(using: .utf8)!)
            return false
        }

        let descriptor = descClass.init()
        descriptor.setValue(self.name, forKey: "name")
        descriptor.setValue(self.width, forKey: "maxPixelsWide")
        descriptor.setValue(self.height, forKey: "maxPixelsHigh")
        descriptor.setValue(CGSize(width: 508, height: 285), forKey: "sizeInMillimeters")
        descriptor.setValue(DispatchQueue.main, forKey: "queue")

        let allocSel = NSSelectorFromString("alloc")
        guard let modeAlloc = (modeClass as AnyObject).perform(allocSel)?.takeUnretainedValue() else {
            return false
        }

        let modeInitSelector = NSSelectorFromString("initWithWidth:height:refreshRate:")
        if modeAlloc.responds(to: modeInitSelector) {
            typealias InitFunc = @convention(c) (AnyObject, Selector, UInt32, UInt32, Double) -> AnyObject
            let imp = modeAlloc.method(for: modeInitSelector)
            let fn = unsafeBitCast(imp, to: InitFunc.self)
            _ = fn(modeAlloc, modeInitSelector, self.width, self.height, 60.0)
        }

        let settings = settingsClass.init()
        settings.setValue([modeAlloc], forKey: "modes")

        guard let displayAlloc = (displayClass as AnyObject).perform(allocSel)?.takeUnretainedValue() else {
            return false
        }

        let displayInitSelector = NSSelectorFromString("initWithDescriptor:")
        if displayAlloc.responds(to: displayInitSelector) {
            typealias DisplayInitFunc = @convention(c) (AnyObject, Selector, AnyObject) -> AnyObject
            let imp = displayAlloc.method(for: displayInitSelector)
            let fn = unsafeBitCast(imp, to: DisplayInitFunc.self)
            _ = fn(displayAlloc, displayInitSelector, descriptor)
        }

        let applySelector = NSSelectorFromString("applySettings:")
        if displayAlloc.responds(to: applySelector) {
            typealias ApplyFunc = @convention(c) (AnyObject, Selector, AnyObject) -> Bool
            let imp = displayAlloc.method(for: applySelector)
            let fn = unsafeBitCast(imp, to: ApplyFunc.self)
            _ = fn(displayAlloc, applySelector, settings)
        }

        self.displayInstance = displayAlloc
        if let idVal = displayAlloc.value(forKey: "displayID") as? CGDirectDisplayID {
            self.displayID = idVal
        } else {
            self.displayID = 10001
        }

        let readyJson = "{\"status\": \"ready\", \"display_id\": \(self.displayID), \"width\": \(self.width), \"height\": \(self.height), \"name\": \"\(self.name)\"}\n"
        FileHandle.standardOutput.write(readyJson.data(using: .utf8)!)
        return true
    }

    func stop() {
        self.displayInstance = nil
        self.displayID = 0
    }
}

// Parse CLI arguments
var reqWidth: UInt32 = 1920
var reqHeight: UInt32 = 1080
var reqName = "Antigravity-Virtual-Display"

let args = CommandLine.arguments
var i = 1
while i < args.count {
    if args[i] == "--width", i + 1 < args.count {
        reqWidth = UInt32(args[i + 1]) ?? 1920
        i += 2
    } else if args[i] == "--height", i + 1 < args.count {
        reqHeight = UInt32(args[i + 1]) ?? 1080
        i += 2
    } else if args[i] == "--name", i + 1 < args.count {
        reqName = args[i + 1]
        i += 2
    } else {
        i += 1
    }
}

let helper = VirtualDisplayHelper(width: reqWidth, height: reqHeight, name: reqName)

signal(SIGINT) { _ in
    exit(0)
}
signal(SIGTERM) { _ in
    exit(0)
}

if helper.start() {
    dispatchMain()
} else {
    exit(1)
}
