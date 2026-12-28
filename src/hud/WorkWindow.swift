import AppKit
import ApplicationServices

/// Whether the agent works behind the person's windows, or takes the screen and shows each step there.
enum WorkMode {
    private static let key = "WorkBehind"

    static var behind: Bool {
        get { UserDefaults.standard.bool(forKey: key) }
        set {
            UserDefaults.standard.set(newValue, forKey: key)
            BridgeIPCClient.shared.request("/api/work-mode?visible=\(newValue ? 0 : 1)", method: "POST") { _ in }  // also for a task that is running
        }
    }
}

/// Whether it asks before each step of weight, or only before what costs money, can't be undone or was not asked for.
enum Autonomy {
    private static let key = "WorksOnItsOwn"

    static var on: Bool {
        get { UserDefaults.standard.bool(forKey: key) }
        set {
            UserDefaults.standard.set(newValue, forKey: key)
            BridgeIPCClient.shared.request("/api/on-its-own?on=\(newValue ? 1 : 0)", method: "POST") { _ in }  // also for a task that is running
            NotificationCenter.default.post(name: HUDConfigManager.configDidChangeNotification, object: HUDConfigManager.shared.config)
        }
    }
}

/// A small window that says what the agent is doing, and in which window, while it works in the background.
/// It never takes the keyboard. Closing it changes nothing about the work.
final class WorkWindow: NSPanel {
    static let shared = WorkWindow()
    static let width: CGFloat = 300

    var onStop: (() -> Void)?
    var onOpenPanel: (() -> Void)?
    var onAnswer: ((String) -> Void)?
    private(set) var yesButton: NSButton!
    private(set) var noButton: NSButton!
    private(set) var closedByPerson = false  // for the task that is running
    private let heading = NSTextField(labelWithString: "")
    private let window_ = NSTextField(labelWithString: "")
    private let step = NSTextField(wrappingLabelWithString: "")
    private let earlier = NSTextField(wrappingLabelWithString: "")
    private let spinner = NSProgressIndicator()
    private(set) var showButton: NSButton!
    private var stopButton: NSButton!
    private var steps: [String] = []
    private var running = false
    private var placed = false
    private var hideTimer: Timer?

    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }

    private init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: Self.width, height: 110), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        isMovableByWindowBackground = true
        hidesOnDeactivate = false
        isReleasedWhenClosed = false

        let back = NSVisualEffectView()
        back.material = .popover
        back.state = .active
        back.wantsLayer = true
        back.layer?.cornerRadius = 14
        back.layer?.masksToBounds = true
        contentView = back

        heading.font = .systemFont(ofSize: 13, weight: .semibold)
        window_.font = .systemFont(ofSize: 11)
        window_.textColor = .secondaryLabelColor
        step.font = .systemFont(ofSize: 12)
        earlier.font = .systemFont(ofSize: 11)
        earlier.textColor = .tertiaryLabelColor
        for one in [heading, window_] {
            one.lineBreakMode = .byTruncatingMiddle
            one.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        }
        for one in [step, earlier] {
            one.maximumNumberOfLines = 3
            one.preferredMaxLayoutWidth = Self.width - 28
        }
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false

        let close = NSButton(image: NSImage(systemSymbolName: "xmark", accessibilityDescription: "Close this window")!, target: self, action: #selector(closeIt))
        close.isBordered = false
        close.contentTintColor = .secondaryLabelColor
        close.toolTip = "Close. The work goes on"
        let top = NSStackView(views: [spinner, heading, NSView(), close])
        top.spacing = 6

        showButton = button("Show Window", #selector(showIt))
        showButton.toolTip = "Bring the window it is working in to the front"
        stopButton = button("Stop", #selector(stopIt))
        let bottom = NSStackView(views: [showButton, button("Open Panel", #selector(openPanel)), NSView(), stopButton])
        bottom.spacing = 6

        yesButton = button("Yes", #selector(sayYes))
        noButton = button("No", #selector(sayNo))
        yesButton.isHidden = true
        noButton.isHidden = true
        let answers = NSStackView(views: [noButton, yesButton])
        answers.spacing = 6

        let rows = NSStackView(views: [top, window_, step, answers, earlier, bottom])
        rows.orientation = .vertical
        rows.alignment = .leading
        rows.spacing = 5
        rows.setCustomSpacing(9, after: earlier)
        rows.translatesAutoresizingMaskIntoConstraints = false
        back.addSubview(rows)
        NSLayoutConstraint.activate([
            rows.topAnchor.constraint(equalTo: back.topAnchor, constant: 11), rows.bottomAnchor.constraint(equalTo: back.bottomAnchor, constant: -11),
            rows.leadingAnchor.constraint(equalTo: back.leadingAnchor, constant: 14), rows.trailingAnchor.constraint(equalTo: back.trailingAnchor, constant: -14),
            rows.widthAnchor.constraint(equalToConstant: Self.width - 28),
            top.widthAnchor.constraint(equalTo: rows.widthAnchor), bottom.widthAnchor.constraint(equalTo: rows.widthAnchor)
        ])
    }

    private func button(_ title: String, _ act: Selector) -> NSButton {
        let button = NSButton(title: title, target: self, action: act)
        button.bezelStyle = .rounded
        button.controlSize = .small
        button.font = .systemFont(ofSize: 11)
        return button
    }

    // MARK: - What it is told

    /// needs: an app in which the person has to click something themselves. The window then comes back even if it was closed.
    func work(_ text: String, app: String, window: String, needs: String = "") {
        if !running {
            running = true
            closedByPerson = false
            steps = []
        }
        hideTimer?.invalidate()
        answered()
        if steps.last != text { steps.append(text) }
        heading.stringValue = app.isEmpty ? "Working in the background" : "Working in \(app)"
        window_.stringValue = window
        step.stringValue = text
        earlier.stringValue = steps.dropLast().suffix(2).joined(separator: "\n")
        spinner.startAnimation(nil)
        if !needs.isEmpty { heading.stringValue = "Mac Agent needs your click" }
        showButton.title = needs.isEmpty ? "Show Window" : "Show \(needs)"
        showButton.isHidden = app.isEmpty && needs.isEmpty
        stopButton.isHidden = false
        refresh()
        if WorkMode.behind && (!closedByPerson || !needs.isEmpty) { appear() }
        if !WorkMode.behind && !needs.isEmpty {  // the question is up a moment later
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in self?.showIt() }
        }
    }

    /// What came of it. It is shown for a while, unless the person closed the window during the work.
    func end(_ text: String?) {
        guard running || text != nil else { return }
        running = false
        answered()
        spinner.stopAnimation(nil)
        stopButton.isHidden = true
        if let text = text, !text.isEmpty {
            heading.stringValue = "Mac Agent"
            window_.stringValue = ""
            step.stringValue = text
            earlier.stringValue = ""
            refresh()
            if WorkMode.behind && !closedByPerson { appear() }
        }
        hideTimer?.invalidate()
        hideTimer = Timer.scheduledTimer(withTimeInterval: 12, repeats: false) { [weak self] _ in self?.orderOut(nil) }
    }

    /// A question. It comes back for that even if it was closed, because the work can't go on without an answer.
    func ask(_ question: String) {
        hideTimer?.invalidate()
        heading.stringValue = "Mac Agent asks"
        step.stringValue = question
        let yesOrNo = question.hasSuffix("Shall I?")  // others are answered in the panel, by typing
        yesButton.isHidden = !yesOrNo
        noButton.isHidden = !yesOrNo
        spinner.stopAnimation(nil)
        stopButton.isHidden = false
        refresh()
        appear()
    }

    /// The question is over.
    func answered() {
        yesButton.isHidden = true
        noButton.isHidden = true
        refresh()
    }

    /// From the menu, after it was closed.
    func open() {
        closedByPerson = false
        if !running {
            heading.stringValue = "Mac Agent"
            step.stringValue = "Nothing to do right now."
            window_.stringValue = ""
            earlier.stringValue = ""
            showButton.isHidden = true
            stopButton.isHidden = true
        }
        refresh()
        appear()
    }

    private func refresh() {
        window_.isHidden = window_.stringValue.isEmpty
        earlier.isHidden = earlier.stringValue.isEmpty
        guard let content = contentView else { return }
        content.layoutSubtreeIfNeeded()
        let height = content.fittingSize.height
        setFrame(NSRect(x: frame.minX, y: frame.maxY - height, width: Self.width, height: height), display: true)
    }

    private func appear() {
        guard !isVisible else { return }
        if !NSScreen.screens.contains(where: { $0.visibleFrame.intersects(frame) }) || !placed, let screen = NSScreen.main?.visibleFrame {
            placed = true
            setFrameOrigin(NSPoint(x: screen.maxX - frame.width - 16, y: screen.maxY - frame.height - 16))
        }
        orderFrontRegardless()
    }

    // MARK: - Buttons

    @objc private func closeIt() {
        closedByPerson = true
        orderOut(nil)
    }

    @objc private func sayYes() { answer("Yes") }
    @objc private func sayNo() { answer("No") }

    private func answer(_ text: String) {
        answered()
        onAnswer?(text)
    }

    @objc private func stopIt() { onStop?() }
    @objc private func openPanel() { onOpenPanel?() }

    @objc private func showIt() {
        FrontKeeper.shared.allow(for: 3)
        BridgeIPCClient.shared.request("/api/show-work", method: "POST") { answer in
            guard let process = answer["process"] as? Int, process > 0 else { return }
            guard let app = NSRunningApplication(processIdentifier: pid_t(process)) else { return }
            FrontKeeper.bringForward(app)
        }
    }
}

/// Some apps come to the front by themselves when they open or get a new window. While the agent works in the background, the app
/// that the person was in then gets the front back. That is only done to the app that the agent is just opening, for a few seconds
/// and once. Everything else, such as a password question, Spotlight, the Dock or another desktop, is the person's own.
final class FrontKeeper {
    static let shared = FrontKeeper()
    private var front: NSRunningApplication?
    private var allowedUntil = Date.distantPast
    private var expected = ""
    private var expectedUntil = Date.distantPast
    private var watching = false
    var isNeeded: () -> Bool = { false }

    func start() {
        guard !watching else { return }
        watching = true
        front = NSWorkspace.shared.frontmostApplication
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { [weak self] note in
            guard let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication else { return }
            self?.changed(to: app)
        }
    }

    /// The agent is about to open this app.
    func expect(_ app: String) {
        // The person may be in it already. There can be two Chromes, theirs and the agent's, so that one counts all the same.
        if app != "Google Chrome", NSWorkspace.shared.frontmostApplication?.localizedName?.caseInsensitiveCompare(app) == .orderedSame { return }
        (expected, expectedUntil) = (app, Date().addingTimeInterval(6))
    }

    func allow(for seconds: Double) { allowedUntil = Date().addingTimeInterval(seconds) }

    /// Whether a change of the front app was the person's own doing.
    static func isPersons(sinceClick: Double, sinceModifier: Double) -> Bool { sinceClick < 0.8 || sinceModifier < 1 }

    private func changed(to app: NSRunningApplication) {
        let clicks = [CGEventType.leftMouseDown, .leftMouseUp, .rightMouseDown].map { CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) }
        let modifier = CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .flagsChanged)
        guard isNeeded(), Date() > allowedUntil, !Self.isPersons(sinceClick: clicks.min() ?? 0, sinceModifier: modifier),
              Date() < expectedUntil, app.localizedName?.caseInsensitiveCompare(expected) == .orderedSame,
              let before = front, !before.isTerminated, before != app else {
            front = app
            return
        }
        expectedUntil = .distantPast  // once. If the app comes again, someone wants it
        Self.bringForward(before)
    }

    /// macOS may refuse activate() to an app that isn't active, so the same is asked for in the other way too.
    static func bringForward(_ app: NSRunningApplication) {
        app.activate()
        let element = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(element, 0.5)  // an app that hangs must not hold up the panel
        AXUIElementSetAttributeValue(element, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
    }
}
