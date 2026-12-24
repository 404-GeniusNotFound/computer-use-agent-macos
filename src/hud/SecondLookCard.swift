import AppKit

/// A small card in the corner that shows two quotes which disagree: one from what you are writing, one from another window.
/// It never takes the keyboard, so you can go on typing.
final class SecondLookCard: NSPanel {
    static let shared = SecondLookCard()

    private static let width: CGFloat = 360
    private let yoursLabel = SecondLookCard.text(size: 13, weight: .medium)
    private let theirsTitle = SecondLookCard.text(size: 11, color: .secondaryLabelColor)
    private let theirsLabel = SecondLookCard.text(size: 13, weight: .medium)
    let goButton = NSButton(title: "", target: nil, action: nil)
    private var window_ = ""
    private var hideTimer: Timer?

    override var canBecomeKey: Bool { false }

    private init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: Self.width, height: 150), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        isReleasedWhenClosed = false

        let back = NSVisualEffectView()
        back.material = .popover
        back.state = .active
        back.wantsLayer = true
        back.layer?.cornerRadius = 14
        back.layer?.masksToBounds = true
        contentView = back

        goButton.target = self
        goButton.action = #selector(go)
        let ignore = NSButton(title: "Ignore", target: self, action: #selector(hide))
        for button in [goButton, ignore] { button.bezelStyle = .rounded }
        let buttons = NSStackView(views: [ignore, goButton])
        buttons.spacing = 8

        let yoursTitle = Self.text(size: 11, color: .secondaryLabelColor)
        yoursTitle.stringValue = "You wrote"
        let rows = NSStackView(views: [yoursTitle, yoursLabel, theirsTitle, theirsLabel, buttons])
        rows.orientation = .vertical
        rows.alignment = .leading
        rows.spacing = 4
        rows.setCustomSpacing(12, after: yoursLabel)
        rows.setCustomSpacing(12, after: theirsLabel)
        rows.translatesAutoresizingMaskIntoConstraints = false
        back.addSubview(rows)
        NSLayoutConstraint.activate([
            rows.leadingAnchor.constraint(equalTo: back.leadingAnchor, constant: 16),
            rows.trailingAnchor.constraint(equalTo: back.trailingAnchor, constant: -16),
            rows.topAnchor.constraint(equalTo: back.topAnchor, constant: 14),
            rows.bottomAnchor.constraint(equalTo: back.bottomAnchor, constant: -14),
            back.widthAnchor.constraint(equalToConstant: Self.width)
        ])
    }

    private static func text(size: CGFloat, weight: NSFont.Weight = .regular, color: NSColor = .labelColor) -> NSTextField {
        let label = NSTextField(wrappingLabelWithString: "")
        label.font = .systemFont(ofSize: size, weight: weight)
        label.textColor = color
        label.maximumNumberOfLines = 4
        label.preferredMaxLayoutWidth = width - 32
        label.isSelectable = false
        return label
    }

    func show(yours: String, theirs: String, window: String) {
        window_ = window
        yoursLabel.stringValue = yours
        theirsLabel.stringValue = theirs
        let elsewhere = !["", "your draft", "the calendar"].contains(window)
        theirsTitle.stringValue = elsewhere ? "\(window) says" : "But"
        goButton.title = "Go to \(window)"
        goButton.isHidden = !elsewhere
        contentView?.layoutSubtreeIfNeeded()
        let size = contentView?.fittingSize ?? frame.size
        if let screen = NSScreen.main?.visibleFrame {
            setFrame(NSRect(x: screen.maxX - size.width - 16, y: screen.maxY - size.height - 16, width: size.width, height: size.height), display: true)
        }
        orderFrontRegardless()
        hideTimer?.invalidate()
        hideTimer = Timer.scheduledTimer(withTimeInterval: 30, repeats: false) { [weak self] _ in self?.hide() }
    }

    @objc func hide() {
        hideTimer?.invalidate()
        orderOut(nil)
    }

    @objc private func go() {
        NSWorkspace.shared.runningApplications.first { $0.localizedName == window_ }?.activate(options: [.activateAllWindows])
        hide()
    }
}
