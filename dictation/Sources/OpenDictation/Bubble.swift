import AppKit
import SwiftUI

/// The small bubble at the bottom of the screen. It never takes the focus from the app being typed into.
@MainActor
final class Bubble {
    enum Look: Equatable { case starting, listening(hint: String), writing, message(String) }

    final class Model: ObservableObject {
        @Published var look = Look.writing
        @Published var levels = [Float](repeating: 0, count: 16)
    }

    private let model = Model()
    private var hiding: Task<Void, Never>?
    private lazy var panel: NSPanel = {
        let panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        panel.level = .statusBar
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        let view = NSHostingView(rootView: BubbleView(model: model))
        view.sizingOptions = []  // otherwise a long message resizes and moves the panel
        panel.contentView = view
        return panel
    }()

    var isListening: Bool { if case .listening = model.look { return panel.isVisible } else { return false } }

    func show(_ look: Look, for seconds: Double? = nil) {
        hiding?.cancel()
        if case .listening = look, isListening {} else { model.levels = model.levels.map { _ in 0 } }
        model.look = look
        let screen = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.main
        if let area = screen?.visibleFrame {
            let size = NSSize(width: 520, height: 90)
            panel.setFrame(NSRect(x: area.midX - size.width / 2, y: area.minY + 12, width: size.width, height: size.height), display: true)
        }
        panel.orderFrontRegardless()
        if let seconds {
            hiding = Task { [weak self] in
                try? await Task.sleep(nanoseconds: UInt64(seconds * 1e9))
                if !Task.isCancelled { self?.hide() }
            }
        }
    }

    func level(_ value: Float) {
        model.levels.removeFirst()
        model.levels.append(value)
    }

    func hide() {
        hiding?.cancel()
        panel.orderOut(nil)
    }
}

private struct BubbleView: View {
    @ObservedObject var model: Bubble.Model

    var body: some View {
        HStack(spacing: 10) {
            switch model.look {
            case .starting:
                Text("Starting the microphone").foregroundStyle(.white.opacity(0.75))
            case .listening(let hint):
                HStack(spacing: 3) {
                    ForEach(model.levels.indices, id: \.self) { i in
                        Capsule().fill(.white).frame(width: 3, height: 4 + 18 * CGFloat(model.levels[i]))
                    }
                }
                .frame(height: 24)
                .animation(.linear(duration: 0.08), value: model.levels)
                Text(hint).foregroundStyle(.white.opacity(0.75))
            case .writing:
                ProgressView().controlSize(.small).colorScheme(.dark)
                Text("Writing")
            case .message(let text):
                Text(text).multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
            }
        }
        .font(.system(size: 13, weight: .medium))
        .foregroundStyle(.white)
        .padding(.horizontal, 18)
        .padding(.vertical, 10)
        .background(Color.black.opacity(0.85), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 22, style: .continuous).strokeBorder(.white.opacity(0.2)))
        .padding(1)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
        .accessibilityElement(children: .combine)
    }
}
