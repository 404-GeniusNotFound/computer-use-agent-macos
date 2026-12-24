import AppKit
import AVFoundation
import DictationCore
import FluidAudio
import NaturalLanguage
import ServiceManagement

@MainActor
final class App: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private enum Model { case loading(Double), ready, failed(String) }

    private static let longest = 600.0  // seconds in one dictation
    private static let silentStart = 3.0  // seconds to wait for the first sound from the microphone
    private static let tail = 0.2  // seconds kept after the key is let go, for the end of the last word
    private static let pause = 0.25  // seconds of quiet before reading ahead
    private static let longestDraft = 60  // seconds: reading a longer recording again at every pause would waste power
    private static let quietest: Float = 0.02  // below this level nobody spoke

    private let ears = Ears(), paster = Paster(), bubble = Bubble()
    private let sound: SoundSource
    private let testing: Bool
    private let icon = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    private var model = Model.loading(0)
    private var shortcut = Shortcut()
    private var hotKey: HotKey?, escape: HotKey?
    private var recording = false
    private var ending = false  // the key is up, and the last word is still coming in
    private var hearing = false  // sound has arrived since the key went down
    private var pressedAt = 0.0
    private var recordingNumber = 0
    private var loudest: Float = 0
    private var work: Task<Void, Never>?
    private var last = ""  // in memory only
    private var draft: Task<String, Error>?  // read during a pause, and still complete
    private var quietSince: Double?
    private var unwritten: [Float] = []  // the last recording, until its text has been delivered. In memory only

    override init() {
        let file = ProcessInfo.processInfo.environment["OPEN_DICTATION_SOUND"]
        testing = file != nil
        sound = file.map { SoundFile($0) } ?? Microphone()
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        menu.delegate = self
        icon.menu = menu
        drawIcon()
        setShortcut(Settings.shortcut)
        loadModel()
        if testing { return }
        Task {
            _ = await AVCaptureDevice.requestAccess(for: .audio)
            if !Paster.mayPaste { askToPaste() }
        }
    }

    // MARK: Speech model

    private func loadModel() {
        model = .loading(0)
        Task {
            do {
                try await ears.load { part in Task { @MainActor [weak self] in
                    if let self, case .loading = self.model { self.model = .loading(part) }
                } }
                model = .ready
                log("ready")
                if !testing { bubble.show(.message("Ready. Hold \(Settings.shortcut.name) and speak."), for: 4) }
            } catch {
                model = .failed(error.localizedDescription)
                log("model failed: \(error)")
                bubble.show(.message("The speech model did not load. Check the internet connection, then press \(Settings.shortcut.name) to try again."), for: 6)
            }
        }
    }

    // MARK: Recording

    private func setShortcut(_ choice: HotKey.Choice) {
        hotKey?.remove()
        hotKey = HotKey(choice, down: { [weak self] in self?.pressed() }, up: { [weak self] in self?.released() })
        if hotKey == nil { bubble.show(.message("Another app uses \(choice.name). Pick a different shortcut in the menu."), for: 6) }
    }

    private var now: Double { ProcessInfo.processInfo.systemUptime }

    private func pressed() {
        if ending { return }
        switch model {
        case .ready: break
        case .loading(let part):
            bubble.show(.message("Getting the speech model ready (\(Int(part * 100))%). The first time takes a few minutes."), for: 3)
            return
        case .failed:
            loadModel()
            bubble.show(.message("Trying to load the speech model again."), for: 3)
            return
        }
        act(on: shortcut.down(at: now))
    }

    private func released() {
        act(on: shortcut.up(at: now))
        if recording, shortcut.isHandsFree, bubble.isListening { bubble.show(.listening(hint: handsFreeHint)) }
    }

    private var handsFreeHint: String { "\(Settings.shortcut.name) to finish, Esc to cancel" }

    private func act(on action: Shortcut.Action) {
        switch action {
        case .none: break
        case .start: start()
        case .finish: finish()
        }
    }

    private func start() {
        if !testing, AVCaptureDevice.authorizationStatus(for: .audio) == .denied {
            shortcut.reset()
            bubble.show(.message("Allow the microphone for Open Dictation in System Settings, under Privacy & Security."), for: 6)
            return
        }
        loudest = 0
        pressedAt = now
        hearing = false
        draft = nil
        quietSince = nil
        recordingNumber += 1
        let number = recordingNumber
        do {
            try sound.start(level: { value in
                DispatchQueue.main.async { [weak self] in
                    guard let self, self.recording, self.recordingNumber == number else { return }
                    if !self.hearing {  // say "Listening" only once sound really arrives
                        self.hearing = true
                        self.log(String(format: "listening after %.0f ms", (self.now - self.pressedAt) * 1000))
                        self.bubble.show(.listening(hint: self.shortcut.isHandsFree ? self.handsFreeHint : "Listening"))
                    }
                    self.loudest = max(self.loudest, value)
                    self.readAhead(value)
                    self.bubble.level(value)
                }
            }, lost: { [weak self] in
                Task { @MainActor in self?.finish() }  // keep what was said before the microphone went away
            })
        } catch {
            shortcut.reset()
            log("microphone failed: \(error)")
            bubble.show(.message("The microphone did not start. Check that one is connected."), for: 5)
            return
        }
        recording = true
        escape = HotKey(HotKey.escape, down: { [weak self] in self?.cancel() })
        bubble.show(.starting)
        drawIcon()
        DispatchQueue.main.asyncAfter(deadline: .now() + App.silentStart) { [weak self] in
            guard let self, self.recording, self.recordingNumber == number, !self.hearing else { return }
            _ = self.stopRecording()
            self.log("the microphone sent nothing")
            self.bubble.show(.message("The microphone is on but sends no sound. Try another one in System Settings, under Sound."), for: 6)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + App.longest) { [weak self] in
            if let self, self.recording, self.recordingNumber == number { self.finish() }
        }
    }

    /// People usually pause before they let go. Reading then means that the text is ready when they do.
    private func readAhead(_ level: Float) {
        guard loudest >= App.quietest else { return }
        if level > max(App.quietest, loudest * 0.06) {
            draft = nil  // more was said, so what was read is no longer complete
            quietSince = nil
            return
        }
        let since = quietSince ?? now
        quietSince = since
        guard draft == nil, now - since >= App.pause else { return }
        let samples = sound.soFar()
        guard samples.count < App.longestDraft * Int(Recording.rate) else { return }
        let ears = ears
        draft = Task { try await ears.read(samples) }
    }

    private func stopRecording() -> [Float] {
        endRecording()
        return sound.stop()
    }

    private func endRecording() {
        recording = false
        shortcut.reset()
        escape?.remove()
        escape = nil
        drawIcon()
    }

    private func cancel() {
        guard recording else { return }
        unwritten = stopRecording()
        bubble.show(.message("Cancelled. To write it after all, use the menu."), for: 2)
        log("cancelled")
    }

    private func finish() {
        guard recording else { return }
        endRecording()
        ending = true
        let app = NSWorkspace.shared.frontmostApplication?.processIdentifier
        let released = now
        bubble.show(.writing)
        let draft = draft
        DispatchQueue.main.asyncAfter(deadline: .now() + (draft == nil ? App.tail : 0)) { [weak self] in
            guard let self else { return }
            self.ending = false
            let samples = self.sound.stop()
            self.unwritten = samples
            guard samples.count > Int(Recording.rate * 0.25), self.loudest >= App.quietest else {
                self.bubble.show(.message("I didn't hear anything."), for: 2)
                self.log("nothing heard")
                return
            }
            self.enqueue(samples, draft: draft, into: app, released: released)
        }
    }

    /// One at a time, in the order spoken.
    private func enqueue(_ samples: [Float], draft: Task<String, Error>? = nil, into app: pid_t?, released: Double) {
        let before = work
        work = Task {
            await before?.value
            await write(samples, draft: draft, into: app, released: released)
        }
    }

    @objc private func writeAgain() {
        guard case .ready = model, !recording, !unwritten.isEmpty else { return }
        bubble.show(.writing)
        enqueue(unwritten, into: NSWorkspace.shared.frontmostApplication?.processIdentifier, released: now)
    }

    // MARK: Writing

    private func write(_ samples: [Float], draft: Task<String, Error>?, into app: pid_t?, released: Double) async {
        let heard: String
        do {
            if let early = try? await draft?.value { heard = early } else { heard = try await ears.read(samples) }
        } catch {
            log("reading failed: \(error)")
            say("That could not be read, but the recording is kept. Choose Write Last Recording in the menu.")
            return
        }
        let text = App.tidy(heard)
        log(String(format: "read %.1f s of sound, text ready %.2f s after letting go%@", Double(samples.count) / Recording.rate, now - released, draft == nil ? "" : ", read ahead"))
        guard !text.isEmpty else { return say("I didn't catch any words.") }
        last = text
        if unwritten == samples { unwritten = [] }  // from here the text itself is safe, in the menu
        // Never type into an app that came to the front after the person finished speaking.
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == app else {
            paster.copy(text)
            return say("You switched apps, so the text is on the clipboard. Press ⌘V to paste it.")
        }
        let outcome = await paster.paste(Settings.spaceAfter && text.last?.isNewline != true ? text + " " : text)
        log("\(outcome)")
        switch outcome {
        case .pasted:
            log(String(format: "typed %.2f s after letting go", paster.arrivedAt - released))
            if !recording { bubble.hide() }
        case .passwordField:
            say("A password field or a secure app is active, so nothing was typed. Copy it from the menu.")
        case .notAllowed, .notTaken:
            paster.copy(text)
            say("The text could not be pasted, so it is on the clipboard. Press ⌘V. If this keeps happening, choose Allow Pasting in the menu.")
        }
    }

    /// Does not cover up a dictation that has already begun.
    private func say(_ message: String) {
        if !recording { bubble.show(.message(message), for: 6) }
    }

    static func tidy(_ heard: String) -> String {
        Tidy.text(heard, words: Settings.words, exact: Settings.exact || !isEnglish(heard)) {
            TextNormalizer.shared.normalizeSentence($0, smallNumbersAsWords: true)
        }
    }

    /// The rules are for English. "Um", for example, is a real word in German and Portuguese.
    private static func isEnglish(_ text: String) -> Bool {
        let recognizer = NLLanguageRecognizer()
        recognizer.processString(text)
        return recognizer.dominantLanguage == .english
    }

    // MARK: Menu

    private func drawIcon() {
        icon.button?.image = NSImage(systemSymbolName: recording ? "mic.fill" : "mic", accessibilityDescription: "Open Dictation")
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let status: String
        switch model {
        case .loading(let part): status = "Getting the speech model ready (\(Int(part * 100))%)"
        case .ready: status = "Hold \(Settings.shortcut.name) and speak, or tap it to talk hands-free"
        case .failed: status = "The speech model did not load"
        }
        menu.addItem(NSMenuItem(title: status, action: nil, keyEquivalent: ""))
        if case .failed = model { add("Try Again", #selector(tryAgain), to: menu) }
        menu.addItem(.separator())
        add("Copy Last Dictation", last.isEmpty ? nil : #selector(copyLast), to: menu)
        add("Write Last Recording", unwritten.isEmpty ? nil : #selector(writeAgain), to: menu)
        add("Edit My Words…", #selector(editWords), to: menu)
        menu.addItem(.separator())
        let shortcuts = NSMenu()
        for choice in HotKey.choices {
            let item = add(choice.name, #selector(pickShortcut), to: shortcuts)
            item.representedObject = choice.id
            item.state = choice.id == Settings.shortcut.id ? .on : .off
        }
        let parent = NSMenuItem(title: "Shortcut", action: nil, keyEquivalent: "")
        parent.submenu = shortcuts
        menu.addItem(parent)
        add("Type Exactly What I Say", #selector(toggleExact), to: menu).state = Settings.exact ? .on : .off
        add("Add a Space After Each Dictation", #selector(toggleSpace), to: menu).state = Settings.spaceAfter ? .on : .off
        add("Open at Login", #selector(toggleLogin), to: menu).state = SMAppService.mainApp.status == .enabled ? .on : .off
        add("Allow Pasting…", #selector(allowPasting), to: menu)
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Quit Open Dictation", action: #selector(NSApplication.terminate), keyEquivalent: "q"))
    }

    @discardableResult
    private func add(_ title: String, _ action: Selector?, to menu: NSMenu) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
        item.target = self
        menu.addItem(item)
        return item
    }

    @objc private func tryAgain() { loadModel() }
    @objc private func copyLast() { paster.copy(last) }
    @objc private func toggleExact() { Settings.exact.toggle() }
    @objc private func toggleSpace() { Settings.spaceAfter.toggle() }
    @objc private func allowPasting() { askToPaste() }

    @objc private func editWords() {
        do {
            try Settings.makeWordsFile()
            NSWorkspace.shared.open(Settings.wordsFile)
        } catch { bubble.show(.message("The word list could not be opened: \(error.localizedDescription)"), for: 5) }
    }

    @objc private func pickShortcut(_ item: NSMenuItem) {
        guard !recording, let choice = HotKey.choices.first(where: { $0.id == item.representedObject as? String }) else { return }
        Settings.shortcut = choice
        setShortcut(choice)
    }

    @objc private func toggleLogin() {
        do {
            if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() } else { try SMAppService.mainApp.register() }
        } catch { bubble.show(.message("Open at Login could not be changed: \(error.localizedDescription)"), for: 5) }
    }

    /// macOS 27.3 moved this permission to a new list, where the request alone shows nothing.
    private func askToPaste() {
        CGRequestPostEventAccess()
        let isNew = ProcessInfo.processInfo.isOperatingSystemAtLeast(OperatingSystemVersion(majorVersion: 27, minorVersion: 3, patchVersion: 0))
        let alert = NSAlert()
        alert.messageText = "Let Open Dictation paste into your apps"
        alert.informativeText = isNew
            ? "In System Settings, open Privacy & Security, then System & App Protection Override. Click +, pick Open Dictation, then choose the apps you dictate into, or Override System Protections for all of them.\n\nWithout this, your text goes to the clipboard and you press ⌘V yourself."
            : "In System Settings, open Privacy & Security, then Accessibility, and turn on Open Dictation.\n\nWithout this, your text goes to the clipboard and you press ⌘V yourself."
        alert.addButton(withTitle: "Open System Settings")
        alert.addButton(withTitle: "Not Now")
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn, let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility") {
            NSWorkspace.shared.open(url)
        }
    }

    /// What happened, never what was said.
    private func log(_ message: String) { FileHandle.standardError.write(Data("dictation: \(message)\n".utf8)) }
}
