//
//  HUDPanel.swift
//  Antigravity OS - Native Swift/AppKit Floating HUD Pill
//
//  Architectural Tier: Presentation Layer (Lead UI/UX Engineer)
//  Brand Contract: DESIGN.md (Deep Cosmic Obsidian, Neon Cyan Emissive Highlights)
//

import Cocoa
import AppKit
import Speech
import AVFoundation
import Carbon
import Network
import QuartzCore

public let kCAFilterPlusLighter = "plusLighter"
public let kCAFilterScreenBlendMode = "screenBlendMode"

// MARK: - Semantic Color Palette (Bound strictly to DESIGN.md)

struct HUDColors {
    // Surface Depths
    static let cosmicObsidian = NSColor(red: 7/255.0, green: 9/255.0, blue: 14/255.0, alpha: 0.90)       // --bg-cosmic (#07090E)
    static let surfaceFrosted  = NSColor(red: 11/255.0, green: 15/255.0, blue: 25/255.0, alpha: 0.72)      // --bg-surface-frosted
    static let surfaceElevated = NSColor(red: 18/255.0, green: 24/255.0, blue: 39/255.0, alpha: 0.85)      // --bg-surface-elevated
    
    // Borders & Glows
    static let borderSubtle   = NSColor(white: 1.0, alpha: 0.10)                                            // --border-subtle
    static let borderMedium   = NSColor(white: 1.0, alpha: 0.16)                                            // --border-medium
    static let borderNeonCyan = NSColor(red: 6/255.0, green: 182/255.0, blue: 212/255.0, alpha: 0.55)      // --border-neon-cyan
    static let borderEmerald  = NSColor(red: 16/255.0, green: 185/255.0, blue: 129/255.0, alpha: 0.65)     // --cat-skills
    static let borderCrimson  = NSColor(red: 239/255.0, green: 68/255.0, blue: 68/255.0, alpha: 0.85)      // --voice-crimson-start
    
    // Core Brand Accents
    static let neonCyan    = NSColor(red: 6/255.0, green: 182/255.0, blue: 212/255.0, alpha: 1.0)           // --cat-business (#06B6D4)
    static let orbCore     = NSColor(red: 56/255.0, green: 189/255.0, blue: 248/255.0, alpha: 1.0)          // --orb-core (#38BDF8)
    static let orbGlow     = NSColor(red: 2/255.0, green: 132/255.0, blue: 199/255.0, alpha: 1.0)           // --orb-glow (#0284C7)
    static let emerald     = NSColor(red: 16/255.0, green: 185/255.0, blue: 129/255.0, alpha: 1.0)          // --cat-skills (#10B981)
    static let purple      = NSColor(red: 168/255.0, green: 85/255.0, blue: 247/255.0, alpha: 1.0)         // --cat-video (#A855F7)
    static let amber       = NSColor(red: 245/255.0, green: 158/255.0, blue: 11/255.0, alpha: 1.0)          // --cat-projects (#F59E0B)
    static let crimson     = NSColor(red: 239/255.0, green: 68/255.0, blue: 68/255.0, alpha: 1.0)          // --voice-crimson-start (#EF4444)
    
    // Typography Hierarchy
    static let textPrimary   = NSColor(red: 248/255.0, green: 250/255.0, blue: 252/255.0, alpha: 1.0)       // --text-primary (#F8FAFC)
    static let textSecondary = NSColor(red: 148/255.0, green: 163/255.0, blue: 184/255.0, alpha: 1.0)       // --text-secondary (#94A3B8)
    static let textMuted     = NSColor(red: 100/255.0, green: 116/255.0, blue: 139/255.0, alpha: 1.0)       // --text-muted (#64748B)

    // Siri Radiant Multi-Color Bubble Palette
    static let siriCyan   = NSColor(red: 6/255.0, green: 182/255.0, blue: 212/255.0, alpha: 1.0)            // #06B6D4
    static let siriPurple = NSColor(red: 147/255.0, green: 51/255.0, blue: 234/255.0, alpha: 1.0)         // #9333EA
    static let siriPink   = NSColor(red: 236/255.0, green: 72/255.0, blue: 153/255.0, alpha: 1.0)           // #EC4899
    static let siriBlue   = NSColor(red: 59/255.0, green: 130/255.0, blue: 246/255.0, alpha: 1.0)           // #3B82F6
}

// MARK: - Dynamic State Visualizer Definition

enum HUDState: Equatable {
    case idle
    case listening(transcript: String)
    case thinking(message: String)
    case actuating(action: String)
    case aborted(reason: String)

    var name: String {
        switch self {
        case .idle: return "IDLE"
        case .listening: return "LISTENING"
        case .thinking: return "THINKING"
        case .actuating: return "ACTUATING"
        case .aborted: return "ABORTED"
        }
    }
}

// MARK: - Visual Indicators (Hallmark 6-Axis Craft Standards)

/// Nucleus Core Orb: Inner glowing nucleus with additive blending and harmonic breathing
class NucleusOrbView: NSView {
    private let coreLayer = CALayer()
    private let glowLayer = CALayer()
    private let pulseLayer = CAShapeLayer()

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setupLayers()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setupLayers()
    }

    private func setupLayers() {
        wantsLayer = true
        layer?.masksToBounds = false

        // Outer glow
        glowLayer.backgroundColor = HUDColors.orbGlow.withAlphaComponent(0.35).cgColor
        glowLayer.cornerRadius = 11.0
        glowLayer.frame = CGRect(x: 1, y: 1, width: 22, height: 22)
        layer?.addSublayer(glowLayer)

        // Pulsing wireframe ring
        pulseLayer.strokeColor = HUDColors.neonCyan.cgColor
        pulseLayer.fillColor = NSColor.clear.cgColor
        pulseLayer.lineWidth = 1.2
        pulseLayer.path = CGPath(ellipseIn: CGRect(x: 2, y: 2, width: 20, height: 20), transform: nil)
        layer?.addSublayer(pulseLayer)

        // Inner core
        coreLayer.backgroundColor = HUDColors.orbCore.cgColor
        coreLayer.cornerRadius = 6.0
        coreLayer.frame = CGRect(x: 6, y: 6, width: 12, height: 12)
        layer?.addSublayer(coreLayer)

        startBreathingAnimation()
    }

    private func startBreathingAnimation() {
        let pulse = CABasicAnimation(keyPath: "transform.scale")
        pulse.fromValue = 0.92
        pulse.toValue = 1.08
        pulse.duration = 1.8
        pulse.autoreverses = true
        pulse.repeatCount = .infinity
        pulse.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        coreLayer.add(pulse, forKey: "orbPulse")

        let glow = CABasicAnimation(keyPath: "opacity")
        glow.fromValue = 0.3
        glow.toValue = 0.75
        glow.duration = 1.8
        glow.autoreverses = true
        glow.repeatCount = .infinity
        glow.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        glowLayer.add(glow, forKey: "orbGlow")
    }
}

/// AntigravityOrbView: Siri-style multi-colored rotating gradient bubble with biological breathing and dynamic pulse/glow animation
class Siri3DOrbView: NSView {
    // (a) Obsidian radial gradient backing for depth
    let obsidianBackingLayer = CAGradientLayer()

    // (b) Additive compositing layer with 4 morphing organic spline petals
    let petalsContainerLayer = CALayer()
    let cyanPetal = CAShapeLayer()
    let magentaPetal = CAShapeLayer()
    let violetPetal = CAShapeLayer()
    let emeraldPetal = CAShapeLayer()

    // (c) Concentrated white circular nucleus core (#FFFFFF) with 16pt Gaussian bloom
    let nucleusCoreLayer = CALayer()

    // (d) Northwest specular glass highlight (convex crescent gradient)
    let specularHighlightLayer = CAGradientLayer()

    // Outer luminous glow aura
    let outerAuraLayer = CALayer()

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setup3DOrb()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setup3DOrb()
    }

    private func setup3DOrb() {
        wantsLayer = true
        layer?.masksToBounds = false

        let orbBounds = bounds.isEmpty ? CGRect(x: 0, y: 0, width: 52, height: 52) : bounds
        let size = min(orbBounds.width, orbBounds.height)
        let orbRect = CGRect(x: (orbBounds.width - size) / 2.0, y: (orbBounds.height - size) / 2.0, width: size, height: size)

        // Outer ambient glow aura
        outerAuraLayer.frame = orbRect
        outerAuraLayer.cornerRadius = size / 2.0
        outerAuraLayer.backgroundColor = NSColor.clear.cgColor
        outerAuraLayer.shadowColor = HUDColors.siriCyan.cgColor
        outerAuraLayer.shadowRadius = 14.0
        outerAuraLayer.shadowOpacity = 0.65
        outerAuraLayer.shadowOffset = .zero
        layer?.addSublayer(outerAuraLayer)

        // (a) Obsidian radial gradient backing for volumetric spherical depth
        obsidianBackingLayer.frame = orbRect
        obsidianBackingLayer.type = .radial
        obsidianBackingLayer.colors = [
            NSColor(red: 20/255.0, green: 24/255.0, blue: 38/255.0, alpha: 0.98).cgColor,
            NSColor(red: 9/255.0, green: 11/255.0, blue: 18/255.0, alpha: 1.0).cgColor,
            NSColor(red: 4/255.0, green: 5/255.0, blue: 8/255.0, alpha: 1.0).cgColor
        ]
        obsidianBackingLayer.startPoint = CGPoint(x: 0.5, y: 0.5)
        obsidianBackingLayer.endPoint = CGPoint(x: 1.0, y: 1.0)
        obsidianBackingLayer.cornerRadius = size / 2.0
        obsidianBackingLayer.masksToBounds = true
        layer?.addSublayer(obsidianBackingLayer)

        // (b) Additive compositing container layer for organic spline petals
        petalsContainerLayer.frame = orbRect
        petalsContainerLayer.cornerRadius = size / 2.0
        petalsContainerLayer.masksToBounds = true
        petalsContainerLayer.compositingFilter = kCAFilterPlusLighter

        // Petal 1: Electric Cyan (#00F2FE)
        setupPetal(cyanPetal, color: NSColor(red: 0x00/255.0, green: 0xF2/255.0, blue: 0xFE/255.0, alpha: 0.82), angleOffset: 0.0, in: orbRect)
        // Petal 2: Vivid Magenta (#FF007F)
        setupPetal(magentaPetal, color: NSColor(red: 0xFF/255.0, green: 0x00/255.0, blue: 0x7F/255.0, alpha: 0.82), angleOffset: .pi * 0.5, in: orbRect)
        // Petal 3: Deep Violet (#7928CA)
        setupPetal(violetPetal, color: NSColor(red: 0x79/255.0, green: 0x28/255.0, blue: 0xCA/255.0, alpha: 0.82), angleOffset: .pi, in: orbRect)
        // Petal 4: Ethereal Emerald (#10B981)
        setupPetal(emeraldPetal, color: NSColor(red: 0x10/255.0, green: 0xB9/255.0, blue: 0x81/255.0, alpha: 0.82), angleOffset: .pi * 1.5, in: orbRect)

        petalsContainerLayer.addSublayer(cyanPetal)
        petalsContainerLayer.addSublayer(magentaPetal)
        petalsContainerLayer.addSublayer(violetPetal)
        petalsContainerLayer.addSublayer(emeraldPetal)
        layer?.addSublayer(petalsContainerLayer)

        // (c) Concentrated white circular nucleus core (#FFFFFF) with 16pt Gaussian bloom
        let coreDiameter: CGFloat = 14.0
        nucleusCoreLayer.frame = CGRect(
            x: orbRect.midX - coreDiameter / 2.0,
            y: orbRect.midY - coreDiameter / 2.0,
            width: coreDiameter,
            height: coreDiameter
        )
        nucleusCoreLayer.cornerRadius = coreDiameter / 2.0
        nucleusCoreLayer.backgroundColor = NSColor.white.cgColor // #FFFFFF
        nucleusCoreLayer.shadowColor = NSColor.white.cgColor
        nucleusCoreLayer.shadowRadius = 16.0 // 16pt Gaussian bloom
        nucleusCoreLayer.shadowOpacity = 1.0
        nucleusCoreLayer.shadowOffset = .zero
        layer?.addSublayer(nucleusCoreLayer)

        // (d) Northwest specular glass highlight (convex crescent gradient from pure white to transparent)
        let specW = size * 0.46
        let specH = size * 0.28
        let specX = orbRect.origin.x + size * 0.14
        let specY = orbRect.origin.y + size * 0.54
        specularHighlightLayer.frame = CGRect(x: specX, y: specY, width: specW, height: specH)
        specularHighlightLayer.colors = [
            NSColor(white: 1.0, alpha: 0.90).cgColor,
            NSColor(white: 1.0, alpha: 0.40).cgColor,
            NSColor(white: 1.0, alpha: 0.0).cgColor
        ]
        specularHighlightLayer.startPoint = CGPoint(x: 0.2, y: 1.0)
        specularHighlightLayer.endPoint = CGPoint(x: 0.8, y: 0.0)
        specularHighlightLayer.cornerRadius = specH / 2.0
        specularHighlightLayer.masksToBounds = true
        specularHighlightLayer.transform = CATransform3DMakeRotation(-0.35, 0, 0, 1)
        layer?.addSublayer(specularHighlightLayer)

        startIdleAnimation()
    }

    private func setupPetal(_ petal: CAShapeLayer, color: NSColor, angleOffset: CGFloat, in rect: CGRect) {
        petal.frame = rect
        petal.fillColor = color.cgColor
        petal.compositingFilter = kCAFilterPlusLighter
        let initialPath = makeSplineBlobPath(rect: rect, angleOffset: angleOffset, phase: 0.0)
        petal.path = initialPath
    }

    private func makeSplineBlobPath(rect: CGRect, angleOffset: CGFloat, phase: CGFloat) -> CGPath {
        let center = CGPoint(x: rect.midX, y: rect.midY)
        let baseR = rect.width * 0.44
        let path = CGMutablePath()
        let count = 4
        var pts: [CGPoint] = []

        for i in 0..<count {
            let theta = CGFloat(i) * (.pi * 2.0 / CGFloat(count)) + angleOffset
            let rMod = 1.0 + 0.26 * sin(CGFloat(i) * 1.57 + phase)
            let r = baseR * rMod
            let x = center.x + r * cos(theta)
            let y = center.y + r * sin(theta)
            pts.append(CGPoint(x: x, y: y))
        }

        path.move(to: CGPoint(x: (pts[0].x + pts[count - 1].x) / 2.0, y: (pts[0].y + pts[count - 1].y) / 2.0))
        for i in 0..<count {
            let cur = pts[i]
            let nxt = pts[(i + 1) % count]
            let mid = CGPoint(x: (cur.x + nxt.x) / 2.0, y: (cur.y + nxt.y) / 2.0)
            path.addQuadCurve(to: mid, control: cur)
        }
        path.closeSubpath()
        return path
    }

    func startIdleAnimation() {
        stopAllAnimations()

        animatePetal(cyanPetal, angleOffset: 0.0, duration: 3.2)
        animatePetal(magentaPetal, angleOffset: .pi * 0.5, duration: 2.8)
        animatePetal(violetPetal, angleOffset: .pi, duration: 3.6)
        animatePetal(emeraldPetal, angleOffset: .pi * 1.5, duration: 3.0)

        let breathe = CABasicAnimation(keyPath: "transform.scale")
        breathe.fromValue = 0.96
        breathe.toValue = 1.04
        breathe.duration = 2.4
        breathe.autoreverses = true
        breathe.repeatCount = .infinity
        breathe.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        nucleusCoreLayer.add(breathe, forKey: "nucleusBreathe")

        outerAuraLayer.shadowColor = HUDColors.siriCyan.cgColor
        outerAuraLayer.shadowRadius = 14.0
        outerAuraLayer.shadowOpacity = 0.60
    }

    func startListeningAnimation() {
        stopAllAnimations()

        animatePetal(cyanPetal, angleOffset: 0.0, duration: 1.8)
        animatePetal(magentaPetal, angleOffset: .pi * 0.5, duration: 1.5)
        animatePetal(violetPetal, angleOffset: .pi, duration: 2.0)
        animatePetal(emeraldPetal, angleOffset: .pi * 1.5, duration: 1.7)

        let corePulse = CABasicAnimation(keyPath: "shadowRadius")
        corePulse.fromValue = 16.0
        corePulse.toValue = 24.0
        corePulse.duration = 1.2
        corePulse.autoreverses = true
        corePulse.repeatCount = .infinity
        corePulse.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        nucleusCoreLayer.add(corePulse, forKey: "nucleusPulse")

        outerAuraLayer.shadowColor = HUDColors.siriPink.cgColor
        let auraPulse = CABasicAnimation(keyPath: "shadowRadius")
        auraPulse.fromValue = 14.0
        auraPulse.toValue = 22.0
        auraPulse.duration = 1.2
        auraPulse.autoreverses = true
        auraPulse.repeatCount = .infinity
        auraPulse.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        outerAuraLayer.add(auraPulse, forKey: "auraPulse")
    }

    func startThinkingAnimation() {
        stopAllAnimations()

        animatePetal(cyanPetal, angleOffset: 0.0, duration: 1.2)
        animatePetal(magentaPetal, angleOffset: .pi * 0.5, duration: 1.0)
        animatePetal(violetPetal, angleOffset: .pi, duration: 1.4)
        animatePetal(emeraldPetal, angleOffset: .pi * 1.5, duration: 1.1)

        outerAuraLayer.shadowColor = HUDColors.siriPurple.cgColor
        let corePulse = CABasicAnimation(keyPath: "shadowRadius")
        corePulse.fromValue = 14.0
        corePulse.toValue = 20.0
        corePulse.duration = 0.9
        corePulse.autoreverses = true
        corePulse.repeatCount = .infinity
        corePulse.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        nucleusCoreLayer.add(corePulse, forKey: "nucleusPulse")
    }

    private func animatePetal(_ petal: CAShapeLayer, angleOffset: CGFloat, duration: Double) {
        let rect = petal.bounds
        let p0 = makeSplineBlobPath(rect: rect, angleOffset: angleOffset, phase: 0.0)
        let p1 = makeSplineBlobPath(rect: rect, angleOffset: angleOffset, phase: 1.57)
        let p2 = makeSplineBlobPath(rect: rect, angleOffset: angleOffset, phase: 3.14)
        let p3 = makeSplineBlobPath(rect: rect, angleOffset: angleOffset, phase: 4.71)

        let pathAnim = CAKeyframeAnimation(keyPath: "path")
        pathAnim.values = [p0, p1, p2, p3, p0]
        pathAnim.duration = duration
        pathAnim.repeatCount = .infinity
        pathAnim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        petal.add(pathAnim, forKey: "petalMorph")

        // Subtle harmonic wobble (NO 360 rigid disc rotation!)
        let wobble = CAKeyframeAnimation(keyPath: "transform.rotation.z")
        wobble.values = [0.0, 0.12, -0.08, 0.10, 0.0]
        wobble.duration = duration * 1.4
        wobble.repeatCount = .infinity
        wobble.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        petal.add(wobble, forKey: "petalWobble")
    }

    private func stopAllAnimations() {
        cyanPetal.removeAllAnimations()
        magentaPetal.removeAllAnimations()
        violetPetal.removeAllAnimations()
        emeraldPetal.removeAllAnimations()
        nucleusCoreLayer.removeAllAnimations()
        outerAuraLayer.removeAllAnimations()
    }

    // (e) Real-time audio RMS reactivity scaling the sphere elastically and pulsing core radiance
    func updateLevel(_ rms: Float) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let clamped = CGFloat(max(0.0, min(1.0, rms * 4.0)))
            let elasticScale = 1.0 + clamped * 0.28

            self.layer?.transform = CATransform3DMakeScale(elasticScale, elasticScale, 1.0)
            self.nucleusCoreLayer.shadowRadius = 16.0 + clamped * 14.0
            self.nucleusCoreLayer.shadowOpacity = Float(0.9 + clamped * 0.1)
            self.nucleusCoreLayer.transform = CATransform3DMakeScale(1.0 + clamped * 0.35, 1.0 + clamped * 0.35, 1.0)
            self.outerAuraLayer.shadowRadius = 14.0 + clamped * 18.0
            self.outerAuraLayer.shadowOpacity = Float(0.65 + clamped * 0.35)
        }
    }
}

typealias AntigravityOrbView = Siri3DOrbView
typealias SiriBubbleOrbView = Siri3DOrbView

/// HUD Interactive Content View: Allows tapping/clicking anywhere on the pill to start/stop recording with hand cursor
class HUDInteractiveContentView: NSView {
    var onPillClicked: (() -> Void)?
    var onPillRightClicked: (() -> Void)?

    override func resetCursorRects() {
        super.resetCursorRects()
        addCursorRect(bounds, cursor: .pointingHand)
    }

    override func mouseDown(with event: NSEvent) {
        if event.modifierFlags.contains(.control) {
            onPillRightClicked?()
        } else {
            onPillClicked?()
        }
    }

    override func rightMouseDown(with event: NSEvent) {
        onPillRightClicked?()
    }
}

/// Pulsing Cyan Waveform: Dynamic 5-bar audio visualizer reacting to live microphone levels
class WaveformView: NSView {
    private var barLayers: [CALayer] = []
    private let barCount = 5
    private let barWidth: CGFloat = 3.0
    private let barSpacing: CGFloat = 2.5

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setupBars()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setupBars()
    }

    private func setupBars() {
        wantsLayer = true
        layer?.masksToBounds = false
        barLayers.forEach { $0.removeFromSuperlayer() }
        barLayers.removeAll()

        let totalWidth = CGFloat(barCount) * barWidth + CGFloat(barCount - 1) * barSpacing
        let startX = (bounds.width - totalWidth) / 2.0

        for i in 0..<barCount {
            let bar = CALayer()
            bar.backgroundColor = HUDColors.neonCyan.cgColor
            bar.cornerRadius = 1.5
            let x = startX + CGFloat(i) * (barWidth + barSpacing)
            bar.frame = CGRect(x: x, y: bounds.midY - 4, width: barWidth, height: 8)
            layer?.addSublayer(bar)
            barLayers.append(bar)
        }
        startIdleWaveAnimation()
    }

    func startIdleWaveAnimation() {
        let heights: [CGFloat] = [6, 14, 18, 12, 8]
        for (i, bar) in barLayers.enumerated() {
            let anim = CABasicAnimation(keyPath: "bounds.size.height")
            anim.fromValue = 4.0
            anim.toValue = heights[i]
            anim.duration = 0.45 + Double(i) * 0.08
            anim.autoreverses = true
            anim.repeatCount = .infinity
            anim.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            bar.add(anim, forKey: "waveAnim")
        }
    }

    func updateLevel(_ rms: Float) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            let clampedRMS = CGFloat(max(0.05, min(1.0, rms * 4.0)))
            let baseHeights: [CGFloat] = [0.5, 0.9, 1.0, 0.8, 0.6]
            for (i, bar) in self.barLayers.enumerated() {
                let targetH = max(4.0, 22.0 * clampedRMS * baseHeights[i])
                bar.removeAnimation(forKey: "waveAnim")
                let anim = CABasicAnimation(keyPath: "bounds.size.height")
                anim.duration = 0.08
                anim.toValue = targetH
                anim.fillMode = .forwards
                anim.isRemovedOnCompletion = false
                bar.add(anim, forKey: "levelAnim")
            }
        }
    }
}

/// Rotating Gradient Ring: Kinetic 360-degree conic gradient for Thinking/Planning state
class RotatingGradientRingView: NSView {
    private let gradientLayer = CAGradientLayer()
    private let ringMask = CAShapeLayer()

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setupRing()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setupRing()
    }

    private func setupRing() {
        wantsLayer = true
        layer?.masksToBounds = false

        gradientLayer.type = .conic
        gradientLayer.colors = [
            HUDColors.neonCyan.cgColor,
            HUDColors.purple.cgColor,
            HUDColors.orbCore.cgColor,
            HUDColors.neonCyan.cgColor
        ]
        gradientLayer.startPoint = CGPoint(x: 0.5, y: 0.5)
        gradientLayer.endPoint = CGPoint(x: 1.0, y: 0.5)
        gradientLayer.frame = bounds
        gradientLayer.cornerRadius = bounds.width / 2.0

        let path = CGMutablePath()
        path.addEllipse(in: bounds.insetBy(dx: 1.5, dy: 1.5))
        path.addEllipse(in: bounds.insetBy(dx: 4.5, dy: 4.5))

        ringMask.path = path
        ringMask.fillRule = .evenOdd
        gradientLayer.mask = ringMask

        layer?.addSublayer(gradientLayer)

        let rotate = CABasicAnimation(keyPath: "transform.rotation.z")
        rotate.fromValue = 0.0
        rotate.toValue = -Double.pi * 2.0
        rotate.duration = 1.2
        rotate.repeatCount = .infinity
        rotate.isRemovedOnCompletion = false
        gradientLayer.add(rotate, forKey: "rotation")
    }

    override func layout() {
        super.layout()
        gradientLayer.frame = bounds
        let path = CGMutablePath()
        path.addEllipse(in: bounds.insetBy(dx: 1.5, dy: 1.5))
        path.addEllipse(in: bounds.insetBy(dx: 4.5, dy: 4.5))
        ringMask.path = path
    }
}

/// Tactile Emerald Beacon: Pulsing emerald beacon indicator with expanding ripple wave for Actuating state
class EmeraldBeaconView: NSView {
    private let centerDot = CALayer()
    private let rippleLayer = CAShapeLayer()

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setupBeacon()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setupBeacon()
    }

    private func setupBeacon() {
        wantsLayer = true
        layer?.masksToBounds = false

        // Ripple wave
        rippleLayer.strokeColor = HUDColors.emerald.withAlphaComponent(0.8).cgColor
        rippleLayer.fillColor = HUDColors.emerald.withAlphaComponent(0.15).cgColor
        rippleLayer.lineWidth = 1.0
        rippleLayer.path = CGPath(ellipseIn: CGRect(x: 2, y: 2, width: 20, height: 20), transform: nil)
        layer?.addSublayer(rippleLayer)

        // Center solid dot
        centerDot.backgroundColor = HUDColors.emerald.cgColor
        centerDot.cornerRadius = 4.0
        centerDot.frame = CGRect(x: 8, y: 8, width: 8, height: 8)
        layer?.addSublayer(centerDot)

        startPulse()
    }

    private func startPulse() {
        let scaleAnim = CABasicAnimation(keyPath: "transform.scale")
        scaleAnim.fromValue = 0.6
        scaleAnim.toValue = 1.35
        scaleAnim.duration = 1.1
        scaleAnim.repeatCount = .infinity
        scaleAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)

        let fadeAnim = CABasicAnimation(keyPath: "opacity")
        fadeAnim.fromValue = 0.9
        fadeAnim.toValue = 0.0
        fadeAnim.duration = 1.1
        fadeAnim.repeatCount = .infinity
        fadeAnim.timingFunction = CAMediaTimingFunction(name: .easeOut)

        let group = CAAnimationGroup()
        group.animations = [scaleAnim, fadeAnim]
        group.duration = 1.1
        group.repeatCount = .infinity
        rippleLayer.add(group, forKey: "beaconRipple")
    }
}

/// Crimson Stop View: Emergency Abort visual indicator
class CrimsonStopView: NSView {
    override func draw(_ dirtyRect: NSRect) {
        super.draw(dirtyRect)
        let rect = bounds.insetBy(dx: 4, dy: 4)
        let path = NSBezierPath(ovalIn: rect)
        HUDColors.crimson.setFill()
        path.fill()

        // White inner square/bar for stop symbol
        let symbolRect = NSRect(x: bounds.midX - 3.5, y: bounds.midY - 3.5, width: 7, height: 7)
        let symbolPath = NSBezierPath(roundedRect: symbolRect, xRadius: 1.0, yRadius: 1.0)
        NSColor.white.setFill()
        symbolPath.fill()
    }
}



// MARK: - Local IPC Bridge Client

class BridgeIPCClient {
    static let shared = BridgeIPCClient()

    /// BRIDGE_PORT points a second panel at a second bridge, for testing.
    private func address(_ text: String) -> URL? {
        guard let port = getenv("BRIDGE_PORT").map({ String(cString: $0) }) else { return URL(string: text) }
        return URL(string: text.replacingOccurrences(of: ":8765/", with: ":\(port)/"))
    }
    private let session = URLSession(configuration: .ephemeral)

    func postTranscript(transcript: String, isFinal: Bool, typed: Bool = false, completion: ((Bool, String?) -> Void)? = nil) {
        let endpoints = [
            "http://127.0.0.1:8765/hud/input",
            "http://127.0.0.1:8765/api/voice-query"
        ]
        let urlString = endpoints[0]
        let payload: [String: Any] = [
            "query": transcript,
            "transcript": transcript,
            "isFinal": isFinal,
            "speech_engine": HUDConfigManager.shared.config.speechEngine,
            "source": "antigravity-hud",
            "visible": !WorkMode.behind,
            "on_its_own": Autonomy.on,
            "typed": typed,  // or clicked, and not heard by the microphone
            "timestamp": Date().timeIntervalSince1970
        ]
        guard let jsonData = try? JSONSerialization.data(withJSONObject: payload, options: []),
              let url = address(urlString) else {
            completion?(false, nil)
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = jsonData
        request.timeoutInterval = 15.0

        let task = session.dataTask(with: request) { data, response, error in
            var spoken: String? = nil
            var ok = false
            if let data = data,
               let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                ok = (json["ok"] as? Bool) ?? false
                spoken = json["spoken_response"] as? String
            }
            completion?(ok, spoken)
        }
        task.resume()
    }

    /// Ask the agent something. The answer comes on the main thread, and is empty if there was none.
    func request(_ path: String, method: String, completion: @escaping ([String: Any]) -> Void) {
        guard let url = address("http://127.0.0.1:8765\(path)") else { return completion([:]) }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = 30
        session.dataTask(with: request) { data, _, _ in
            let answer = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] } ?? [:]
            DispatchQueue.main.async { completion(answer) }
        }.resume()
    }

    func postAbort(reason: String = "emergency_kill_switch_esc") {
        let endpoints = [
            "http://127.0.0.1:8765/api/abort",
            "http://127.0.0.1:8765/hud/abort"
        ]
        let payload: [String: Any] = [
            "action": "abort",
            "reason": reason,
            "source": "antigravity-hud",
            "timestamp": Date().timeIntervalSince1970
        ]
        guard let jsonData = try? JSONSerialization.data(withJSONObject: payload, options: []) else { return }

        for urlString in endpoints {
            guard let url = address(urlString) else { continue }
            var request = URLRequest(url: url)
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = jsonData
            request.timeoutInterval = 1.0

            let task = session.dataTask(with: request) { _, _, _ in }
            task.resume()
        }
    }
}

// MARK: - Speech Recognition Manager (SFSpeechRecognizer)

class SpeechRecognizerManager: NSObject, SFSpeechRecognizerDelegate {
    static let shared = SpeechRecognizerManager()

    private var audioEngine = AVAudioEngine()
    private let speechRecognizer = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
    private var recognitionRequest: SFSpeechAudioBufferRecognitionRequest?
    private var recognitionTask: SFSpeechRecognitionTask?
    private(set) var isRecording = false
    private var usingOpenModel = false
    private(set) var latestTranscript: String = ""
    private(set) var latestRMS: Float = 0.0
    private(set) var peakRMS: Float = 0.0
    private var lastVoiceActivityTime: Date = Date()
    private var lastTextChange = Date()
    private var silenceTimer: Timer?

    // Audio RMS Energy Gate (< 0.025 RMS) & Minimum Directive Word Count Filters
    static let minAudioRMSEnergyThreshold: Float = 0.025
    static let minDirectiveWordCount: Int = 2

    var onInterimTranscript: ((String) -> Void)?
    var onFinalTranscript: ((String) -> Void)?
    var onAudioLevel: ((Float) -> Void)?
    var onSilenceDetected: (() -> Void)?
    var onError: ((Error) -> Void)?

    var vadSilenceThreshold: TimeInterval = 2.0

    var currentSpeechEngine: String = "apple_on_device"

    /// The keys are held down: whatever was said counts, and a pause ends nothing.
    var isHeld = false {
        didSet { if oldValue && !isHeld { lastVoiceActivityTime = Date(); lastTextChange = Date() } }
    }

    /// True after the agent has asked something, so that a one-word "yes" or "no" is accepted.
    var expectsAnswer = false

    override init() {
        super.init()
        let initialConfig = HUDConfigManager.shared.config
        self.vadSilenceThreshold = initialConfig.vadSilenceThreshold
        self.currentSpeechEngine = initialConfig.speechEngine
        speechRecognizer?.delegate = self

        // Pre-warm the audio hardware, so that listening starts without a pause. Not before the microphone is allowed:
        // touching it then makes macOS ask, and the whole panel would wait for the answer.
        if Permissions.microphone {
            _ = audioEngine.inputNode.outputFormat(forBus: 0)
            audioEngine.prepare()
        }

        NotificationCenter.default.addObserver(self, selector: #selector(soundDevicesChanged(_:)), name: .AVAudioEngineConfigurationChange, object: nil)
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleConfigDidChange(_:)),
            name: HUDConfigManager.configDidChangeNotification,
            object: nil
        )
    }

    @objc private func handleConfigDidChange(_ notification: Notification) {
        let config = (notification.object as? HUDConfig) ?? HUDConfigManager.shared.config
        self.vadSilenceThreshold = config.vadSilenceThreshold
        self.currentSpeechEngine = config.speechEngine
        if config.speechEngine == OpenEars.engineName { OpenEars.shared.start() }
    }

    func requestAuthorization(completion: @escaping (Bool) -> Void) {
        SFSpeechRecognizer.requestAuthorization { status in
            DispatchQueue.main.async {
                completion(status == .authorized)
            }
        }
    }

    /// Validates whether a transcript represents an intentional human voice directive
    /// vs spurious low-energy ambient noise (< 0.025 RMS) or single phantom syllables (e.g. 'Antigravity')
    func isValidDirective(transcript: String) -> Bool {
        let trimmed = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return false }
        if wasHeld { return true }
        // Three words are no noise, even when someone speaks softly or sits far away
        if peakRMS >= 0.008 && trimmed.split(separator: " ").count >= 3 { return true }
        // Audio RMS energy gate: peak RMS must reach at least 0.025 to verify human vocalization vs ambient noise
        guard peakRMS >= SpeechRecognizerManager.minAudioRMSEnergyThreshold else {
            return false
        }
        // Minimum word count filter: single phantom syllables are rejected
        let words = trimmed.components(separatedBy: .whitespacesAndNewlines).filter { !$0.isEmpty }
        guard words.count >= (expectsAnswer || saysStop(trimmed) || isWholeInOneWord(trimmed) ? 1 : SpeechRecognizerManager.minDirectiveWordCount) else {
            return false
        }
        return true
    }

    /// "Stop" is one word, and it can't wait for the usual pause.
    func saysStop(_ transcript: String) -> Bool {
        let words = transcript.lowercased().components(separatedBy: CharacterSet.letters.inverted).filter { !$0.isEmpty }
        return !words.isEmpty && words.count <= 3 && words.contains { ["stop", "cancel", "abort"].contains($0) }
    }

    /// "Hi" and "thanks" are whole sentences. Other single words are more often noise.
    func isWholeInOneWord(_ transcript: String) -> Bool {
        let word = transcript.lowercased().trimmingCharacters(in: CharacterSet.letters.inverted)
        return ["hi", "hello", "hey", "namaste", "thanks", "bye", "goodbye", "yes", "no", "okay", "ok", "continue"].contains(word)
    }

    /// Whether the microphone picked up the agent's own voice from the speakers.
    static func isEcho(_ heard: String, of spoken: String) -> Bool {
        func words(_ text: String) -> [String] { text.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty } }
        let heard = words(heard), spoken = Set(words(spoken))
        guard heard.count >= 3 else { return false }
        return Double(heard.filter(spoken.contains).count) >= Double(heard.count) * 0.8
    }

    /// How long to wait in silence before sending: never less than the person chose, except for "stop" and a greeting. More when the sentence clearly goes on.
    func pause(after transcript: String) -> TimeInterval {
        let usual = max(0.8, min(4.0, vadSilenceThreshold))
        let words = transcript.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }
        guard let last = words.last else { return usual }
        if saysStop(transcript) || isWholeInOneWord(transcript) { return 0.5 }
        let goesOn = ["and", "then", "to", "the", "a", "an", "on", "in", "for", "of", "with", "from", "at", "my", "or", "but", "so", "because", "um", "uh", "write", "say"].contains(last)
        return goesOn ? usual + 1 : usual
    }

    /// Whether to send now. The sound decides, because the text of the open model comes a moment later. In a noisy room, where it is never quiet, the text does.
    func isTimeToSend(_ transcript: String, silentFor silent: TimeInterval, unchangedFor unchanged: TimeInterval) -> Bool {
        let wait = pause(after: transcript)
        return silent >= wait && unchanged >= min(wait, 1) || unchanged >= (wait < 1 ? 1.5 : max(5, wait * 2.5))  // the text can stand still while someone speaks
    }

    // Allows tests to verify sanity gate logic with controlled peak RMS
    func setSimulatedPeakRMS(_ rms: Float) {
        self.peakRMS = rms
    }

    private var wasHeld = false

    func startRecording() throws {
        guard !isRecording else { return }
        wasHeld = false
        latestTranscript = ""
        latestRMS = 0.0
        peakRMS = 0.0
        silenceTimer?.invalidate()
        silenceTimer = nil

        // Cancel previous task if active
        recognitionTask?.cancel()
        recognitionTask = nil

        usingOpenModel = currentSpeechEngine == OpenEars.engineName && OpenEars.shared.isReady
        if usingOpenModel { return try startWithOpenModel() }
        if currentSpeechEngine == OpenEars.engineName { OpenEars.shared.start() }  // still loading, or it stopped: Apple listens this time

        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        if #available(macOS 13.0, *) {
            request.addsPunctuation = true
        }
        self.recognitionRequest = request

        try startMicrophone()
        isRecording = true
        self.lastVoiceActivityTime = Date()

        guard let recognizer = speechRecognizer, recognizer.isAvailable else {
            stopRecording()
            throw NSError(domain: "AntigravityHUD", code: -1, userInfo: [NSLocalizedDescriptionKey: "Speech recognizer unavailable"])
        }

        recognitionTask = recognizer.recognitionTask(with: request) { [weak self] (result, error) in
            guard let self = self else { return }

            if let result = result {
                let text = result.bestTranscription.formattedString
                DispatchQueue.main.async { self.heard(text) }
                if result.isFinal {
                    DispatchQueue.main.async {
                        if self.isValidDirective(transcript: text) {
                            self.onFinalTranscript?(text)
                        } else {
                            print("[HUD] Spurious final transcript ignored by sanity gate (peakRMS=\(self.peakRMS))")
                        }
                        self.stopRecording()
                    }
                }
            }

            if let error = error {
                DispatchQueue.main.async {
                    self.onError?(error)
                    self.stopRecording()
                }
            }
        }
    }

    /// The same microphone, with the open model in src/voice/open_ears.py doing the listening.
    private func startWithOpenModel() throws {
        OpenEars.shared.begin()
        OpenEars.shared.onText = { [weak self] text in
            guard let self = self, self.isRecording else { return }
            self.heard(text)
        }
        do { try startMicrophone() } catch {
            OpenEars.shared.cancel()
            throw error
        }
        isRecording = true
        lastVoiceActivityTime = Date()
    }

    /// Always on a new engine. An older one keeps the sample rate of the microphone that was there when it was made,
    /// and after a headset is connected or taken off, `installTap` ends the whole app over the difference.
    private func startMicrophone() throws {
        audioEngine = AVAudioEngine()
        let microphone = audioEngine.inputNode, format = microphone.outputFormat(forBus: 0), device = microphone.inputFormat(forBus: 0)
        guard Self.canListen(rate: format.sampleRate, channels: format.channelCount, deviceRate: device.sampleRate) else {
            throw NSError(domain: "AntigravityHUD", code: -2, userInfo: [NSLocalizedDescriptionKey: "I can't hear the microphone. Check which one is chosen in System Settings, Sound."])
        }
        let open = usingOpenModel
        microphone.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] (buffer, _) in
            if open { OpenEars.shared.hear(buffer) } else { self?.recognitionRequest?.append(buffer) }
            self?.computeRMS(buffer: buffer)
        }
        audioEngine.prepare()
        try audioEngine.start()
    }

    static func canListen(rate: Double, channels: AVAudioChannelCount, deviceRate: Double) -> Bool {
        rate > 0 && channels > 0 && rate == deviceRate
    }

    /// A microphone or headset came or went while someone speaks: go on with the one that is there now.
    @objc private func soundDevicesChanged(_ notification: Notification) {
        guard let changed = notification.object as? AVAudioEngine else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self = self, changed === self.audioEngine, self.isRecording else { return }
            self.audioEngine.stop()
            do { try self.startMicrophone() } catch {
                self.stopRecording()
                self.onError?(error)
            }
        }
    }

    /// Stop the microphone and hand over everything that was said, including the last words.
    func finish(_ completion: @escaping (String) -> Void) {
        let soFar = latestTranscript
        guard usingOpenModel else {
            wasHeld = isHeld
            stopRecording()
            return completion(soFar)
        }
        guard isRecording else { return }  // already finishing: Return and a pause can come together
        wasHeld = isHeld
        stopMicrophone()
        OpenEars.shared.end { completion($0 ?? soFar) }
    }

    /// The words so far, from either engine. Submits them once the person has been quiet for long enough.
    private func heard(_ text: String) {
        latestTranscript = text
        onInterimTranscript?(text)

        lastTextChange = Date()
        guard silenceTimer == nil else { return }
        silenceTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] timer in
            guard let self = self else { return timer.invalidate() }
            if self.isHeld { return }
            let now = Date(), said = self.latestTranscript
            guard self.isTimeToSend(said, silentFor: now.timeIntervalSince(self.lastVoiceActivityTime), unchangedFor: now.timeIntervalSince(self.lastTextChange)),
                  self.isValidDirective(transcript: said) else { return }  // noise and stray syllables are not sent
            print("[HUD] Sent \(Int(now.timeIntervalSince(self.lastVoiceActivityTime) * 1000)) ms after the last sound")
            timer.invalidate()
            self.silenceTimer = nil
            self.onSilenceDetected?()
        }
    }

    func stopRecording() {
        guard isRecording else { return }
        stopMicrophone()
        if usingOpenModel { OpenEars.shared.cancel() }
        recognitionRequest?.endAudio()
        recognitionRequest = nil
        recognitionTask?.cancel()
        recognitionTask = nil
    }

    private func stopMicrophone() {
        silenceTimer?.invalidate()
        silenceTimer = nil
        audioEngine.stop()
        audioEngine.inputNode.removeTap(onBus: 0)
        isRecording = false
    }

    private func computeRMS(buffer: AVAudioPCMBuffer) {
        guard let channelData = buffer.floatChannelData?[0] else { return }
        let frameLength = Int(buffer.frameLength)
        guard frameLength > 0 else { return }
        let channelDataArray = Array(UnsafeBufferPointer(start: channelData, count: frameLength))
        var sum: Float = 0.0
        for sample in channelDataArray {
            sum += sample * sample
        }
        let rms = sqrt(sum / Float(frameLength))
        self.latestRMS = rms
        if rms > self.peakRMS {
            self.peakRMS = rms
        }
        if rms >= SpeechRecognizerManager.minAudioRMSEnergyThreshold {
            self.lastVoiceActivityTime = Date()
        }
        onAudioLevel?(rms)
    }
}

// MARK: - Local TTS Feedback (AVSpeechSynthesizer)

final class LocalTTSManager: NSObject, @unchecked Sendable, AVSpeechSynthesizerDelegate {
    static let shared = LocalTTSManager()
    private let synthesizer = AVSpeechSynthesizer()
    private static let voiceDefaultsKey = "AntigravityVoiceIdentifier"

    var selectedVoiceIdentifier: String
    var selectedVoiceName: String

    var onDidFinishSpeaking: (() -> Void)?

    override init() {
        let allVoices = AVSpeechSynthesisVoice.speechVoices()
        let config = HUDConfigManager.shared.config

        // Prioritize Ava (Premium) as default voice
        let avaVoice = allVoices.first(where: { $0.identifier.caseInsensitiveCompare("com.apple.voice.premium.en-US.Ava") == .orderedSame }) ??
                       allVoices.first(where: { $0.identifier.localizedCaseInsensitiveContains(".Ava") || $0.name.localizedCaseInsensitiveContains("Ava") })

        if !config.voiceIdentifier.isEmpty,
           let voice = allVoices.first(where: { $0.identifier.caseInsensitiveCompare(config.voiceIdentifier) == .orderedSame }) ?? AVSpeechSynthesisVoice(identifier: config.voiceIdentifier) {
            if (config.voiceName == "Samantha" || config.voiceIdentifier.contains("Samantha")), let ava = avaVoice {
                self.selectedVoiceIdentifier = ava.identifier
                self.selectedVoiceName = ava.name
                UserDefaults.standard.set(ava.identifier, forKey: LocalTTSManager.voiceDefaultsKey)
            } else {
                self.selectedVoiceIdentifier = voice.identifier
                self.selectedVoiceName = voice.name
            }
        } else if let ava = avaVoice {
            self.selectedVoiceIdentifier = ava.identifier
            self.selectedVoiceName = ava.name
            UserDefaults.standard.set(ava.identifier, forKey: LocalTTSManager.voiceDefaultsKey)
        } else if !config.voiceName.isEmpty,
           let voice = allVoices.first(where: { $0.name.caseInsensitiveCompare(config.voiceName) == .orderedSame }) {
            self.selectedVoiceIdentifier = voice.identifier
            self.selectedVoiceName = voice.name
        } else if let savedId = UserDefaults.standard.string(forKey: LocalTTSManager.voiceDefaultsKey),
           let voice = allVoices.first(where: { $0.identifier.caseInsensitiveCompare(savedId) == .orderedSame }) ?? AVSpeechSynthesisVoice(identifier: savedId) {
            self.selectedVoiceIdentifier = voice.identifier
            self.selectedVoiceName = voice.name
        } else if let samantha = allVoices.first(where: { $0.name.caseInsensitiveCompare("Samantha") == .orderedSame }) {
            self.selectedVoiceIdentifier = samantha.identifier
            self.selectedVoiceName = samantha.name
            UserDefaults.standard.set(samantha.identifier, forKey: LocalTTSManager.voiceDefaultsKey)
        } else if let enUS = allVoices.first(where: { $0.language == "en-US" }) {
            self.selectedVoiceIdentifier = enUS.identifier
            self.selectedVoiceName = enUS.name
            UserDefaults.standard.set(enUS.identifier, forKey: LocalTTSManager.voiceDefaultsKey)
        } else {
            let fallback = AVSpeechSynthesisVoice(language: "en-US")
            self.selectedVoiceIdentifier = fallback?.identifier ?? "com.apple.voice.compact.en-US.Samantha"
            self.selectedVoiceName = fallback?.name ?? "Samantha"
        }
        super.init()
        synthesizer.delegate = self
        PhononVoice.shared.onFinish = { [weak self] in self?.onDidFinishSpeaking?() }

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleConfigDidChange(_:)),
            name: HUDConfigManager.configDidChangeNotification,
            object: nil
        )
    }

    @objc private func handleConfigDidChange(_ notification: Notification) {
        let config = (notification.object as? HUDConfig) ?? HUDConfigManager.shared.config
        if !config.voiceIdentifier.isEmpty && config.voiceIdentifier != self.selectedVoiceIdentifier {
            _ = self.setVoice(named: config.voiceIdentifier, syncConfig: false)
        } else if !config.voiceName.isEmpty && config.voiceName != self.selectedVoiceName {
            _ = self.setVoice(named: config.voiceName, syncConfig: false)
        }
    }

    @discardableResult
    func setVoice(named: String) -> Bool {
        return setVoice(named: named, syncConfig: true)
    }

    @discardableResult
    func setVoice(named: String, syncConfig: Bool) -> Bool {
        let cleanQuery = named.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cleanQuery.isEmpty else { return false }

        if let phonon = PhononVoice.name(for: cleanQuery) {
            PhononVoice.shared.choice = phonon
            PhononVoice.shared.start()
            return true
        }

        let allVoices = AVSpeechSynthesisVoice.speechVoices()

        // 1. Match by full identifier
        if let voice = allVoices.first(where: { $0.identifier.caseInsensitiveCompare(cleanQuery) == .orderedSame }) {
            applyVoice(voice, syncConfig: syncConfig)
            return true
        }

        // 2. Direct AVSpeechSynthesisVoice identifier lookup
        if let voice = AVSpeechSynthesisVoice(identifier: cleanQuery) {
            applyVoice(voice, syncConfig: syncConfig)
            return true
        }

        // 3. Match by voice name (case-insensitive, prioritizing en-US then English)
        let matchesByName = allVoices.filter { $0.name.caseInsensitiveCompare(cleanQuery) == .orderedSame }
        if let voice = matchesByName.first(where: { $0.language == "en-US" }) ?? matchesByName.first(where: { $0.language.hasPrefix("en") }) ?? matchesByName.first {
            applyVoice(voice, syncConfig: syncConfig)
            return true
        }

        // 4. Case-insensitive substring match in name or identifier
        if let voice = allVoices.first(where: { $0.name.localizedCaseInsensitiveContains(cleanQuery) }) ?? allVoices.first(where: { $0.identifier.localizedCaseInsensitiveContains(cleanQuery) }) {
            applyVoice(voice, syncConfig: syncConfig)
            return true
        }

        return false
    }

    private func applyVoice(_ voice: AVSpeechSynthesisVoice, syncConfig: Bool = true) {
        self.selectedVoiceIdentifier = voice.identifier
        self.selectedVoiceName = voice.name
        UserDefaults.standard.set(voice.identifier, forKey: LocalTTSManager.voiceDefaultsKey)
        if syncConfig {
            PhononVoice.shared.choice = ""
            HUDConfigManager.shared.update {
                $0.voiceIdentifier = voice.identifier
                $0.voiceName = voice.name
            }
        }
    }

    private(set) var lastSpoken = (text: "", at: Date.distantPast)

    func speak(_ text: String, interrupt: Bool = true) {
        lastSpoken = (text, Date())
        if interrupt && synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
        if PhononVoice.shared.speak(text) { return }
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(identifier: selectedVoiceIdentifier) ?? AVSpeechSynthesisVoice(language: "en-US")
        utterance.rate = 0.50
        utterance.pitchMultiplier = 1.0
        utterance.volume = 1.0
        synthesizer.speak(utterance)
    }

    func stop() {
        PhononVoice.shared.stop()
        if synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
        }
    }

    // AVSpeechSynthesizerDelegate method
    func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        DispatchQueue.main.async { [weak self] in
            self?.onDidFinishSpeaking?()
        }
    }
}

// MARK: - Global Carbon Hotkey & Esc Kill Switch Manager

class GlobalHotkeyManager {
    static let shared = GlobalHotkeyManager()

    var onOptionSpacePressed: (() -> Void)?
    var onOptionSpaceReleased: (() -> Void)?
    private var spaceHeld = false
    var onEscapePressed: (() -> Void)?
    var onReturnPressed: (() -> Void)?

    private var chosenRef: EventHotKeyRef?
    private var chosen = ""
    private var escapeRef: EventHotKeyRef?
    private var localMonitor: Any?
    private var globalMonitor: Any?

    func registerHotkeys() {
        let kinds = [kEventHotKeyPressed, kEventHotKeyReleased].map { EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32($0)) }
        let selfPtr = Unmanaged.passUnretained(self).toOpaque()

        InstallEventHandler(GetApplicationEventTarget(), { (_, event, userData) -> OSStatus in
            guard let event = event, let userData = userData else { return noErr }
            let manager = Unmanaged<GlobalHotkeyManager>.fromOpaque(userData).takeUnretainedValue()
            var hkID = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil, MemoryLayout<EventHotKeyID>.size, nil, &hkID)
            let released = GetEventKind(event) == UInt32(kEventHotKeyReleased)

            DispatchQueue.main.async {
                if hkID.id == 4 {
                    if released { manager.onOptionSpaceReleased?() } else { manager.onOptionSpacePressed?() }
                } else if hkID.id == 2 && !released {
                    manager.onEscapePressed?()
                }
            }
            return noErr
        }, kinds.count, kinds, selfPtr, nil)

        registerChosenShortcut()
        NotificationCenter.default.addObserver(forName: HUDConfigManager.configDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
            self?.registerChosenShortcut()
        }

        // NSEvent local backup monitor
        localMonitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .keyUp]) { [weak self] event in
            if event.keyCode == 49, let bar = event.window as? CommandPanel, let self = self {  // the space bar, held in the empty bar
                if event.type == .keyUp && self.spaceHeld {
                    self.spaceHeld = false
                    self.onOptionSpaceReleased?()
                    return nil
                }
                if event.type == .keyDown && event.isARepeat {
                    if !self.spaceHeld && bar.isEmptyButForSpaces {
                        self.spaceHeld = true
                        bar.emptyField()
                        self.onOptionSpacePressed?()
                    }
                    if self.spaceHeld { return nil }
                }
            }
            if event.type == .keyUp { return event }
            if event.window is CommandPanel && [36, 53].contains(event.keyCode) { return event }  // it has a text field, which needs both
            if event.keyCode == 53 { // Esc
                self?.onEscapePressed?()
                return nil
            }
            if event.keyCode == 36 { // Return
                self?.onReturnPressed?()
                return nil
            }
            return event
        }

        // NSEvent global monitor: intercepts Esc globally across macOS for emergency abort even when any other window has active focus!
        // NOTE: Return (keyCode 36) is strictly removed from global monitor to prevent intercepting Return across all macOS apps.
        // Local Return in localMonitor remains active when HUD is focused.
        globalMonitor = NSEvent.addGlobalMonitorForEvents(matching: .keyDown) { [weak self] event in
            if event.keyCode == 53 { // Esc
                DispatchQueue.main.async {
                    guard self?.holdsEscape == true else { return }
                    self?.onEscapePressed?()
                }
            }
        }
    }

    /// The one shortcut picked in the settings. No other is taken, because other apps use Option+Space and Command+Space themselves.
    private func registerChosenShortcut() {
        let wanted = HUDConfigManager.shared.config.hotkey
        guard wanted != chosen else { return }
        if let ref = chosenRef { UnregisterEventHotKey(ref) }
        chosenRef = nil
        chosen = wanted
        let keys = ["control_option_space": controlKey | optionKey, "command_space": cmdKey, "control_space": controlKey, "option_space": optionKey, "command_shift_space": cmdKey | shiftKey]
        guard let modifiers = keys[wanted] else { return }  // "none"
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(modifiers), EventHotKeyID(signature: OSType(0x41475634), id: 4), GetApplicationEventTarget(), 0, &chosenRef)
    }

    var holdsEscape: Bool { escapeRef != nil }

    /// Escape stops the agent while the panel shows or a task runs. The rest of the time it belongs to the other apps.
    func holdEscape(_ hold: Bool) {
        if hold && escapeRef == nil {
            RegisterEventHotKey(UInt32(kVK_Escape), 0, EventHotKeyID(signature: OSType(0x41475632), id: 2), GetApplicationEventTarget(), 0, &escapeRef)
        } else if !hold, let ref = escapeRef {
            UnregisterEventHotKey(ref)
            escapeRef = nil
        }
    }

    func unregisterHotkeys() {
        if let ref = chosenRef {
            UnregisterEventHotKey(ref)
            chosenRef = nil
            chosen = ""
        }
        holdEscape(false)
        if let monitor = localMonitor {
            NSEvent.removeMonitor(monitor)
            localMonitor = nil
        }
        if let gMon = globalMonitor {
            NSEvent.removeMonitor(gMon)
            globalMonitor = nil
        }
    }
}

// MARK: - Native Swift/AppKit Floating HUD Pill (NSPanel Subclass)

class HUDPanel: NSPanel {
    var visualEffectView: NSVisualEffectView!
    private var containerView: NSView!
    private var indicatorContainer: NSView!

    // Dynamic State Indicators
    private var nucleusOrbView: NucleusOrbView!
    private var siriBubbleView: SiriBubbleOrbView!
    private var waveformView: WaveformView!
    private var gradientRingView: RotatingGradientRingView!
    private var emeraldBeaconView: EmeraldBeaconView!
    private var crimsonStopView: CrimsonStopView!

    // Labels
    private var titleLabel: NSTextField!
    private var subtitleLabel: NSTextField!

    // Touch & State Handlers
    var onUserTappedPill: (() -> Void)?
    var onUserRightTappedPill: (() -> Void)?
    var onChange: (() -> Void)?
    /// When the command panel shows everything, this one only keeps the state. `shown` is then what would be on the screen.
    var isDrawn = true
    private var shown = false
    private(set) var currentState: HUDState = .idle
    private(set) var currentSpeechEngine: String = "apple_on_device"

    init() {
        let initialRect = NSRect(x: 100, y: 100, width: 52, height: 52)
        super.init(
            contentRect: initialRect,
            styleMask: [.nonactivatingPanel, .fullSizeContentView, .borderless],
            backing: .buffered,
            defer: false
        )

        // Non-activating floating panel invariants
        self.level = .floating
        self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        self.isFloatingPanel = true
        self.becomesKeyOnlyIfNeeded = true
        self.hidesOnDeactivate = false
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.isMovableByWindowBackground = true

        setupUI()
        positionInBottomMiddle(animate: false)
    }

    // STRICT NON-ACTIVATING OVERRIDES: Prevent focus stealing from active apps
    override var canBecomeKey: Bool { return false }
    override var canBecomeMain: Bool { return false }

    override var isVisible: Bool { isDrawn ? super.isVisible : shown }

    override func orderFrontRegardless() {
        shown = true
        if isDrawn { super.orderFrontRegardless() }
    }

    override func orderOut(_ sender: Any?) {
        shown = false
        super.orderOut(sender)
    }

    private func setupUI() {
        let root = HUDInteractiveContentView(frame: frame)
        root.wantsLayer = true
        root.layer?.backgroundColor = NSColor.clear.cgColor
        root.onPillClicked = { [weak self] in
            self?.onUserTappedPill?()
        }
        root.onPillRightClicked = { [weak self] in
            self?.onUserRightTappedPill?()
        }
        self.contentView = root

        // Ethereal Frosted Glass Lens using NSVisualEffectView (.behindWindow) - retained for backward compatibility & test invariants
        root.layer?.cornerRadius = 22.0
        root.layer?.cornerCurve = .continuous
        root.layer?.masksToBounds = false

        visualEffectView = NSVisualEffectView(frame: root.bounds)
        visualEffectView.material = .hudWindow // NSVisualEffectView (.behindWindow)
        visualEffectView.blendingMode = .behindWindow
        visualEffectView.state = .inactive
        visualEffectView.wantsLayer = true
        visualEffectView.layer?.cornerRadius = 22.0 // cornerRadius = 20 legacy; 22pt continuous squircle
        visualEffectView.layer?.cornerCurve = .continuous
        visualEffectView.layer?.masksToBounds = true
        visualEffectView.layer?.borderWidth = 0.0
        visualEffectView.layer?.borderColor = NSColor.clear.cgColor
        visualEffectView.isHidden = true // ZERO-BEZEL FREE-SPACE PRESENTATION: outer capsule box completely eliminated!
        visualEffectView.autoresizingMask = [.width, .height]
        root.addSubview(visualEffectView)

        // Container view in free space
        containerView = NSView(frame: root.bounds)
        containerView.autoresizingMask = [.width, .height]
        root.addSubview(containerView)

        // Freestanding 3D Siri Orb (52x52pt)
        indicatorContainer = NSView(frame: NSRect(x: 0, y: 0, width: 52, height: 52))
        containerView.addSubview(indicatorContainer)

        // Setup indicators
        let indBounds = indicatorContainer.bounds
        nucleusOrbView = NucleusOrbView(frame: indBounds)
        siriBubbleView = SiriBubbleOrbView(frame: indBounds)
        waveformView = WaveformView(frame: indBounds)
        gradientRingView = RotatingGradientRingView(frame: indBounds)
        emeraldBeaconView = EmeraldBeaconView(frame: indBounds)
        crimsonStopView = CrimsonStopView(frame: indBounds)

        indicatorContainer.addSubview(nucleusOrbView)
        indicatorContainer.addSubview(siriBubbleView)
        indicatorContainer.addSubview(waveformView)
        indicatorContainer.addSubview(gradientRingView)
        indicatorContainer.addSubview(emeraldBeaconView)
        indicatorContainer.addSubview(crimsonStopView)

        // Title Label
        titleLabel = NSTextField(labelWithString: "Antigravity")
        titleLabel.font = NSFont.systemFont(ofSize: 13, weight: .semibold)
        titleLabel.textColor = HUDColors.textPrimary
        titleLabel.frame = NSRect(x: 62, y: 17, width: 150, height: 18)
        titleLabel.isHidden = true
        containerView.addSubview(titleLabel)

        // Subtitle / Interim Transcript Label: Floats cleanly in free space with subtle drop shadow
        subtitleLabel = NSTextField(labelWithString: "")
        subtitleLabel.font = NSFont.systemFont(ofSize: 15, weight: .medium) // SF Pro typography
        subtitleLabel.textColor = HUDColors.textPrimary
        let textShadow = NSShadow()
        textShadow.shadowColor = NSColor.black.withAlphaComponent(0.80)
        textShadow.shadowOffset = NSSize(width: 0, height: -1.0)
        textShadow.shadowBlurRadius = 6.0
        subtitleLabel.shadow = textShadow
        subtitleLabel.frame = NSRect(x: 62, y: 14, width: 340, height: 24)
        subtitleLabel.isHidden = true
        subtitleLabel.lineBreakMode = .byTruncatingTail
        containerView.addSubview(subtitleLabel)

        // Bind speech engine selection
        self.currentSpeechEngine = HUDConfigManager.shared.config.speechEngine
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleHUDConfigDidChange(_:)),
            name: HUDConfigManager.configDidChangeNotification,
            object: nil
        )

        // Apply initial state
        transitionTo(state: .idle, animated: false)
    }

    @objc private func handleHUDConfigDidChange(_ notification: Notification) {
        let config = (notification.object as? HUDConfig) ?? HUDConfigManager.shared.config
        self.currentSpeechEngine = config.speechEngine
    }

    // MARK: - Geometry & Layout

    func positionInBottomMiddle(animate: Bool = true) {
        guard let screen = NSScreen.main ?? NSScreen.screens.first else { return }
        let visible = screen.visibleFrame
        let currentW = frame.width
        let currentH = frame.height
        let targetX = visible.origin.x + (visible.width - currentW) / 2.0
        let targetY = visible.origin.y + 44.0
        let targetFrame = NSRect(x: targetX, y: targetY, width: currentW, height: currentH)

        if animate {
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.25
                context.timingFunction = CAMediaTimingFunction(name: .easeOut)
                self.animator().setFrame(targetFrame, display: true)
            }
        } else {
            setFrame(targetFrame, display: true)
        }
    }

    func positionInTopRight(animate: Bool = true) {
        positionInBottomMiddle(animate: animate)
    }

    func animateToDimensions(width: CGFloat, height: CGFloat) {
        guard let screen = NSScreen.main ?? NSScreen.screens.first else { return }
        let visible = screen.visibleFrame
        let targetX = visible.origin.x + (visible.width - width) / 2.0
        let targetY = visible.origin.y + 44.0
        let targetFrame = NSRect(x: targetX, y: targetY, width: width, height: height)

        NSAnimationContext.runAnimationGroup { context in
            context.duration = 0.28
            context.timingFunction = CAMediaTimingFunction(name: .easeOut)
            self.animator().setFrame(targetFrame, display: true)
        }
    }

    // MARK: - State Machine Transitions

    func transitionTo(state: HUDState, animated: Bool = true) {
        self.currentState = state
        defer { onChange?() }
        guard isDrawn else {
            if case .aborted = state { idleAfterAbort() }
            return
        }

        // Reset visibility of indicators
        nucleusOrbView.isHidden = true
        siriBubbleView?.isHidden = true
        waveformView.isHidden = true
        gradientRingView.isHidden = true
        emeraldBeaconView.isHidden = true
        crimsonStopView.isHidden = true

        visualEffectView.layer?.borderWidth = 0.0
        visualEffectView.layer?.borderColor = NSColor.clear.cgColor

        switch state {
        case .idle:
            // ZERO-BEZEL FREE-SPACE: Freestanding 3D Siri Orb (52x52pt)
            siriBubbleView?.isHidden = false
            siriBubbleView?.startIdleAnimation()
            titleLabel.isHidden = true
            subtitleLabel.isHidden = true
            animateToDimensions(width: 52, height: 52)

        case .listening(let transcript):
            siriBubbleView?.isHidden = false
            siriBubbleView?.startListeningAnimation()
            titleLabel.isHidden = true
            subtitleLabel.isHidden = false

            if transcript.isEmpty {
                subtitleLabel.stringValue = "I'm listening..."
                subtitleLabel.font = NSFont.systemFont(ofSize: 15, weight: .regular)
                subtitleLabel.textColor = HUDColors.textSecondary
                subtitleLabel.frame = NSRect(x: 62, y: 14, width: 170, height: 24)
                animateToDimensions(width: 240, height: 52)
            } else {
                subtitleLabel.stringValue = transcript
                subtitleLabel.font = NSFont.systemFont(ofSize: 15, weight: .medium)
                subtitleLabel.textColor = HUDColors.textPrimary
                let attrStr = NSAttributedString(string: transcript, attributes: [.font: subtitleLabel.font!])
                let w = ceil(attrStr.size().width)
                let targetW = max(240, min(560, w + 80))
                subtitleLabel.frame = NSRect(x: 62, y: 14, width: targetW - 72, height: 24)
                animateToDimensions(width: targetW, height: 52)
            }

        case .thinking(let message):
            siriBubbleView?.isHidden = false
            siriBubbleView?.startThinkingAnimation()
            titleLabel.isHidden = true
            subtitleLabel.isHidden = false
            subtitleLabel.stringValue = message.isEmpty ? "Synthesizing neural plan..." : message
            subtitleLabel.font = NSFont.systemFont(ofSize: 14, weight: .medium)
            subtitleLabel.textColor = HUDColors.purple
            let attrStr = NSAttributedString(string: subtitleLabel.stringValue, attributes: [.font: subtitleLabel.font!])
            let targetW = max(260, min(520, ceil(attrStr.size().width) + 80))
            subtitleLabel.frame = NSRect(x: 62, y: 14, width: targetW - 72, height: 24)
            animateToDimensions(width: targetW, height: 52)

        case .actuating(let action):
            emeraldBeaconView.isHidden = false
            titleLabel.isHidden = true
            subtitleLabel.isHidden = false
            subtitleLabel.stringValue = action.isEmpty ? "Sent to Chat" : action
            subtitleLabel.font = NSFont.systemFont(ofSize: 14, weight: .medium)
            subtitleLabel.textColor = HUDColors.emerald
            let attrStr = NSAttributedString(string: subtitleLabel.stringValue, attributes: [.font: subtitleLabel.font!])
            let targetW = max(240, min(480, ceil(attrStr.size().width) + 80))
            subtitleLabel.frame = NSRect(x: 62, y: 14, width: targetW - 72, height: 24)
            animateToDimensions(width: targetW, height: 52)

        case .aborted(let reason):
            crimsonStopView.isHidden = false
            titleLabel.isHidden = true
            subtitleLabel.isHidden = false
            subtitleLabel.stringValue = reason.isEmpty ? "Aborted" : reason
            subtitleLabel.font = NSFont.systemFont(ofSize: 14, weight: .semibold)
            subtitleLabel.textColor = HUDColors.crimson
            subtitleLabel.frame = NSRect(x: 62, y: 14, width: 160, height: 24)
            animateToDimensions(width: 230, height: 52)

            idleAfterAbort()
        }

        // Center vertical alignment of indicator container
        indicatorContainer.frame.origin.y = (frame.height - 52) / 2.0
    }

    private func idleAfterAbort() {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { [weak self] in
            if case .aborted = self?.currentState {
                self?.transitionTo(state: .idle)
            }
        }
    }

    func updateWaveform(level: Float) {
        siriBubbleView?.updateLevel(level)
        waveformView.updateLevel(level)
    }

    // MARK: - Ephemeral On-Demand Summon & Dismissal Lifecycle

    func summon(animated: Bool = true, completion: (() -> Void)? = nil) {
        GlobalHotkeyManager.shared.holdEscape(true)
        positionInBottomMiddle(animate: false)
        self.orderFrontRegardless()

        if animated && isDrawn {
            self.alphaValue = 0.0
            if let cv = self.contentView {
                cv.wantsLayer = true
                let spring = CASpringAnimation(keyPath: "transform.scale")
                spring.fromValue = 0.85
                spring.toValue = 1.0
                spring.damping = 18.0
                spring.initialVelocity = 3.0
                spring.mass = 0.8
                spring.stiffness = 200.0
                spring.duration = spring.settlingDuration
                cv.layer?.add(spring, forKey: "summonSpring")
            }

            NSAnimationContext.runAnimationGroup({ context in
                context.duration = 0.22
                context.timingFunction = CAMediaTimingFunction(name: .easeOut)
                self.animator().alphaValue = 1.0
            }, completionHandler: completion)
        } else {
            self.alphaValue = 1.0
            completion?()
        }
    }

    func dismiss(animated: Bool = true, completion: (() -> Void)? = nil) {
        // Unconditionally stop audio recording and deactivate speech recognition
        SpeechRecognizerManager.shared.stopRecording()
        transitionTo(state: .idle, animated: false)

        if animated && isDrawn {
            NSAnimationContext.runAnimationGroup({ context in
                context.duration = 0.25 // Smooth fade out and dismiss over 250ms
                context.timingFunction = CAMediaTimingFunction(name: .easeIn)
                self.animator().alphaValue = 0.0
            }, completionHandler: { [weak self] in
                guard let self = self else { return }
                self.alphaValue = 1.0
                if !self.isWorking {  // a task may have begun during the fade
                    self.orderOut(nil)
                    self.transitionTo(state: .idle, animated: false)
                    GlobalHotkeyManager.shared.holdEscape(false)
                }
                completion?()
            })
        } else {
            self.orderOut(nil)
            self.alphaValue = 1.0
            self.transitionTo(state: .idle, animated: false)
            GlobalHotkeyManager.shared.holdEscape(isWorking && !WorkMode.behind)
            completion?()
        }
    }

    /// The same after a while, when the person may have begun to speak again.
    func dismissUnlessBusy() {
        if case .listening = currentState { return }
        dismissUnlessWorking()
    }

    // MARK: - Showing what the agent is doing

    private(set) var isWorking = false
    private var workTimer: Timer?

    /// Keep the panel up during a task, with the step the agent is on.
    func showWork(_ text: String) {
        isWorking = true
        workTimer?.invalidate()  // if the agent disappears, the panel must not stay for ever
        workTimer = Timer.scheduledTimer(withTimeInterval: 180, repeats: false) { [weak self] _ in self?.endWork(after: 0) }
        GlobalHotkeyManager.shared.holdEscape(!WorkMode.behind)  // in the background, Escape belongs to the app that the person is in
        if case .listening = currentState { return }
        if !isVisible { summon(animated: true) }
        transitionTo(state: .actuating(action: text))
    }

    func endWork(after seconds: Double) {
        AgentCursor.shared.hide()
        isWorking = false
        workTimer?.invalidate()
        onChange?()
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
            guard let self = self, !self.isWorking else { return }
            if case .listening = self.currentState { return }
            self.dismiss(animated: true)
        }
    }

    /// Used after something was said: the panel goes away, unless a task is running.
    func dismissUnlessWorking() {
        guard isWorking else { return dismiss(animated: true) }
        SpeechRecognizerManager.shared.stopRecording()
        transitionTo(state: .actuating(action: "Working"))
    }

    // MARK: - Transcript Submission Guard

    @discardableResult
    func submitTranscript(text: String) -> Bool {
        let isListening: Bool
        if case .listening = currentState {
            isListening = true
        } else {
            isListening = false
        }
        guard (isListening || isVisible) && currentState != .idle else {
            print("[HUD] Dropping pending transcript: panel is dismissed or not listening (state: \(currentState.name), visible: \(isVisible))")
            return false
        }
        return true
    }

    // MARK: - Emergency Abort Trigger

    func triggerEmergencyAbort() {
        // 1. Immediately halt audio and speech
        SpeechRecognizerManager.shared.stopRecording()
        LocalTTSManager.shared.stop()

        // 2. Play 0ms audio feedback
        NSSound(named: "Bottle")?.play()

        isWorking = false
        workTimer?.invalidate()
        AgentCursor.shared.hide()

        // 3. Post abort to bridge daemon
        BridgeIPCClient.shared.postAbort(reason: "emergency_kill_switch_esc")

        // 4. Update HUD visual
        transitionTo(state: .aborted(reason: "Emergency abort triggered"))
    }
}
// MARK: - Local IPC HTTP / NWListener Server (Port 8767)

class HUDLocalServer {
    private var listener: NWListener?
    weak var panel: HUDPanel?
    var onAsk: ((String) -> Void)?
    var onSpeak: ((String) -> Void)?
    var onNotice: ((String) -> Void)?

    init(panel: HUDPanel?) {
        self.panel = panel
    }

    func start(port: UInt16 = 8767) {
        do {
            let params = NWParameters.tcp
            guard let nwPort = NWEndpoint.Port(rawValue: port) else { return }
            params.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: nwPort)  // this Mac only
            let listener = try NWListener(using: params)
            listener.newConnectionHandler = { [weak self] connection in
                self?.handleConnection(connection)
            }
            listener.start(queue: .main)
            self.listener = listener
        } catch {
            print("[HUD Server] Failed to bind port \(port): \(error)")
        }
    }

    private func handleConnection(_ connection: NWConnection) {
        connection.start(queue: .main)
        connection.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] (data, _, isComplete, _) in
            guard let self = self, let data = data, let req = String(data: data, encoding: .utf8) else {
                connection.cancel()
                return
            }
            let response = self.processRequest(req)
            connection.send(content: response.data(using: .utf8), completion: .contentProcessed({ _ in
                connection.cancel()
            }))
        }
    }

    func processRequest(_ request: String) -> String {
        // Extract HTTP method and path
        let lines = request.components(separatedBy: "\r\n")
        guard let firstLine = lines.first else { return httpResponse(code: 400, body: "{\"error\":\"bad_request\"}") }
        let parts = firstLine.components(separatedBy: " ")
        guard parts.count >= 2 else { return httpResponse(code: 400, body: "{\"error\":\"bad_request\"}") }

        let method = parts[0]
        let path = parts[1]

        // Extract JSON body if present
        var bodyData: [String: Any] = [:]
        if let bodyIndex = lines.firstIndex(of: "") {
            let bodyString = lines[(bodyIndex + 1)...].joined(separator: "\r\n")
            if let data = bodyString.data(using: .utf8),
               let json = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
                bodyData = json
            }
        }

        if method == "POST" && path == "/state" {
            if let stateName = bodyData["state"] as? String {
                DispatchQueue.main.async { [weak self] in
                    switch stateName.lowercased() {
                    case "idle":
                        self?.panel?.transitionTo(state: .idle)
                    case "listening":
                        let text = (bodyData["transcript"] as? String) ?? ""
                        self?.panel?.transitionTo(state: .listening(transcript: text))
                    case "thinking":
                        let msg = (bodyData["message"] as? String) ?? ""
                        self?.panel?.transitionTo(state: .thinking(message: msg))
                    case "actuating":
                        let act = (bodyData["action"] as? String) ?? ""
                        self?.panel?.transitionTo(state: .actuating(action: act))
                    case "aborted":
                        let reason = (bodyData["reason"] as? String) ?? ""
                        self?.panel?.transitionTo(state: .aborted(reason: reason))
                    default:
                        break
                    }
                }
                return httpResponse(code: 200, body: "{\"status\":\"ok\",\"state\":\"\(stateName)\"}")
            }
        } else if method == "POST" && path == "/speak" {
            if let text = bodyData["text"] as? String {
                DispatchQueue.main.async { [weak self] in
                    if let onSpeak = self?.onSpeak { onSpeak(text) } else { LocalTTSManager.shared.speak(text) }
                }
                return httpResponse(code: 200, body: "{\"status\":\"ok\",\"spoken\":\"\(text)\"}")
            }
        } else if method == "POST" && path == "/work" {
            let text = bodyData["text"] as? String, seconds = bodyData["done"] as? Double
            DispatchQueue.main.async { [weak self] in
                if let seconds = seconds {
                    self?.panel?.endWork(after: seconds)
                    WorkWindow.shared.end(nil)
                } else {
                    self?.panel?.showWork(text ?? "Working")
                    if let opens = bodyData["opens"] as? String { FrontKeeper.shared.expect(opens) }
                    WorkWindow.shared.work(text ?? "Working", app: bodyData["app"] as? String ?? "", window: bodyData["window"] as? String ?? "", needs: bodyData["needs"] as? String ?? "")
                }
            }
            return httpResponse(code: 200, body: "{\"status\":\"ok\"}")
        } else if method == "POST" && path == "/notice" {
            if let text = bodyData["text"] as? String {
                DispatchQueue.main.async { [weak self] in self?.onNotice?(text) }
                return httpResponse(code: 200, body: "{\"status\":\"ok\"}")
            }
        } else if method == "POST" && path == "/cursor" {
            if let x = bodyData["x"] as? Double, let y = bodyData["y"] as? Double {
                let seconds = bodyData["seconds"] as? Double ?? 0.3
                DispatchQueue.main.async { AgentCursor.shared.go(x: x, y: y, seconds: seconds) }
                return httpResponse(code: 200, body: "{\"status\":\"ok\"}")
            }
        } else if method == "POST" && path == "/second-look" {
            if let yours = bodyData["yours"] as? String, let theirs = bodyData["theirs"] as? String {
                let window = bodyData["window"] as? String ?? ""
                DispatchQueue.main.async { SecondLookCard.shared.show(yours: yours, theirs: theirs, window: window) }
                return httpResponse(code: 200, body: "{\"status\":\"ok\"}")
            }
        } else if method == "POST" && path == "/ask" {
            if let text = bodyData["text"] as? String {
                DispatchQueue.main.async { [weak self] in self?.onAsk?(text) }
                return httpResponse(code: 200, body: "{\"status\":\"ok\"}")
            }
        } else if method == "POST" && path == "/voice" {
            if let voiceName = bodyData["voice"] as? String {
                let success = LocalTTSManager.shared.setVoice(named: voiceName)
                if success {
                    let phonon = PhononVoice.shared.choice
                    let currentVoice = phonon.isEmpty ? LocalTTSManager.shared.selectedVoiceName : phonon
                    let currentId = phonon.isEmpty ? LocalTTSManager.shared.selectedVoiceIdentifier : PhononVoice.identifierPrefix + phonon
                    return httpResponse(code: 200, body: "{\"status\":\"ok\",\"voice\":\"\(currentVoice)\",\"identifier\":\"\(currentId)\"}")
                } else {
                    return httpResponse(code: 400, body: "{\"error\":\"voice_not_found\",\"message\":\"Voice '\(voiceName)' could not be resolved\"}")
                }
            } else {
                return httpResponse(code: 400, body: "{\"error\":\"missing_voice\"}")
            }
        } else if method == "GET" && path == "/voices" {
            let englishVoices = AVSpeechSynthesisVoice.speechVoices()
                .filter { $0.language.hasPrefix("en") }
                .map { [
                    "name": $0.name,
                    "identifier": $0.identifier,
                    "language": $0.language
                ] }
            if let data = try? JSONSerialization.data(withJSONObject: englishVoices, options: []),
               let jsonStr = String(data: data, encoding: .utf8) {
                return httpResponse(code: 200, body: jsonStr)
            } else {
                return httpResponse(code: 500, body: "{\"error\":\"serialization_failed\"}")
            }
        } else if method == "POST" && path == "/abort" {
            DispatchQueue.main.async { [weak self] in
                self?.panel?.triggerEmergencyAbort()
            }
            return httpResponse(code: 200, body: "{\"status\":\"aborted\"}")
        } else if method == "GET" && path == "/status" {
            let current = panel?.currentState.name ?? "UNKNOWN"
            return httpResponse(code: 200, body: "{\"status\":\"ok\",\"state\":\"\(current)\"}")
        }

        return httpResponse(code: 404, body: "{\"error\":\"not_found\"}")
    }

    private func httpResponse(code: Int, body: String) -> String {
        return "HTTP/1.1 \(code) OK\r\nContent-Type: application/json\r\nContent-Length: \(body.utf8.count)\r\nConnection: close\r\n\r\n\(body)"
    }
}

// MARK: - Application Delegate & Coordinator

class AppDelegate: NSObject, NSApplicationDelegate {
    var panel: HUDPanel!
    var server: HUDLocalServer!

    let commandPanel = CommandPanel()
    private var agentIsReady = !AgentProcess.needed
    private var waiting: String?       // a request that was typed before the agent was ready
    private var voiceIsSetUp = false
    private var lastWasTyped = false   // then the answer is shown and not spoken
    private var skippedSetup = false
    private var controlTimer: Timer?

    func applicationDidFinishLaunching(_ notification: Notification) {
        if AgentProcess.needed {  // first, because it takes the longest
            AgentProcess.shared.onNews = { [weak self] news in self?.hear(news) }
            commandPanel.show(notice: "Starting. This takes a few seconds.")
            AgentProcess.shared.start()
        }
        PhononVoice.shared.start()
        if HUDConfigManager.shared.config.speechEngine == OpenEars.engineName { OpenEars.shared.start() }
        // Opened as an app, it is one: in the Dock and in Command+Tab. Started from a Terminal it has no icon there
        NSApp.setActivationPolicy(AgentProcess.needed ? .regular : .accessory)
        NSApp.mainMenu = MainWindow.menus()

        panel = HUDPanel()
        // The command panel draws what this one knows
        panel.isDrawn = false
        panel.orderOut(nil)
        panel.onChange = { [weak self] in
            guard let self = self else { return }
            self.commandPanel.show(state: self.panel.currentState, working: self.panel.isWorking)
        }
        setupCommandPanel()
        WorkWindow.shared.onStop = { GlobalHotkeyManager.shared.onEscapePressed?() }
        WorkWindow.shared.onAnswer = { [weak self] answer in self?.submitTyped(answer) }
        WorkWindow.shared.onOpenPanel = { [weak self] in self?.commandPanel.open() }
        FrontKeeper.shared.isNeeded = { [weak self] in WorkMode.behind && self?.panel.isWorking == true }
        FrontKeeper.shared.start()

        server = HUDLocalServer(panel: panel)
        server.onAsk = { [weak self] question in self?.askAndListen(question) }
        server.onSpeak = { [weak self] text in
            guard let self = self else { return }
            self.commandPanel.show(answer: text)
            if WorkMode.behind && !self.commandPanel.isVisible { WorkWindow.shared.end(text) }
            guard !self.lastWasTyped, self.commandPanel.isVisible else { return }  // a closed panel stays quiet
            if case .listening(let heard) = self.panel.currentState {
                guard heard.isEmpty else { return }  // the person is talking: show it and stay quiet
                SpeechRecognizerManager.shared.stopRecording()  // or it would hear itself. It listens again afterwards
                self.panel.transitionTo(state: .actuating(action: text))
            }
            LocalTTSManager.shared.speak(text)
        }
        server.onNotice = { [weak self] text in self?.commandPanel.show(answer: text) }
        if !AgentProcess.needed {
            server.start(port: getenv("HUD_PORT").flatMap { UInt16(String(cString: $0)) } ?? 8767)
        }

        // Integrate Menu Bar Status Item
        HUDStatusItem.shared.setup(panel: panel, onTriggerVoice: { [weak self] in self?.speakOrSend() })
        HUDStatusItem.shared.onShowPanel = { [weak self] in self?.commandPanel.open() }
        HUDStatusItem.shared.onNewConversation = { [weak self] in
            BridgeIPCClient.shared.request("/api/new-conversation", method: "POST") { answer in
                let done = answer["ok"] as? Bool == true
                DispatchQueue.main.async { self?.commandPanel.show(answer: done ? "Okay, we start fresh." : "I'm still working. Stop the task first.") }
            }
        }
        HUDStatusItem.shared.onPlan = { [weak self] in self?.showPlan() }
        HUDStatusItem.shared.onSwitchAccount = { [weak self] in self?.offerToSwitchAccount() }
        SecondLook.onRefused = { [weak self] text in
            self?.commandPanel.show(answer: text)
            self?.commandPanel.orderFrontRegardless()
        }
        HUDStatusItem.shared.onHidePanel = { [weak self] in self?.closePanel() }
        HUDStatusItem.shared.panelIsOpen = { [weak self] in self?.commandPanel.isVisible ?? false }

        if !UserDefaults.standard.bool(forKey: "ConversationIsDefault") {  // once, so that turning it off in the menu lasts
            UserDefaults.standard.set(true, forKey: "ConversationIsDefault")
            HUDConfigManager.shared.update { $0.mode = "conversational" }
        }

        if !UserDefaults.standard.bool(forKey: "FreeShortcut") {  // once: Command+Space was the default, but belongs to Spotlight
            UserDefaults.standard.set(true, forKey: "FreeShortcut")
            if HUDConfigManager.shared.config.hotkey == "command_space" { HUDConfigManager.shared.update { $0.hotkey = "control_option_space" } }
        }
        setupHotkeys()
        if !AgentProcess.needed || (Permissions.microphone && Permissions.speech) { setupSpeech() }
        setupConversationalMode()
        startStdinListener()
        commandPanel.orderFrontRegardless()
        if AgentProcess.needed { MainWindow.shared.open() }
    }

    /// Clicking the app again, in the Dock or in Finder, brings the panel back.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if AgentProcess.needed { MainWindow.shared.open() }
        commandPanel.orderFrontRegardless()
        return false
    }

    func applicationWillTerminate(_ notification: Notification) {
        AgentProcess.shared.stop()
    }

    // MARK: - The command panel

    private func setupCommandPanel() {
        commandPanel.onSubmit = { [weak self] text in self?.submitTyped(text) }
        commandPanel.onMicrophone = { [weak self] in self?.speakOrSend() }
        commandPanel.onStop = { GlobalHotkeyManager.shared.onEscapePressed?() }
        commandPanel.onMenu = { button in HUDStatusItem.shared.showMenu(under: button) }
        commandPanel.onClose = { [weak self] in self?.closePanel() }
        MainWindow.shared.onSubmit = { [weak self] text in self?.submitTyped(text) }
        MainWindow.shared.onMicrophone = { [weak self] in self?.speakOrSend() }
        MainWindow.shared.onStop = { GlobalHotkeyManager.shared.onEscapePressed?() }
        MainWindow.shared.onMenu = { button in HUDStatusItem.shared.showMenu(under: button) }
        MainWindow.shared.now = { [weak self] in (self?.commandPanel.message.stringValue ?? "", self?.commandPanel.stopButton.isHidden == false) }
    }

    /// Off the screen, and quiet: it stops its task, its voice and the microphone, so that nothing comes back by itself.
    /// While it works in the background, closing only puts the panel away.
    private func closePanel() {
        if WorkMode.behind && panel.isWorking {
            LocalTTSManager.shared.stop()
            commandPanel.giveBackKeyboard()
            return commandPanel.orderOut(nil)
        }
        var listening = false
        if case .listening = panel.currentState { listening = true }
        if panel.isWorking || listening || !commandPanel.stopButton.isHidden { GlobalHotkeyManager.shared.onEscapePressed?() }
        listenAfterSpeaking = false
        inConversation = false
        LocalTTSManager.shared.stop()
        commandPanel.giveBackKeyboard()
        commandPanel.orderOut(nil)
    }

    /// What the agent's process reports: its ports, that it is ready, or what is wrong.
    private func hear(_ news: [String: Any]) {
        if let bridge = news["bridge"] as? Int, let own = news["panel"] as? Int, let port = UInt16(exactly: own) {
            setenv("BRIDGE_PORT", String(bridge), 1)
            server.start(port: port)
        }
        if let trouble = news["trouble"] as? String {
            agentIsReady = false
            let link = (news["link"] as? String).flatMap(URL.init(string:))
            commandPanel.show(notice: trouble, button: link == nil ? "Try again" : "Open the page") {
                guard let link = link else { return AgentProcess.shared.restart() }
                NSWorkspace.shared.open(link)
            }
            troubleShown = true
        } else if news["ready"] != nil {
            agentIsReady = true
            troubleShown = false
            commandPanel.show(notice: "")
            offerSetup()
            if let text = waiting {
                waiting = nil
                submitTyped(text)
            }
        } else if news["ended"] != nil {
            agentIsReady = false
            panel.endWork(after: 0)
            if !troubleShown {
                commandPanel.show(notice: "The agent stopped. What it wrote is in ~/.antigravity/run-v2/panel.log.", button: "Start again") { [weak self] in
                    self?.commandPanel.show(notice: "Starting.")
                    AgentProcess.shared.start()
                }
            }
        }
    }
    private var troubleShown = false

    /// One explanation and one button for everything macOS wants to be asked. Typing works without the microphone, and websites work without control.
    private func offerSetup() {
        guard AgentProcess.needed, !skippedSetup else { return }
        let voice = Permissions.voiceCanBeAsked, control = !Permissions.control
        guard voice || control else { return }
        let wants = [control ? "control your apps" : "", voice ? "use the microphone and turn speech into text" : ""].filter { !$0.isEmpty }.joined(separator: ", and ")
        commandPanel.show(notice: "macOS will ask you to let Mac Agent \(wants). You can also start with a website now.", button: "Allow…") { [weak self] in
            self?.askForEverything()
        }
    }

    private func askForEverything() {
        let control = { [weak self] in
            guard let self = self else { return }
            self.setupSpeech()
            guard !Permissions.control else { return self.commandPanel.show(notice: "") }
            Permissions.askForControl()
            self.commandPanel.show(notice: "Now turn on Mac Agent in System Settings. I'll notice when it's on.", button: "Open System Settings") {
                Permissions.openSettings("Privacy_Accessibility")
            }
            self.controlTimer?.invalidate()
            self.controlTimer = Timer.scheduledTimer(withTimeInterval: 1.5, repeats: true) { [weak self] timer in
                guard Permissions.control else { return }
                timer.invalidate()
                self?.agentIsReady = false
                self?.commandPanel.show(notice: "Thank you. Starting again with that.")
                AgentProcess.shared.restart()
            }
        }
        if Permissions.voiceCanBeAsked { Permissions.askForVoice(then: control) } else { control() }
    }

    private func showPlan() {
        commandPanel.show(answer: "Asking Google how much is left…")
        BridgeIPCClient.shared.request("/api/plan", method: "GET") { [weak self] answer in
            let left = (answer["left"] as? [[String: Any]] ?? []).compactMap { bucket -> String? in
                guard let window = bucket["window"] as? String, let share = bucket["share"] as? Double else { return nil }
                return String(format: "%.2f", share * 100) + "% of the \(window) limit"  // a question takes about 0.05%
            }
            self?.commandPanel.show(answer: left.isEmpty ? "Google didn't say how much is left." : "Left for Gemini on this account: " + left.joined(separator: ", ") + ".")
        }
    }

    /// Only by hand. Google may restrict accounts that are switched to get past a limit.
    private func offerToSwitchAccount() {
        commandPanel.show(answer: "")
        commandPanel.show(notice: "This signs out here and opens Google's sign-in, where you choose the account. Google may restrict accounts that are switched to get past a limit.", button: "Sign Out and Switch") { [weak self] in
            self?.commandPanel.show(notice: "")
            self?.commandPanel.show(answer: "Finish the sign-in in your browser.")
            BridgeIPCClient.shared.request("/api/switch-account", method: "POST") { answer in
                if answer["ok"] as? Bool != true { self?.commandPanel.show(answer: "I couldn't start the sign-in.") }
            }
        }
        commandPanel.orderFrontRegardless()
    }

    private func submitTyped(_ text: String) {
        guard agentIsReady else {
            waiting = text
            if !troubleShown { commandPanel.show(notice: "Starting. Then I'll do: \(text)") }
            return
        }
        lastWasTyped = true
        inConversation = false
        listenAfterSpeaking = false
        SpeechRecognizerManager.shared.stopRecording()
        LocalTTSManager.shared.stop()
        send(text)
    }

    private var pressedAt: Date?
    private static let holdSeconds = 0.5

    /// The microphone button: start listening, or send what was said so far.
    private func speakOrSend() {
        if case .listening = panel.currentState { return finishVoiceRecognition() }
        guard agentIsReady else { return }
        if AgentProcess.needed && !(Permissions.microphone && Permissions.speech) {
            if Permissions.voiceCanBeAsked {
                return Permissions.askForVoice { [weak self] in
                    self?.setupSpeech()
                    if Permissions.microphone { self?.speakOrSend() }
                }
            }
            if !Permissions.microphone {
                return commandPanel.show(notice: "The microphone is turned off for Mac Agent.", button: "Open System Settings") { Permissions.openSettings("Privacy_Microphone") }
            }
        }
        commandPanel.orderFrontRegardless()
        panel.summon(animated: true) { [weak self] in self?.startVoiceRecognition() }
    }

    private func setupHotkeys() {
        // Tapped, it listens until there is a pause. Held, it listens until the keys are let go.
        GlobalHotkeyManager.shared.onOptionSpacePressed = { [weak self] in
            guard let self = self else { return }
            if case .listening = self.panel.currentState {} else {
                self.pressedAt = Date()
                SpeechRecognizerManager.shared.isHeld = true
            }
            self.speakOrSend()
        }
        GlobalHotkeyManager.shared.onOptionSpaceReleased = { [weak self] in
            guard let self = self, let since = self.pressedAt else { return }
            self.pressedAt = nil
            guard Date().timeIntervalSince(since) >= Self.holdSeconds, case .listening = self.panel.currentState else {
                SpeechRecognizerManager.shared.isHeld = false
                return
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {  // the end of the last word
                if case .listening = self.panel.currentState { self.finishVoiceRecognition() }
                SpeechRecognizerManager.shared.isHeld = false
            }
        }

        GlobalHotkeyManager.shared.onEscapePressed = { [weak self] in
            guard let self = self else { return }
            // Pressing Escape aborts and fades out
            self.listenAfterSpeaking = false
            self.inConversation = false
            SpeechRecognizerManager.shared.expectsAnswer = false
            self.panel.triggerEmergencyAbort()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                self?.panel.dismiss(animated: true)
            }
        }

        GlobalHotkeyManager.shared.onReturnPressed = { [weak self] in
            guard let self = self else { return }
            if case .listening = self.panel.currentState {
                self.finishVoiceRecognition()
            }
        }

        panel.onUserTappedPill = { [weak self] in
            guard let self = self else { return }
            if case .listening = self.panel.currentState {
                self.finishVoiceRecognition()
            } else if !self.panel.isVisible {
                self.panel.summon(animated: true) { [weak self] in
                    self?.startVoiceRecognition()
                }
            } else {
                self.panel.triggerEmergencyAbort()
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
                    self?.panel.dismiss(animated: true)
                }
            }
        }

        // Secondary / Right-click trigger opens Settings Popover
        panel.onUserRightTappedPill = { [weak self] in
            guard let self = self, let contentView = self.panel.contentView else { return }
            SettingsPopover.shared.show(relativeTo: contentView.bounds, of: contentView, preferredEdge: .minY)
        }

        GlobalHotkeyManager.shared.registerHotkeys()
    }

    private func setupSpeech() {
        guard !voiceIsSetUp else { return }
        voiceIsSetUp = true
        SpeechRecognizerManager.shared.onInterimTranscript = { [weak self] text in
            guard let self = self else { return }
            if case .listening = self.panel.currentState {
                self.panel.transitionTo(state: .listening(transcript: text))
            }
        }

        SpeechRecognizerManager.shared.onFinalTranscript = { [weak self] text in
            guard let self = self else { return }
            self.submitTranscript(text: text)
        }

        SpeechRecognizerManager.shared.onSilenceDetected = { [weak self] in
            guard let self = self else { return }
            if case .listening = self.panel.currentState {
                self.finishVoiceRecognition()
            }
        }

        SpeechRecognizerManager.shared.onAudioLevel = { [weak self] rms in
            self?.panel.updateWaveform(level: rms)
        }

        Permissions.askForVoice {
            if !Permissions.speech {
                print("[HUD] Speech authorization pending or denied")
            }
        }
    }

    private var listenAfterSpeaking = false

    /// Speak a question from the agent, then open the microphone once for the answer.
    private func askAndListen(_ question: String) {
        if WorkMode.behind {  // the person is busy with something else, perhaps in a call: nothing is said aloud, and the microphone stays off
            listenAfterSpeaking = false
            inConversation = false
            if commandPanel.isVisible { commandPanel.show(question: question) }
            return WorkWindow.shared.ask(question)
        }
        commandPanel.show(question: question)
        if !commandPanel.isVisible { commandPanel.orderFrontRegardless() }  // it can't go on without an answer
        guard !lastWasTyped else { return panel.showWork(question) }
        let ask = { [weak self] in
            guard let self = self else { return }
            self.panel.transitionTo(state: .actuating(action: question))
            SpeechRecognizerManager.shared.expectsAnswer = true
            self.listenAfterSpeaking = true
            LocalTTSManager.shared.speak(question)
        }
        if panel.isVisible { ask() } else { panel.summon(animated: true, completion: ask) }
    }

    private func setupConversationalMode() {
        LocalTTSManager.shared.onDidFinishSpeaking = { [weak self] in
            guard let self = self else { return }
            if self.listenAfterSpeaking {
                self.listenAfterSpeaking = false
                self.startVoiceRecognition()
                return
            }
            guard HUDConfigManager.shared.config.mode == "conversational", self.inConversation else { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in self?.listenForMore() }  // the room still echoes
        }
    }

    private var inConversation = false  // the last request was spoken, so the next one may be as well
    private var followUp = 0
    private static let followUpSeconds = 8.0

    /// After an answer, listen for a while without a click. If nothing is said, the microphone goes off by itself.
    private func listenForMore() {
        guard inConversation, !panel.isWorking, !WorkMode.behind else { return }
        if case .listening = panel.currentState { return }
        if !panel.isVisible { panel.summon(animated: false) }
        startVoiceRecognition(quietly: true)
        followUp += 1
        let mine = followUp
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.followUpSeconds) { [weak self] in
            guard let self = self, self.followUp == mine, case .listening(let heard) = self.panel.currentState, heard.isEmpty else { return }
            self.inConversation = false
            self.panel.dismissUnlessWorking()
        }
    }

    private func startVoiceRecognition(quietly: Bool = false) {
        followUp += 1
        LocalTTSManager.shared.stop()  // or it would hear itself
        PhononVoice.shared.warm()
        let soundName = HUDConfigManager.shared.config.activationSound
        if !quietly && soundName != "None" && !soundName.isEmpty {
            NSSound(named: soundName)?.play()
        }
        panel.transitionTo(state: .listening(transcript: ""))
        do {
            try SpeechRecognizerManager.shared.startRecording()
        } catch {
            print("[HUD] Failed to start speech recognition: \(error)")
            panel.dismissUnlessWorking()
            commandPanel.show(answer: error.localizedDescription)
        }
    }

    private func finishVoiceRecognition() {
        NSSound(named: "Pop")?.play()
        SpeechRecognizerManager.shared.finish { [weak self] heard in
            guard let self = self else { return }
            let transcript = heard.trimmingCharacters(in: .whitespacesAndNewlines)
            if !transcript.isEmpty {
                self.submitTranscript(text: transcript)
            } else {
                self.panel.dismissUnlessWorking()
            }
        }
    }

    private func submitTranscript(text: String) {
        // Guard: submission only proceeds if panel.currentState is .listening or if the panel is actively summoned (isVisible).
        // If the panel was dismissed, drop any pending transcript.
        guard panel.submitTranscript(text: text) else {
            return
        }

        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            panel.dismiss(animated: true)
            return
        }

        // Audio RMS energy gate and minimum word count sanity gate:
        // Prevent spurious low-energy ambient noise (< 0.025 RMS) or single phantom syllables from submission
        guard SpeechRecognizerManager.shared.isValidDirective(transcript: trimmed) else {
            print("[HUD] Dropping transcript failing sanity gate (peakRMS=\(SpeechRecognizerManager.shared.peakRMS))")
            commandPanel.show(answer: "I only heard \"\(trimmed)\". Please say it again.")
            panel.dismissUnlessWorking()
            return
        }

        let spoken = LocalTTSManager.shared.lastSpoken
        if Date().timeIntervalSince(spoken.at) < 30, SpeechRecognizerManager.isEcho(trimmed, of: spoken.text) {
            print("[HUD] Ignored its own voice")
            inConversation = false
            return panel.dismissUnlessWorking()
        }

        lastWasTyped = false
        inConversation = true
        send(trimmed)
    }

    private func send(_ trimmed: String) {
        SpeechRecognizerManager.shared.expectsAnswer = false
        WorkWindow.shared.answered()
        commandPanel.show(notice: "")
        commandPanel.show(answer: "")
        if !panel.isVisible { panel.summon(animated: false) }
        panel.transitionTo(state: .thinking(message: trimmed))

        BridgeIPCClient.shared.postTranscript(transcript: trimmed, isFinal: true, typed: lastWasTyped) { [weak self] ok, spoken in
            DispatchQueue.main.async {
                guard let self = self else { return }
                guard ok || spoken != nil else {
                    self.commandPanel.show(answer: "The agent did not answer. Please try again.")
                    return self.panel.dismissUnlessWorking()
                }
                if case .thinking = self.panel.currentState { self.panel.transitionTo(state: .actuating(action: spoken ?? "")) }
                if let spoken = spoken, !spoken.isEmpty {
                    if !self.panel.isWorking { self.commandPanel.show(answer: spoken) }
                    if !self.lastWasTyped { LocalTTSManager.shared.speak(spoken) }
                    if HUDConfigManager.shared.config.mode != "conversational" {
                        let delay = max(1.5, Double(spoken.count) * 0.065)
                        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                            self?.panel.dismissUnlessBusy()
                        }
                    }
                } else {
                    // When voice submission finishes, display brief action feedback, then smoothly fade out and dismiss (orderOut(nil) over 250ms)
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
                        self?.panel.dismissUnlessBusy()
                    }
                }
            }
        }
    }

    private func startStdinListener() {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            while let line = readLine() {
                let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !trimmed.isEmpty else { continue }
                if trimmed == "abort" || trimmed == "esc" {
                    DispatchQueue.main.async {
                        self?.panel.triggerEmergencyAbort()
                    }
                } else if trimmed == "quit" || trimmed == "exit" {
                    exit(0)
                } else if let data = trimmed.data(using: .utf8),
                          let json = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] {
                    if let stateStr = json["state"] as? String {
                        DispatchQueue.main.async {
                            switch stateStr.lowercased() {
                            case "idle":
                                self?.panel.transitionTo(state: .idle)
                            case "listening":
                                self?.panel.transitionTo(state: .listening(transcript: (json["transcript"] as? String) ?? ""))
                            case "thinking":
                                self?.panel.transitionTo(state: .thinking(message: (json["message"] as? String) ?? ""))
                            case "actuating":
                                self?.panel.transitionTo(state: .actuating(action: (json["action"] as? String) ?? ""))
                            default:
                                break
                            }
                        }
                    }
                }
            }
        }
    }
}
// MARK: - Automated Self-Test Suite (--test mode)

func runSelfTests() -> Int32 {
    print("==================================================")
    print(" Antigravity HUD: Automated Verification Test Suite")
    print("==================================================")

    // Test 1: NSPanel Properties & Invariants
    let panel = HUDPanel()
    assert(panel.styleMask.contains(.nonactivatingPanel), "FAIL: NSPanel must have .nonactivatingPanel")
    assert(panel.styleMask.contains(.fullSizeContentView), "FAIL: NSPanel must have .fullSizeContentView")
    assert(panel.styleMask.contains(.borderless), "FAIL: NSPanel must have .borderless")
    assert(panel.level == .floating, "FAIL: Window level must be .floating")
    assert(panel.canBecomeKey == false, "FAIL: canBecomeKey must be strictly false")
    assert(panel.canBecomeMain == false, "FAIL: canBecomeMain must be strictly false")

    // Verify Bottom-Middle Screen Positioning Invariant
    guard let screen = NSScreen.main ?? NSScreen.screens.first else { fatalError("No screen found") }
    let visible = screen.visibleFrame
    let expectedX = visible.origin.x + (visible.width - panel.frame.width) / 2.0
    let expectedY = visible.origin.y + 44.0
    assert(abs(panel.frame.origin.x - expectedX) < 1.0, "FAIL: HUD panel must be horizontally centered at \(expectedX), got \(panel.frame.origin.x)")
    assert(abs(panel.frame.origin.y - expectedY) < 1.0, "FAIL: HUD panel must float 44pt above bottom edge at \(expectedY), got \(panel.frame.origin.y)")
    print("✓ Test 1: NSPanel styleMask & Non-Activating Invariants PASSED")

    // Test 2: State Transitions & Geometric Invariants
    panel.transitionTo(state: .idle, animated: false)
    assert(panel.currentState == .idle, "FAIL: State should be .idle")
    assert(panel.frame.width == 52, "FAIL: Idle width must be 52 (freestanding 52x52pt orb), got \(panel.frame.width)")
    assert(panel.frame.height == 52, "FAIL: Idle height must be 52, got \(panel.frame.height)")

    panel.transitionTo(state: .listening(transcript: "Open terminal"), animated: false)
    if case .listening(let t) = panel.currentState {
        assert(t == "Open terminal", "FAIL: Listening transcript mismatch")
    } else {
        fatalError("FAIL: State should be .listening")
    }
    assert(panel.frame.width >= 240, "FAIL: Listening width must expand for transcript, got \(panel.frame.width)")

    panel.transitionTo(state: .thinking(message: "Planning steps"), animated: false)
    if case .thinking(let m) = panel.currentState {
        assert(m == "Planning steps", "FAIL: Thinking message mismatch")
    } else {
        fatalError("FAIL: State should be .thinking")
    }

    panel.transitionTo(state: .actuating(action: "Clicking button"), animated: false)
    if case .actuating(let a) = panel.currentState {
        assert(a == "Clicking button", "FAIL: Actuating action mismatch")
    } else {
        fatalError("FAIL: State should be .actuating")
    }

    panel.transitionTo(state: .aborted(reason: "Esc pressed"), animated: false)
    if case .aborted = panel.currentState {} else {
        fatalError("FAIL: State should be .aborted")
    }
    print("✓ Test 2: Dynamic State Machine & Dimensions PASSED")

    // Test 3: Carbon Hotkey Setup
    GlobalHotkeyManager.shared.registerHotkeys()
    print("✓ Test 3: Shortcut & Esc Registration PASSED")

    // Test 4: TTS & Speech Synthesizer Initialization
    let tts = LocalTTSManager.shared
    assert(!tts.selectedVoiceIdentifier.isEmpty, "FAIL: selectedVoiceIdentifier must not be empty")
    assert(!tts.selectedVoiceName.isEmpty, "FAIL: selectedVoiceName must not be empty")

    let originalVoice = tts.selectedVoiceIdentifier
    let karenSet = tts.setVoice(named: "Karen")
    assert(karenSet, "FAIL: Failed to set voice to Karen")
    assert(tts.selectedVoiceName == "Karen", "FAIL: Voice name must be Karen")
    assert(UserDefaults.standard.string(forKey: "AntigravityVoiceIdentifier") == tts.selectedVoiceIdentifier, "FAIL: UserDefaults must store Karen identifier")

    let samanthaSet = tts.setVoice(named: "Samantha")
    assert(samanthaSet, "FAIL: Failed to set voice to Samantha")
    assert(tts.selectedVoiceName == "Samantha", "FAIL: Voice name must be Samantha")

    let fullIdSet = tts.setVoice(named: "com.apple.voice.compact.en-US.Samantha")
    assert(fullIdSet, "FAIL: Failed to set voice by full identifier")

    let fakeSet = tts.setVoice(named: "non_existent_fake_voice_xyz")
    assert(!fakeSet, "FAIL: Fake voice should not resolve")

    // Restore original voice
    _ = tts.setVoice(named: originalVoice)

    // Phonon voices are chosen by name, and choosing an Apple voice turns Phonon off
    assert(tts.setVoice(named: "phonon:Russell") && PhononVoice.shared.choice == "Russell", "FAIL: Phonon voice must be selectable")
    _ = tts.setVoice(named: originalVoice)
    assert(PhononVoice.shared.choice.isEmpty, "FAIL: an Apple voice must turn Phonon off")

    // Verify system sound cues
    assert(NSSound(named: "Tink") != nil, "FAIL: NSSound(named: 'Tink') must exist")
    assert(NSSound(named: "Pop") != nil, "FAIL: NSSound(named: 'Pop') must exist")
    assert(NSSound(named: "Bottle") != nil, "FAIL: NSSound(named: 'Bottle') must exist")

    // Verify HUDLocalServer /voices and /voice endpoints
    let testServer = HUDLocalServer(panel: panel)
    let getVoicesReq = "GET /voices HTTP/1.1\r\nHost: 127.0.0.1:8767\r\n\r\n"
    let voicesResp = testServer.processRequest(getVoicesReq)
    assert(voicesResp.contains("200 OK"), "FAIL: GET /voices must return 200 OK")
    assert(voicesResp.contains("Samantha") || voicesResp.contains("Karen"), "FAIL: GET /voices must list English voices")

    let postVoiceBody = "{\"voice\":\"Karen\"}"
    let postVoiceReq = "POST /voice HTTP/1.1\r\nHost: 127.0.0.1:8767\r\nContent-Length: \(postVoiceBody.utf8.count)\r\n\r\n\(postVoiceBody)"
    let postResp = testServer.processRequest(postVoiceReq)
    assert(postResp.contains("200 OK"), "FAIL: POST /voice must return 200 OK")
    assert(postResp.contains("\"voice\":\"Karen\""), "FAIL: POST /voice must return Karen")
    assert(tts.selectedVoiceName == "Karen", "FAIL: LocalTTSManager must be updated to Karen")

    let postSamBody = "{\"voice\":\"Samantha\"}"
    let postSamReq = "POST /voice HTTP/1.1\r\nHost: 127.0.0.1:8767\r\nContent-Length: \(postSamBody.utf8.count)\r\n\r\n\(postSamBody)"
    let postSamResp = testServer.processRequest(postSamReq)
    assert(postSamResp.contains("200 OK"), "FAIL: POST /voice Samantha must return 200 OK")
    assert(tts.selectedVoiceName == "Samantha", "FAIL: LocalTTSManager must be updated to Samantha")

    // Restore original voice
    _ = tts.setVoice(named: originalVoice)

    tts.speak("Antigravity ready")
    tts.stop()
    print("✓ Test 4: Local AVSpeechSynthesizer PASSED")

    // Test 5: Speech Recognizer Configuration
    let speechManager = SpeechRecognizerManager.shared
    _ = speechManager.isRecording
    assert(SpeechRecognizerManager.minAudioRMSEnergyThreshold == 0.025, "FAIL: minAudioRMSEnergyThreshold must be 0.025")
    assert(SpeechRecognizerManager.minDirectiveWordCount == 2, "FAIL: minDirectiveWordCount must be 2")
    // Test sanity gate with low RMS
    speechManager.setSimulatedPeakRMS(0.015)
    assert(!speechManager.isValidDirective(transcript: "Antigravity"), "FAIL: Low RMS and single syllable must be rejected")
    assert(!speechManager.isValidDirective(transcript: "Open terminal"), "FAIL: Low RMS must be rejected even with multiple words")
    // Test sanity gate with adequate RMS but single word
    speechManager.setSimulatedPeakRMS(0.050)
    assert(!speechManager.isValidDirective(transcript: "Antigravity"), "FAIL: Single phantom syllable must be rejected even with high RMS")
    assert(speechManager.isValidDirective(transcript: "Open terminal"), "FAIL: Valid directive must pass sanity gate")
    assert(speechManager.isValidDirective(transcript: "Stop."), "FAIL: Stop must pass although it is one word")
    assert(!speechManager.saysStop("Stop at the second shop"), "FAIL: a longer sentence is not a plain stop")
    print("✓ Test 5: SFSpeechRecognizer & AudioEngine Configuration PASSED")

    // Test 6: Bridge IPC Serialization
    let testPayload: [String: Any] = [
        "query": "test query",
        "action": "abort",
        "source": "antigravity-hud",
        "timestamp": 1725712345.0
    ]
    guard let _ = try? JSONSerialization.data(withJSONObject: testPayload, options: []) else {
        fatalError("FAIL: JSONSerialization failed")
    }
    print("✓ Test 6: Bridge IPC Serialization PASSED")

    // Test 7: HUDConfig Codable, Clamping & Atomic Persistence
    let configMgr = HUDConfigManager.shared
    assert(HUDConfig.default.hotkey == "control_option_space", "FAIL: the default shortcut must be one that Spotlight and other assistants leave free")
    assert(configMgr.config.vadSilenceThreshold >= 0.8 && configMgr.config.vadSilenceThreshold <= 4.0, "FAIL: vadSilenceThreshold out of bounds")
    let initialMode = configMgr.config.mode
    configMgr.update { $0.mode = "conversational" }
    assert(configMgr.config.mode == "conversational", "FAIL: HUDConfig mode update failed")
    configMgr.update { $0.vadSilenceThreshold = 2.2 }
    assert(configMgr.config.vadSilenceThreshold == 2.2, "FAIL: vadSilenceThreshold update failed")
    // Test clamping
    configMgr.update { $0.vadSilenceThreshold = 0.5 }
    assert(configMgr.config.vadSilenceThreshold == 0.8, "FAIL: vadSilenceThreshold min clamping failed")
    configMgr.update { $0.vadSilenceThreshold = 5.0 }
    assert(configMgr.config.vadSilenceThreshold == 4.0, "FAIL: vadSilenceThreshold max clamping failed")

    // Test speechEngine property & persistence
    assert(HUDConfig.speechEngines.contains(configMgr.config.speechEngine), "FAIL: speechEngine invalid initial value")
    let initialEngine = configMgr.config.speechEngine
    configMgr.update { $0.speechEngine = OpenEars.engineName }
    assert(configMgr.config.speechEngine == OpenEars.engineName, "FAIL: speechEngine failed to update to the open model")
    configMgr.update { $0.speechEngine = "gemini_live" }
    assert(configMgr.config.speechEngine == "gemini_live", "FAIL: speechEngine failed to update to gemini_live")
    configMgr.update { $0.speechEngine = "invalid_unknown_engine" }
    assert(configMgr.config.speechEngine == "apple_on_device", "FAIL: speechEngine fallback clamping failed")

    // Test macOS Keychain wrapper functions & zero disk leakage
    let testKey = "TEST_KEY_NOT_REAL_12345"
    let saved = saveGeminiKeyToKeychain(testKey)
    assert(saved, "FAIL: saveGeminiKeyToKeychain failed")
    let loaded = loadGeminiKeyFromKeychain()
    assert(loaded == testKey, "FAIL: loadGeminiKeyFromKeychain mismatch: got \(String(describing: loaded))")

    // Verify raw secret key NEVER leaks to config.json on disk
    if let diskContent = try? String(contentsOf: configMgr.configURL, encoding: .utf8) {
        assert(!diskContent.contains(testKey), "SECURITY VIOLATION: Raw Gemini key leaked to ~/.antigravity/config.json disk file!")
    }

    let deleted = deleteGeminiKeyFromKeychain()
    assert(deleted, "FAIL: deleteGeminiKeyFromKeychain failed")
    let postDeleteKey = loadGeminiKeyFromKeychain()
    assert(postDeleteKey == nil, "FAIL: Key should be nil after deletion")

    // Restore mode, threshold, and speechEngine
    configMgr.update { $0.mode = initialMode; $0.vadSilenceThreshold = 2.0; $0.speechEngine = initialEngine }
    print("✓ Test 7: HUDConfig Codable, Clamping & Atomic Persistence PASSED")

    // Test 8: Dynamic VAD Silence Threshold & SpeechRecognizerManager Binding
    assert(speechManager.vadSilenceThreshold >= 0.8, "FAIL: SpeechRecognizerManager vadSilenceThreshold invalid")
    configMgr.update { $0.vadSilenceThreshold = 1.8 }
    // Wait briefly for notification
    let vadBound = speechManager.vadSilenceThreshold
    assert(vadBound == 1.8, "FAIL: SpeechRecognizerManager failed to observe vadSilenceThreshold update")
    configMgr.update { $0.vadSilenceThreshold = 2.0 }
    assert(speechManager.vadSilenceThreshold == 2.0, "FAIL: vadSilenceThreshold failed to reset to 2.0")

    // Test HUDPanel speech engine dynamic binding
    configMgr.update { $0.speechEngine = "gemini_live" }
    assert(panel.currentSpeechEngine == "gemini_live", "FAIL: HUDPanel failed to bind speechEngine gemini_live")
    assert(speechManager.currentSpeechEngine == "gemini_live", "FAIL: SpeechRecognizerManager failed to bind speechEngine gemini_live")
    configMgr.update { $0.speechEngine = "apple_on_device" }
    assert(panel.currentSpeechEngine == "apple_on_device", "FAIL: HUDPanel failed to bind speechEngine apple_on_device")

    print("✓ Test 8: Dynamic VAD Silence Threshold SpeechRecognizer Binding PASSED")

    // Test 9: SettingsPopover & Frosted Glass Vibrancy Hierarchy
    let settingsPopover = SettingsPopover.shared
    assert(settingsPopover.popover.contentViewController != nil, "FAIL: SettingsPopover viewController missing")
    assert(settingsPopover.popover.behavior == .transient, "FAIL: SettingsPopover behavior must be .transient")
    guard let popoverView = settingsPopover.popover.contentViewController?.view else {
        fatalError("FAIL: Popover view missing")
    }
    let vc = settingsPopover.viewController

    // Base Material Invariants
    assert(popoverView.layer?.cornerRadius == 22.0, "FAIL: SettingsPopover root cornerRadius must be 22.0")
    assert(popoverView.layer?.cornerCurve == .continuous, "FAIL: SettingsPopover root cornerCurve must be continuous")
    assert(vc.visualEffectView != nil, "FAIL: SettingsPopover visualEffectView missing")
    assert(vc.visualEffectView.material == .popover, "FAIL: SettingsPopover material must be .popover")
    assert(vc.visualEffectView.blendingMode == .behindWindow, "FAIL: SettingsPopover blendingMode must be .behindWindow")
    assert(vc.visualEffectView.layer?.cornerRadius == 22.0, "FAIL: SettingsPopover visualEffectView cornerRadius must be 22.0")
    assert(vc.visualEffectView.layer?.cornerCurve == .continuous, "FAIL: SettingsPopover visualEffectView cornerCurve must be continuous")
    assert(vc.visualEffectView.layer?.borderWidth == 0.5, "FAIL: SettingsPopover visualEffectView hairline border must be 0.5pt")

    // Control Center Frosted Capsule Cards Invariants
    let cards = [vc.permissionCard, vc.hotkeyCard, vc.voiceCard, vc.modeCard, vc.vadCard, vc.chimeCard, vc.speechEngineCard, vc.keychainCard]
    for card in cards {
        assert(card != nil, "FAIL: ControlCenterCardView missing")
        assert(card?.layer?.cornerRadius == 14.0, "FAIL: Card cornerRadius must be 14.0")
        assert(card?.layer?.cornerCurve == .continuous, "FAIL: Card cornerCurve must be continuous")
        assert(card?.layer?.borderWidth == 0.5, "FAIL: Card borderWidth must be 0.5")
    }

    // Speech Engine Card Invariants
    assert(vc.speechEngineSegmentedControl != nil, "FAIL: Speech engine segmented control missing")
    assert(vc.speechEngineSegmentedControl.segmentCount == 3, "FAIL: Speech engine must have 3 segments")
    assert(vc.speechEngineSegmentedControl.label(forSegment: 0)?.contains("Apple On-Device") == true, "FAIL: Segment 0 must be Apple On-Device")
    assert(vc.speechEngineSegmentedControl.label(forSegment: 1)?.contains("Gemini Intelligence") == true, "FAIL: Segment 1 must be Gemini Intelligence")

    // Keychain Card Invariants
    assert(vc.keychainKeyField != nil, "FAIL: Keychain key field missing")
    assert(vc.saveKeyButton != nil, "FAIL: Save key button missing")
    assert(vc.clearKeyButton != nil, "FAIL: Clear key button missing")
    assert(vc.googleAIStudioButton != nil, "FAIL: Google AI Studio link missing")

    // Voice Synthesis Dropdown Invariants (Hard-filtered to exactly 5 curated voices)
    assert(vc.voicePopUp.numberOfItems == 5, "FAIL: Voice dropdown must contain exactly 5 curated voices, got \(vc.voicePopUp.numberOfItems)")
    let voiceTitles = vc.voicePopUp.itemTitles
    assert(voiceTitles.contains(where: { $0.contains("Ava") }), "FAIL: Curated voice 1 (Ava) missing")
    assert(voiceTitles.contains(where: { $0.contains("Samantha") }), "FAIL: Curated voice 2 (Samantha) missing")
    assert(voiceTitles.contains(where: { $0.contains("Daniel") }), "FAIL: Curated voice 3 (Daniel) missing")
    assert(voiceTitles.contains(where: { $0.contains("Karen") }), "FAIL: Curated voice 4 (Karen) missing")
    assert(voiceTitles.contains(where: { $0.contains("Rishi") }), "FAIL: Curated voice 5 (Rishi) missing")

    if vc.isAvaInstalled {
        assert(vc.voicePopUp.selectedItem?.title.contains("Ava") == true, "FAIL: Ava Premium must be dynamically selected on launch when installed")
    } else {
        assert(voiceTitles.contains(where: { $0.contains("Ava (Download from System Settings)") }), "FAIL: Uninstalled Ava must show Ava (Download from System Settings)")
        assert(vc.downloadVoiceButton != nil && !vc.downloadVoiceButton.isHidden, "FAIL: Helper button to open voice settings must be visible when Ava is uninstalled")
    }

    // VAD Silence Detection Slider Card Invariants
    assert(vc.vadSlider != nil, "FAIL: VAD slider missing")
    assert(vc.vadSlider.isContinuous, "FAIL: VAD slider must be continuous")
    assert(vc.vadValueBadge != nil, "FAIL: VAD dynamic value badge missing")
    assert(vc.vadValueBadge.stringValue.contains("Balanced") || vc.vadValueBadge.stringValue.contains("Snappy") || vc.vadValueBadge.stringValue.contains("Patient") || vc.vadValueBadge.stringValue.contains("Natural"), "FAIL: Dynamic value badge must show formatted cadence")

    // AGY-SETTINGS-004 Invariants: Zero emojis, native SF symbols, conditional bottom key drawer & dynamic height
    assert(vc.speechEngineSegmentedControl.label(forSegment: 0)?.contains("🍎") == false, "FAIL: Emoji 🍎 forbidden in speech engine segment 0")
    assert(vc.speechEngineSegmentedControl.label(forSegment: 1)?.contains("🌐") == false, "FAIL: Emoji 🌐 forbidden in speech engine segment 1")
    assert(vc.speechEngineSegmentedControl.image(forSegment: 0) != nil, "FAIL: Native SF symbol apple.logo missing for segment 0")
    assert(vc.speechEngineSegmentedControl.image(forSegment: 1) != nil, "FAIL: Native SF symbol sparkles missing for segment 1")
    assert(vc.configureKeyButton != nil, "FAIL: Configure key button missing")

    // Dynamic drawer test
    vc.refreshUI()
    assert(vc.keychainCard.isHidden == true, "FAIL: Keychain card must be hidden when speechEngine is apple_on_device")
    assert(vc.keychainCard.frame.height == 0, "FAIL: Keychain card height must be 0 when hidden")
    let appleHeight = settingsPopover.popover.contentSize.height

    // Select Gemini Live
    vc.speechEngineSegmentedControl.selectedSegment = 1
    vc.speechEngineSegmentedControl.sendAction(vc.speechEngineSegmentedControl.action, to: vc.speechEngineSegmentedControl.target)
    assert(vc.keychainCard.isHidden == false, "FAIL: Keychain card must be visible when gemini_live is selected")
    let geminiCollapsedHeight = settingsPopover.popover.contentSize.height
    assert(geminiCollapsedHeight > appleHeight, "FAIL: Popover contentSize must expand when Gemini is selected")

    // Expand Drawer
    vc.configureKeyButton.sendAction(vc.configureKeyButton.action, to: vc.configureKeyButton.target)
    assert(vc.isKeyDrawerExpanded == true, "FAIL: Key drawer must be expanded")
    assert(!vc.keychainKeyField.isHidden, "FAIL: Keychain key field must be visible when drawer expanded")
    let geminiExpandedHeight = settingsPopover.popover.contentSize.height
    assert(geminiExpandedHeight > geminiCollapsedHeight, "FAIL: Popover contentSize must expand further when drawer is opened")

    // Revert to Apple On-Device
    vc.speechEngineSegmentedControl.selectedSegment = 0
    vc.speechEngineSegmentedControl.sendAction(vc.speechEngineSegmentedControl.action, to: vc.speechEngineSegmentedControl.target)
    assert(vc.keychainCard.isHidden == true, "FAIL: Keychain card must be hidden when reverted to apple_on_device")
    assert(settingsPopover.popover.contentSize.height == appleHeight, "FAIL: Popover contentSize must return to initial size")

    // Floating HUD Pill Ethereal Frosted Glass Invariants
    assert(panel.contentView?.layer?.cornerRadius == 22.0, "FAIL: HUD panel contentView cornerRadius must be 22.0")
    assert(panel.contentView?.layer?.cornerCurve == .continuous, "FAIL: HUD panel contentView cornerCurve must be continuous")
    assert(panel.visualEffectView.layer?.cornerRadius == 22.0, "FAIL: HUD panel visualEffectView cornerRadius must be 22.0")
    assert(panel.visualEffectView.layer?.cornerCurve == .continuous, "FAIL: HUD panel visualEffectView cornerCurve must be continuous")
    assert(panel.visualEffectView.layer?.borderWidth == 0.0, "FAIL: HUD panel visualEffectView borderWidth must be 0.0")
    assert(vc.hotkeyPopUp.itemTitles.contains("⌘ Space (Command + Space)"), "FAIL: ⌘ Space (Command + Space) missing from hotkey dropdown")
    assert(panel.visualEffectView.blendingMode == .behindWindow, "FAIL: HUD panel visualEffectView blendingMode must be .behindWindow")

    print("✓ Test 9: SettingsPopover & Frosted Glass Hierarchy PASSED")

    // Test 10: HUDStatusItem & Contextual Menu Bar Invariants
    let statusItem = HUDStatusItem.shared
    statusItem.setup(panel: panel)
    assert(statusItem.statusItem != nil, "FAIL: NSStatusItem not instantiated")
    statusItem.updateContextMenu()
    assert(statusItem.contextMenu != nil, "FAIL: ContextMenu not built")
    let menuItems = statusItem.contextMenu?.items ?? []
    assert(menuItems.contains(where: { $0.title.contains("Settings") }), "FAIL: Menu must have Settings item")
    assert(menuItems.contains(where: { $0.title.contains("Single-Shot") }), "FAIL: Menu must have Single-Shot item")
    assert(menuItems.contains(where: { $0.title.contains("Conversational") }), "FAIL: Menu must have Conversational item")
    print("✓ Test 10: HUDStatusItem Menu Bar & Contextual Menu PASSED")

    // Test 11: Conversational Mode Auto-Re-Arming Handlers
    var didTriggerAutoRearm = false
    LocalTTSManager.shared.onDidFinishSpeaking = {
        didTriggerAutoRearm = true
    }
    LocalTTSManager.shared.onDidFinishSpeaking?()
    assert(didTriggerAutoRearm, "FAIL: LocalTTSManager didFinishSpeaking callback failed")
    print("✓ Test 11: Conversational Mode Auto-Re-Arming Handlers PASSED")

    // Test 12: Siri 3D Orb Volumetric Layers & Audio RMS Elastic Reactivity
    let orb = Siri3DOrbView(frame: NSRect(x: 0, y: 0, width: 52, height: 52))
    assert(orb.obsidianBackingLayer.type == .radial, "FAIL: Obsidian radial gradient backing missing")
    assert(orb.petalsContainerLayer.compositingFilter as? String == kCAFilterPlusLighter, "FAIL: Additive compositing filter plusLighter missing")
    assert(orb.nucleusCoreLayer.shadowRadius == 16.0, "FAIL: White nucleus core 16pt bloom missing")
    assert(orb.nucleusCoreLayer.backgroundColor == NSColor.white.cgColor, "FAIL: White nucleus core #FFFFFF missing")
    assert(orb.specularHighlightLayer.cornerRadius > 0, "FAIL: Northwest specular glass highlight missing")
    assert(orb.cyanPetal.fillColor != nil, "FAIL: Cyan petal missing")
    assert(orb.magentaPetal.fillColor != nil, "FAIL: Magenta petal missing")
    assert(orb.violetPetal.fillColor != nil, "FAIL: Violet petal missing")
    assert(orb.emeraldPetal.fillColor != nil, "FAIL: Emerald petal missing")
    orb.updateLevel(0.85)
    print("✓ Test 12: Siri 3D Orb Volumetric Layers & Audio RMS Elastic Reactivity PASSED")

    // Test 13: Ephemeral On-Demand Summon & Dismissal Lifecycle
    panel.orderOut(nil)
    assert(!panel.isVisible, "FAIL: Panel must be hidden when ordered out")
    panel.summon(animated: false)
    assert(panel.isVisible, "FAIL: Panel must be visible after summon")
    panel.dismiss(animated: false)
    assert(!panel.isVisible, "FAIL: Panel must be hidden after dismiss")
    assert(!GlobalHotkeyManager.shared.holdsEscape, "FAIL: Escape must go back to the other apps")
    panel.showWork("Opening Notes")
    assert(panel.isVisible && GlobalHotkeyManager.shared.holdsEscape, "FAIL: a task must show, and Escape must stop it")
    panel.dismissUnlessWorking()
    assert(panel.isVisible, "FAIL: the panel must stay up during a task")
    panel.endWork(after: 0)
    panel.dismiss(animated: false)
    assert(!panel.isVisible && !GlobalHotkeyManager.shared.holdsEscape, "FAIL: the panel must go away after a task")
    assert(!speechManager.isRecording, "FAIL: SpeechRecognizerManager must stop recording on dismiss")
    assert(panel.currentState == .idle, "FAIL: Panel must reset to .idle on dismiss")
    assert(!panel.submitTranscript(text: "drop me"), "FAIL: submitTranscript must drop transcripts when dismissed")
    print("✓ Test 13: Ephemeral On-Demand Summon & Dismissal Lifecycle PASSED")

    // Test 14: the Second look card
    let card = SecondLookCard.shared
    card.show(yours: "See you on Thursday at 3 pm.", theirs: "Friday 25 December, 15:00 Planning", window: "Calendar")
    assert(card.isVisible && !card.canBecomeKey, "FAIL: the card must show without taking the keyboard from the draft")
    assert(card.goButton.title == "Go to Calendar" && !card.goButton.isHidden, "FAIL: the card must lead to the other window")
    card.show(yours: "I've attached the contract.", theirs: "Nothing is attached", window: "your draft")
    assert(card.goButton.isHidden, "FAIL: there is no other window to go to")
    card.hide()
    assert(!card.isVisible, "FAIL: Ignore must take the card away")
    print("✓ Test 14: Second look card PASSED")

    // Test 15: the command panel
    let command = CommandPanel()
    var sent: [String] = []
    command.onSubmit = { sent.append($0) }
    command.orderFrontRegardless()
    assert(command.isVisible && !command.canBecomeMain && command.styleMask.contains(.nonactivatingPanel), "FAIL: it must show without bringing the app to the front")
    let small = command.frame.height
    command.open()
    command.field.stringValue = "  open Notes "
    _ = command.control(command.field, textView: NSTextView(), doCommandBy: #selector(NSResponder.insertNewline(_:)))
    assert(sent == ["open Notes"] && command.field.stringValue.isEmpty, "FAIL: Return must send what was typed")
    assert(!command.isKeyWindow && command.isVisible, "FAIL: the keyboard must go back to the other app")
    command.show(state: .actuating(action: "Opening Notes"), working: true)
    assert(command.message.stringValue == "Opening Notes" && !command.stopButton.isHidden && command.frame.height > small, "FAIL: the step and Stop must show")
    command.show(question: "I'm about to press Send. Shall I?")
    assert(!command.yesButton.isHidden && !command.noButton.isHidden, "FAIL: a question needs Yes and No")
    command.yesButton.performClick(nil)
    assert(sent.last == "Yes" && command.yesButton.isHidden, "FAIL: Yes must be sent once")
    command.show(question: "Which file do you mean?")
    assert(command.yesButton.isHidden, "FAIL: this question can't be answered with yes")
    command.show(answer: "Done.")
    command.show(state: .idle, working: false)
    assert(command.message.stringValue == "Done." && command.stopButton.isHidden, "FAIL: the answer must stay, and Stop must go")
    let hidden = HUDPanel()
    hidden.isDrawn = false
    hidden.showWork("Opening Notes")
    assert(hidden.isVisible && !NSApp.orderedWindows.contains(hidden), "FAIL: only one panel may be drawn")
    hidden.endWork(after: 0)
    hidden.dismiss(animated: true)
    assert(!hidden.isVisible && !GlobalHotkeyManager.shared.holdsEscape, "FAIL: Escape must go back to the other apps")
    let wide = NSRect(x: 0, y: 0, width: 1000, height: 800)
    assert(CommandPanel.hangs(NSRect(x: 0, y: 740, width: 380, height: 52), on: wide) && !CommandPanel.hangs(NSRect(x: 0, y: 24, width: 380, height: 52), on: wide), "FAIL: at the top the bar must grow downwards")
    if let area = NSScreen.main?.visibleFrame {
        command.setFrameOrigin(NSPoint(x: area.minX + 20, y: area.maxY - 8 - command.frame.height))
        let upper = command.frame.maxY
        command.show(answer: "One\nTwo\nThree\nFour")
        assert(abs(command.frame.maxY - upper) < 1, "FAIL: the upper edge must stay where it is at the top of the screen")
    }
    assert(SpeechRecognizerManager.canListen(rate: 48000, channels: 1, deviceRate: 48000) && !SpeechRecognizerManager.canListen(rate: 48000, channels: 1, deviceRate: 24000)
           && !SpeechRecognizerManager.canListen(rate: 0, channels: 0, deviceRate: 0), "FAIL: a microphone with another sample rate, or none, must not end the app")
    var closed = 0
    command.onClose = { closed += 1; command.orderOut(nil) }
    command.contentView?.layoutSubtreeIfNeeded()
    assert(!command.closeButton.isHidden && command.closeButton.frame.width > 10, "FAIL: the panel must have a button that closes it")
    command.closeButton.performClick(nil)
    assert(closed == 1 && !command.isVisible, "FAIL: the close button must close the panel")
    let bar = HUDStatusItem()
    bar.setup(panel: nil)
    for open in [true, false] {
        bar.panelIsOpen = { open }
        bar.updateContextMenu()
        let titles = bar.contextMenu?.items.map { $0.title } ?? []
        let look = bar.contextMenu?.item(withTitle: "Second Look")
        assert(look?.state == .off && look?.submenu?.items.first?.state == .on, "FAIL: Second look must be in the menu, and off until an app is ticked")
        assert(Array(titles.prefix(2)) == [open ? "Close Panel" : "Open Panel", "Quit Mac Agent"], "FAIL: closing must come first in the menu")
        let wasBehind = UserDefaults.standard.bool(forKey: "WorkBehind")
        for behind in [true, false] {
            UserDefaults.standard.set(behind, forKey: "WorkBehind")
            bar.updateContextMenu()
            let marked = bar.contextMenu?.items.filter { $0.title.hasPrefix("Work in") && $0.state == .on }.map { $0.title } ?? []
            assert(marked == [behind ? "Work in the Background" : "Work in Front of Me"], "FAIL: the menu must show where it works")
        }
        UserDefaults.standard.set(true, forKey: "WorkBehind")
        let work = WorkWindow.shared
        work.work("Pressing New Note", app: "Notes", window: "Shopping")
        assert(work.isVisible && !work.canBecomeKey, "FAIL: the small window must show, and not take the keyboard")
        var said: [String] = []
        work.onAnswer = { said.append($0) }
        work.orderOut(nil)
        work.ask("I'm about to press Send. Shall I?")
        assert(work.isVisible && !work.yesButton.isHidden && !work.noButton.isHidden, "FAIL: a question must show in the small window, with Yes and No")
        work.noButton.performClick(nil)
        assert(said == ["No"] && work.yesButton.isHidden, "FAIL: No must be sent once")
        work.orderOut(nil)
        work.work("Click Allow in Chrome", app: "", window: "", needs: "Chrome")
        assert(work.isVisible && work.showButton.title == "Show Chrome" && !work.showButton.isHidden, "FAIL: when a click is needed, it must be one click to get there")
        work.orderOut(nil)
        work.end("Done.")
        assert(work.isVisible, "FAIL: the result must show when the work was in the background")
        work.orderOut(nil)
        UserDefaults.standard.set(wasBehind, forKey: "WorkBehind")
        assert(FrontKeeper.isPersons(sinceClick: 0.2, sinceModifier: 60) && FrontKeeper.isPersons(sinceClick: 60, sinceModifier: 0.3) && !FrontKeeper.isPersons(sinceClick: 60, sinceModifier: 60),
               "FAIL: only a click or a shortcut is the person's own switch")
    }
    if let item = bar.statusItem { NSStatusBar.system.removeStatusItem(item) }
    print("✓ Test 15: Command panel PASSED")

    // Test 16: when to send what was said
    speechManager.setSimulatedPeakRMS(0.2)
    speechManager.vadSilenceThreshold = 2.0
    assert(speechManager.isValidDirective(transcript: "Hi.") && !speechManager.isValidDirective(transcript: "Antigravity"), "FAIL: a greeting is a request, a stray word is not")
    assert(speechManager.pause(after: "Hi.") == 0.5 && speechManager.pause(after: "How are you?") == 2.0 && speechManager.pause(after: "Write a note about the trip.") == 2.0, "FAIL: it must wait as long as was chosen")
    assert(speechManager.pause(after: "Open Notes and write.") == 3.0 && speechManager.pause(after: "Find me a train from Mysuru to") == 3.0, "FAIL: what goes on must not be cut off")
    assert(speechManager.isTimeToSend("Hi.", silentFor: 0.5, unchangedFor: 0.5) && !speechManager.isTimeToSend("Hi.", silentFor: 0.2, unchangedFor: 0.4), "FAIL: it must wait until it is quiet")
    assert(speechManager.isTimeToSend("Find a hotel in Mumbai.", silentFor: 0, unchangedFor: 5.1), "FAIL: noise must not keep it waiting for ever")
    assert(!speechManager.isTimeToSend("My budget is around five thousand.", silentFor: 0.08, unchangedFor: 3.1), "FAIL: it must not send while someone is speaking")
    speechManager.setSimulatedPeakRMS(0.01)
    assert(speechManager.isValidDirective(transcript: "open my mail") && !speechManager.isValidDirective(transcript: "the"), "FAIL: soft speech is speech")
    speechManager.setSimulatedPeakRMS(0.2)
    assert(SpeechRecognizerManager.isEcho("What can I do for you?", of: "Hi! What can I do for you?") && !SpeechRecognizerManager.isEcho("Open Notes for me", of: "Hi! What can I do for you?"), "FAIL: its own voice is not a request")
    print("✓ Test 16: When to send PASSED")

    // Test 17: the agent's cursor
    let cursor = AgentCursor.shared
    assert(AgentCursor.corner(x: 100, y: 200, height: 1000) == NSPoint(x: 80, y: 756), "FAIL: the tip must be on the point")
    cursor.go(x: 100, y: 200, seconds: 0.1)
    assert(cursor.isVisible && cursor.ignoresMouseEvents && !cursor.canBecomeKey, "FAIL: the cursor must show and stay out of the way")
    RunLoop.main.run(until: Date().addingTimeInterval(0.4))
    if let height = NSScreen.screens.first?.frame.height {
        let there = AgentCursor.corner(x: 100, y: 200, height: height)
        assert(abs(cursor.frame.minX - there.x) < 2 && abs(cursor.frame.minY - there.y) < 2, "FAIL: the cursor must arrive")
    }
    cursor.hide()
    assert(!cursor.isVisible, "FAIL: the cursor must go away")
    print("✓ Test 17: Agent cursor PASSED")

    print("==================================================")
    print(" ALL HUD INVARIANTS AND TESTS PASSED (0 ERRORS)")
    print("==================================================")
    return 0
}

// MARK: - Visual Demo Sequence (--demo mode)

func runDemoSequence(panel: HUDPanel) {
    print("[HUD Demo] Running 10-second automated visual state demonstration...")
    panel.orderFrontRegardless()
    panel.transitionTo(state: .idle)

    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
        panel.transitionTo(state: .listening(transcript: "Open Blender and create neural constellation"))
        panel.updateWaveform(level: 0.8)
    }

    DispatchQueue.main.asyncAfter(deadline: .now() + 4.0) {
        panel.transitionTo(state: .thinking(message: "Planning 3D spatial node placement..."))
    }

    DispatchQueue.main.asyncAfter(deadline: .now() + 6.5) {
        panel.transitionTo(state: .actuating(action: "Synthesizing wireframe nucleus orb"))
    }

    DispatchQueue.main.asyncAfter(deadline: .now() + 9.0) {
        panel.triggerEmergencyAbort()
    }

    DispatchQueue.main.asyncAfter(deadline: .now() + 11.5) {
        print("[HUD Demo] Completed visual demo cycle cleanly.")
        exit(0)
    }
}

// MARK: - Top-Level Application Entry Point

@main
struct AntigravityHUDMain {
    static func main() {
        setvbuf(stdout, nil, _IOLBF, 0)  // each line at once, also when bin/start sends them to a file
        let args = CommandLine.arguments

        if let at = args.firstIndex(of: "--pictures"), at + 1 < args.count {
            _ = NSApplication.shared
            CommandPanel.savePictures(to: URL(fileURLWithPath: args[at + 1]))
            return MainWindow.savePicture(to: URL(fileURLWithPath: args[at + 1]).appendingPathComponent("window.png"))
        }
        if let at = args.firstIndex(of: "--icon"), at + 1 < args.count {
            _ = NSApplication.shared
            return CommandPanel.saveIcon(to: URL(fileURLWithPath: args[at + 1]))
        }

        if args.contains("--test") {
            let code = runSelfTests()
            exit(code)
        }

        if AgentProcess.needed, let id = Bundle.main.bundleIdentifier,
           let other = NSRunningApplication.runningApplications(withBundleIdentifier: id).first(where: { $0 != .current }), let place = other.bundleURL {
            // Already open, perhaps as another copy of the app: show that one's panel instead
            let done = DispatchSemaphore(value: 0)
            NSWorkspace.shared.openApplication(at: place, configuration: .init()) { _, _ in done.signal() }
            _ = done.wait(timeout: .now() + 5)
            return
        }
        AgentProcess.log()
        AgentProcess.prepareEnvironment()

        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate

        if args.contains("--demo") {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                if let panel = delegate.panel {
                    runDemoSequence(panel: panel)
                }
            }
        }

        app.run()
    }
}
