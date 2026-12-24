import Carbon

/// System-wide shortcuts. This old interface needs no permission, and tells when a key is let go.
final class HotKey {
    struct Choice { let id: String, name: String, key: Int, modifiers: Int }
    static let choices = [
        Choice(id: "control-shift-space", name: "⌃⇧Space", key: kVK_Space, modifiers: controlKey | shiftKey),
        Choice(id: "option-shift-space", name: "⌥⇧Space", key: kVK_Space, modifiers: optionKey | shiftKey),
        Choice(id: "control-option-d", name: "⌃⌥D", key: kVK_ANSI_D, modifiers: controlKey | optionKey),
        Choice(id: "f5", name: "F5", key: kVK_F5, modifiers: 0),
    ]
    static let escape = Choice(id: "escape", name: "Esc", key: kVK_Escape, modifiers: 0)

    private static var all: [UInt32: HotKey] = [:]
    private static var next: UInt32 = 1
    private static var listening = false
    private let id: UInt32
    private var ref: EventHotKeyRef?
    private let down: () -> Void, up: () -> Void

    /// Nil when another app already owns the shortcut.
    init?(_ choice: Choice, down: @escaping () -> Void, up: @escaping () -> Void = {}) {
        HotKey.listen()
        id = HotKey.next
        HotKey.next += 1
        self.down = down
        self.up = up
        let name = EventHotKeyID(signature: 0x4F44_4943, id: id)  // "ODIC"
        guard RegisterEventHotKey(UInt32(choice.key), UInt32(choice.modifiers), name, GetApplicationEventTarget(), 0, &ref) == noErr else { return nil }
        HotKey.all[id] = self
    }

    func remove() {
        if let ref { UnregisterEventHotKey(ref) }
        ref = nil
        HotKey.all[id] = nil
    }

    private static func listen() {
        guard !listening else { return }
        listening = true
        var kinds = [kEventHotKeyPressed, kEventHotKeyReleased].map { EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32($0)) }
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            var name = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil, MemoryLayout<EventHotKeyID>.size, nil, &name)
            guard let key = HotKey.all[name.id] else { return OSStatus(eventNotHandledErr) }
            GetEventKind(event) == UInt32(kEventHotKeyPressed) ? key.down() : key.up()
            return noErr
        }, kinds.count, &kinds, nil, nil)
    }
}
