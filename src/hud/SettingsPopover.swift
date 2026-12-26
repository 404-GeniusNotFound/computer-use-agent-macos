//
//  SettingsPopover.swift
//  Antigravity OS - Presentation Layer
//
//  Apple Control Center Glassmorphism Redesign
//  Brand Contract: DESIGN.md (Frosted Glass Vibrancy, Specular Highlights)
//

import Cocoa
import AppKit
import AVFoundation

// MARK: - Control Center Frosted Capsule Card View

final class ControlCenterCardView: NSView {
    override var isFlipped: Bool { true }  // the places below count from the top

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        setupCard()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        setupCard()
    }

    private func setupCard() {
        wantsLayer = true
        layer?.backgroundColor = NSColor(white: 1.0, alpha: 0.08).cgColor
        layer?.cornerRadius = 14.0
        layer?.cornerCurve = .continuous
        layer?.masksToBounds = true
        layer?.borderWidth = 0.5
        layer?.borderColor = NSColor(white: 1.0, alpha: 0.12).cgColor
    }
}

// MARK: - Circular Frosted Icon Well View (32x32)

final class CircularIconWellView: NSView {
    private let imageView = NSImageView()

    init(symbolName: String, frame: NSRect = NSRect(x: 0, y: 0, width: 32, height: 32)) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = NSColor.white.cgColor
        layer?.cornerRadius = 16.0
        layer?.cornerCurve = .continuous
        layer?.masksToBounds = true
        layer?.borderWidth = 0.5
        layer?.borderColor = NSColor(white: 1.0, alpha: 0.15).cgColor

        imageView.frame = NSRect(x: 6, y: 6, width: 20, height: 20)
        let symbolConfig = NSImage.SymbolConfiguration(pointSize: 13, weight: .semibold)
        if let img = NSImage(systemSymbolName: symbolName, accessibilityDescription: nil)?.withSymbolConfiguration(symbolConfig) {
            imageView.image = img
            imageView.contentTintColor = NSColor.systemBlue
        }
        addSubview(imageView)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }
}

// MARK: - Flipped Container View for Top-Down Control Center Layout

final class FlippedLayoutView: NSView {
    override var isFlipped: Bool { return true }
}

// MARK: - Settings Popover Container & Controller

final class SettingsPopover: NSObject, NSPopoverDelegate {
    static let shared = SettingsPopover()

    let popover = NSPopover()
    let viewController = SettingsViewController()

    override init() {
        super.init()
        popover.contentViewController = viewController
        viewController.popover = popover
        popover.behavior = .transient
        popover.animates = true
        popover.appearance = NSAppearance(named: .vibrantDark)
        popover.contentSize = NSSize(width: 380, height: 760)
        popover.delegate = self
    }

    var isShown: Bool {
        return popover.isShown
    }

    func show(relativeTo positioningRect: NSRect, of positioningView: NSView, preferredEdge: NSRectEdge) {
        viewController.refreshUI()
        popover.show(relativeTo: positioningRect, of: positioningView, preferredEdge: preferredEdge)
    }

    func toggle(relativeTo positioningRect: NSRect, of positioningView: NSView, preferredEdge: NSRectEdge) {
        if popover.isShown {
            popover.performClose(nil)
        } else {
            show(relativeTo: positioningRect, of: positioningView, preferredEdge: preferredEdge)
        }
    }

    func close() {
        if popover.isShown {
            popover.performClose(nil)
        }
    }
}

// MARK: - Settings View Controller

final class SettingsViewController: NSViewController {

    weak var popover: NSPopover?

    // Visual Material
    var visualEffectView: NSVisualEffectView!
    var scrollView: NSScrollView!
    var documentView: FlippedLayoutView!

    // Header Components
    var headerView: NSView!
    var titleLabel: NSTextField!
    var subtitleLabel: NSTextField!

    // Section 1: Speech Engine Card ([ Apple On-Device ] vs [ Gemini Intelligence ])
    var speechEngineCard: ControlCenterCardView!
    var speechEngineSegmentedControl: NSSegmentedControl!
    var speechEngineDescriptionLabel: NSTextField!

    // Section 2: Voice Synthesis Card (Ava Premium, Samantha, Daniel, Karen, Rishi)
    var voiceCard: ControlCenterCardView!
    var voicePopUp: NSPopUpButton!
    var testVoiceButton: NSButton!
    var downloadVoiceButton: NSButton!

    // Section 3: Silence Detection (VAD) Slider Card
    var vadCard: ControlCenterCardView!
    var vadHeaderLabel: NSTextField!
    var vadValueBadge: NSTextField!
    var vadSlider: NSSlider!
    var vadSnappyLabel: NSTextField!
    var vadPatientLabel: NSTextField!
    var vadBalancedLabel: NSTextField!

    // Section 4: Turn-Taking Mode Card
    var modeCard: ControlCenterCardView!
    var modeSegmentedControl: NSSegmentedControl!
    var modeDescriptionLabel: NSTextField!

    var permissionCard: ControlCenterCardView!
    var permissionControl: NSSegmentedControl!

    // Section 5: Hotkey Card
    var hotkeyCard: ControlCenterCardView!
    var hotkeyPopUp: NSPopUpButton!

    // Section 6: Acoustic Feedback / Chime Selector
    var chimeCard: ControlCenterCardView!
    var chimePopUp: NSPopUpButton!

    // Section 7: Secure Keychain Card (Gemini API Key) - Collapsible Drawer at the Bottom
    var keychainCard: ControlCenterCardView!
    var configureKeyButton: NSButton!
    var isKeyDrawerExpanded: Bool = false
    var keychainKeyField: NSSecureTextField!
    var saveKeyButton: NSButton!
    var clearKeyButton: NSButton!
    var googleAIStudioButton: NSButton!
    var keyStatusLabel: NSTextField!

    // Footer
    var footerLabel: NSTextField!

    // Available Voices Cache
    private var installedVoices: [AVSpeechSynthesisVoice] = []
    var isAvaInstalled: Bool = false

    override func loadView() {
        let root = NSView(frame: NSRect(x: 0, y: 0, width: 380, height: 760))
        root.wantsLayer = true
        root.layer?.cornerRadius = 22.0
        root.layer?.cornerCurve = .continuous
        root.layer?.masksToBounds = true
        self.view = root

        setupVisualEffect()
        setupControls()
        refreshUI()
    }

    private func setupVisualEffect() {
        visualEffectView = NSVisualEffectView(frame: view.bounds)
        visualEffectView.material = .popover
        visualEffectView.blendingMode = .behindWindow
        visualEffectView.state = .active
        visualEffectView.wantsLayer = true
        visualEffectView.layer?.cornerRadius = 22.0
        visualEffectView.layer?.cornerCurve = .continuous
        visualEffectView.layer?.masksToBounds = true
        visualEffectView.layer?.borderWidth = 0.5
        visualEffectView.layer?.borderColor = NSColor(white: 1.0, alpha: 0.25).cgColor
        visualEffectView.autoresizingMask = [.width, .height]
        view.addSubview(visualEffectView)
    }

    private func setupControls() {
        scrollView = NSScrollView(frame: visualEffectView.bounds)
        scrollView.drawsBackground = false
        scrollView.contentView.drawsBackground = false
        scrollView.hasVerticalScroller = true
        scrollView.hasHorizontalScroller = false
        scrollView.autohidesScrollers = true
        scrollView.autoresizingMask = [.width, .height]
        visualEffectView.addSubview(scrollView)

        documentView = FlippedLayoutView(frame: NSRect(x: 0, y: 0, width: 380, height: 760))
        scrollView.documentView = documentView

        let cardWidth: CGFloat = 344.0
        let cardX: CGFloat = 18.0

        // --- TOP HEADER ---
        headerView = NSView(frame: NSRect(x: cardX, y: 18, width: cardWidth, height: 22))
        titleLabel = makeLabel(text: "Antigravity Settings", font: .systemFont(ofSize: 15, weight: .bold), color: .white)
        titleLabel.frame = NSRect(x: 0, y: 0, width: cardWidth, height: 22)
        headerView.addSubview(titleLabel)

        subtitleLabel = makeLabel(text: "", font: .systemFont(ofSize: 11, weight: .regular), color: .clear)
        subtitleLabel.isHidden = true
        headerView.addSubview(subtitleLabel)
        documentView.addSubview(headerView)

        // --- SECTION 1: SPEECH ENGINE CARD ---
        speechEngineCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 56, width: cardWidth, height: 94))
        let engineIcon = CircularIconWellView(symbolName: "cpu.fill", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        speechEngineCard.addSubview(engineIcon)

        let engineTitle = makeLabel(text: "Speech Engine", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        engineTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        speechEngineCard.addSubview(engineTitle)

        speechEngineSegmentedControl = NSSegmentedControl(labels: ["Apple On-Device", "Gemini Intelligence", "Open"], trackingMode: .selectOne, target: self, action: #selector(speechEngineChanged(_:)))
        speechEngineSegmentedControl.frame = NSRect(x: 14, y: 55, width: 316, height: 26)
        speechEngineSegmentedControl.segmentStyle = .texturedRounded
        let symConfig = NSImage.SymbolConfiguration(pointSize: 11, weight: .medium)
        if let appleImg = NSImage(systemSymbolName: "apple.logo", accessibilityDescription: "Apple")?.withSymbolConfiguration(symConfig) {
            speechEngineSegmentedControl.setImage(appleImg, forSegment: 0)
        }
        if let geminiImg = NSImage(systemSymbolName: "sparkles", accessibilityDescription: "Gemini")?.withSymbolConfiguration(symConfig) {
            speechEngineSegmentedControl.setImage(geminiImg, forSegment: 1)
        }
        for (segment, width) in [118.0, 136.0, 60.0].enumerated() {
            speechEngineSegmentedControl.setWidth(width, forSegment: segment)
        }
        speechEngineSegmentedControl.setAccessibilityLabel("Speech Engine Selector: Apple On-Device, Gemini Intelligence or an open model on this Mac")
        speechEngineCard.addSubview(speechEngineSegmentedControl)

        speechEngineDescriptionLabel = makeLabel(text: "", font: .systemFont(ofSize: 10, weight: .regular), color: .clear)
        speechEngineDescriptionLabel.isHidden = true
        speechEngineCard.addSubview(speechEngineDescriptionLabel)
        documentView.addSubview(speechEngineCard)

        // --- SECTION 2: VOICE SYNTHESIS CARD ---
        voiceCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 166, width: cardWidth, height: 94))
        let voiceIcon = CircularIconWellView(symbolName: "waveform", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        voiceCard.addSubview(voiceIcon)

        let voiceTitle = makeLabel(text: "Voice", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        voiceTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        voiceCard.addSubview(voiceTitle)

        voicePopUp = NSPopUpButton(frame: NSRect(x: 14, y: 55, width: 236, height: 26), pullsDown: false)
        populateVoices()
        voicePopUp.target = self
        voicePopUp.action = #selector(voiceChanged(_:))
        voicePopUp.setAccessibilityLabel("Voice Selector Dropdown")
        voiceCard.addSubview(voicePopUp)

        testVoiceButton = NSButton(frame: NSRect(x: 256, y: 55, width: 74, height: 26))
        testVoiceButton.title = "Test"
        let playConfig = NSImage.SymbolConfiguration(pointSize: 9, weight: .bold)
        testVoiceButton.image = NSImage(systemSymbolName: "play.fill", accessibilityDescription: "Test Voice")?.withSymbolConfiguration(playConfig)
        testVoiceButton.imagePosition = .imageLeading
        testVoiceButton.bezelStyle = .rounded
        testVoiceButton.font = .systemFont(ofSize: 11, weight: .semibold)
        testVoiceButton.target = self
        testVoiceButton.action = #selector(testVoiceClicked(_:))
        testVoiceButton.toolTip = "Listen to real-time speech sample using selected voice"
        testVoiceButton.setAccessibilityLabel("Test Voice Audio Preview")
        voiceCard.addSubview(testVoiceButton)

        downloadVoiceButton = NSButton(frame: NSRect(x: 14, y: 88, width: 316, height: 20))
        downloadVoiceButton.title = "Ava (Download from System Settings) ↗"
        let dlConfig = NSImage.SymbolConfiguration(pointSize: 10, weight: .medium)
        downloadVoiceButton.image = NSImage(systemSymbolName: "arrow.down.circle", accessibilityDescription: "Download")?.withSymbolConfiguration(dlConfig)
        downloadVoiceButton.imagePosition = .imageLeading
        downloadVoiceButton.isBordered = false
        downloadVoiceButton.font = .systemFont(ofSize: 10.5, weight: .medium)
        downloadVoiceButton.contentTintColor = NSColor.systemBlue
        downloadVoiceButton.target = self
        downloadVoiceButton.action = #selector(openVoiceSettingsClicked(_:))
        downloadVoiceButton.toolTip = "Open macOS Spoken Content settings to download Ava neural voice"
        downloadVoiceButton.setAccessibilityLabel("Download Ava in System Settings")
        downloadVoiceButton.isHidden = isAvaInstalled
        voiceCard.addSubview(downloadVoiceButton)
        documentView.addSubview(voiceCard)

        // --- SECTION 3: SILENCE DETECTION (VAD) SLIDER CARD ---
        vadCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 276, width: cardWidth, height: 106))
        let vadIcon = CircularIconWellView(symbolName: "timer", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        vadCard.addSubview(vadIcon)

        vadHeaderLabel = makeLabel(text: "Wait Before Sending", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        vadHeaderLabel.frame = NSRect(x: 54, y: 20, width: 136, height: 18)
        vadCard.addSubview(vadHeaderLabel)

        vadValueBadge = makeLabel(text: "2.0s Natural (Default)", font: .systemFont(ofSize: 11, weight: .semibold), color: .white)
        vadValueBadge.alignment = .center
        vadValueBadge.wantsLayer = true
        vadValueBadge.layer?.backgroundColor = NSColor(white: 1.0, alpha: 0.12).cgColor
        vadValueBadge.layer?.cornerRadius = 11.0
        vadValueBadge.layer?.cornerCurve = .continuous
        vadValueBadge.layer?.borderWidth = 0.5
        vadValueBadge.layer?.borderColor = NSColor(white: 1.0, alpha: 0.15).cgColor
        vadValueBadge.frame = NSRect(x: 192, y: 18, width: 138, height: 22)
        vadCard.addSubview(vadValueBadge)

        vadSlider = NSSlider(value: 2.0, minValue: 0.8, maxValue: 4.0, target: self, action: #selector(vadSliderChanged(_:)))
        vadSlider.frame = NSRect(x: 14, y: 55, width: 316, height: 20)
        vadSlider.isContinuous = true
        vadSlider.setAccessibilityLabel("Voice Activity Silence Slider")
        vadCard.addSubview(vadSlider)

        let hareConfig = NSImage.SymbolConfiguration(pointSize: 11, weight: .medium)
        let hareImgView = NSImageView(frame: NSRect(x: 14, y: 80, width: 14, height: 14))
        if let hareImg = NSImage(systemSymbolName: "hare.fill", accessibilityDescription: "Snappy")?.withSymbolConfiguration(hareConfig) {
            hareImgView.image = hareImg
            hareImgView.contentTintColor = NSColor(white: 1.0, alpha: 0.70)
        }
        vadCard.addSubview(hareImgView)

        vadSnappyLabel = makeLabel(text: "0.8s Snappy", font: .systemFont(ofSize: 10, weight: .regular), color: NSColor(white: 1.0, alpha: 0.60))
        vadSnappyLabel.frame = NSRect(x: 32, y: 79, width: 76, height: 16)
        vadCard.addSubview(vadSnappyLabel)

        vadBalancedLabel = makeLabel(text: "2.0s Natural (Default)", font: .systemFont(ofSize: 10, weight: .regular), color: NSColor(white: 1.0, alpha: 0.50))
        vadBalancedLabel.alignment = .center
        vadBalancedLabel.frame = NSRect(x: 102, y: 79, width: 140, height: 16)
        vadCard.addSubview(vadBalancedLabel)

        vadPatientLabel = makeLabel(text: "4.0s Patient", font: .systemFont(ofSize: 10, weight: .regular), color: NSColor(white: 1.0, alpha: 0.60))
        vadPatientLabel.alignment = .right
        vadPatientLabel.frame = NSRect(x: 242, y: 79, width: 70, height: 16)
        vadCard.addSubview(vadPatientLabel)

        let tortoiseConfig = NSImage.SymbolConfiguration(pointSize: 11, weight: .medium)
        let tortoiseImgView = NSImageView(frame: NSRect(x: 316, y: 80, width: 14, height: 14))
        if let tortoiseImg = NSImage(systemSymbolName: "tortoise.fill", accessibilityDescription: "Patient")?.withSymbolConfiguration(tortoiseConfig) {
            tortoiseImgView.image = tortoiseImg
            tortoiseImgView.contentTintColor = NSColor(white: 1.0, alpha: 0.70)
        }
        vadCard.addSubview(tortoiseImgView)
        documentView.addSubview(vadCard)

        // --- SECTION 4: TURN-TAKING MODE CARD ---
        modeCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 398, width: cardWidth, height: 94))
        let modeIcon = CircularIconWellView(symbolName: "bubble.left.and.bubble.right.fill", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        modeCard.addSubview(modeIcon)

        let modeTitle = makeLabel(text: "Turn-Taking", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        modeTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        modeCard.addSubview(modeTitle)

        modeSegmentedControl = NSSegmentedControl(labels: ["Single-Shot", "Conversational"], trackingMode: .selectOne, target: self, action: #selector(modeChanged(_:)))
        modeSegmentedControl.frame = NSRect(x: 14, y: 55, width: 316, height: 26)
        modeSegmentedControl.segmentStyle = .texturedRounded
        modeSegmentedControl.setAccessibilityLabel("Turn-Taking Mode Toggle")
        modeCard.addSubview(modeSegmentedControl)

        modeDescriptionLabel = makeLabel(text: "", font: .systemFont(ofSize: 10, weight: .regular), color: .clear)
        modeDescriptionLabel.isHidden = true
        modeCard.addSubview(modeDescriptionLabel)
        documentView.addSubview(modeCard)

        // --- WHEN IT ASKS ---
        permissionCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 398, width: cardWidth, height: 126))
        permissionCard.addSubview(CircularIconWellView(symbolName: "hand.raised.fill", frame: NSRect(x: 14, y: 13, width: 32, height: 32)))
        let permissionTitle = makeLabel(text: "Before a Risky Step", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        permissionTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        permissionCard.addSubview(permissionTitle)
        permissionControl = NSSegmentedControl(labels: ["Ask Me First", "Work on Its Own"], trackingMode: .selectOne, target: self, action: #selector(permissionChanged(_:)))
        permissionControl.frame = NSRect(x: 14, y: 55, width: 316, height: 26)
        permissionControl.segmentStyle = .texturedRounded
        permissionControl.setAccessibilityLabel("Before a risky step")
        permissionCard.addSubview(permissionControl)
        let permissionNote = NSTextField(wrappingLabelWithString: "On its own, it still asks before it pays, deletes for good, or sends something you didn't ask for.")
        permissionNote.font = .systemFont(ofSize: 10)
        permissionNote.textColor = NSColor(white: 1.0, alpha: 0.60)
        permissionNote.frame = NSRect(x: 14, y: 87, width: 316, height: 30)
        permissionCard.addSubview(permissionNote)
        documentView.addSubview(permissionCard)

        // --- SECTION 5: TRIGGER HOTKEY CARD ---
        hotkeyCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 508, width: cardWidth, height: 94))
        let hotkeyIcon = CircularIconWellView(symbolName: "keyboard", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        hotkeyCard.addSubview(hotkeyIcon)

        let hotkeyTitle = makeLabel(text: "Shortcut for Speaking", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        hotkeyTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        hotkeyCard.addSubview(hotkeyTitle)

        hotkeyPopUp = NSPopUpButton(frame: NSRect(x: 14, y: 55, width: 316, height: 26), pullsDown: false)
        hotkeyPopUp.addItem(withTitle: "⌃⌥ Space (Control + Option + Space)")
        hotkeyPopUp.lastItem?.representedObject = "control_option_space"
        hotkeyPopUp.addItem(withTitle: "None")
        hotkeyPopUp.lastItem?.representedObject = "none"
        hotkeyPopUp.addItem(withTitle: "⌘ Space (Command + Space)")
        hotkeyPopUp.lastItem?.representedObject = "command_space"
        hotkeyPopUp.addItem(withTitle: "⌃ Space (Control + Space)")
        hotkeyPopUp.lastItem?.representedObject = "control_space"
        hotkeyPopUp.addItem(withTitle: "⌥ Space (Option + Space)")
        hotkeyPopUp.lastItem?.representedObject = "option_space"
        hotkeyPopUp.addItem(withTitle: "⇧⌘ Space (Command + Shift + Space)")
        hotkeyPopUp.lastItem?.representedObject = "command_shift_space"
        hotkeyPopUp.target = self
        hotkeyPopUp.action = #selector(hotkeyChanged(_:))
        hotkeyPopUp.setAccessibilityLabel("Trigger Hotkey Selector")
        hotkeyCard.addSubview(hotkeyPopUp)
        let hotkeyNote = NSTextField(wrappingLabelWithString: "Hold the keys while you speak, and let go to send. Or tap them once, and it sends after your pause. In the empty bar, holding the space bar works too.")
        hotkeyNote.font = .systemFont(ofSize: 10)
        hotkeyNote.textColor = NSColor(white: 1.0, alpha: 0.60)
        hotkeyNote.frame = NSRect(x: 14, y: 87, width: 316, height: 42)
        hotkeyCard.addSubview(hotkeyNote)
        documentView.addSubview(hotkeyCard)

        // --- SECTION 6: ACOUSTIC FEEDBACK (CHIME) CARD ---
        chimeCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 618, width: cardWidth, height: 94))
        let chimeIcon = CircularIconWellView(symbolName: "bell.fill", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        chimeCard.addSubview(chimeIcon)

        let chimeTitle = makeLabel(text: "Acoustic Feedback", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        chimeTitle.frame = NSRect(x: 54, y: 20, width: 276, height: 18)
        chimeCard.addSubview(chimeTitle)

        chimePopUp = NSPopUpButton(frame: NSRect(x: 14, y: 55, width: 316, height: 26), pullsDown: false)
        let chimes = ["Tink", "Pop", "Bottle", "Purr", "Ping", "Submarine", "None"]
        for c in chimes {
            chimePopUp.addItem(withTitle: c)
        }
        chimePopUp.target = self
        chimePopUp.action = #selector(chimeChanged(_:))
        chimePopUp.setAccessibilityLabel("Chime Sound Selector")
        chimeCard.addSubview(chimePopUp)
        documentView.addSubview(chimeCard)

        // --- SECTION 7: SECURE KEYCHAIN CARD (Conditional Gemini Drawer at the Bottom) ---
        keychainCard = ControlCenterCardView(frame: NSRect(x: cardX, y: 728, width: cardWidth, height: 58))
        let keyIcon = CircularIconWellView(symbolName: "key.fill", frame: NSRect(x: 14, y: 13, width: 32, height: 32))
        keychainCard.addSubview(keyIcon)

        let keyTitle = makeLabel(text: "Gemini API Key", font: .systemFont(ofSize: 13, weight: .semibold), color: .white)
        keyTitle.frame = NSRect(x: 54, y: 20, width: 110, height: 18)
        keychainCard.addSubview(keyTitle)

        configureKeyButton = NSButton(frame: NSRect(x: 216, y: 16, width: 114, height: 26))
        configureKeyButton.title = "Configure Key..."
        configureKeyButton.bezelStyle = .rounded
        configureKeyButton.font = .systemFont(ofSize: 11, weight: .medium)
        configureKeyButton.target = self
        configureKeyButton.action = #selector(toggleKeyDrawer(_:))
        configureKeyButton.setAccessibilityLabel("Configure Gemini API Key")
        keychainCard.addSubview(configureKeyButton)

        keyStatusLabel = makeLabel(text: "No key saved", font: .systemFont(ofSize: 10, weight: .medium), color: NSColor(white: 1.0, alpha: 0.45))
        keyStatusLabel.frame = NSRect(x: 160, y: 21, width: 54, height: 16)
        keychainCard.addSubview(keyStatusLabel)

        keychainKeyField = NSSecureTextField(frame: NSRect(x: 14, y: 55, width: 196, height: 24))
        keychainKeyField.placeholderString = "Paste Gemini API Key (AIza...)"
        keychainKeyField.bezelStyle = .roundedBezel
        keychainKeyField.font = .systemFont(ofSize: 11)
        keychainKeyField.setAccessibilityLabel("Gemini API Key Secure Input")
        keychainKeyField.isHidden = true
        keychainCard.addSubview(keychainKeyField)

        saveKeyButton = NSButton(frame: NSRect(x: 216, y: 55, width: 56, height: 24))
        saveKeyButton.title = "Save"
        saveKeyButton.bezelStyle = .rounded
        saveKeyButton.font = .systemFont(ofSize: 11, weight: .semibold)
        saveKeyButton.target = self
        saveKeyButton.action = #selector(saveKeyClicked(_:))
        saveKeyButton.setAccessibilityLabel("Save Gemini API Key to Keychain")
        saveKeyButton.isHidden = true
        keychainCard.addSubview(saveKeyButton)

        clearKeyButton = NSButton(frame: NSRect(x: 276, y: 55, width: 54, height: 24))
        clearKeyButton.title = "Clear"
        clearKeyButton.bezelStyle = .rounded
        clearKeyButton.font = .systemFont(ofSize: 11, weight: .regular)
        clearKeyButton.target = self
        clearKeyButton.action = #selector(clearKeyClicked(_:))
        clearKeyButton.setAccessibilityLabel("Clear Gemini API Key from Keychain")
        clearKeyButton.isHidden = true
        keychainCard.addSubview(clearKeyButton)

        googleAIStudioButton = NSButton(frame: NSRect(x: 14, y: 86, width: 196, height: 20))
        googleAIStudioButton.title = "Get API Key in Google AI Studio ↗"
        let studioConfig = NSImage.SymbolConfiguration(pointSize: 10, weight: .medium)
        googleAIStudioButton.image = NSImage(systemSymbolName: "arrow.up.right.square", accessibilityDescription: "Google AI Studio")?.withSymbolConfiguration(studioConfig)
        googleAIStudioButton.imagePosition = .imageLeading
        googleAIStudioButton.isBordered = false
        googleAIStudioButton.font = .systemFont(ofSize: 10.5, weight: .medium)
        googleAIStudioButton.contentTintColor = NSColor.systemBlue
        googleAIStudioButton.target = self
        googleAIStudioButton.action = #selector(openGoogleAIStudioClicked(_:))
        googleAIStudioButton.setAccessibilityLabel("Open Google AI Studio to get API Key")
        googleAIStudioButton.isHidden = true
        keychainCard.addSubview(googleAIStudioButton)
        documentView.addSubview(keychainCard)

        // --- FOOTER ---
        footerLabel = makeLabel(text: "\((HUDConfigManager.shared.configURL.path as NSString).abbreviatingWithTildeInPath) · In-Memory Dynamic Broadcast", font: .monospacedSystemFont(ofSize: 9, weight: .regular), color: NSColor(white: 1.0, alpha: 0.40))
        footerLabel.alignment = .center
        footerLabel.frame = NSRect(x: cardX, y: 800, width: cardWidth, height: 16)
        documentView.addSubview(footerLabel)
    }

    private func populateVoices() {
        voicePopUp.removeAllItems()
        let allVoices = AVSpeechSynthesisVoice.speechVoices()

        let curatedDefs: [(search: String, installedTitle: String, uninstalledTitle: String?, defaultId: String)] = [
            ("Ava", "Ava (Premium / Neural)", "Ava (Download from System Settings)", "com.apple.voice.compact.en-US.Ava"),
            ("Samantha", "Samantha (Natural Siri)", nil, "com.apple.voice.compact.en-US.Samantha"),
            ("Daniel", "Daniel (British Studio)", nil, "com.apple.voice.super-compact.en-GB.Daniel"),
            ("Karen", "Karen (Australian Crisp)", nil, "com.apple.voice.super-compact.en-AU.Karen"),
            ("Rishi", "Rishi (Indian English)", nil, "com.apple.voice.compact.en-IN.Rishi")
        ]

        self.installedVoices = []

        for name in PhononVoice.names {
            voicePopUp.addItem(withTitle: "\(name) (Phonon, on this Mac)")
            voicePopUp.lastItem?.representedObject = PhononVoice.identifierPrefix + name
        }

        for def in curatedDefs {
            let matches = allVoices.filter {
                $0.name.localizedCaseInsensitiveContains(def.search) ||
                $0.identifier.localizedCaseInsensitiveContains("." + def.search)
            }
            let match = matches.first(where: { $0.identifier.contains("premium") }) ?? matches.first

            if let voice = match {
                voicePopUp.addItem(withTitle: def.installedTitle)
                voicePopUp.lastItem?.representedObject = voice.identifier
                self.installedVoices.append(voice)
                if def.search == "Ava" {
                    self.isAvaInstalled = true
                }
            } else {
                let displayTitle = def.uninstalledTitle ?? def.installedTitle
                voicePopUp.addItem(withTitle: displayTitle)
                voicePopUp.lastItem?.representedObject = def.defaultId
                if def.search == "Ava" {
                    self.isAvaInstalled = false
                }
            }
        }
    }

    // MARK: - Synchronize UI with HUDConfigManager

    func refreshUI() {
        let config = HUDConfigManager.shared.config

        // 1. Speech Engine
        let engine = config.speechEngine
        speechEngineSegmentedControl.selectedSegment = (engine == "gemini_live") ? 1 : (engine == OpenEars.engineName ? 2 : 0)

        // 2. Keychain Gemini Key
        if let key = loadGeminiKeyFromKeychain(), !key.isEmpty {
            keychainKeyField.stringValue = key
            updateKeyStatus(saved: true, message: isKeyDrawerExpanded ? "● Saved in Keychain" : "● Saved")
        } else {
            keychainKeyField.stringValue = ""
            updateKeyStatus(saved: false, message: isKeyDrawerExpanded ? "No key saved" : "No key")
        }

        // 3. Hotkey
        if let item = hotkeyPopUp.itemArray.first(where: { ($0.representedObject as? String) == config.hotkey }) {
            hotkeyPopUp.select(item)
        } else {
            hotkeyPopUp.selectItem(at: 0)
        }

        // 4. Voice
        let phonon = PhononVoice.identifierPrefix + PhononVoice.shared.choice
        if let item = voicePopUp.itemArray.first(where: { ($0.representedObject as? String) == phonon }) {
            voicePopUp.select(item)
        } else if isAvaInstalled {
            // Prioritize Ava (Premium) by default when available, unless user specifically picked a non-Ava/non-Samantha voice
            if let customItem = voicePopUp.itemArray.first(where: {
                guard let id = $0.representedObject as? String, !config.voiceIdentifier.isEmpty else { return false }
                return id.caseInsensitiveCompare(config.voiceIdentifier) == .orderedSame &&
                       !id.localizedCaseInsensitiveContains("Samantha") &&
                       !id.localizedCaseInsensitiveContains("Ava")
            }) {
                voicePopUp.select(customItem)
            } else if let avaItem = voicePopUp.itemArray.first(where: { $0.title.contains("Ava") }) {
                voicePopUp.select(avaItem)
                if let id = avaItem.representedObject as? String, let avaVoice = installedVoices.first(where: { $0.identifier == id }) {
                    LocalTTSManager.shared.setVoice(named: avaVoice.identifier)
                }
            }
        } else if let item = voicePopUp.itemArray.first(where: {
            if let id = $0.representedObject as? String, !config.voiceIdentifier.isEmpty {
                return id.caseInsensitiveCompare(config.voiceIdentifier) == .orderedSame
            }
            return $0.title.lowercased().contains(config.voiceName.lowercased())
        }) {
            voicePopUp.select(item)
        } else if let samantha = voicePopUp.itemArray.first(where: { $0.title.contains("Samantha") }) {
            voicePopUp.select(samantha)
        }
        updateVoiceControlsState()

        // 5. Mode
        let isConversational = config.mode == "conversational"
        modeSegmentedControl.selectedSegment = isConversational ? 1 : 0
        permissionControl.selectedSegment = Autonomy.on ? 1 : 0

        // 6. VAD Silence Threshold
        let vad = max(0.8, min(4.0, config.vadSilenceThreshold))
        vadSlider.doubleValue = vad
        updateVadLabel(value: vad)

        // 7. Chime
        if let item = chimePopUp.item(withTitle: config.activationSound) {
            chimePopUp.select(item)
        } else {
            chimePopUp.selectItem(at: 0)
        }

        updateDrawerState(animated: false)
    }

    private func updateVoiceControlsState() {
        let isAvaSelected = voicePopUp.selectedItem?.title.contains("Ava") == true
        if !isAvaInstalled {
            downloadVoiceButton?.isHidden = false
            if isAvaSelected {
                downloadVoiceButton?.contentTintColor = NSColor.systemBlue
            }
        } else {
            downloadVoiceButton?.isHidden = true
        }
    }

    // MARK: - Dynamic Layout & Drawer State

    @objc func toggleKeyDrawer(_ sender: NSButton) {
        isKeyDrawerExpanded.toggle()
        updateDrawerState(animated: true)
    }

    func updateDrawerState(animated: Bool = false) {
        let hasKey = (loadGeminiKeyFromKeychain()?.isEmpty == false)
        if isKeyDrawerExpanded {
            configureKeyButton.title = "Done"
            keychainKeyField.isHidden = false
            saveKeyButton.isHidden = false
            clearKeyButton.isHidden = false
            googleAIStudioButton.isHidden = false
            keyStatusLabel.frame = NSRect(x: 214, y: 88, width: 116, height: 16)
            keyStatusLabel.alignment = .right
            updateKeyStatus(saved: hasKey, message: hasKey ? "● Saved in Keychain" : "No key saved")
        } else {
            configureKeyButton.title = "Configure Key..."
            keychainKeyField.isHidden = true
            saveKeyButton.isHidden = true
            clearKeyButton.isHidden = true
            googleAIStudioButton.isHidden = true
            keyStatusLabel.frame = NSRect(x: 160, y: 21, width: 54, height: 16)
            keyStatusLabel.alignment = .center
            updateKeyStatus(saved: hasKey, message: hasKey ? "● Saved" : "No key")
        }
        relayoutCards(animated: animated)
    }

    func relayoutCards(animated: Bool = false) {
        let cardX: CGFloat = 18.0
        let cardWidth: CGFloat = 344.0
        let cardGap: CGFloat = 16.0
        var currentY: CGFloat = 18.0

        // Header
        headerView.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: 22.0)
        currentY += 22.0 + cardGap

        permissionCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: 126)
        currentY += 126 + cardGap

        // 1. Speech Engine Card
        let engineH: CGFloat = 94.0
        speechEngineCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: engineH)
        currentY += engineH + cardGap

        // 2. Voice Card
        let voiceH: CGFloat = isAvaInstalled ? 94.0 : 118.0
        voiceCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: voiceH)
        currentY += voiceH + cardGap

        // 3. Silence Threshold Card
        let vadH: CGFloat = 106.0
        vadCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: vadH)
        currentY += vadH + cardGap

        // 4. Turn-Taking Card
        let modeH: CGFloat = 94.0
        modeCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: modeH)
        currentY += modeH + cardGap

        // 5. Hotkey Card
        let hotkeyH: CGFloat = 138.0
        hotkeyCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: hotkeyH)
        currentY += hotkeyH + cardGap

        // 6. Chime Card
        let chimeH: CGFloat = 94.0
        chimeCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: chimeH)
        currentY += chimeH

        // 7. Gemini API Key Card (Moved to bottom, hidden when Apple On-Device, collapsible drawer when Gemini Live)
        let isGemini = (speechEngineSegmentedControl?.selectedSegment == 1)
        if isGemini {
            currentY += cardGap
            keychainCard.isHidden = false
            let keyCardH: CGFloat = isKeyDrawerExpanded ? 118.0 : 58.0
            keychainCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: keyCardH)
            currentY += keyCardH
        } else {
            keychainCard.isHidden = true
            keychainCard.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: 0.0)
        }

        // Footer
        currentY += cardGap
        footerLabel.frame = NSRect(x: cardX, y: currentY, width: cardWidth, height: 16.0)
        currentY += 16.0 + 18.0 // bottom padding

        let totalContentHeight = currentY
        documentView.frame = NSRect(x: 0, y: 0, width: 380.0, height: totalContentHeight)

        // Dynamic height adjustment for popover
        let screenH = NSScreen.main?.visibleFrame.height ?? 900.0
        let maxPopoverH = max(550.0, screenH - 80.0)
        let targetPopoverHeight = min(totalContentHeight, maxPopoverH)
        let targetSize = NSSize(width: 380.0, height: targetPopoverHeight)

        if animated {
            NSAnimationContext.runAnimationGroup({ context in
                context.duration = 0.25
                context.allowsImplicitAnimation = true
                view.setFrameSize(targetSize)
                visualEffectView.frame = NSRect(origin: .zero, size: targetSize)
                scrollView.frame = visualEffectView.bounds
                self.popover?.contentSize = targetSize
                self.preferredContentSize = targetSize
            })
        } else {
            view.setFrameSize(targetSize)
            visualEffectView.frame = NSRect(origin: .zero, size: targetSize)
            scrollView.frame = visualEffectView.bounds
            self.popover?.contentSize = targetSize
            self.preferredContentSize = targetSize
        }
    }

    // MARK: - Action Handlers

    @objc private func speechEngineChanged(_ sender: NSSegmentedControl) {
        let engine = ["apple_on_device", "gemini_live", OpenEars.engineName][max(0, sender.selectedSegment)]
        HUDConfigManager.shared.update {
            $0.speechEngine = engine
        }
        relayoutCards(animated: true)
    }

    @objc private func saveKeyClicked(_ sender: NSButton) {
        let key = keychainKeyField.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty else {
            updateKeyStatus(saved: false, message: "Key is empty")
            return
        }
        let success = saveGeminiKeyToKeychain(key)
        if success {
            updateKeyStatus(saved: true, message: isKeyDrawerExpanded ? "● Saved in Keychain" : "● Saved")
        } else {
            updateKeyStatus(saved: false, message: "Failed to save")
        }
    }

    @objc private func clearKeyClicked(_ sender: NSButton) {
        _ = deleteGeminiKeyFromKeychain()
        keychainKeyField.stringValue = ""
        updateKeyStatus(saved: false, message: isKeyDrawerExpanded ? "No key saved" : "No key")
    }

    @objc private func openGoogleAIStudioClicked(_ sender: Any?) {
        if let url = URL(string: "https://aistudio.google.com/app/apikey") {
            NSWorkspace.shared.open(url)
        }
    }

    private func updateKeyStatus(saved: Bool, message: String) {
        keyStatusLabel.stringValue = message
        if saved {
            keyStatusLabel.textColor = NSColor(red: 0.25, green: 0.85, blue: 0.45, alpha: 1.0)
        } else {
            keyStatusLabel.textColor = NSColor(white: 1.0, alpha: 0.45)
        }
    }

    @objc private func hotkeyChanged(_ sender: NSPopUpButton) {
        guard let chosen = sender.selectedItem?.representedObject as? String else { return }
        HUDConfigManager.shared.update { $0.hotkey = chosen }
    }

    @objc private func voiceChanged(_ sender: NSPopUpButton) {
        guard let selectedItem = sender.selectedItem else { return }
        let voiceId = selectedItem.representedObject as? String ?? ""

        let isAvaUninstalled = !isAvaInstalled && selectedItem.title.contains("Ava")
        if isAvaUninstalled {
            updateVoiceControlsState()
            return
        }

        if voiceId.hasPrefix(PhononVoice.identifierPrefix) {
            LocalTTSManager.shared.setVoice(named: voiceId)
        } else if let voice = installedVoices.first(where: { $0.identifier == voiceId }) {
            LocalTTSManager.shared.setVoice(named: voice.identifier)
            HUDConfigManager.shared.update {
                $0.voiceIdentifier = voice.identifier
                $0.voiceName = voice.name
            }
        }
        updateVoiceControlsState()
    }

    @objc private func testVoiceClicked(_ sender: NSButton) {
        let chosenId = voicePopUp.selectedItem?.representedObject as? String ?? ""
        let isAvaUninstalled = !isAvaInstalled && (voicePopUp.selectedItem?.title.contains("Ava") == true)

        if isAvaUninstalled {
            LocalTTSManager.shared.speak("Ava neural voice is not installed. You can download it in System Settings.", interrupt: true)
            return
        }

        if !chosenId.isEmpty {
            LocalTTSManager.shared.setVoice(named: chosenId)
        }
        let previewPhrase = "Antigravity voice engine ready."
        LocalTTSManager.shared.speak(previewPhrase, interrupt: true)
    }

    @objc private func openVoiceSettingsClicked(_ sender: Any?) {
        let candidateURLs = [
            "x-apple.systempreferences:com.apple.Accessibility-Settings.extension?SpokenContent",
            "x-apple.systempreferences:com.apple.preference.universalaccess?TextToSpeech",
            "x-apple.systempreferences:com.apple.preference.speech"
        ]
        for urlStr in candidateURLs {
            if let url = URL(string: urlStr), NSWorkspace.shared.open(url) {
                return
            }
        }
    }

    @objc private func permissionChanged(_ sender: NSSegmentedControl) { Autonomy.on = sender.selectedSegment == 1 }

    @objc private func modeChanged(_ sender: NSSegmentedControl) {
        let isConversational = sender.selectedSegment == 1
        HUDConfigManager.shared.update {
            $0.mode = isConversational ? "conversational" : "single_shot"
        }
    }

    @objc private func vadSliderChanged(_ sender: NSSlider) {
        let value = sender.doubleValue
        updateVadLabel(value: value)
        HUDConfigManager.shared.update {
            $0.vadSilenceThreshold = (value * 10.0).rounded() / 10.0
        }
    }

    private func updateVadLabel(value: Double) {
        let cadence: String
        if value <= 1.05 {
            cadence = "Snappy"
        } else if value <= 1.65 {
            cadence = "Balanced"
        } else if value <= 2.45 {
            cadence = "Natural (Default)"
        } else if value <= 3.45 {
            cadence = "Relaxed"
        } else {
            cadence = "Patient"
        }
        vadValueBadge.stringValue = String(format: "%.1fs %@", value, cadence)
    }

    @objc private func chimeChanged(_ sender: NSPopUpButton) {
        let soundName = sender.titleOfSelectedItem ?? "Tink"
        if soundName != "None" {
            NSSound(named: soundName)?.play()
        }
        HUDConfigManager.shared.update {
            $0.activationSound = soundName
        }
    }

    // MARK: - Factory Helpers

    private func makeLabel(text: String, font: NSFont, color: NSColor) -> NSTextField {
        let field = NSTextField(labelWithString: text)
        field.font = font
        field.textColor = color
        field.isEditable = false
        field.isSelectable = false
        field.drawsBackground = false
        field.isBezeled = false
        return field
    }
}
