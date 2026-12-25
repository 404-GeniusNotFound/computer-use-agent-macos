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
    var onHidePanel: (() -> Void)?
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
        guard let event = NSApp.currentEvent else {
            toggleSettingsPopover(sender)
            return
        }

        if event.type == .rightMouseUp || event.modifierFlags.contains(.control) {
            showContextMenu(sender)
        } else {
            toggleSettingsPopover(sender)
        }
    }

    func toggleSettingsPopover(_ anchorView: NSView) {
        SettingsPopover.shared.toggle(relativeTo: anchorView.bounds, of: anchorView, preferredEdge: .minY)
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

        // 1. Header (Brand)
        let header = NSMenuItem(title: "Mac Agent", action: nil, keyEquivalent: "")
        header.isEnabled = false
        menu.addItem(header)

        // 2. Status Info
        let stateName = panel?.currentState.name ?? "IDLE"
        let statusItem = NSMenuItem(title: "Status: \(stateName)", action: nil, keyEquivalent: "")
        statusItem.isEnabled = false
        menu.addItem(statusItem)

        menu.addItem(NSMenuItem.separator())

        for (title, act) in [("Show Panel", #selector(menuShowPanel)), ("Hide Panel", #selector(menuHidePanel))] {
            let item = NSMenuItem(title: title, action: act, keyEquivalent: "")
            item.target = self
            menu.addItem(item)
        }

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
        let hotkey = config.hotkey
        let hotkeyDisplay = hotkey == "command_space" ? "⌘Space" : (hotkey == "option_space" ? "⌥Space" : (hotkey == "command_shift_space" ? "⇧⌘Space" : "⌃Space"))
        let voiceItem = NSMenuItem(title: "Speak a Task (\(hotkeyDisplay))", action: #selector(menuTriggerVoice), keyEquivalent: "")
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

        let visibleItem = NSMenuItem(title: "Show Me the Work", action: #selector(menuToggleVisible), keyEquivalent: "")
        visibleItem.target = self
        visibleItem.state = UserDefaults.standard.bool(forKey: "WorkBehind") ? .off : .on
        menu.addItem(visibleItem)

        menu.addItem(NSMenuItem.separator())

        // 6. Quit Action
        let quitItem = NSMenuItem(title: "Quit Mac Agent", action: #selector(menuQuit), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)
    }

    /// The same menu, from the button in the panel.
    func showMenu(under view: NSView) {
        updateContextMenu()
        contextMenu?.popUp(positioning: nil, at: NSPoint(x: 0, y: view.bounds.height + 4), in: view)
    }

    @objc private func menuShowPanel() { onShowPanel?() }
    @objc private func menuPlan() { onPlan?() }
    @objc private func menuSwitchAccount() { onSwitchAccount?() }
    @objc private func menuHidePanel() { onHidePanel?() }

    private func showContextMenu(_ button: NSStatusBarButton) {
        updateContextMenu()
        if let menu = contextMenu {
            menu.popUp(positioning: nil, at: NSPoint(x: 0, y: button.bounds.height + 4), in: button)
        }
    }

    @objc private func menuOpenSettings() {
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

    /// On: apps come to the front, with the agent's cursor. Off: it works behind what the person is doing.
    @objc private func menuToggleVisible() {
        UserDefaults.standard.set(!UserDefaults.standard.bool(forKey: "WorkBehind"), forKey: "WorkBehind")
    }

    @objc private func menuQuit() {
        NSApp.terminate(nil)
    }
}
