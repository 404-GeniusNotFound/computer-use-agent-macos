import AppKit

/// The small panel that stays on the screen: click it, type or say what to do, and watch each step.
///
/// It takes the keyboard only while someone types in it, and never brings itself to the front of the other apps.
/// It shows what `HUDPanel` knows. That one still keeps the state, but is not drawn when this panel is there.
final class CommandPanel: NSPanel, NSTextFieldDelegate {
    static let width: CGFloat = 380
    private static let ready = "Click here and tell me what to do"

    var onSubmit: ((String) -> Void)?
    var onMicrophone: (() -> Void)?
    var onStop: (() -> Void)?
    var onMenu: ((NSView) -> Void)?
    var onClose: (() -> Void)?

    let field = NSTextField()
    let message = NSTextField(wrappingLabelWithString: "")
    let stopButton = NSButton()
    let microphone = NSButton()
    let yesButton = NSButton(title: "Yes", target: nil, action: nil)
    let noButton = NSButton(title: "No", target: nil, action: nil)
    let noticeButton = NSButton(title: "", target: nil, action: nil)
    private let more = NSButton()
    private let spinner = NSProgressIndicator()
    private let clear = NSButton()
    let closeButton = NSButton()
    private var messageRow: NSStackView!
    private var answers: NSStackView!
    private let rows = NSStackView()

    private var mayTakeKeyboard = true
    private var noticeAction: (() -> Void)?
    private var notice = ""    // about the agent itself, such as "Starting"
    private var answer = ""    // the last thing the agent said
    private var question = ""  // what the agent is waiting for
    private var state: HUDState = .idle
    private var working = false

    override var canBecomeKey: Bool { mayTakeKeyboard }
    override var canBecomeMain: Bool { false }

    init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: Self.width, height: 52), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        isFloatingPanel = true
        becomesKeyOnlyIfNeeded = true
        hidesOnDeactivate = false
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        isMovableByWindowBackground = true
        isReleasedWhenClosed = false
        title = "Mac Agent"
        build()
        refresh()
        place()
    }

    // MARK: - What it looks like

    private func build() {
        let back = NSVisualEffectView()
        back.material = .popover
        back.state = .active
        back.wantsLayer = true
        back.layer?.cornerRadius = 18
        back.layer?.cornerCurve = .continuous
        back.layer?.masksToBounds = true
        contentView = back

        field.placeholderString = Self.ready
        field.font = .systemFont(ofSize: 15)
        field.isBordered = false
        field.drawsBackground = false
        field.focusRingType = .none
        field.lineBreakMode = .byTruncatingTail
        field.cell?.isScrollable = true
        field.cell?.usesSingleLineMode = true
        field.delegate = self
        field.setAccessibilityLabel("What should I do?")
        field.setContentHuggingPriority(.defaultLow, for: .horizontal)

        message.font = .systemFont(ofSize: 13)
        message.isSelectable = false
        message.maximumNumberOfLines = 10
        message.lineBreakMode = .byWordWrapping
        message.cell?.truncatesLastVisibleLine = true
        message.setContentHuggingPriority(.defaultLow, for: .horizontal)

        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false

        symbol(microphone, "mic.fill", "Speak", #selector(speak))
        symbol(stopButton, "stop.fill", "Stop", #selector(stop))
        stopButton.contentTintColor = .systemRed
        symbol(more, "ellipsis", "More", #selector(showMenu))
        symbol(closeButton, "xmark.circle.fill", "Close the panel", #selector(closePanel), size: 17)
        symbol(clear, "chevron.down", "Fold this answer away", #selector(clearAnswer), size: 12)

        for (button, act) in [(yesButton, #selector(sayYes)), (noButton, #selector(sayNo)), (noticeButton, #selector(doNotice))] {
            button.bezelStyle = .rounded
            button.target = self
            button.action = act
        }
        for button in [yesButton, noticeButton] { button.font = .boldSystemFont(ofSize: NSFont.systemFontSize) }  // the blue of a main button only shows in the active app

        messageRow = NSStackView(views: [spinner, message, clear])
        messageRow.alignment = .top
        messageRow.spacing = 8
        answers = NSStackView(views: [noButton, yesButton, noticeButton])
        answers.spacing = 8
        let input = NSStackView(views: [field, microphone, stopButton, more, closeButton])
        input.spacing = 10

        for row in [messageRow!, answers!, input] { rows.addArrangedSubview(row) }
        rows.orientation = .vertical
        rows.alignment = .leading
        rows.spacing = 10
        rows.translatesAutoresizingMaskIntoConstraints = false
        back.addSubview(rows)
        NSLayoutConstraint.activate([
            back.widthAnchor.constraint(equalToConstant: Self.width),
            rows.leadingAnchor.constraint(equalTo: back.leadingAnchor, constant: 16),
            rows.trailingAnchor.constraint(equalTo: back.trailingAnchor, constant: -16),
            rows.topAnchor.constraint(equalTo: back.topAnchor, constant: 14),
            rows.bottomAnchor.constraint(equalTo: back.bottomAnchor, constant: -14),
            input.widthAnchor.constraint(equalTo: rows.widthAnchor),
            input.heightAnchor.constraint(equalToConstant: 24),
            messageRow.widthAnchor.constraint(equalTo: rows.widthAnchor),
            clear.widthAnchor.constraint(equalTo: closeButton.widthAnchor)
        ])
    }

    private func symbol(_ button: NSButton, _ name: String, _ label: String, _ act: Selector, size: CGFloat = 15) {
        button.image = NSImage(systemSymbolName: name, accessibilityDescription: label)?
            .withSymbolConfiguration(.init(pointSize: size, weight: .medium))
        button.isBordered = false
        button.imagePosition = .imageOnly
        button.contentTintColor = .secondaryLabelColor
        button.toolTip = label
        button.setAccessibilityLabel(label)
        button.target = self
        button.action = act
        button.setContentHuggingPriority(.required, for: .horizontal)
    }

    /// Where it was left, or at the top in the middle the first time. In the upper half of the screen its upper edge stays, and it grows downwards.
    private func place() {
        guard let screen = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame else { return }
        var corner = NSPoint(x: screen.midX - frame.width / 2, y: screen.maxY - 8 - frame.height)
        if let saved = UserDefaults.standard.string(forKey: "BarPlace") {
            var point = NSPointFromString(saved)
            if UserDefaults.standard.bool(forKey: "BarHangs") { point.y -= frame.height }
            let there = NSRect(origin: point, size: frame.size)
            if NSScreen.screens.contains(where: { $0.visibleFrame.contains(there) }) { corner = point }
        }
        setFrameOrigin(corner)
    }

    static func hangs(_ frame: NSRect, on screen: NSRect) -> Bool { frame.midY > screen.midY }

    override func mouseUp(with event: NSEvent) {
        super.mouseUp(with: event)
        guard let screen = (screen ?? NSScreen.main)?.visibleFrame else { return }
        let hangs = Self.hangs(frame, on: screen)
        UserDefaults.standard.set(hangs, forKey: "BarHangs")
        UserDefaults.standard.set(NSStringFromPoint(NSPoint(x: frame.minX, y: hangs ? frame.maxY : frame.minY)), forKey: "BarPlace")
    }

    private func refresh() {
        var text = answer, busy = working, listening = false
        switch state {
        case .listening(let heard):
            listening = true
            text = heard.isEmpty ? "I'm listening." : heard
        case .thinking(let asked):
            busy = true
            text = asked
        case .actuating(let step):
            if working || answer.isEmpty { text = step }
        case .aborted:
            busy = false
            text = "Stopped."
        case .idle:
            break
        }
        if !question.isEmpty && !listening { text = question }
        if text.isEmpty { text = notice }

        message.stringValue = text
        let yesOrNo = !question.isEmpty && question.hasSuffix("Shall I?")
        yesButton.isHidden = !yesOrNo
        noButton.isHidden = !yesOrNo
        noticeButton.isHidden = noticeAction == nil || text != notice
        answers.isHidden = !yesOrNo && noticeButton.isHidden
        messageRow.isHidden = text.isEmpty
        clear.isHidden = busy || listening || !question.isEmpty || answer.isEmpty
        stopButton.isHidden = !busy && question.isEmpty
        microphone.contentTintColor = listening ? .systemRed : .secondaryLabelColor
        microphone.toolTip = listening ? "Send what I said" : "Speak"
        field.placeholderString = !question.isEmpty ? "Or type your answer" : busy ? "Add or change something" : Self.ready
        if busy && question.isEmpty { spinner.startAnimation(nil) } else { spinner.stopAnimation(nil) }
        spinner.isHidden = !busy || !question.isEmpty
        message.preferredMaxLayoutWidth = Self.width - 32 - (spinner.isHidden ? 0 : 24) - (clear.isHidden ? 0 : 28)

        // It grows towards the middle of the screen, and stays on it.
        guard let content = contentView else { return }
        content.layoutSubtreeIfNeeded()
        var new = NSRect(origin: frame.origin, size: NSSize(width: Self.width, height: content.fittingSize.height))
        if let area = (screen ?? NSScreen.main)?.visibleFrame {
            if Self.hangs(frame, on: area) { new.origin.y = frame.maxY - new.height }
            new.origin.y = max(min(new.origin.y, area.maxY - new.height), area.minY)
        }
        if new != frame { setFrame(new, display: true) }
        invalidateShadow()
    }

    // MARK: - What it is told

    func show(state: HUDState, working: Bool) {
        self.state = state
        self.working = working
        if case .aborted = state { question = ""; answer = "" }
        if case .idle = state, !working { question = "" }
        refresh()
    }

    /// Something the agent said. It stays until the next request.
    func show(answer text: String) {
        answer = text
        question = ""
        refresh()
    }

    func show(question text: String) {
        question = text
        refresh()
        orderFrontRegardless()
    }

    /// Something about the agent itself, with a button if there is something to do about it.
    func show(notice text: String, button: String = "", act: (() -> Void)? = nil) {
        notice = text
        noticeButton.title = button
        noticeAction = act
        refresh()
    }

    var isEmptyButForSpaces: Bool { (field.currentEditor()?.string ?? field.stringValue).allSatisfy { $0 == " " } }

    func emptyField() {
        field.currentEditor()?.string = ""
        field.stringValue = ""
    }

    /// Show it and let the person type at once.
    func open() {
        mayTakeKeyboard = true
        orderFrontRegardless()
        makeKey()
        makeFirstResponder(field)
    }

    /// Give the keyboard back to the app that the person was in.
    func giveBackKeyboard() {
        makeFirstResponder(nil)
        guard isKeyWindow else { return }
        mayTakeKeyboard = false
        orderOut(nil)
        orderFrontRegardless()
        mayTakeKeyboard = true
    }

    // MARK: - What the person does

    private func submit(_ text: String) {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        answer = ""
        question = ""
        field.stringValue = ""
        giveBackKeyboard()
        refresh()
        onSubmit?(text)
    }

    func control(_ control: NSControl, textView: NSTextView, doCommandBy selector: Selector) -> Bool {
        if selector == #selector(NSResponder.insertNewline(_:)) {
            submit(field.stringValue)
            return true
        }
        if selector == #selector(NSResponder.cancelOperation(_:)) {
            if stopButton.isHidden { giveBackKeyboard() } else { stop() }
            return true
        }
        return false
    }

    /// An app without a menu bar has no Edit menu, and so no Command+V.
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        let held = event.modifierFlags.intersection(.deviceIndependentFlagsMask).subtracting(.capsLock)
        let acts: [String: Selector] = ["v": #selector(NSText.paste(_:)), "c": #selector(NSText.copy(_:)), "x": #selector(NSText.cut(_:)),
                                        "a": #selector(NSResponder.selectAll(_:)), "z": Selector(("undo:"))]
        if held == .command, let act = acts[event.charactersIgnoringModifiers ?? ""], NSApp.sendAction(act, to: nil, from: self) { return true }
        return super.performKeyEquivalent(with: event)
    }

    @objc private func sayYes() { submit("Yes") }
    @objc private func sayNo() { submit("No") }
    @objc private func stop() { onStop?() }
    @objc private func doNotice() { noticeAction?() }
    @objc private func showMenu() { onMenu?(more) }
    @objc private func closePanel() { onClose?() }

    @objc private func speak() {
        giveBackKeyboard()
        onMicrophone?()
    }

    @objc private func clearAnswer() {
        answer = ""
        refresh()
    }

    // MARK: - Pictures, to look at it on a machine that nobody sits at

    static func savePictures(to folder: URL) {
        let shots: [(String, (CommandPanel) -> Void)] = [
            ("ready", { _ in }),
            ("working", { $0.show(state: .actuating(action: "Typing: 12 × 7 ="), working: true) }),
            ("question", { $0.show(state: .actuating(action: ""), working: true); $0.show(question: "I'm about to press Send. Shall I?") }),
            ("answer", { $0.show(answer: "The cheapest book is \"The Long Haul (Diary of a Wimpy Kid #9)\" at £44.07.") }),
            ("notice", { $0.show(notice: "macOS will ask you to let Mac Agent control your apps, and use the microphone and turn speech into text. You can also start with a website now.", button: "Allow…", act: {}) })
        ]
        for (name, prepare) in shots {
            let panel = CommandPanel()
            prepare(panel)
            panel.orderFrontRegardless()
            RunLoop.main.run(until: Date().addingTimeInterval(0.2))
            guard let view = panel.contentView, let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { continue }
            view.cacheDisplay(in: view.bounds, to: bitmap)
            try? bitmap.representation(using: .png, properties: [:])?.write(to: folder.appendingPathComponent("\(name).png"))
            panel.orderOut(nil)
        }
    }

    /// The app's icon, drawn here so that the repository needs no picture files.
    static func saveIcon(to file: URL) {
        let side = 1024
        guard let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: side, pixelsHigh: side, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                            isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { return }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        let shape = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
        NSGradient(starting: NSColor(red: 0.16, green: 0.20, blue: 0.34, alpha: 1), ending: NSColor(red: 0.06, green: 0.08, blue: 0.15, alpha: 1))?.draw(in: shape, angle: -90)
        let style = NSImage.SymbolConfiguration(pointSize: 430, weight: .semibold).applying(.init(paletteColors: [.white]))
        if let arrow = NSImage(systemSymbolName: "cursorarrow.rays", accessibilityDescription: nil)?.withSymbolConfiguration(style) {
            let size = arrow.size
            arrow.draw(in: NSRect(x: 512 - size.width / 2, y: 512 - size.height / 2, width: size.width, height: size.height))
        }
        NSGraphicsContext.restoreGraphicsState()
        try? bitmap.representation(using: .png, properties: [:])?.write(to: file)
    }
}
