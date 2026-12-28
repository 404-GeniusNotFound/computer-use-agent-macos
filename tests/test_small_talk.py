import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
from small_talk import reply  # noqa: E402

NOW = time.struct_time((2026, 12, 25, 21, 5, 0, 4, 359, 0))


@pytest.mark.parametrize("said, start", [
    ("hi", "Hi!"), ("Hi.", "Hi!"), ("Hello there!", "Hi!"), ("Good morning.", "Good morning!"), ("Hey, how are you?", "Hi! I'm doing well"),
    ("How are you doing today?", "I'm doing well"), ("Thank you so much.", "You're welcome"), ("Thanks, that's all.", "You're welcome"), ("Who are you?", "I'm Mac Agent"),
    ("Can you hear me?", "Yes"), ("What time is it?", "It's 9:05 PM."), ("What\u2019s the time?", "It's 9:05 PM."), ("What day is it today?", "It's Friday, 25 December 2026."),
])
def test_small_talk_is_answered_here(said, start):
    assert reply(said, NOW).startswith(start)


@pytest.mark.parametrize("said", [
    "Hi, open Notes", "hello world in Python", "What time is it in Tokyo?", "Say hi to Priya on WhatsApp", "Thank you note for my teacher", "What day is Diwali?",
    "How are you able to fly a kite", "Good Morning America episodes", "What is the date of the match?", "High five", "Hi 5", "", "42", "Great Expectations",
])
def test_anything_more_goes_to_gemini(said):
    assert reply(said, NOW) == ""
