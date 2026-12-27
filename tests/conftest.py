"""Tests must never add to, or be helped by, what the agent has really learned on this computer, or by each other."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import about_you  # noqa: E402
import chat  # noqa: E402
import learned  # noqa: E402


@pytest.fixture(autouse=True)
def nothing_learned_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(learned, "FILE", tmp_path / "learned.json")
    monkeypatch.setattr(chat, "FILE", tmp_path / "conversation.json")
    monkeypatch.setattr(about_you, "SETTING", tmp_path / "notes.json")
    monkeypatch.setattr(about_you, "USUAL", tmp_path / "Notes")
