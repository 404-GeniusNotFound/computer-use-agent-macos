import Foundation

/// Turns what the speech model heard into what should be typed.
public enum Tidy {
    public static func text(_ heard: String, words: [Word] = [], removeFillers: Bool = true) -> String {
        var text = heard.trimmingCharacters(in: .whitespacesAndNewlines)
        if removeFillers { text = withoutFillers(text) }
        text = withLineBreaks(text)
        text = Word.apply(words, to: text)
        return text.contains { $0.isLetter || $0.isNumber || $0.isSymbol } ? text : ""
    }

    // Only "um", "uh", "uhm" and "erm". Not "UM", "uh-huh" or "umbrella".
    private static let filler = #"(?<![-\p{L}\p{N}])(?:[Uu]m+|[Uu]h+m*|[Ee]rm)(?![-'’\p{L}\p{N}])"#

    private static func withoutFillers(_ text: String) -> String {
        var text = text
        // At the start of a sentence, the next word takes the capital. Repeat for "Um, uh, yes".
        while true {
            let next = replace(#"(^|[.!?…]\s+)"# + filler + #"[,.…]*\s*(\p{L}?)"#, in: text) { $0[1] + $0[2].uppercased() }
            if next == text { break }
            text = next
        }
        return replace(#",?\s+"# + filler + ",?", in: text) { _ in "" }
    }

    /// "New line" and "new paragraph" are commands only when said on their own, so "a new line of shoes" stays as it is.
    private static func withLineBreaks(_ text: String) -> String {
        replace(#"(^|[.,!?;:…])\s*[Nn]ew ?(line|paragraph)(?:[.,!?;:…]+\s*|\s*$)(\p{L}?)"#, in: text) {
            $0[1] + ($0[2] == "line" ? "\n" : "\n\n") + $0[3].uppercased()
        }
    }
}

/// One line of the person's own word list.
public struct Word: Equatable {
    public let heard: String, typed: String

    public init(heard: String, typed: String) { self.heard = heard; self.typed = typed }

    /// `Sathvik` fixes the capitals of a name. `sat vick => Sathvik` replaces what was heard. `\n` is a line break.
    public static func list(from file: String) -> [Word] {
        file.components(separatedBy: .newlines).compactMap { line in
            let line = line.trimmingCharacters(in: .whitespaces)
            guard !line.isEmpty, !line.hasPrefix("#") else { return nil }
            guard let arrow = line.range(of: "=>") else { return Word(heard: line, typed: line) }
            let heard = line[..<arrow.lowerBound].trimmingCharacters(in: .whitespaces)
            let typed = line[arrow.upperBound...].trimmingCharacters(in: .whitespaces)
            return heard.isEmpty ? nil : Word(heard: heard, typed: typed.replacingOccurrences(of: "\\n", with: "\n"))
        }
    }

    /// All at once and longest first, so one replacement is never replaced again.
    static func apply(_ words: [Word], to text: String) -> String {
        guard !words.isEmpty else { return text }
        let sorted = words.sorted { $0.heard.count > $1.heard.count }
        let choices = sorted.map { word in
            let parts = word.heard.split(whereSeparator: \.isWhitespace).map { NSRegularExpression.escapedPattern(for: String($0)) }
            return "(" + parts.joined(separator: #"\s+"#) + ")"
        }
        let pattern = #"(?i)(?<![\p{L}\p{N}])(?:"# + choices.joined(separator: "|") + #")(?![\p{L}\p{N}])"#
        return replace(pattern, in: text) { groups in
            guard let index = groups.dropFirst().firstIndex(where: { !$0.isEmpty }) else { return groups[0] }
            return sorted[index - 1].typed
        }
    }
}

/// Replaces every match with what `change` returns for its groups. A group that took no part is empty.
private func replace(_ pattern: String, in text: String, _ change: ([String]) -> String) -> String {
    guard let regex = try? NSRegularExpression(pattern: pattern) else { return text }
    let whole = text as NSString
    var result = "", done = 0
    for match in regex.matches(in: text, range: NSRange(location: 0, length: whole.length)) {
        result += whole.substring(with: NSRange(location: done, length: match.range.location - done))
        result += change((0..<match.numberOfRanges).map {
            let range = match.range(at: $0)
            return range.location == NSNotFound ? "" : whole.substring(with: range)
        })
        done = match.range.location + match.range.length
    }
    return result + whole.substring(from: done)
}
