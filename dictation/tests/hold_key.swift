// Presses a key for some seconds, as a hand would: swift hold_key.swift <key code> <seconds> [control] [shift] [command]
import CoreGraphics
import Foundation

let arguments = CommandLine.arguments
let key = CGKeyCode(arguments[1])!, seconds = Double(arguments[2])!
var flags: CGEventFlags = []
if arguments.contains("control") { flags.insert(.maskControl) }
if arguments.contains("shift") { flags.insert(.maskShift) }
if arguments.contains("command") { flags.insert(.maskCommand) }
for down in [true, false] {
    let event = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)!
    event.flags = flags
    event.post(tap: .cghidEventTap)
    if down { Thread.sleep(forTimeInterval: seconds) }
}
Thread.sleep(forTimeInterval: 0.1)
