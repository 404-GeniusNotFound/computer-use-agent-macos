import Cocoa
import Foundation

// PiPOverlayPanel: Cocoa NSPanel non-activating floating live preview overlay
// Features:
//   - Non-activating panel (.nonactivatingPanel, canBecomeKey = false, canBecomeMain = false)
//   - Floating level (.floating)
//   - Can join all spaces (.canJoinAllSpaces, .fullScreenAuxiliary, .stationary)
//   - Compact (340x192) and Expanded (960x540) toggle
//   - "Take Over" button to explicitly activate target application (e.g. Google Chrome)
//   - Dismiss button

public final class PiPPanel: NSPanel {
    public init(contentRect: NSRect) {
        super.init(
            contentRect: contentRect,
            styleMask: [.borderless, .nonactivatingPanel, .resizable],
            backing: .buffered,
            defer: false
        )
        self.isFloatingPanel = true
        self.level = .floating
        self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        self.isOpaque = false
        self.backgroundColor = NSColor.windowBackgroundColor.withAlphaComponent(0.92)
        self.hasShadow = true
        self.isMovableByWindowBackground = true
    }

    public override var canBecomeKey: Bool { false }
    public override var canBecomeMain: Bool { false }
}

public final class PiPViewController: NSViewController {
    public private(set) var isExpanded: Bool = false
    public let compactSize = NSSize(width: 340, height: 192)
    public let expandedSize = NSSize(width: 960, height: 540)
    private var titleLabel: NSTextField!
    private var previewImageView: NSImageView!

    public override func loadView() {
        let view = NSView(frame: NSRect(origin: .zero, size: compactSize))
        view.wantsLayer = true
        view.layer?.cornerRadius = 10.0
        view.layer?.masksToBounds = true
        view.layer?.borderColor = NSColor.systemBlue.withAlphaComponent(0.6).cgColor
        view.layer?.borderWidth = 1.5
        view.layer?.backgroundColor = NSColor.black.withAlphaComponent(0.85).cgColor

        // Title / Status Label
        titleLabel = NSTextField(labelWithString: "Antigravity Background Live Preview")
        titleLabel.frame = NSRect(x: 10, y: compactSize.height - 28, width: 220, height: 20)
        titleLabel.textColor = NSColor.white
        titleLabel.font = NSFont.systemFont(ofSize: 11, weight: .semibold)
        view.addSubview(titleLabel)

        // Preview Image View
        previewImageView = NSImageView(frame: NSRect(x: 10, y: 40, width: compactSize.width - 20, height: compactSize.height - 72))
        previewImageView.imageScaling = .scaleProportionallyUpOrDown
        previewImageView.autoresizingMask = [.width, .height]
        view.addSubview(previewImageView)

        // Controls container
        setupControls(in: view)
        self.view = view
    }

    private func setupControls(in parentView: NSView) {
        // Enlarge / Shrink toggle button
        let toggleBtn = NSButton(title: "⛶", target: self, action: #selector(toggleExpand))
        toggleBtn.frame = NSRect(x: 10, y: 8, width: 30, height: 24)
        toggleBtn.bezelStyle = .texturedRounded
        parentView.addSubview(toggleBtn)

        // "Take Over" button: Explicit user request to bring target application to foreground
        let takeOverBtn = NSButton(title: "Take Over", target: self, action: #selector(takeOverTargetApp))
        takeOverBtn.frame = NSRect(x: 48, y: 8, width: 85, height: 24)
        takeOverBtn.bezelStyle = .texturedRounded
        takeOverBtn.contentTintColor = NSColor.systemGreen
        parentView.addSubview(takeOverBtn)

        // Dismiss button
        let dismissBtn = NSButton(title: "✕", target: self, action: #selector(dismissPanel))
        dismissBtn.frame = NSRect(x: parentView.bounds.width - 34, y: parentView.bounds.height - 28, width: 24, height: 20)
        dismissBtn.bezelStyle = .texturedRounded
        dismissBtn.autoresizingMask = [.minXMargin, .minYMargin]
        parentView.addSubview(dismissBtn)
    }

    @objc public func toggleExpand() {
        isExpanded.toggle()
        let targetSize = isExpanded ? expandedSize : compactSize
        if let window = self.view.window {
            var frame = window.frame
            frame.origin.y += (frame.size.height - targetSize.height)
            frame.size = targetSize
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.25
                context.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
                window.animator().setFrame(frame, display: true)
            }
        }
    }

    @objc public func takeOverTargetApp() {
        // User explicitly requests foreground focus
        if let app = NSRunningApplication.runningApplications(withBundleIdentifier: "com.google.Chrome").first {
            app.activate()
        }
    }

    @objc public func dismissPanel() {
        self.view.window?.orderOut(nil)
    }

    public func updateFrame(image: NSImage) {
        DispatchQueue.main.async {
            self.previewImageView.image = image
        }
    }
}

public final class PiPOverlayManager {
    public static let shared = PiPOverlayManager()
    public private(set) var panel: PiPPanel?

    public func show() -> PiPPanel {
        if let existing = panel {
            existing.orderFrontRegardless()
            return existing
        }

        let screenRect = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let initialRect = NSRect(
            x: screenRect.maxX - 360,
            y: screenRect.minY + 20,
            width: 340,
            height: 192
        )

        let pipPanel = PiPPanel(contentRect: initialRect)
        let vc = PiPViewController()
        pipPanel.contentViewController = vc
        pipPanel.orderFrontRegardless()
        self.panel = pipPanel
        return pipPanel
    }

    public func hide() {
        panel?.orderOut(nil)
        panel = nil
    }
}
