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
        XCTAssertEqual(Tidy.text("Um café, por favor.", exact: true), "Um café, por favor.")
    }

    func testCorrections() {
        for (said, typed) in [
            ("Let's meet Monday at 6, wait, no, 9:30.", "Let's meet Monday at 9:30."),
            ("Come at 6. Wait, no, 7 works.", "Come at 7 works."),
            ("Send it on Tuesday, no, Wednesday.", "Send it on Wednesday."),
            ("Send it on Tuesday, sorry, on Wednesday.", "Send it on Wednesday."),
            ("Book it for March, I mean April.", "Book it for April."),
            ("It costs $40, no, $45, no, wait, $50 in total.", "It costs $50 in total."),
            ("It is 5, no, wait, 6.", "It is 6."),
            ("It cost 3.50 in total. Scratch that. Never mind.", "Never mind."),
            ("Bring two, no, three chairs.", "Bring three chairs."),
            ("Hello there. Buy some milk. Scratch that. Buy eggs.", "Hello there. Buy eggs."),
            ("Buy some milk, scratch that, buy eggs.", "Buy eggs."),
        ] { XCTAssertEqual(Tidy.text(said), typed) }
    }

    func testWhatIsNotACorrection() {
        for text in [
            "The answer is 5. No, 6 people came.",
            "There are no 6 left, no.",
            "On Monday, no one came, and 3 left.",
            "I waited until 6, sorry about that, and left at 7.",
            "Page 5, line 6.",
            "In option one, no two are alike.",
            "Walk to gate 3, wait 5 minutes.",
            "They came at 5. Sorry, 3 trains were late.",
            "I may wait, no problem.",
            "It is 1,000 or 2,000.",
            "Don't scratch that surface.",
        ] { XCTAssertEqual(Tidy.text(text), text) }
        XCTAssertEqual(Tidy.text("Um, at 6, no, 7.", exact: true), "Um, at 6, no, 7.")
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
