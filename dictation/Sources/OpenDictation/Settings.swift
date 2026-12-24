import DictationCore
import Foundation

enum Settings {
    private static let store = UserDefaults.standard

    static var shortcut: HotKey.Choice {
        get { HotKey.choices.first { $0.id == store.string(forKey: "shortcut") } ?? HotKey.choices[0] }
        set { store.set(newValue.id, forKey: "shortcut") }
    }
    /// Type exactly what was said: no fillers removed, no corrections made, no numbers rewritten.
    static var exact: Bool {
        get { store.bool(forKey: "exact") }
        set { store.set(newValue, forKey: "exact") }
    }
    static var spaceAfter: Bool {
        get { store.object(forKey: "spaceAfter") as? Bool ?? true }
        set { store.set(newValue, forKey: "spaceAfter") }
    }

    static let wordsFile = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("OpenDictation/words.txt")

    /// Read again each time, so an edit counts from the next dictation.
    static var words: [Word] { Word.list(from: (try? String(contentsOf: wordsFile, encoding: .utf8)) ?? "") }

    static func makeWordsFile() throws {
        guard !FileManager.default.fileExists(atPath: wordsFile.path) else { return }
        try FileManager.default.createDirectory(at: wordsFile.deletingLastPathComponent(), withIntermediateDirectories: true)
        try """
        # My words. One per line. Save this file, and the next dictation uses it.
        #
        # A name on its own gets the right capitals:
        #   LangGraph
        #
        # With an arrow, what was heard on the left is typed as what is on the right. \\n is a line break:
        #   lang graph => LangGraph
        #   my email => me@example.com

        """.write(to: wordsFile, atomically: true, encoding: .utf8)
    }
}
