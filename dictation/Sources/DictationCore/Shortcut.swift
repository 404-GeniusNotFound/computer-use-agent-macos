/// What one shortcut key does: hold it to talk, or tap it to talk hands-free until the next tap.
public struct Shortcut {
    public enum Action: Equatable { case none, start, finish }
    private enum State { case idle, held(since: Double), handsFree }

    public static let tap = 0.35  // seconds: a shorter press is a tap
    private var state = State.idle

    public init() {}

    public var isHandsFree: Bool { if case .handsFree = state { return true } else { return false } }

    public mutating func down(at time: Double) -> Action {
        switch state {
        case .idle:
            state = .held(since: time)
            return .start
        case .held:
            return .none
        case .handsFree:
            state = .idle
            return .finish
        }
    }

    public mutating func up(at time: Double) -> Action {
        guard case .held(let since) = state else { return .none }
        if time - since < Shortcut.tap {
            state = .handsFree
            return .none
        }
        state = .idle
        return .finish
    }

    /// The recording ended some other way, such as Escape.
    public mutating func reset() { state = .idle }
}
