import Cocoa
import Foundation
import QuartzCore

// MARK: - Flash-Hogan Minimum-Jerk Mathematics

/// Computes normalized position s(tau) along the Flash-Hogan (1985) minimum-jerk trajectory.
/// s(tau) = 10 * tau^3 - 15 * tau^4 + 6 * tau^5 for tau in [0, 1].
/// First and second derivatives are strictly zero at tau=0 and tau=1 (smooth biological ease).
@inline(__always)
public func minimumJerkInterpolation(tau: Double) -> Double {
    let t = min(max(tau, 0.0), 1.0)
    return t * t * t * (10.0 + t * (-15.0 + 6.0 * t))
}

/// Evaluates a 2D quadratic Bézier curve at parameter s in [0, 1]:
/// B(s) = (1 - s)^2 * P0 + 2 * (1 - s) * s * Pc + s^2 * P1
@inline(__always)
public func quadraticBezier(p0: CGPoint, pc: CGPoint, p1: CGPoint, s: Double) -> CGPoint {
    let clampedS = min(max(s, 0.0), 1.0)
    let oneMinusS = 1.0 - clampedS
    let a = oneMinusS * oneMinusS
    let b = 2.0 * oneMinusS * clampedS
    let c = clampedS * clampedS
    return CGPoint(
        x: a * p0.x + b * pc.x + c * p1.x,
        y: a * p0.y + b * pc.y + c * p1.y
    )
}

/// Computes a subtle natural biological arc control point between p0 and p1
public func computeBiologicalControlPoint(p0: CGPoint, p1: CGPoint) -> CGPoint {
    let dx = p1.x - p0.x
    let dy = p1.y - p0.y
    let dist = hypot(dx, dy)
    if dist < 20.0 {
        return CGPoint(x: (p0.x + p1.x) * 0.5, y: (p0.y + p1.y) * 0.5)
    }
    // Normal vector perpendicular to trajectory
    let nx = -dy / dist
    let ny = dx / dist
    // Subtle arc height capped at 35px
    let arcHeight = min(35.0, dist * 0.075)
    return CGPoint(
        x: (p0.x + p1.x) * 0.5 + nx * arcHeight,
        y: (p0.y + p1.y) * 0.5 + ny * arcHeight
    )
}

// MARK: - VirtualCursorPanel (Cocoa NSPanel Floating Overlay)

public final class VirtualCursorPanel: NSPanel {
    public init(screenFrame: NSRect) {
        super.init(
            contentRect: screenFrame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        self.isFloatingPanel = true
        self.level = .screenSaver
        self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.ignoresMouseEvents = true
        self.hidesOnDeactivate = false
    }

    public override var canBecomeKey: Bool { false }
    public override var canBecomeMain: Bool { false }
}

// MARK: - VirtualCursorOverlayView (CALayer Reticle, Particle Trail & Ripple)

public final class VirtualCursorOverlayView: NSView {
    // Reticle geometry
    public static let reticleDiameter: CGFloat = 20.0
    public static let innerDotDiameter: CGFloat = 4.0
    public static let cyanColor = NSColor(calibratedRed: 0.0, green: 0.941, blue: 1.0, alpha: 1.0).cgColor
    public static let cyanGlowColor = NSColor(calibratedRed: 0.0, green: 0.941, blue: 1.0, alpha: 0.9).cgColor

    // Sublayers
    private let trailContainerLayer = CALayer()
    private let rippleContainerLayer = CALayer()
    private let reticleContainer = CALayer()
    private let reticleCircle = CALayer()
    private let reticleDot = CALayer()

    // Current desktop coordinate (top-left origin)
    public private(set) var currentDesktopPos: CGPoint = CGPoint(x: 200, y: 200)

    // Animation state
    private var glideTimer: DispatchSourceTimer?
    private var isGliding: Bool = false
    private var lastParticlePos: CGPoint = .zero

    public override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        self.wantsLayer = true
        self.layer?.masksToBounds = false
        setupLayers()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        self.wantsLayer = true
        self.layer?.masksToBounds = false
        setupLayers()
    }

    private func setupLayers() {
        guard let rootLayer = self.layer else { return }

        // Trail & ripple layers below reticle
        trailContainerLayer.frame = rootLayer.bounds
        trailContainerLayer.masksToBounds = false
        rootLayer.addSublayer(trailContainerLayer)

        rippleContainerLayer.frame = rootLayer.bounds
        rippleContainerLayer.masksToBounds = false
        rootLayer.addSublayer(rippleContainerLayer)

        // Reticle container
        reticleContainer.bounds = CGRect(x: 0, y: 0, width: Self.reticleDiameter, height: Self.reticleDiameter)
        reticleContainer.anchorPoint = CGPoint(x: 0.5, y: 0.5)

        // Outer cyan circle with glow
        reticleCircle.frame = reticleContainer.bounds
        reticleCircle.cornerRadius = Self.reticleDiameter * 0.5
        reticleCircle.backgroundColor = Self.cyanColor
        reticleCircle.borderColor = NSColor.white.withAlphaComponent(0.85).cgColor
        reticleCircle.borderWidth = 1.0
        reticleCircle.shadowColor = Self.cyanGlowColor
        reticleCircle.shadowRadius = 8.0
        reticleCircle.shadowOpacity = 0.95
        reticleCircle.shadowOffset = .zero
        reticleCircle.masksToBounds = false
        reticleContainer.addSublayer(reticleCircle)

        // Center white dot
        let dotOrigin = (Self.reticleDiameter - Self.innerDotDiameter) * 0.5
        reticleDot.frame = CGRect(x: dotOrigin, y: dotOrigin, width: Self.innerDotDiameter, height: Self.innerDotDiameter)
        reticleDot.cornerRadius = Self.innerDotDiameter * 0.5
        reticleDot.backgroundColor = NSColor.white.cgColor
        reticleContainer.addSublayer(reticleDot)

        rootLayer.addSublayer(reticleContainer)

        // Position reticle at initial location
        updateReticlePosition(toDesktopPos: currentDesktopPos)
    }

    // MARK: - Coordinate Conversions

    /// Converts desktop coordinates (top-left origin) to Cocoa view coordinates (bottom-left origin).
    public func desktopToView(point: CGPoint) -> CGPoint {
        guard let window = self.window else {
            let screenHeight = NSScreen.main?.frame.height ?? 1080.0
            return CGPoint(x: point.x, y: screenHeight - point.y)
        }
        let screenOrigin = window.frame.origin
        let primaryScreenHeight = NSScreen.screens.first?.frame.height ?? 1080.0
        let cocoaX = point.x - screenOrigin.x
        let cocoaY = (primaryScreenHeight - point.y) - screenOrigin.y
        return CGPoint(x: cocoaX, y: cocoaY)
    }

    /// Converts Cocoa view coordinates to desktop coordinates.
    public func viewToDesktop(point: CGPoint) -> CGPoint {
        guard let window = self.window else {
            let screenHeight = NSScreen.main?.frame.height ?? 1080.0
            return CGPoint(x: point.x, y: screenHeight - point.y)
        }
        let screenOrigin = window.frame.origin
        let primaryScreenHeight = NSScreen.screens.first?.frame.height ?? 1080.0
        let desktopX = point.x + screenOrigin.x
        let desktopY = primaryScreenHeight - (point.y + screenOrigin.y)
        return CGPoint(x: desktopX, y: desktopY)
    }

    private func updateReticlePosition(toDesktopPos desktopPt: CGPoint) {
        self.currentDesktopPos = desktopPt
        let viewPt = desktopToView(point: desktopPt)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        reticleContainer.position = viewPt
        CATransaction.commit()
    }

    // MARK: - Particle Trail

    private func spawnTrailParticle(atViewPt pt: CGPoint) {
        let particle = CALayer()
        let size: CGFloat = 6.0
        particle.bounds = CGRect(x: 0, y: 0, width: size, height: size)
        particle.position = pt
        particle.cornerRadius = size * 0.5
        particle.backgroundColor = Self.cyanColor
        particle.shadowColor = Self.cyanGlowColor
        particle.shadowRadius = 4.0
        particle.shadowOpacity = 0.8
        particle.shadowOffset = .zero
        particle.opacity = 0.7
        trailContainerLayer.addSublayer(particle)

        let fadeAnim = CABasicAnimation(keyPath: "opacity")
        fadeAnim.fromValue = 0.7
        fadeAnim.toValue = 0.0
        fadeAnim.duration = 0.28
        fadeAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)
        fadeAnim.isRemovedOnCompletion = false
        fadeAnim.fillMode = .forwards

        let scaleAnim = CABasicAnimation(keyPath: "transform.scale")
        scaleAnim.fromValue = 1.0
        scaleAnim.toValue = 0.25
        scaleAnim.duration = 0.28
        scaleAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)
        scaleAnim.isRemovedOnCompletion = false
        scaleAnim.fillMode = .forwards

        let group = CAAnimationGroup()
        group.animations = [fadeAnim, scaleAnim]
        group.duration = 0.28

        CATransaction.begin()
        CATransaction.setCompletionBlock {
            particle.removeFromSuperlayer()
        }
        particle.add(group, forKey: "fadeAndShrink")
        CATransaction.commit()
    }

    // MARK: - Click-Pulse Ripple Animation

    public func triggerClickPulse() {
        guard Thread.isMainThread else {
            DispatchQueue.main.async { self.triggerClickPulse() }
            return
        }

        // 1. Shrink reticle to 12px and spring back to 20px
        let shrinkAnim = CAKeyframeAnimation(keyPath: "transform.scale")
        shrinkAnim.values = [1.0, 0.6, 1.08, 1.0]
        shrinkAnim.keyTimes = [0.0, 0.35, 0.7, 1.0]
        shrinkAnim.duration = 0.22
        shrinkAnim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        reticleContainer.add(shrinkAnim, forKey: "clickShrink")

        // 2. Expanding ripple ring
        let ripple = CAShapeLayer()
        let initialRadius: CGFloat = 6.0
        let finalRadius: CGFloat = 26.0
        let center = reticleContainer.position

        let startPath = CGPath(ellipseIn: CGRect(
            x: center.x - initialRadius,
            y: center.y - initialRadius,
            width: initialRadius * 2,
            height: initialRadius * 2
        ), transform: nil)

        let endPath = CGPath(ellipseIn: CGRect(
            x: center.x - finalRadius,
            y: center.y - finalRadius,
            width: finalRadius * 2,
            height: finalRadius * 2
        ), transform: nil)

        ripple.path = startPath
        ripple.fillColor = nil
        ripple.strokeColor = Self.cyanColor
        ripple.lineWidth = 2.5
        ripple.shadowColor = Self.cyanGlowColor
        ripple.shadowRadius = 6.0
        ripple.shadowOpacity = 0.95
        ripple.shadowOffset = .zero
        rippleContainerLayer.addSublayer(ripple)

        let pathAnim = CABasicAnimation(keyPath: "path")
        pathAnim.fromValue = startPath
        pathAnim.toValue = endPath
        pathAnim.duration = 0.38
        pathAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)

        let widthAnim = CABasicAnimation(keyPath: "lineWidth")
        widthAnim.fromValue = 2.5
        widthAnim.toValue = 0.5
        widthAnim.duration = 0.38
        widthAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)

        let fadeAnim = CABasicAnimation(keyPath: "opacity")
        fadeAnim.fromValue = 1.0
        fadeAnim.toValue = 0.0
        fadeAnim.duration = 0.38
        fadeAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)

        let rippleGroup = CAAnimationGroup()
        rippleGroup.animations = [pathAnim, widthAnim, fadeAnim]
        rippleGroup.duration = 0.38
        rippleGroup.isRemovedOnCompletion = false
        rippleGroup.fillMode = .forwards

        CATransaction.begin()
        CATransaction.setCompletionBlock {
            ripple.removeFromSuperlayer()
        }
        ripple.add(rippleGroup, forKey: "expandRipple")
        CATransaction.commit()
    }

    // MARK: - Gliding Trajectory (Flash-Hogan Minimum-Jerk at 60-120 FPS)

    public func glide(
        to targetDesktopPt: CGPoint,
        from fromDesktopPt: CGPoint? = nil,
        controlPoint: CGPoint? = nil,
        durationMs: Double = 180.0,
        completion: (() -> Void)? = nil
    ) {
        guard Thread.isMainThread else {
            DispatchQueue.main.async {
                self.glide(to: targetDesktopPt, from: fromDesktopPt, controlPoint: controlPoint, durationMs: durationMs, completion: completion)
            }
            return
        }

        // Cancel any active glide
        glideTimer?.cancel()
        glideTimer = nil
        isGliding = false

        let p0 = fromDesktopPt ?? currentDesktopPos
        let p1 = targetDesktopPt
        let pc = controlPoint ?? computeBiologicalControlPoint(p0: p0, p1: p1)
        let totalDuration = max(durationMs / 1000.0, 0.03)

        let startTime = CACurrentMediaTime()
        lastParticlePos = desktopToView(point: p0)
        isGliding = true

        let timer = DispatchSource.makeTimerSource(queue: .main)
        // Schedule at ~120 Hz (8.33 ms interval)
        timer.schedule(deadline: .now(), repeating: .nanoseconds(8_333_333), leeway: .nanoseconds(1_000_000))

        timer.setEventHandler { [weak self] in
            guard let self = self, self.isGliding else { return }

            let elapsed = CACurrentMediaTime() - startTime
            let tau = min(max(elapsed / totalDuration, 0.0), 1.0)
            let s = minimumJerkInterpolation(tau: tau)
            let currentPt = quadraticBezier(p0: p0, pc: pc, p1: p1, s: s)

            self.updateReticlePosition(toDesktopPos: currentPt)

            // Spawn particle trail if moved sufficiently (> 8px)
            let currentViewPt = self.desktopToView(point: currentPt)
            if hypot(currentViewPt.x - self.lastParticlePos.x, currentViewPt.y - self.lastParticlePos.y) >= 8.0 {
                self.spawnTrailParticle(atViewPt: currentViewPt)
                self.lastParticlePos = currentViewPt
            }

            if tau >= 1.0 {
                self.glideTimer?.cancel()
                self.glideTimer = nil
                self.isGliding = false
                self.updateReticlePosition(toDesktopPos: p1)
                completion?()
            }
        }

        self.glideTimer = timer
        timer.resume()
    }

    public func setVisibility(_ visible: Bool) {
        guard Thread.isMainThread else {
            DispatchQueue.main.async { self.setVisibility(visible) }
            return
        }
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.15)
        reticleContainer.opacity = visible ? 1.0 : 0.0
        CATransaction.commit()
    }
}

// MARK: - Virtual Cursor Controller & IPC Runner

public final class VirtualCursorEngine {
    public static let shared = VirtualCursorEngine()

    public private(set) var panel: VirtualCursorPanel?
    public private(set) var overlayView: VirtualCursorOverlayView?

    public init() {}

    public func bootstrap() {
        var totalFrame = NSRect.zero
        for screen in NSScreen.screens {
            totalFrame = totalFrame.union(screen.frame)
        }
        if totalFrame.isEmpty {
            totalFrame = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 1920, height: 1080)
        }

        let p = VirtualCursorPanel(screenFrame: totalFrame)
        let v = VirtualCursorOverlayView(frame: NSRect(origin: .zero, size: totalFrame.size))
        p.contentView = v
        p.orderFrontRegardless()

        self.panel = p
        self.overlayView = v
    }

    public func handleCommand(_ json: [String: Any]) {
        let rawCmd = (json["cmd"] as? String) ?? (json["command"] as? String) ?? ""
        let cmd = rawCmd.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)

        switch cmd {
        case "ping":
            sendOutput(["ok": true, "pong": true])

        case "glide":
            var targetX: Double = 0.0
            var targetY: Double = 0.0
            if let toArr = json["to"] as? [Double], toArr.count >= 2 {
                targetX = toArr[0]
                targetY = toArr[1]
            } else if let x = json["x"] as? Double, let y = json["y"] as? Double {
                targetX = x
                targetY = y
            }

            var fromPt: CGPoint? = nil
            if let fromArr = json["from"] as? [Double], fromArr.count >= 2 {
                fromPt = CGPoint(x: fromArr[0], y: fromArr[1])
            }

            var cpPt: CGPoint? = nil
            if let cpArr = json["cp"] as? [Double], cpArr.count >= 2 {
                cpPt = CGPoint(x: cpArr[0], y: cpArr[1])
            }

            let duration = (json["duration_ms"] as? Double) ?? 180.0

            overlayView?.glide(
                to: CGPoint(x: targetX, y: targetY),
                from: fromPt,
                controlPoint: cpPt,
                durationMs: duration,
                completion: {
                    self.sendOutput(["ok": true, "cmd": "glide", "x": targetX, "y": targetY])
                }
            )

        case "click":
            if let x = json["x"] as? Double, let y = json["y"] as? Double {
                let target = CGPoint(x: x, y: y)
                let shouldGlide = (json["glide"] as? Bool) ?? false
                let duration = (json["duration_ms"] as? Double) ?? 120.0
                if shouldGlide {
                    overlayView?.glide(to: target, durationMs: duration, completion: {
                        self.overlayView?.triggerClickPulse()
                        self.sendOutput(["ok": true, "cmd": "click", "x": x, "y": y])
                    })
                    return
                } else {
                    overlayView?.glide(to: target, durationMs: 0.0)
                }
            }
            overlayView?.triggerClickPulse()
            sendOutput(["ok": true, "cmd": "click"])

        case "pulse":
            overlayView?.triggerClickPulse()
            sendOutput(["ok": true, "cmd": "pulse"])

        case "hide":
            overlayView?.setVisibility(false)
            sendOutput(["ok": true, "cmd": "hide"])

        case "show":
            overlayView?.setVisibility(true)
            sendOutput(["ok": true, "cmd": "show"])

        case "position", "get_position":
            let pos = overlayView?.currentDesktopPos ?? .zero
            sendOutput(["ok": true, "x": pos.x, "y": pos.y])

        case "quit", "exit", "stop":
            sendOutput(["ok": true, "cmd": "quit"])
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
                NSApplication.shared.terminate(nil)
                exit(0)
            }

        default:
            sendOutput(["ok": false, "error": "Unknown command: \(cmd)"])
        }
    }

    private func sendOutput(_ dict: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: dict),
              let str = String(data: data, encoding: .utf8) else { return }
        print(str)
        fflush(stdout)
    }

    public func startStdinListener() {
        Thread.detachNewThread {
            while let line = readLine() {
                let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
                if trimmed.isEmpty { continue }
                guard let data = trimmed.data(using: .utf8),
                      let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                    self.sendOutput(["ok": false, "error": "Malformed JSON input"])
                    continue
                }
                DispatchQueue.main.async {
                    self.handleCommand(json)
                }
            }
            // Stdin closed -> terminate
            DispatchQueue.main.async {
                NSApplication.shared.terminate(nil)
                exit(0)
            }
        }
    }
}

// MARK: - Self-Tests & Benchmark

func runSelfTests() -> Int32 {
    print("Running VirtualCursorPanel self-tests...")

    // 1. Flash-Hogan endpoints & midpoint
    let s0 = minimumJerkInterpolation(tau: 0.0)
    let s1 = minimumJerkInterpolation(tau: 1.0)
    let smid = minimumJerkInterpolation(tau: 0.5)
    assert(abs(s0) < 1e-6, "s(0) must be 0")
    assert(abs(s1 - 1.0) < 1e-6, "s(1) must be 1")
    assert(abs(smid - 0.5) < 1e-6, "s(0.5) must be 0.5")

    // 2. Bézier curve evaluation
    let p0 = CGPoint(x: 0, y: 0)
    let pc = CGPoint(x: 50, y: 100)
    let p1 = CGPoint(x: 100, y: 0)
    let b0 = quadraticBezier(p0: p0, pc: pc, p1: p1, s: 0.0)
    let b1 = quadraticBezier(p0: p0, pc: pc, p1: p1, s: 1.0)
    let bmid = quadraticBezier(p0: p0, pc: pc, p1: p1, s: 0.5)
    assert(hypot(b0.x - p0.x, b0.y - p0.y) < 1e-5, "Bezier start point error")
    assert(hypot(b1.x - p1.x, b1.y - p1.y) < 1e-5, "Bezier end point error")
    assert(abs(bmid.x - 50.0) < 1e-5 && abs(bmid.y - 50.0) < 1e-5, "Bezier midpoint error")

    // 3. Biological control point calculation
    let bioPc = computeBiologicalControlPoint(p0: p0, p1: p1)
    assert(bioPc.x == 50.0, "Bio control point X must be centered")
    assert(bioPc.y > 0.0, "Bio control point Y must arc perpendicular")

    print("All VirtualCursorPanel self-tests passed successfully!")
    return 0
}

func runBenchmark() -> Int32 {
    print("Running Flash-Hogan interpolation benchmark (1,000,000 iterations)...")
    let p0 = CGPoint(x: 100, y: 100)
    let pc = CGPoint(x: 500, y: 800)
    let p1 = CGPoint(x: 900, y: 200)

    let t0 = CACurrentMediaTime()
    var dummySum: Double = 0.0
    let iterations = 1_000_000
    for i in 0..<iterations {
        let tau = Double(i) / Double(iterations)
        let s = minimumJerkInterpolation(tau: tau)
        let pt = quadraticBezier(p0: p0, pc: pc, p1: p1, s: s)
        dummySum += pt.x + pt.y
    }
    let elapsedMs = (CACurrentMediaTime() - t0) * 1000.0
    print(String(format: "Benchmark complete: 1M evaluations in %.2f ms (dummySum=%.2f)", elapsedMs, dummySum))
    return 0
}

// MARK: - Main Entrypoint

@main
struct VirtualCursorMain {
    static func main() {
        let args = CommandLine.arguments

        if args.contains("--test") {
            exit(runSelfTests())
        }

        if args.contains("--benchmark") {
            exit(runBenchmark())
        }

        let app = NSApplication.shared
        app.setActivationPolicy(.accessory) // Non-activating accessory, no Dock icon

        let engine = VirtualCursorEngine.shared
        engine.bootstrap()
        engine.startStdinListener()

        if args.contains("--demo") {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                engine.overlayView?.glide(to: CGPoint(x: 600, y: 400), durationMs: 250, completion: {
                    engine.overlayView?.triggerClickPulse()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                        engine.overlayView?.glide(to: CGPoint(x: 300, y: 300), durationMs: 200, completion: {
                            engine.overlayView?.triggerClickPulse()
                            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                                exit(0)
                            }
                        })
                    }
                })
            }
        }

        app.run()
    }
}
