import XCTest
@testable import DictationCore

final class TidyTests: XCTestCase {
    func testFillersGo() {
        XCTAssertEqual(Tidy.text("Um, I think, uh, we should go."), "I think we should go.")
        XCTAssertEqual(Tidy.text("Let's go. Um, uh, yes, now."), "Let's go. Yes, now.")
        XCTAssertEqual(Tidy.text("We are done, um."), "We are done.")
        XCTAssertEqual(Tidy.text("Um."), "")
    }

    func testRealWordsStay() {
        for text in ["Uh-huh, that works.", "Bring an umbrella.", "She studied at UM in 2020.", "The drum is loud.", "We sell a new line of shoes.", "5 + 5"] {
            XCTAssertEqual(Tidy.text(text), text)
        }
        XCTAssertEqual(Tidy.text("Um café, por favor.", removeFillers: false), "Um café, por favor.")
    }

    func testLineBreaks() {
        XCTAssertEqual(Tidy.text("Dear team, new line, thank you all."), "Dear team,\nThank you all.")
        XCTAssertEqual(Tidy.text("That's all. New paragraph. See you soon."), "That's all.\n\nSee you soon.")
        XCTAssertEqual(Tidy.text("First. Newline."), "First.\n")
    }

    func testMyWords() {
        let words = Word.list(from: """
        # a comment
        Sathvik
        lang graph => LangGraph
        my email => me@example.com
        sign off => Thanks,\\nSathvik
        c++ => C++
        costs => $1
        """)
        XCTAssertEqual(words.count, 6)
        XCTAssertEqual(Tidy.text("Ask sathvik about Lang  Graph.", words: words), "Ask Sathvik about LangGraph.")
        XCTAssertEqual(Tidy.text("It's my email. Sathviks", words: words), "It's me@example.com. Sathviks")
        XCTAssertEqual(Tidy.text("sign off", words: words), "Thanks,\nSathvik")
        XCTAssertEqual(Tidy.text("I like c++ costs", words: words), "I like C++ $1")
    }

    func testAReplacementIsNotReplacedAgain() {
        let words = [Word(heard: "a", typed: "b"), Word(heard: "b", typed: "c")]
        XCTAssertEqual(Tidy.text("a b", words: words), "b c")
    }
}

final class ShortcutTests: XCTestCase {
    func testHoldToTalk() {
        var key = Shortcut()
        XCTAssertEqual(key.down(at: 0), .start)
        XCTAssertEqual(key.up(at: 2), .finish)
        XCTAssertEqual(key.up(at: 2.1), .none)
    }

    func testTapToTalkHandsFree() {
        var key = Shortcut()
        XCTAssertEqual(key.down(at: 0), .start)
        XCTAssertEqual(key.up(at: 0.1), .none)
        XCTAssertTrue(key.isHandsFree)
        XCTAssertEqual(key.down(at: 9), .finish)
        XCTAssertEqual(key.up(at: 9.1), .none)
        XCTAssertEqual(key.down(at: 10), .start)
    }

    func testEscapeWhileHeld() {
        var key = Shortcut()
        _ = key.down(at: 0)
        key.reset()
        XCTAssertEqual(key.up(at: 2), .none)
        XCTAssertEqual(key.down(at: 3), .start)
    }
}
