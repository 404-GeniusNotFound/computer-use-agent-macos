#!/usr/bin/env python3
"""Second look on a real Mac: an invoice open in Preview and in Safari, and a draft in TextEdit with a wrong total. Gemini is not needed.

    python3 tests/mac_second_look.py
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src/agent"), str(ROOT / "tests/second_look")]
import watch  # noqa: E402
from cases import INVOICE  # noqa: E402

DRAFT = "Hello, we will pay the total due of $1,247.40 for the brochures this week."


def main():
    folder = Path(tempfile.mkdtemp())
    text, pdf, page, draft = folder / "invoice.txt", folder / "invoice.pdf", folder / "invoice.html", folder / "draft.txt"
    text.write_text(INVOICE)
    page.write_text("<!doctype html><title>Invoice</title>" + "".join(f"<p>{line}</p>" for line in INVOICE.splitlines()))
    draft.write_text("Hello,")
    pdf.write_bytes(subprocess.run(["cupsfilter", str(text)], capture_output=True).stdout)
    found = {}
    for app, file in (("Preview", pdf), ("Safari", page)):
        subprocess.run(["open", "-a", app, str(file)], check=False)
    subprocess.run(["open", "-a", "TextEdit", str(draft)], check=True)
    time.sleep(8)
    windows = watch.Windows(["TextEdit", "Preview", "Safari"])
    # The runner has nobody at the keyboard, so the front app is given and the draft is typed through the same tools as the agent's.
    windows.front = lambda: "TextEdit"
    try:
        for app in windows.allowed:
            began = time.time()
            seen = windows.read(app)
            print(f"{app}: {len(seen)} texts in {time.time() - began:.2f} s, total found: {any('1,274.40' in t for _, t in seen)}")
            print("   ", [t[:60] for _, t in seen][:12])
        watcher = watch.Watcher(windows, lambda conflict: found.setdefault(conflict.window, conflict))
        watcher.look()
        subprocess.run(["osascript", "-e", f'tell application "TextEdit" to set text of front document to "{DRAFT}"'], check=True)
        deadline = time.time() + 15
        typed = time.time()
        while not found and time.time() < deadline:
            watcher.look()
            time.sleep(0.3)
        print(f"Warned after {time.time() - typed:.1f} s: {found}")
    finally:
        windows.close()
    sys.exit(0 if any("1,274.40" in c.theirs for c in found.values()) else "No warning.")


if __name__ == "__main__":
    main()
