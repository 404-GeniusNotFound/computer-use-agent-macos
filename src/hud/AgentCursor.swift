import AppKit

/// A second cursor that shows where the agent presses and types. The person's own mouse is not moved, and clicks go through it.
final class AgentCursor: NSPanel {
    static let shared = AgentCursor()
    private static let side: CGFloat = 64
    private static let tip = CGPoint(x: 20, y: 44)  // of the arrow, inside the window
    private let ring = CAShapeLayer()
    private var hideTimer: Timer?

    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }

    private init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: Self.side, height: Self.side), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .screenSaver
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        ignoresMouseEvents = true
        hidesOnDeactivate = false
        isReleasedWhenClosed = false

        let view = NSView(frame: NSRect(x: 0, y: 0, width: Self.side, height: Self.side))
        view.wantsLayer = true
        contentView = view

        ring.path = CGPath(ellipseIn: CGRect(x: -16, y: -16, width: 32, height: 32), transform: nil)
        ring.position = Self.tip
        ring.fillColor = NSColor.controlAccentColor.withAlphaComponent(0.25).cgColor
        ring.strokeColor = NSColor.controlAccentColor.cgColor
        ring.lineWidth = 2
        ring.opacity = 0
        view.layer?.addSublayer(ring)

        let shape = CGMutablePath()
        shape.addLines(between: [(0, 0), (0, -22), (5.5, -17), (9.5, -26), (13.5, -24), (9.5, -15.5), (16.5, -15.5)].map { CGPoint(x: $0.0, y: $0.1) })
        shape.closeSubpath()
        let arrow = CAShapeLayer()
        arrow.path = shape
        arrow.position = Self.tip
        arrow.fillColor = NSColor.controlAccentColor.cgColor
        arrow.strokeColor = NSColor.white.cgColor
        arrow.lineWidth = 1.5
        arrow.lineJoin = .round
        arrow.shadowOpacity = 0.35
        arrow.shadowRadius = 3
        arrow.shadowOffset = CGSize(width: 0, height: -1)
        view.layer?.addSublayer(arrow)
    }

    /// Where the window has to be for the tip to be on a point. Apps and web pages count from the top left of the first screen, windows from the bottom left.
    static func corner(x: Double, y: Double, height: CGFloat) -> NSPoint {
        NSPoint(x: CGFloat(x) - tip.x, y: height - CGFloat(y) - tip.y)
    }

    /// Glide to a control, and show a ring there on arrival.
    func go(x: Double, y: Double, seconds: Double) {
        guard let first = NSScreen.screens.first else { return }
        let corner = Self.corner(x: x, y: y, height: first.frame.height)
        if !isVisible {  // it comes from the person's own mouse
            let mouse = NSEvent.mouseLocation
            setFrameOrigin(NSPoint(x: mouse.x - Self.tip.x, y: mouse.y - Self.tip.y))
            alphaValue = 1
            orderFrontRegardless()
        }
        hideTimer?.invalidate()
        NSAnimationContext.runAnimationGroup({ context in
            context.duration = max(0.05, min(1, seconds))
            context.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            animator().setFrame(NSRect(origin: corner, size: frame.size), display: true)
        }, completionHandler: { [weak self] in self?.press() })
        hideTimer = Timer.scheduledTimer(withTimeInterval: 20, repeats: false) { [weak self] _ in self?.hide() }  // if the agent disappears
    }

    private func press() {
        let grow = CABasicAnimation(keyPath: "transform.scale")
        grow.fromValue = 0.3
        grow.toValue = 1.1
        let fade = CABasicAnimation(keyPath: "opacity")
        fade.fromValue = 1
        fade.toValue = 0
        let both = CAAnimationGroup()
        both.animations = [grow, fade]
        both.duration = 0.35
        ring.add(both, forKey: "press")
    }

    func hide() {
        hideTimer?.invalidate()
        orderOut(nil)
    }
}
