import AppKit

/// The app's own window: the conversation so far, a field for the next request, and what is connected.
///
/// The bar stays for quick requests over other apps. Both show the same conversation, and closing this window stops nothing.
final class MainWindow: NSObject, NSTextFieldDelegate {
    static let shared = MainWindow()

    var onSubmit: ((String) -> Void)?
    var onMicrophone: (() -> Void)?
    var onStop: (() -> Void)?
    var onMenu: ((NSView) -> Void)?
    /// What the bar says at this moment, and whether a task is running.
    var now: (() -> (text: String, working: Bool))?

    let window: NSWindow
    private let talk = NSTextView()
    private let field = NSTextField()
    private let live = NSTextField(labelWithString: "")
    private let stopButton = NSButton(title: "Stop", target: nil, action: nil)
    private let chromeButton = NSButton(title: "", target: nil, action: nil)
    private let notesButton = NSButton(title: "My Notes", target: nil, action: nil)
    private let more = NSButton(title: "More", target: nil, action: nil)
    private var timer: Timer?
    private var shown: NSDictionary?

    private override init() {
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 680, height: 560), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: true)
        super.init()
        window.title = "Mac Agent"
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 480, height: 360)
        window.tabbingMode = .disallowed
        build()
        window.center()
        window.setFrameAutosaveName("MainWindow")
    }

    private func build() {
        let scroll = NSScrollView()
        scroll.hasVerticalScroller = true
        scroll.borderType = .noBorder
        scroll.drawsBackground = false
        talk.isEditable = false
        talk.isSelectable = true
        talk.drawsBackground = false
        talk.textContainerInset = NSSize(width: 4, height: 8)
        talk.isVerticallyResizable = true
        talk.isHorizontallyResizable = false
        talk.autoresizingMask = [.width]
        talk.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
        talk.textContainer?.widthTracksTextView = true
        talk.setAccessibilityLabel("Conversation")
        scroll.documentView = talk

        field.placeholderString = "What should I do?"
        field.font = .systemFont(ofSize: 15)
        field.bezelStyle = .roundedBezel
        field.delegate = self
        field.setAccessibilityLabel("What should I do?")
        field.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let speak = NSButton(title: "Speak", target: self, action: #selector(speakNow))
        let send = NSButton(title: "Send", target: self, action: #selector(submit))
        send.keyEquivalent = "\r"
        for (button, act) in [(stopButton, #selector(stopNow)), (chromeButton, #selector(connectChrome)), (notesButton, #selector(openNotes(_:))), (more, #selector(showMenu))] {
            button.target = self
            button.action = act
        }
        for button in [speak, send, stopButton, chromeButton, notesButton, more] { button.bezelStyle = .rounded }

        live.textColor = .secondaryLabelColor
        live.lineBreakMode = .byTruncatingTail
        live.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        live.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let space = NSView()
        space.setContentHuggingPriority(.init(1), for: .horizontal)
        let top = NSStackView(views: [chromeButton, notesButton, space, more])
        let working = NSStackView(views: [live, stopButton])
        let input = NSStackView(views: [field, speak, send])
        let rows = NSStackView(views: [top, scroll, working, input])
        for row in [top, working, input, rows] { row.distribution = .fill }
        rows.orientation = .vertical
        rows.alignment = .leading
        rows.spacing = 10
        rows.edgeInsets = NSEdgeInsets(top: 14, left: 16, bottom: 16, right: 16)
        rows.translatesAutoresizingMaskIntoConstraints = false
        guard let content = window.contentView else { return }
        content.addSubview(rows)
        NSLayoutConstraint.activate([
            rows.leadingAnchor.constraint(equalTo: content.leadingAnchor), rows.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            rows.topAnchor.constraint(equalTo: content.topAnchor), rows.bottomAnchor.constraint(equalTo: content.bottomAnchor)
        ] + [top, scroll, working, input].map { $0.widthAnchor.constraint(equalTo: rows.widthAnchor, constant: -32) })
        show(["turns": [[String: Any]]()])
        tick()
    }

    func open() {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(field)
        refresh()
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            guard let self = self, self.window.isVisible else { return }
            self.tick()
            self.refresh()
        }
    }

    private func tick() {
        let (text, working) = now?() ?? ("", false)
        live.stringValue = text.replacingOccurrences(of: "\n", with: " ")
        stopButton.isHidden = !working
    }

    private func refresh() {
        BridgeIPCClient.shared.request("/api/home", method: "GET") { [weak self] answer in
            if answer["turns"] != nil { self?.show(answer) }
        }
    }

    /// The conversation, newest at the end. Nothing is drawn again while it stays the same, so a selection isn't lost.
    func show(_ answer: [String: Any]) {
        guard shown != answer as NSDictionary else { return }
        shown = answer as NSDictionary
        let turns = answer["turns"] as? [[String: Any]] ?? []
        let text = NSMutableAttributedString()
        let close = NSMutableParagraphStyle(), apart = NSMutableParagraphStyle()
        close.paragraphSpacing = 3
        apart.paragraphSpacing = 16
        func add(_ line: String, _ font: NSFont, _ colour: NSColor, _ style: NSParagraphStyle) {
            text.append(NSAttributedString(string: line + "\n", attributes: [.font: font, .foregroundColor: colour, .paragraphStyle: style]))
        }
        if turns.isEmpty {
            add("Tell me what to do on this Mac.", .boldSystemFont(ofSize: 17), .labelColor, close)
            add("For example: \"Find a quiet hotel in Pune for Friday and show me the best two\" or \"Remember that I wear size 43\".", .systemFont(ofSize: 13), .secondaryLabelColor, apart)
        }
        for turn in turns {
            let notes = (turn["notes"] as? [String] ?? []).map { (($0 as NSString).lastPathComponent as NSString).deletingPathExtension }
            add(turn["asked"] as? String ?? "", .boldSystemFont(ofSize: 13), .labelColor, close)
            add(turn["came"] as? String ?? "", .systemFont(ofSize: 13), .labelColor, notes.isEmpty ? apart : close)
            if !notes.isEmpty { add("From your notes: " + notes.joined(separator: ", "), .systemFont(ofSize: 11), .secondaryLabelColor, apart) }
        }
        talk.textStorage?.setAttributedString(text)
        talk.scrollToEndOfDocument(nil)
        let connected = answer["chrome"] as? String == "extension"
        chromeButton.title = connected ? "Chrome Is Connected" : "Connect Chrome for Good…"
        chromeButton.isEnabled = !connected
    }

    // MARK: - What the person does

    @objc private func submit() {
        let text = field.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        field.stringValue = ""
        onSubmit?(text)
        tick()
    }

    @objc private func speakNow() { onMicrophone?() }
    @objc private func stopNow() { onStop?() }
    @objc private func showMenu() { onMenu?(more) }

    /// Chrome asks after each start of Mac Agent unless the extension is there. Only the person can add it.
    @objc func connectChrome() {
        let ask = NSAlert()
        ask.messageText = "Connect Chrome for Good"
        ask.informativeText = """
            Chrome then doesn't ask you to allow debugging any more. You do this once, in the Chrome window where you are signed in:

            1. On the page that opens, turn on Developer mode, at the top right.
            2. Drag the folder "chrome-extension" from the Finder window onto that page.

            The extension works only in tabs that Mac Agent opens itself. It can't see your other tabs. While it works, Chrome shows a line saying that Mac Agent is debugging the browser. Cancel there stops the task.
            """
        ask.addButton(withTitle: "Open Both")
        ask.addButton(withTitle: "Not Now")
        NSApp.activate(ignoringOtherApps: true)
        guard ask.runModal() == .alertFirstButtonReturn, let folder = AgentProcess.folder() else { return }
        NSWorkspace.shared.activateFileViewerSelecting([folder.appendingPathComponent("chrome-extension")])
        if let chrome = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.google.Chrome"), let page = URL(string: "chrome://extensions/") {
            NSWorkspace.shared.open([page], withApplicationAt: chrome, configuration: .init()) { _, _ in }
        }
    }

    @objc private func openNotes(_ sender: NSButton) {
        let menu = NSMenu()
        for (title, act) in [("Open the Folder", #selector(showNotes)), ("Use Another Folder or Obsidian Vault…", #selector(chooseNotes))] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            menu.addItem(item)
        }
        menu.popUp(positioning: nil, at: NSPoint(x: 0, y: sender.bounds.height + 4), in: sender)
    }

    @objc func showNotes() {
        BridgeIPCClient.shared.request("/api/open-notes", method: "POST") { answer in
            if let folder = answer["folder"] as? String { NSWorkspace.shared.open(URL(fileURLWithPath: folder)) }
        }
    }

    /// Choosing a folder in this window also tells macOS that Mac Agent may read it.
    @objc func chooseNotes() {
        let choose = NSOpenPanel()
        choose.canChooseDirectories = true
        choose.canChooseFiles = false
        choose.canCreateDirectories = true
        choose.message = "Mac Agent searches this folder on your Mac. The lines that a task needs go to Gemini, so choose a folder that is meant for this."
        choose.prompt = "Use This Folder"
        NSApp.activate(ignoringOtherApps: true)
        guard choose.runModal() == .OK, let folder = choose.url else { return }
        var allowed = CharacterSet.urlQueryAllowed
        allowed.remove(charactersIn: "&+=#?")
        let path = folder.path.addingPercentEncoding(withAllowedCharacters: allowed) ?? ""
        BridgeIPCClient.shared.request("/api/notes-folder?path=\(path)", method: "POST") { _ in }
    }

    /// Without these, an app with a Dock icon has no Quit, no Copy and no Paste.
    static func menus() -> NSMenu {
        let all = NSMenu()
        func add(_ title: String, _ items: [(String, Selector?, String, AnyObject?)]) {
            let menu = NSMenu(title: title), item = NSMenuItem()
            for (name, act, key, target) in items {
                if name.isEmpty { menu.addItem(.separator()); continue }
                let one = NSMenuItem(title: name, action: act, keyEquivalent: key)
                one.target = target
                menu.addItem(one)
            }
            item.submenu = menu
            all.addItem(item)
        }
        add("Mac Agent", [("About Mac Agent", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), "", nil), ("", nil, "", nil),
                          ("Settings…", #selector(HUDStatusItem.menuOpenSettings), ",", HUDStatusItem.shared), ("", nil, "", nil),
                          ("Hide Mac Agent", #selector(NSApplication.hide(_:)), "h", nil), ("Quit Mac Agent", #selector(NSApplication.terminate(_:)), "q", nil)])
        add("Edit", [("Undo", Selector(("undo:")), "z", nil), ("Cut", #selector(NSText.cut(_:)), "x", nil), ("Copy", #selector(NSText.copy(_:)), "c", nil),
                     ("Paste", #selector(NSText.paste(_:)), "v", nil), ("Select All", #selector(NSText.selectAll(_:)), "a", nil)])
        add("Window", [("Conversation", #selector(MainWindow.openFromMenu), "0", MainWindow.shared), ("Close", #selector(NSWindow.performClose(_:)), "w", nil),
                       ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m", nil)])
        return all
    }

    @objc private func openFromMenu() { open() }

    /// A picture of it, to look at it on a machine that nobody sits at.
    static func savePicture(to file: URL) {
        let one = MainWindow.shared
        one.now = { ("Reading your note About me", true) }
        one.tick()
        one.show(["chrome": "none", "turns": [["asked": "Which of these jobs fits me best?", "came": "The one at Example Ltd., because it asks for Kotlin and is in Pune.", "notes": ["About me.md"]],
                                              ["asked": "Remember that I like morning trains", "came": "I noted that you like morning trains.", "notes": [String]()]]])
        one.window.orderFrontRegardless()
        RunLoop.main.run(until: Date().addingTimeInterval(0.3))
        guard let view = one.window.contentView, let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        NSColor.windowBackgroundColor.setFill()
        view.bounds.fill()
        NSGraphicsContext.restoreGraphicsState()
        view.cacheDisplay(in: view.bounds, to: bitmap)
        try? bitmap.representation(using: .png, properties: [:])?.write(to: file)
        one.window.orderOut(nil)
    }
}
