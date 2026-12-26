#!/usr/bin/env python3
"""
test_hud.py - Automated Unit & Integration Tests for Native Swift HUDPanel
"""

import os
import subprocess
import unittest

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_SCRIPT = os.path.join(WORKSPACE_ROOT, "bin", "build_hud.sh")
HUD_BIN = os.path.join(WORKSPACE_ROOT, "bin", "AntigravityHUD")
SWIFT_SOURCE = os.path.join(WORKSPACE_ROOT, "src", "hud", "HUDPanel.swift")

class TestHUDPanel(unittest.TestCase):

    def test_01_build_script_exists_and_executable(self):
        self.assertTrue(os.path.exists(BUILD_SCRIPT), "bin/build_hud.sh must exist")
        self.assertTrue(os.access(BUILD_SCRIPT, os.X_OK), "bin/build_hud.sh must be executable")

    def test_02_swift_source_exists(self):
        self.assertTrue(os.path.exists(SWIFT_SOURCE), "src/hud/HUDPanel.swift must exist")

    def test_03_clean_compilation_zero_warnings(self):
        result = subprocess.run([BUILD_SCRIPT], capture_output=True, text=True, cwd=WORKSPACE_ROOT)
        self.assertEqual(result.returncode, 0, f"Compilation failed: {result.stderr}")
        self.assertNotIn("warning:", result.stderr.lower(), f"Compilation had warnings: {result.stderr}")
        self.assertTrue(os.path.exists(HUD_BIN), "Compiled binary must exist")
        self.assertTrue(os.access(HUD_BIN, os.X_OK), "Compiled binary must be executable")

    def test_04_native_hud_self_tests(self):
        result = subprocess.run([HUD_BIN, "--test"], capture_output=True, text=True, cwd=WORKSPACE_ROOT)
        self.assertEqual(result.returncode, 0, f"Self-test failed: {result.stderr}")
        self.assertIn("ALL HUD INVARIANTS AND TESTS PASSED", result.stdout)
        self.assertIn("Test 1: NSPanel styleMask & Non-Activating Invariants PASSED", result.stdout)
        self.assertIn("Test 2: Dynamic State Machine & Dimensions PASSED", result.stdout)
        self.assertIn("Test 3: Carbon Command+Space, Option+Space & Esc Hotkey Registration PASSED", result.stdout)
        self.assertIn("Test 4: Local AVSpeechSynthesizer PASSED", result.stdout)
        self.assertIn("Test 5: SFSpeechRecognizer & AudioEngine Configuration PASSED", result.stdout)
        self.assertIn("Test 6: Bridge IPC Serialization PASSED", result.stdout)
        self.assertIn("Test 7: HUDConfig Codable, Clamping & Atomic Persistence PASSED", result.stdout)
        self.assertIn("Test 8: Dynamic VAD Silence Threshold SpeechRecognizer Binding PASSED", result.stdout)
        self.assertIn("Test 9: SettingsPopover & Frosted Glass Hierarchy PASSED", result.stdout)
        self.assertIn("Test 10: HUDStatusItem Menu Bar & Contextual Menu PASSED", result.stdout)
        self.assertIn("Test 11: Conversational Mode Auto-Re-Arming Handlers PASSED", result.stdout)
        self.assertIn("Test 12: Siri 3D Orb Volumetric Layers & Audio RMS Elastic Reactivity PASSED", result.stdout)
        self.assertIn("Test 13: Ephemeral On-Demand Summon & Dismissal Lifecycle PASSED", result.stdout)

    def test_05_design_md_compliance(self):
        with open(SWIFT_SOURCE, "r", encoding="utf-8") as f:
            src = f.read()

        # Invariants from prompt and DESIGN.md
        self.assertIn(".nonactivatingPanel", src, "Must have .nonactivatingPanel")
        self.assertIn(".fullSizeContentView", src, "Must have .fullSizeContentView")
        self.assertIn(".borderless", src, "Must have .borderless")
        self.assertIn(".floating", src, "Level must be .floating")
        self.assertIn(".hudWindow", src, "Material must be .hudWindow")
        self.assertIn("cornerRadius = 20", src, "Corner radius must be 20px")
        self.assertIn("canBecomeKey: Bool { return false }", src, "Must strictly not become key")
        self.assertIn("canBecomeMain: Bool { return false }", src, "Must strictly not become main")
        self.assertIn("kVK_Space", src, "Option+Space Carbon hotkey")
        self.assertIn("kVK_Escape", src, "Esc emergency kill switch")
        self.assertIn("cmdKey", src, "Carbon hotkey must support cmdKey")
        self.assertIn("49", src, "Carbon hotkey must use keyCode 49")
        self.assertIn("http://127.0.0.1:8765/hud/input", src, "Must have IPC endpoint /hud/input")
        self.assertIn("http://127.0.0.1:8765/api/voice-query", src, "Must have IPC endpoint /api/voice-query")
        self.assertIn("http://127.0.0.1:8765/api/abort", src, "Must have IPC abort endpoint /api/abort")

    def test_06_acoustic_cues_and_dynamic_voice_endpoints(self):
        with open(SWIFT_SOURCE, "r", encoding="utf-8") as f:
            src = f.read()

        # Acoustic Cues
        self.assertTrue('NSSound(named: "Tink")?.play()' in src or 'NSSound(named: soundName)?.play()' in src, "Activation sound chime must be played on activation")
        self.assertIn("NSSound(named: \"Pop\")?.play()", src, "Pop chime must be played on finish")
        self.assertIn("NSSound(named: \"Bottle\")?.play()", src, "Bottle sound must be played on abort")

        # Dynamic Voice Selection & Endpoints
        self.assertIn("selectedVoiceIdentifier", src, "LocalTTSManager must have selectedVoiceIdentifier")
        self.assertIn("selectedVoiceName", src, "LocalTTSManager must have selectedVoiceName")
        self.assertIn("func setVoice(named:", src, "LocalTTSManager must have setVoice(named:)")
        self.assertIn("AntigravityVoiceIdentifier", src, "Voice preference key AntigravityVoiceIdentifier")
        self.assertIn("path == \"/voice\"", src, "HUDLocalServer must handle POST /voice")
        self.assertIn("path == \"/voices\"", src, "HUDLocalServer must handle GET /voices")

        # Ava Voice Synthesis Invariants: pitchMultiplier must be 1.0, rate must be 0.50
        self.assertIn("utterance.pitchMultiplier = 1.0", src, "utterance.pitchMultiplier must be 1.0 for natural neural voice clarity")
        self.assertIn("utterance.rate = 0.50", src, "utterance.rate must be 0.50 for natural speech")
        self.assertIn("com.apple.voice.premium.en-US.Ava", src, "LocalTTSManager must prioritize Ava Premium voice identifier")

    def test_07_config_schema_and_settings_persistence(self):
        import json
        config_path = os.path.expanduser("~/.antigravity/config.json")
        self.assertTrue(os.path.exists(config_path), "~/.antigravity/config.json must exist")
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        required_keys = ["activationSound", "hotkey", "mode", "speechEngine", "vadSilenceThreshold", "voiceIdentifier", "voiceName"]
        for key in required_keys:
            self.assertIn(key, data, f"config.json missing key {key}")

        self.assertIn(data["mode"], ["single_shot", "conversational"], "Invalid mode")
        self.assertIn(data["speechEngine"], ["open_on_device", "apple_on_device", "gemini_live"], "Invalid speechEngine")
        self.assertGreaterEqual(data["vadSilenceThreshold"], 0.8, "vadSilenceThreshold < 0.8")
        self.assertLessEqual(data["vadSilenceThreshold"], 4.0, "vadSilenceThreshold > 4.0")
        self.assertEqual(data["vadSilenceThreshold"], 2.0, "vadSilenceThreshold default must be 2.0s")

        # Zero plaintext disk leakage
        self.assertNotIn("apiKey", data, "config.json must never store raw API key")
        self.assertNotIn("geminiKey", data, "config.json must never store raw API key")

        # Ava (Premium) default voice schema invariants
        config_source = os.path.join(WORKSPACE_ROOT, "src", "hud", "HUDConfig.swift")
        self.assertTrue(os.path.exists(config_source), "HUDConfig.swift must exist")
        with open(config_source, "r", encoding="utf-8") as f:
            config_src = f.read()
        self.assertIn("com.apple.voice.premium.en-US.Ava", config_src, "HUDConfig must default to Ava Premium identifier")
        self.assertIn("Ava (Premium)", config_src, "HUDConfig must default to Ava (Premium) name")
        self.assertIn("defaultVoice()", config_src, "HUDConfig must provide dynamic defaultVoice resolution")


    def test_08_control_center_redesign_invariants(self):
        settings_source = os.path.join(WORKSPACE_ROOT, "src", "hud", "SettingsPopover.swift")
        self.assertTrue(os.path.exists(settings_source), "SettingsPopover.swift must exist")
        with open(settings_source, "r", encoding="utf-8") as f:
            settings_src = f.read()

        with open(SWIFT_SOURCE, "r", encoding="utf-8") as f:
            hud_src = f.read()

        # 1. Base Material & Squircle Curvature
        self.assertIn(".popover", settings_src, "Material must be .popover")
        self.assertIn(".behindWindow", settings_src, "BlendingMode must be .behindWindow")
        self.assertIn("cornerRadius = 22.0", settings_src, "Corner radius must be 22.0 squircle")
        self.assertIn("cornerCurve = .continuous", settings_src, "Corner curve must be continuous")
        self.assertIn("borderWidth = 0.5", settings_src, "Hairline border must be 0.5pt")

        # 2. Nested Frosted Capsule Cards
        self.assertIn("class ControlCenterCardView", settings_src, "ControlCenterCardView must exist")
        self.assertIn("alpha: 0.08", settings_src, "Card fill must be rgba(255,255,255,0.08)")
        self.assertIn("cornerRadius = 14.0", settings_src, "Card corner radius must be 14.0")

        # 3. 32x32 Circular Frosted Icon Wells with SF Symbols
        self.assertIn("class CircularIconWellView", settings_src, "CircularIconWellView must exist")
        self.assertIn("cornerRadius = 16.0", settings_src, "Icon well corner radius must be 16.0")
        self.assertIn(chr(34) + "keyboard" + chr(34), settings_src, "Must have keyboard SF Symbol")
        self.assertIn(chr(34) + "waveform" + chr(34), settings_src, "Must have waveform SF Symbol")
        self.assertIn(chr(34) + "bubble.left.and.bubble.right.fill" + chr(34), settings_src, "Must have conversation SF Symbol")
        self.assertIn(chr(34) + "bell.fill" + chr(34), settings_src, "Must have bell.fill SF Symbol")

        # 4. Typography & Harsh Tag Removal
        self.assertNotIn("PREFERENCES", settings_src, "Harsh cyan PREFERENCES tag must be removed")

        # 5. Exactly 5 Curated Natural Voices
        for voice_name in ["Ava", "Samantha", "Daniel", "Karen", "Rishi"]:
            self.assertIn(chr(34) + voice_name + chr(34), settings_src, f"Curated voice {voice_name} must be defined")
        self.assertIn("Ava (Download from System Settings)", settings_src, "Must show uninstalled download prompt for Ava")
        self.assertIn("downloadVoiceButton", settings_src, "Helper button for voice settings must exist")

        # 6. VAD Silence Slider Control Center Card
        self.assertIn("vadValueBadge", settings_src, "Dynamic value badge must exist")
        self.assertIn(chr(34) + "hare.fill" + chr(34), settings_src, "Hare icon must exist below slider")
        self.assertIn(chr(34) + "tortoise.fill" + chr(34), settings_src, "Tortoise icon must exist below slider")

        # 7. HUDPanel Floating Pill Glass Lens & Speech Engine Binding
        self.assertIn("cornerRadius = 22.0", hud_src, "HUD panel pill cornerRadius must be 22.0")
        self.assertIn("cornerCurve = .continuous", hud_src, "HUD panel pill cornerCurve must be continuous")
        self.assertIn("borderWidth = 0.0", hud_src, "HUD panel pill borderWidth must be 0.0")
        self.assertIn(".behindWindow", hud_src, "HUD panel pill blendingMode must be .behindWindow")
        self.assertIn("currentSpeechEngine", hud_src, "HUDPanel must bind speech engine selection")

        # 8. Apple Control Center Generous Spacing & Solid White Wells
        self.assertIn("14.0", settings_src, "Must have 14pt vertical spacing")
        self.assertIn("18.0", settings_src, "Must have 18pt window edge margins")
        self.assertIn("NSColor.white", settings_src, "Icon well must have solid white NSColor.white fill")
        self.assertIn("NSColor.systemBlue", settings_src, "Icon well must have electric blue NSColor.systemBlue glyph")

        # 8b. AGY-SETTINGS-004: 16pt Card Gap & Zero Emojis Invariants
        self.assertIn("16.0", settings_src, "Must have 16pt vertical card gap")
        self.assertNotIn("🍎", settings_src, "Zero consumer emojis (no 🍎)")
        self.assertNotIn("🌐", settings_src, "Zero consumer emojis (no 🌐)")
        self.assertIn("apple.logo", settings_src, "Must use apple.logo SF symbol")
        self.assertIn("sparkles", settings_src, "Must use sparkles SF symbol")

        # 8c. AGY-SETTINGS-004: Pure Title + Control Cards (Zero Verbose Clutter)
        self.assertNotIn("Apple Control Center Preferences", settings_src)
        self.assertNotIn("Apple On-Device: Low-latency", settings_src)
        self.assertNotIn("On-device neural engine or cloud intelligence", settings_src)
        self.assertNotIn("Curated neural and natural studio voices", settings_src)
        self.assertNotIn("Turn-taking silence threshold", settings_src)
        self.assertNotIn("Single-Shot: Listens once", settings_src)
        self.assertNotIn("Single-Shot or continuous conversational loop", settings_src)
        self.assertNotIn("Global activation keyboard shortcut", settings_src)

        # 9. Speech Engine Card: [ Apple On-Device ] vs [ Gemini Intelligence ]
        self.assertIn("speechEngineCard", settings_src, "speechEngineCard must exist")
        self.assertIn("speechEngineSegmentedControl", settings_src, "speechEngineSegmentedControl must exist")
        self.assertIn("Apple On-Device", settings_src, "Apple On-Device must be defined")
        self.assertIn("Gemini Intelligence", settings_src, "Gemini Intelligence must be defined")

        # 10. Secure Keychain Card
        self.assertIn("keychainCard", settings_src, "keychainCard must exist")
        self.assertIn("keychainKeyField", settings_src, "keychainKeyField must exist")
        self.assertIn("NSSecureTextField", settings_src, "NSSecureTextField must exist")
        self.assertIn("saveKeyButton", settings_src, "saveKeyButton must exist")
        self.assertIn("clearKeyButton", settings_src, "clearKeyButton must exist")
        self.assertIn("googleAIStudioButton", settings_src, "googleAIStudioButton must exist")
        self.assertIn("aistudio.google.com", settings_src, "Helper link to Google AI Studio must exist")

        # 11. AGY-SETTINGS-004: Collapsible Drawer & Dynamic Height Adjustment
        self.assertIn("configureKeyButton", settings_src, "Must have configureKeyButton")
        self.assertIn("isKeyDrawerExpanded", settings_src, "Must have isKeyDrawerExpanded")
        self.assertIn("relayoutCards", settings_src, "Must have dynamic relayoutCards")

        # 12. AGY-HUD-SIRI-001: Bottom-Middle Screen Positioning, Borderless Glassmorphism & No Hotkey Badge
        self.assertIn("visible.origin.y + 44.0", hud_src, "HUD panel must float ~44pt above bottom edge / Dock")
        self.assertIn("(visible.width - currentW) / 2.0", hud_src, "HUD panel must be horizontally centered")
        self.assertNotIn("hotkeyBadge", hud_src, "hotkeyBadge must be completely removed from HUDPanel.swift")
        self.assertIn("⌘ Space (Command + Space)", settings_src, "SettingsPopover must support ⌘ Space (Command + Space)")
        self.assertIn("command_space", settings_src, "SettingsPopover must have command_space represented object")
        self.assertIn("AntigravityOrbView", hud_src, "HUDPanel must define AntigravityOrbView")

    def test_09_keychain_wrapper_and_zero_disk_leakage(self):
        config_source = os.path.join(WORKSPACE_ROOT, "src", "hud", "HUDConfig.swift")
        self.assertTrue(os.path.exists(config_source), "HUDConfig.swift must exist")
        with open(config_source, "r", encoding="utf-8") as f:
            config_src = f.read()

        # Security Framework & Keychain APIs
        self.assertIn("import Security", config_src, "Must import Security framework")
        self.assertIn("com.antigravity.hud.gemini-key", config_src, "Must use service com.antigravity.hud.gemini-key")
        self.assertIn("saveGeminiKeyToKeychain", config_src, "saveGeminiKeyToKeychain must exist")
        self.assertIn("loadGeminiKeyFromKeychain", config_src, "loadGeminiKeyFromKeychain must exist")
        self.assertIn("deleteGeminiKeyFromKeychain", config_src, "deleteGeminiKeyFromKeychain must exist")
        self.assertIn("SecItemAdd", config_src, "Must use SecItemAdd")
        self.assertIn("SecItemCopyMatching", config_src, "Must use SecItemCopyMatching")
        self.assertIn("SecItemDelete", config_src, "Must use SecItemDelete")

    def test_10_on_demand_summon_and_siri_3d_orb(self):
        with open(SWIFT_SOURCE, "r", encoding="utf-8") as f:
            src = f.read()

        # Ephemeral lifecycle
        self.assertIn("panel.orderOut(nil)", src, "Panel must be ordered out on launch")
        self.assertIn("func summon(animated:", src, "Must define summon(animated:)")
        self.assertIn("func dismiss(animated:", src, "Must define dismiss(animated:)")
        self.assertIn("CASpringAnimation", src, "Must use spring scale for summon")

        # Siri 3D Volumetric Orb View
        self.assertIn("class Siri3DOrbView: NSView", src, "Siri3DOrbView must be defined")
        self.assertIn("obsidianBackingLayer", src, "Must have obsidian radial backing")
        self.assertIn(".radial", src, "Obsidian backing must be radial")
        self.assertIn("petalsContainerLayer", src, "Must have petals container layer")
        self.assertIn("kCAFilterPlusLighter", src, "Must use additive compositing filter plusLighter")
        self.assertIn("cyanPetal", src, "Must have Electric Cyan petal")
        self.assertIn("magentaPetal", src, "Must have Vivid Magenta petal")
        self.assertIn("violetPetal", src, "Must have Deep Violet petal")
        self.assertIn("emeraldPetal", src, "Must have Ethereal Emerald petal")
        self.assertIn("nucleusCoreLayer", src, "Must have white nucleus core")
        self.assertIn("shadowRadius = 16.0", src, "Nucleus core must have 16pt Gaussian bloom")
        self.assertIn("specularHighlightLayer", src, "Must have Northwest specular glass highlight")
        self.assertIn("updateLevel", src, "Must implement real-time audio RMS reactivity")
        self.assertNotIn("rotate.toValue = 2 * Double.pi", src, "Flat 360-degree rigid disc rotation must be eliminated")

    def test_11_background_antigravity_chat_injection(self):
        daemon_file = os.path.join(WORKSPACE_ROOT, "plugin", "server", "bridge_daemon.py")
        self.assertTrue(os.path.exists(daemon_file), "bridge_daemon.py must exist")
        with open(daemon_file, "r", encoding="utf-8") as f:
            src = f.read()

        # Broken agentapi send-message removed from _inject_prompt_to_antigravity
        inject_func = src[src.find("def _inject_prompt_to_antigravity"):src.find("def _handle_voice_input")]
        self.assertNotIn("agentapi", inject_func, "Broken agentapi call must be removed from _inject_prompt_to_antigravity")

        # Zero focus stealing AppleScript workflow invariants
        self.assertIn("prev_app", inject_func, "Must record prev_app")
        self.assertIn("AXMinimized", inject_func, "Must check and handle AXMinimized")
        self.assertIn("key code 36", inject_func, "Must press Return key code 36")
        self.assertIn("pbcopy", inject_func, "Must use pbcopy for prompt")
        self.assertIn("keystroke \"v\" using command down", inject_func, "Must paste prompt via Cmd+V")
        self.assertIn("tell application \"{prev_app}\" to activate", inject_func, "Must restore previous application")

        # Invariants for minimized window unminimization, Electron fallback, and precision coordinates
        self.assertIn("Electron", inject_func, "Must dynamically identify target process checking Electron as fallback")
        self.assertIn("set value of attribute \"AXMinimized\" of win to false", inject_func, "Must un-minimize window via AppleScript if minimized")
        self.assertIn("time.sleep(0.25)", inject_func, "Must wait 0.25s for Dock expand animation before input")
        self.assertIn("int(win_w * 0.52)", inject_func, "Prompt x must use win_w * 0.52")
        self.assertIn("win_h - 75", inject_func, "Prompt y must use win_h - 75")
        self.assertIn("set value of attribute \"AXMinimized\" of window 1 to true", inject_func, "Must re-miniaturize window back into Dock if originally minimized")

    def test_12_ghost_voice_and_global_hotkey_safeguards(self):
        with open(SWIFT_SOURCE, "r", encoding="utf-8") as f:
            src = f.read()

        # 1. HUDPanel.dismiss() unconditionally stops recording and deactivates speech recognition
        dismiss_func = src[src.find("func dismiss(animated:"):src.find("func triggerEmergencyAbort()")]
        self.assertIn("SpeechRecognizerManager.shared.stopRecording()", dismiss_func, "dismiss() must unconditionally stop recording")
        self.assertIn("transitionTo(state: .idle, animated: false)", dismiss_func, "dismiss() must unconditionally reset to idle")

        # 2. GlobalHotkeyManager strictly removes keyCode 36 (Return) from globalMonitor
        global_monitor_idx = src.find("globalMonitor = NSEvent.addGlobalMonitorForEvents")
        self.assertNotEqual(global_monitor_idx, -1, "globalMonitor registration must exist")
        global_monitor_block = src[global_monitor_idx:src.find("func unregisterHotkeys()", global_monitor_idx)]
        self.assertNotIn("36", global_monitor_block, "keyCode 36 (Return) must NOT be in globalMonitor")
        self.assertIn("53", global_monitor_block, "keyCode 53 (Escape) must remain in globalMonitor")

        # Local monitor retains keyCode 36 (Return) for focused HUD interaction
        local_monitor_idx = src.find("localMonitor = NSEvent.addLocalMonitorForEvents")
        local_monitor_block = src[local_monitor_idx:global_monitor_idx]
        self.assertIn("36", local_monitor_block, "keyCode 36 (Return) must remain in localMonitor")

        # 3. Audio RMS energy gate (< 0.025 RMS) & minimum word count filter in SpeechRecognizerManager
        self.assertIn("minAudioRMSEnergyThreshold: Float = 0.025", src, "minAudioRMSEnergyThreshold must be 0.025")
        self.assertIn("minDirectiveWordCount: Int = 2", src, "minDirectiveWordCount must be 2")
        self.assertIn("func isValidDirective(transcript:", src, "isValidDirective helper must be defined")
        self.assertIn("guard peakRMS >= SpeechRecognizerManager.minAudioRMSEnergyThreshold", src, "Must gate on minAudioRMSEnergyThreshold")
        self.assertIn("guard words.count >= SpeechRecognizerManager.minDirectiveWordCount", src, "Must gate on minDirectiveWordCount")

        # 4. HUDPanel.submitTranscript guards visibility and listening state
        self.assertIn("func submitTranscript(text:", src, "HUDPanel.submitTranscript must be defined")
        self.assertIn("(isListening || isVisible) && currentState != .idle", src, "submitTranscript must drop pending transcripts if dismissed or idle")

if __name__ == "__main__":
    unittest.main()
