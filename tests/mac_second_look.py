#!/usr/bin/env python3
"""Second look on a real Mac: an invoice open in Preview and in Safari, and a draft in TextEdit with a wrong total. Gemini is not needed.

    python3 tests/mac_second_look.py
"""
import shutil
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


def small_pdf(lines):
    """One page with these lines of text."""
    shown = " ".join(f"({line}) Tj 0 -20 Td" for line in lines)
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 5 0 R /Resources << /Font << /F1 4 0 R >> >> >>",
             "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    stream = f"BT /F1 12 Tf 60 780 Td {shown} ET"
    parts.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{number} 0 obj\n{part}\nendobj\n".encode()
    table = "".join(f"{place:010d} 00000 n \n" for place in places)
    return out + f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n{table}trailer\n<< /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n".encode()


def main():
    folder = Path(tempfile.mkdtemp(dir=ROOT))  # not in the system's temporary folder, which macOS may ask about
    pdf, page = folder / "invoice.pdf", folder / "invoice.html"
    page.write_text("<!doctype html><title>Invoice</title>" + "".join(f"<p>{line}</p>" for line in INVOICE.splitlines()))
    pdf.write_bytes(small_pdf(INVOICE.splitlines()))
    found = {}
    for app, file in (("Preview", pdf), ("Safari", page)):
        subprocess.run(["open", "-a", app, str(file)], check=False)
    subprocess.run(["open", "-a", "TextEdit"], check=True)
    time.sleep(8)
    windows = watch.Windows(["TextEdit", "Preview", "Safari"])
    # The runner has nobody at the keyboard, so the front app is given and the draft is typed through the same tools as the agent's.
    windows.front = lambda: "TextEdit"
    try:
        for app in windows.allowed:
            for attempt in range(3):  # Safari only builds the readable copy of a page once someone has asked for it
                began = time.time()
                seen = windows.read(app)
                print(f"{app}: {len(seen)} texts in {time.time() - began:.2f} s, total found: {any('1,274.40' in t for _, t in seen)}")
                if any("1,274.40" in text or role == "AXTextArea" for role, text in seen):
                    break
                time.sleep(2)
            print("   ", [(role, t[:60]) for role, t in seen][:25], flush=True)
        marks = windows.client.inspect_som(app_name="TextEdit", max_depth=40, max_elements=900)["marks"]
        if new := next((m["mark_id"] for m in marks if m["title"] == "New Document"), None):
            windows.client.press(new)
            time.sleep(2)
            marks = windows.client.inspect_som(app_name="TextEdit", max_depth=40, max_elements=900)["marks"]
        page = next((m["mark_id"] for m in marks if m["role"] == "AXTextArea"), None) or sys.exit(f"TextEdit has no page: {marks}")
        windows.client.set_value(page, "Hello,")
        watcher = watch.Watcher(windows, lambda conflict: found.setdefault(conflict.window, conflict))
        watcher.look()
        marks = windows.client.inspect_som(app_name="TextEdit", max_depth=40, max_elements=900)["marks"]
        windows.client.set_value(next(m["mark_id"] for m in marks if m["role"] == "AXTextArea"), DRAFT)
        deadline = time.time() + 15
        typed = time.time()
        while not found and time.time() < deadline:
            watcher.look()
            time.sleep(0.3)
        print(f"Warned after {time.time() - typed:.1f} s: {found}")
    finally:
        windows.close()
        shutil.rmtree(folder)
    sys.exit(0 if any("1,274.40" in c.theirs for c in found.values()) else "No warning.")


if __name__ == "__main__":
    main()
