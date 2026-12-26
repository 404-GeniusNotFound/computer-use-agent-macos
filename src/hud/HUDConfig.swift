//
//  HUDConfig.swift
//  Antigravity OS - Presentation Layer
//
//  Brand Contract: DESIGN.md
//  Thread-Safe Codable Configuration & Atomic Persistence
//

import Foundation
import Security
import AVFoundation

// MARK: - macOS Keychain Wrapper Constants & Functions

public let kGeminiKeychainService = "com.antigravity.hud.gemini-key"
public let kGeminiKeychainAccount = "gemini_api_key"

/// Securely persist Gemini API Key to macOS Keychain
@discardableResult
public func saveGeminiKeyToKeychain(_ key: String) -> Bool {
    guard let data = key.data(using: .utf8) else { return false }

    // Clean upsert: delete existing item first
    _ = deleteGeminiKeyFromKeychain()

    let query: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: kGeminiKeychainService,
        kSecAttrAccount as String: kGeminiKeychainAccount,
        kSecValueData as String: data,
        kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlock
    ]

    let status = SecItemAdd(query as CFDictionary, nil)
    return status == errSecSuccess
}

/// Retrieve Gemini API Key from macOS Keychain
public func loadGeminiKeyFromKeychain() -> String? {
    let query: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: kGeminiKeychainService,
        kSecAttrAccount as String: kGeminiKeychainAccount,
        kSecReturnData as String: true,
        kSecMatchLimit as String: kSecMatchLimitOne
    ]

    var item: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &item)
    guard status == errSecSuccess, let data = item as? Data, let key = String(data: data, encoding: .utf8) else {
        return nil
    }
    return key
}

/// Delete Gemini API Key from macOS Keychain
@discardableResult
public func deleteGeminiKeyFromKeychain() -> Bool {
    let query: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: kGeminiKeychainService,
        kSecAttrAccount as String: kGeminiKeychainAccount
    ]

    let status = SecItemDelete(query as CFDictionary)
    return status == errSecSuccess || status == errSecItemNotFound
}

// MARK: - HUD Configuration Model

struct HUDConfig: Codable, Equatable {
    var hotkey: String               // "control_option_space", "command_space", "control_space", "option_space", "command_shift_space", "none"
    var voiceIdentifier: String      // AVSpeechSynthesisVoice identifier
    var voiceName: String            // AVSpeechSynthesisVoice name (e.g. "Ava (Premium)")
    var mode: String                 // "single_shot" vs "conversational"
    var vadSilenceThreshold: Double  // 0.8s - 4.0s
    var activationSound: String      // "Tink", "Pop", "Bottle", "Purr", "Ping", "Submarine", "None"
    var speechEngine: String         // one of speechEngines

    static let speechEngines = [OpenEars.engineName, "apple_on_device", "gemini_live"]

    /// Unknown names fall back to Apple's recognizer.
    static func known(engine: String) -> String { speechEngines.contains(engine) ? engine : "apple_on_device" }

    static func defaultVoice() -> (identifier: String, name: String) {
        let allVoices = AVSpeechSynthesisVoice.speechVoices()
        if let ava = allVoices.first(where: { $0.identifier.caseInsensitiveCompare("com.apple.voice.premium.en-US.Ava") == .orderedSame }) ??
                     allVoices.first(where: { $0.identifier.localizedCaseInsensitiveContains(".Ava") || $0.name.localizedCaseInsensitiveContains("Ava") }) {
            return (ava.identifier, ava.name)
        }
        if let samantha = allVoices.first(where: { $0.name.caseInsensitiveCompare("Samantha") == .orderedSame }) {
            return (samantha.identifier, samantha.name)
        }
        return ("com.apple.voice.compact.en-US.Samantha", "Samantha")
    }

    init(
        hotkey: String = "control_option_space",
        voiceIdentifier: String = "com.apple.voice.premium.en-US.Ava",
        voiceName: String = "Ava (Premium)",
        mode: String = "single_shot",
        vadSilenceThreshold: Double = 2.0,
        activationSound: String = "Tink",
        speechEngine: String = OpenEars.engineName
    ) {
        let defVoice = HUDConfig.defaultVoice()
        self.hotkey = hotkey
        if (voiceIdentifier == "com.apple.voice.premium.en-US.Ava" || voiceIdentifier.isEmpty) && defVoice.identifier != "com.apple.voice.premium.en-US.Ava" {
            self.voiceIdentifier = defVoice.identifier
            self.voiceName = defVoice.name
        } else {
            self.voiceIdentifier = voiceIdentifier.isEmpty ? defVoice.identifier : voiceIdentifier
            self.voiceName = voiceName.isEmpty ? defVoice.name : voiceName
        }
        self.mode = mode
        self.vadSilenceThreshold = max(0.8, min(4.0, vadSilenceThreshold))
        self.activationSound = activationSound
        self.speechEngine = HUDConfig.known(engine: speechEngine)
    }

    enum CodingKeys: String, CodingKey {
        case hotkey
        case voiceIdentifier
        case voiceName
        case mode
        case vadSilenceThreshold
        case activationSound
        case speechEngine
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        let defVoice = HUDConfig.defaultVoice()
        self.hotkey = try container.decodeIfPresent(String.self, forKey: .hotkey) ?? "control_option_space"
        let decodedId = try container.decodeIfPresent(String.self, forKey: .voiceIdentifier)
        let decodedName = try container.decodeIfPresent(String.self, forKey: .voiceName)

        if let vid = decodedId, !vid.isEmpty {
            self.voiceIdentifier = vid
            self.voiceName = (decodedName != nil && !decodedName!.isEmpty) ? decodedName! : defVoice.name
        } else {
            self.voiceIdentifier = defVoice.identifier
            self.voiceName = defVoice.name
        }

        self.mode = try container.decodeIfPresent(String.self, forKey: .mode) ?? "single_shot"
        let rawVad = try container.decodeIfPresent(Double.self, forKey: .vadSilenceThreshold) ?? 2.0
        self.vadSilenceThreshold = max(0.8, min(4.0, rawVad))
        self.activationSound = try container.decodeIfPresent(String.self, forKey: .activationSound) ?? "Tink"
        let rawEngine = try container.decodeIfPresent(String.self, forKey: .speechEngine) ?? OpenEars.engineName
        self.speechEngine = HUDConfig.known(engine: rawEngine)
    }

    static let `default` = HUDConfig()
}

// MARK: - Thread-Safe Atomic Config Persistence Manager

final class HUDConfigManager: @unchecked Sendable {
    static let shared = HUDConfigManager()
    static let configDidChangeNotification = Notification.Name("AntigravityConfigDidChange")

    private let queue = DispatchQueue(label: "com.antigravity.hud.config", qos: .userInitiated)
    private var internalConfig: HUDConfig
    let configURL: URL

    var config: HUDConfig {
        return queue.sync { internalConfig }
    }

    init(customURL: URL? = nil) {
        if let custom = customURL {
            self.configURL = custom
        } else {
            // HUD_CONFIG keeps the settings apart from those of an older copy on the same Mac
            let path = getenv("HUD_CONFIG").map { String(cString: $0) } ?? "~/.antigravity/config.json"
            let expandedPath = (path as NSString).expandingTildeInPath
            self.configURL = URL(fileURLWithPath: expandedPath)
        }

        self.internalConfig = HUDConfig.default
        // Load initial config from disk
        self.internalConfig = self.loadFromDisk()
    }

    /// Read config from file if present, else initialize with default
    private func loadFromDisk() -> HUDConfig {
        guard FileManager.default.fileExists(atPath: configURL.path) else {
            return HUDConfig.default
        }

        do {
            let data = try Data(contentsOf: configURL)
            let decoder = JSONDecoder()
            let decoded = try decoder.decode(HUDConfig.self, from: data)
            return decoded
        } catch {
            print("[HUDConfig] Error reading config from \(configURL.path): \(error). Using defaults.")
            return HUDConfig.default
        }
    }

    /// Atomically write current config to disk
    @discardableResult
    private func writeToDisk(_ configToSave: HUDConfig) -> Bool {
        do {
            let dirURL = configURL.deletingLastPathComponent()
            if !FileManager.default.fileExists(atPath: dirURL.path) {
                try FileManager.default.createDirectory(at: dirURL, withIntermediateDirectories: true, attributes: nil)
            }

            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            let data = try encoder.encode(configToSave)

            // Atomic file write using Foundation atomic option
            try data.write(to: configURL, options: .atomic)
            return true
        } catch {
            print("[HUDConfig] Failed to atomically persist config to \(configURL.path): \(error)")
            return false
        }
    }

    /// Synchronously or asynchronously update the configuration, write to disk, and broadcast notification
    func update(_ modifier: (inout HUDConfig) -> Void) {
        var updatedConfig: HUDConfig!
        queue.sync {
            var draft = self.internalConfig
            modifier(&draft)
            draft.vadSilenceThreshold = max(0.8, min(4.0, draft.vadSilenceThreshold))
            draft.speechEngine = HUDConfig.known(engine: draft.speechEngine)
            self.internalConfig = draft
            self.writeToDisk(draft)
            updatedConfig = draft
        }

        DispatchQueue.main.async {
            NotificationCenter.default.post(
                name: HUDConfigManager.configDidChangeNotification,
                object: updatedConfig
            )
        }
    }

    /// Manually reload from disk (e.g. after external edits)
    func reload() {
        var updatedConfig: HUDConfig!
        queue.sync {
            self.internalConfig = self.loadFromDisk()
            updatedConfig = self.internalConfig
        }

        DispatchQueue.main.async {
            NotificationCenter.default.post(
                name: HUDConfigManager.configDidChangeNotification,
                object: updatedConfig
            )
        }
    }

    /// Reset configuration back to defaults
    func resetToDefaults() {
        update { $0 = HUDConfig.default }
    }

    // MARK: - Keychain Delegation Methods

    @discardableResult
    func saveGeminiKeyToKeychain(_ key: String) -> Bool {
        return Antigravity_HUD_KeychainSave(key)
    }

    func loadGeminiKeyFromKeychain() -> String? {
        return Antigravity_HUD_KeychainLoad()
    }

    @discardableResult
    func deleteGeminiKeyFromKeychain() -> Bool {
        return Antigravity_HUD_KeychainDelete()
    }
}

private func Antigravity_HUD_KeychainSave(_ key: String) -> Bool {
    return saveGeminiKeyToKeychain(key)
}

private func Antigravity_HUD_KeychainLoad() -> String? {
    return loadGeminiKeyFromKeychain()
}

private func Antigravity_HUD_KeychainDelete() -> Bool {
    return deleteGeminiKeyFromKeychain()
}
