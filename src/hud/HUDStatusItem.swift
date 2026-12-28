//
//  HUDStatusItem.swift
//  Antigravity OS - Presentation Layer
//
//  Brand Contract: DESIGN.md
//  macOS Menu Bar NSStatusItem with Popover Anchor & Contextual Menu
//

import Cocoa
import AppKit

final class HUDStatusItem: NSObject, NSMenuDelegate {
    static let shared = HUDStatusItem()

    private(set) var statusItem: NSStatusItem?
    private(set) var contextMenu: NSMenu?
    public weak var panel: HUDPanel?
    var onTriggerVoice: (() -> Void)?
    var onShowPanel: (() -> Void)?
    var onNewConversation: (() -> Void)?
    var onHidePanel: (() -> Void)?
    var panelIsOpen: (() -> Bool)?
    var onPlan: (() -> Void)?
    var onSwitchAccount: (() -> Void)?

    override init() {
        super.init()
    }

    func setup(panel: HUDPanel?, onTriggerVoice: (() -> Void)? = nil) {
        self.panel = panel
        self.onTriggerVoice = onTriggerVoice

        // Create standard system menu bar item
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        self.statusItem = item

        if let button = item.button {
            button.image = createTemplateIcon()
            button.imagePosition = .imageOnly
            button.toolTip = "Mac Agent"
            button.sendAction(on: [.leftMouseUp, .rightMouseUp])
            button.action = #selector(handleStatusButtonClick(_:))
            button.target = self
        }

        buildContextMenu()
        observeConfigNotifications()
    }

    private func createTemplateIcon() -> NSImage {
        if let symbol = NSImage(systemSymbolName: "waveform.circle.fill", accessibilityDescription: "Mac Agent") {
            symbol.isTemplate = true
            return symbol
        }

        // Vector template icon fallback: Orbital ring with core dot
        let size = NSSize(width: 18, height: 18)
        let img = NSImage(size: size, flipped: false) { _ in
            let outer = NSRect(x: 2.5, y: 2.5, width: 13, height: 13)
            let path = NSBezierPath(ovalIn: outer)
            path.lineWidth = 1.4
            NSColor.black.setStroke()
            path.stroke()

            let core = NSRect(x: 6.5, y: 6.5, width: 5, height: 5)
            let corePath = NSBezierPath(ovalIn: core)
            NSColor.black.setFill()
            corePath.fill()
            return true
        }
        img.isTemplate = true
        return img
    }

    private func observeConfigNotifications() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(configDidChange(_:)),
            name: HUDConfigManager.configDidChangeNotification,
            object: nil
        )
    }

    @objc private func configDidChange(_ notification: Notification) {
        let config = (notification.object as? HUDConfig) ?? HUDConfigManager.shared.config
        let modeDisplay = config.mode == "conversational" ? "Conversational" : "Single-Shot"
        statusItem?.button?.toolTip = "Mac Agent (\(modeDisplay))"
    }

    // MARK: - Menu Bar Button Action

    @objc private func handleStatusButtonClick(_ sender: NSStatusBarButton) {
        if let event = NSApp.currentEvent, event.type == .rightMouseUp || event.modifierFlags.contains(.control) {
            showContextMenu(sender)
        } else {
            onShowPanel?()  // never closes it: closing also stops a task
        }
    }

    // MARK: - Contextual Menu

    private func buildContextMenu() {
        let menu = NSMenu(title: "Mac Agent")
        menu.delegate = self
        self.contextMenu = menu
    }

    func updateContextMenu() {
        guard let menu = contextMenu else { return }
        menu.removeAllItems()

        // 1. Closing first: it is what someone looks for when the panel is in the way
        let open = panelIsOpen?() ?? true
        for (title, act) in [open ? ("Close Panel", #selector(menuHidePanel)) : ("Open Panel", #selector(menuShowPanel)), ("Open Conversation Window", #selector(menuWindow)), ("Quit Mac Agent", #selector(menuQuit))] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            menu.addItem(item)
        }

        menu.addItem(NSMenuItem.separator())
        // Where it works
        for (title, act, on) in [("Work in the Background", #selector(menuWorkBehind), WorkMode.behind), ("Work in Front of Me", #selector(menuWorkInFront), !WorkMode.behind)] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            item.state = on ? .on : .off
            menu.addItem(item)
        }
        menu.addItem(NSMenuItem.separator())
        for (title, act, on) in [("Ask Me Before Risky Steps", #selector(menuAskFirst), !Autonomy.on), ("Work on Its Own", #selector(menuOnItsOwn), Autonomy.on)] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            item.state = on ? .on : .off
            menu.addItem(item)
        }
        menu.addItem(NSMenuItem.separator())
        let fresh = NSMenuItem(title: "New Conversation", action: #selector(menuNewConversation), keyEquivalent: "")
        fresh.target = self
        menu.addItem(fresh)
        if WorkMode.behind {
            let item = NSMenuItem(title: "Show What It's Doing", action: #selector(menuShowWork), keyEquivalent: "")
            item.target = self
            menu.addItem(item)
        }
        for (title, act) in [("My Notes", #selector(MainWindow.showNotes)), ("Use Another Notes Folder…", #selector(MainWindow.chooseNotes)), ("Connect Chrome for Good…", #selector(MainWindow.connectChrome))] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = MainWindow.shared
            menu.addItem(item)
        }
        menu.addItem(secondLookItem())
        menu.addItem(NSMenuItem.separator())
        for (title, act) in [("How Much Is Left on My Plan", #selector(menuPlan)), ("Switch Google Account…", #selector(menuSwitchAccount))] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            menu.addItem(item)
        }
        menu.addItem(NSMenuItem.separator())

        // 3. Settings / Preferences
        let settingsItem = NSMenuItem(title: "Settings & Preferences...", action: #selector(menuOpenSettings), keyEquivalent: ",")
        settingsItem.target = self
        menu.addItem(settingsItem)

        // 4. Voice Trigger
        let config = HUDConfigManager.shared.config
        let shortcut = ["control_option_space": " (⌃⌥Space)", "command_space": " (⌘Space)", "control_space": " (⌃Space)", "option_space": " (⌥Space)", "command_shift_space": " (⇧⌘Space)"][config.hotkey] ?? ""
        let voiceItem = NSMenuItem(title: "Speak a Task\(shortcut)", action: #selector(menuTriggerVoice), keyEquivalent: "")
        voiceItem.target = self
        menu.addItem(voiceItem)

        menu.addItem(NSMenuItem.separator())

        // 5. Turn-Taking Mode Toggles
        let currentMode = config.mode
        let singleShotItem = NSMenuItem(title: "Listen Only When I Click", action: #selector(menuSelectSingleShot), keyEquivalent: "")
        singleShotItem.target = self
        singleShotItem.state = (currentMode != "conversational") ? .on : .off
        menu.addItem(singleShotItem)

        let conversationalItem = NSMenuItem(title: "Keep Listening After an Answer", action: #selector(menuSelectConversational), keyEquivalent: "")
        conversationalItem.target = self
        conversationalItem.state = (currentMode == "conversational") ? .on : .off
        menu.addItem(conversationalItem)

    }

    /// Which apps Second look reads. It is off until the person ticks one, and off again after Mac Agent is started anew.
    private func secondLookItem() -> NSMenuItem {
        let inside = NSMenu(title: "Second Look")
        func add(_ title: String, _ act: Selector?, on: Bool = false) {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            item.state = on ? .on : .off
            inside.addItem(item)
        }
        add("Off", #selector(menuSecondLookOff), on: SecondLook.apps.isEmpty)
        inside.addItem(NSMenuItem.separator())
        add("Warn me when what I write contradicts these apps:", nil)
        for app in SecondLook.choices { add(app, #selector(menuSecondLookApp(_:)), on: SecondLook.apps.contains(app)) }
        inside.addItem(NSMenuItem.separator())
        add("Let Gemini Judge Unclear Lines (Sends Them to Google)", #selector(menuSecondLookGemini), on: SecondLook.gemini)
        let item = NSMenuItem(title: "Second Look", action: nil, keyEquivalent: "")
        item.state = SecondLook.apps.isEmpty ? .off : .on
        item.submenu = inside
        return item
    }

    @objc private func menuSecondLookOff() { SecondLook.set(apps: []) }
    @objc private func menuSecondLookGemini() { SecondLook.set(apps: SecondLook.apps, gemini: !SecondLook.gemini) }
    @objc private func menuSecondLookApp(_ item: NSMenuItem) {
        SecondLook.set(apps: SecondLook.apps.contains(item.title) ? SecondLook.apps.filter { $0 != item.title } : SecondLook.apps + [item.title])
    }

    /// The same menu, from the button in the panel.
    func showMenu(under view: NSView) {
        updateContextMenu()
        contextMenu?.popUp(positioning: nil, at: NSPoint(x: 0, y: view.bounds.height + 4), in: view)
    }

    @objc private func menuShowPanel() { onShowPanel?() }
    @objc private func menuWindow() { MainWindow.shared.open() }
    @objc private func menuPlan() { onPlan?() }
    @objc private func menuSwitchAccount() { onSwitchAccount?() }
    @objc private func menuHidePanel() { onHidePanel?() }

    private func showContextMenu(_ button: NSStatusBarButton) {
        updateContextMenu()
        if let menu = contextMenu {
            menu.popUp(positioning: nil, at: NSPoint(x: 0, y: button.bounds.height + 4), in: button)
        }
    }

    @objc func menuOpenSettings() {
        if let button = statusItem?.button {
            SettingsPopover.shared.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        } else if let panelView = panel?.contentView {
            SettingsPopover.shared.show(relativeTo: panelView.bounds, of: panelView, preferredEdge: .minY)
        }
    }

    @objc private func menuTriggerVoice() {
        onTriggerVoice?()
    }

    @objc private func menuSelectSingleShot() {
        HUDConfigManager.shared.update { $0.mode = "single_shot" }
    }

    @objc private func menuSelectConversational() {
        HUDConfigManager.shared.update { $0.mode = "conversational" }
    }

    @objc private func menuWorkBehind() { WorkMode.behind = true }
    @objc private func menuWorkInFront() {
        WorkMode.behind = false
        WorkWindow.shared.orderOut(nil)
    }
    @objc private func menuAskFirst() { Autonomy.on = false }
    @objc private func menuOnItsOwn() { Autonomy.on = true }
    @objc private func menuNewConversation() { onNewConversation?() }
    @objc private func menuShowWork() { WorkWindow.shared.open() }

    @objc private func menuQuit() {
        NSApp.terminate(nil)
    }
}
