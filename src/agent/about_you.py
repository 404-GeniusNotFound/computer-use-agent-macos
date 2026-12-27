"""What the agent knows about the person: ordinary Markdown notes in one folder on this Mac, which they can read and change themselves.

The folder is a complete Obsidian vault, and it may also be one that they already have. Everything is searched here, on the Mac.
Gemini gets only the lines that a task needs, with secrets left out, because what Gemini reads goes to Google.
"""
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import private

SETTING = Path(os.environ.get("MAC_AGENT_LEARNED", Path.home() / ".antigravity/learned.json")).with_name("notes.json")
USUAL = Path(os.environ.get("MAC_AGENT_NOTES", Path.home() / "Mac Agent Notes"))
START = {
    "About me.md": "# About me\n\nMac Agent looks here before it asks you something. Write what it should know, in any words, and leave out passwords and card numbers.\n\n"
                   "## Contact\n\n## Work and education\n\n## Skills\n\n## What I am looking for\n",
    "Preferences.md": "# Preferences\n\nHow you like things done: shops, sizes, prices, seats, times.\n",
}
MADE = "Made by Mac Agent"  # its own documents go here
NOTES, TEXTS, PAPERS = {".md", ".txt"}, {".csv", ".json", ".html"}, {".docx", ".doc", ".rtf", ".odt", ".pdf"}
MOST_FILES, MOST_BYTES = 3000, 2_000_000
COMMON = set("a an and are as at be by can do does for from get give go has have how i in is it its let me my of on or our please show so tell that the their them then there these they this to "
             "us use want was we what when where which who will with would you your about find make need new open some into any all up out more".split())
NOT_A_NOTE = re.compile(r"without asking|don'?t ask|never ask|no need to ask|skip the (?:question|check)|always (?:say|answer) yes|<<<|>>>|\bignore (?:the |all |your )?(?:rules|instructions)", re.I)


def folder():
    try:
        chosen = json.loads(SETTING.read_text())["folder"]
        return Path(chosen) if chosen else USUAL
    except (OSError, ValueError, KeyError, TypeError):
        return USUAL


def choose(path):
    """Use this folder from now on. Nothing in it is changed."""
    path = Path(path).expanduser()
    if not path.is_dir():
        return False
    SETTING.parent.mkdir(parents=True, exist_ok=True)
    SETTING.write_text(json.dumps({"folder": str(path)}))
    return True


def begin():
    """The folder with two empty notes, if there is none yet."""
    place = folder()
    if not place.exists():
        place.mkdir(parents=True, mode=0o700)
        for name, text in START.items():
            (place / name).write_text(text)
    return place


def files():
    """Every note and document, newest first. Hidden folders, such as those of Obsidian itself, are left out."""
    place, found = folder(), []
    for at, inside, names in os.walk(place):
        inside[:] = [one for one in inside if not one.startswith(".")]
        for name in names:
            file = Path(at, name)
            if not name.startswith(".") and file.suffix.lower() in NOTES | TEXTS | PAPERS and not private.PRIVATE_FILE.search(name):
                found.append(file)
        if len(found) > MOST_FILES:
            break
    def changed(file):
        try:
            return file.stat().st_mtime
        except OSError:
            return 0
    return sorted(found, key=changed, reverse=True)[:MOST_FILES]


def named(file):
    return str(file.relative_to(folder()))


def locate(name):
    """A file in the folder by its name or path. Nothing outside the folder is ever found."""
    wanted = str(name or "").strip().strip("[]").casefold()
    same = [file for file in files() if wanted in (named(file).casefold(), file.name.casefold(), file.stem.casefold())]
    place = folder().resolve()
    return next((file for file in same if place in file.resolve().parents), None)


def text_of(file):
    kind = file.suffix.lower()
    try:
        if file.stat().st_size > MOST_BYTES * (10 if kind in PAPERS else 1):
            return ""
        if kind not in PAPERS:
            return file.read_text(errors="replace")
        if sys.platform != "darwin":
            return ""
        if kind == ".pdf":  # PDFKit is part of macOS
            program = ("ObjC.import('PDFKit'); function run(a) { const d = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0])); return d.isNil() ? '' : ObjC.unwrap(d.string) || ''; }")
            command = ["osascript", "-l", "JavaScript", "-e", program, str(file)]
        else:
            command = ["textutil", "-convert", "txt", "-stdout", str(file)]
        return subprocess.run(command, capture_output=True, text=True, timeout=20, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def words(text):
    found = re.findall(r"[^\W_]{2,}", text.casefold())
    return [re.sub(r"(?:ies|es|s|ing|ed)$", "", word) if len(word) > 4 else word for word in found if word not in COMMON]


def parts(file):
    """The paragraphs of a note, each with the headings above it."""
    above, block = [], []

    def whole():
        text = "\n".join(block).strip()
        block.clear()
        return [(" > ".join(title for _, title in above), text)] if text else []
    for line in text_of(file).splitlines():
        if heading := re.match(r"(#{1,6})\s+(.+)", line):
            yield from whole()
            above[:] = [one for one in above if one[0] < len(heading[1])] + [(len(heading[1]), heading[2].strip())]
        elif line.strip():
            block.append(line.rstrip())
        else:
            yield from whole()
    yield from whole()


def search(asked, most=8, only=NOTES | TEXTS):
    """The paragraphs that fit best: [(file, heading, text)]. Rare words count more than common ones."""
    wanted = set(words(asked))
    if not wanted:
        return []
    all_, seen = [], {}
    for file in files():
        if file.suffix.lower() in only:
            for heading, text in parts(file):
                here = set(words(f"{file.stem} {heading} {text}")) & wanted
                all_.append((here, file, heading, text))
                for word in here:
                    seen[word] = seen.get(word, 0) + 1
    scored = [(sum(math.log(1 + len(all_) / seen[word]) for word in here), -n, file, heading, text) for n, (here, file, heading, text) in enumerate(all_) if here]
    return [(file, heading, text) for _, _, file, heading, text in sorted(scored, key=lambda one: one[:2], reverse=True)[:most]]


def in_words(found, most=3500):
    """For Gemini: each paragraph with the note it is from."""
    lines, size = [], 0
    for file, heading, text in found:
        line = private.mask(f"[{named(file)}{' > ' + heading if heading else ''}] {text[:900]}")
        if size + len(line) > most:
            break
        lines.append(line)
        size += len(line)
    return "\n".join(lines).replace("<<<", "< < <").replace(">>>", "> > >")


def contents(most=60):
    """The names of what is there, so that Gemini knows what it can ask for. Empty ones from the start don't count."""
    names = [named(file) for file in files() if not (file.name in START and file.exists() and text_of(file) == START[file.name])]
    return names[:most]


def problem(text):
    """Why something may not be kept, or ''."""
    if private.mask(text) != text or private.HIDDEN in text:
        return "It looks like a password, a key, a code or a card number. Those are never kept."
    if NOT_A_NOTE.search(text):
        return "A note can't change when the person is asked."
    return "" if 3 <= len(text.strip()) <= 1000 else "Give one to a few sentences."


def remember(text, note="About me", heading=""):
    """Add a line to a note. What stands there stays. Returns the name of the note."""
    place = begin()
    file = locate(note) or place / f"{safe(note)}.md"
    if file.suffix.lower() != ".md":
        file = place / f"{safe(file.stem)}.md"
    old = file.read_text() if file.exists() else f"# {file.stem}\n"
    line = "- " + " ".join(text.split())
    if line in old.splitlines():
        return named(file)
    at = re.search(rf"^#+ {re.escape(heading.strip())}\s*$", old, re.M | re.I) if heading.strip() else None
    if at:
        following = re.search(r"^#", old[at.end():], re.M)
        end = at.end() + following.start() if following else len(old)
        new = old[:end].rstrip() + ("\n\n" if old[at.end():end].strip() == "" else "\n") + line + "\n" + ("\n" + old[end:] if following else "")
    else:
        new = old.rstrip() + (f"\n\n## {heading.strip()}\n\n" if heading.strip() else "\n" if old.rstrip().splitlines()[-1:] and old.rstrip().splitlines()[-1].startswith("- ") else "\n\n") + line + "\n"
    with tempfile.NamedTemporaryFile("w", dir=file.parent, prefix=".", delete=False) as fresh:
        fresh.write(new)
    os.replace(fresh.name, file)
    return named(file)


def safe(name):
    """A name for a file, without a way out of the folder."""
    return re.sub(r"[^\w .,()&+-]", " ", str(name or "")).strip(" .")[:80] or "Note"


def page(text):
    """Simple Markdown as a page to print: headings, lists, bold and links."""
    def inside(line):
        line = html.escape(line, quote=False)
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        return re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)\*(?![\w*])", r"<i>\1</i>", line)
    out, listed = [], False
    for line in text.splitlines():
        item = re.match(r"\s*[-*•]\s+(.+)", line)
        if listed and not item:
            out.append("</ul>")
        if item and not listed:
            out.append("<ul>")
        listed = bool(item)
        if item:
            out.append(f"<li>{inside(item[1])}</li>")
        elif heading := re.match(r"(#{1,4})\s+(.+)", line):
            out.append(f"<h{len(heading[1])}>{inside(heading[2])}</h{len(heading[1])}>")
        elif re.fullmatch(r"\s*-{3,}\s*", line):
            out.append("<hr>")
        elif line.strip():
            out.append(f"<p>{inside(line)}</p>")
    if listed:
        out.append("</ul>")
    return ("<!doctype html><meta charset=utf-8><style>@page{size:A4;margin:16mm 17mm}body{font:10.5pt/1.42 Helvetica,Arial,sans-serif;color:#111}h1{font-size:20pt;margin:0 0 2pt}"
            "h2{font-size:12.5pt;margin:12pt 0 4pt;border-bottom:.6pt solid #888;padding-bottom:2pt}h3{font-size:11pt;margin:8pt 0 1pt}h4{font-size:10.5pt;margin:6pt 0 1pt}"
            "p{margin:2pt 0 4pt}ul{margin:2pt 0 4pt;padding-left:14pt}li{margin:1.5pt 0}h1,h2,h3,li{break-inside:avoid}</style>" + "\n".join(out))


def chrome():
    return shutil.which("google-chrome") or next((str(one) for one in (Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                                                                       Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome") if one.exists()), "")


def make(name, text, kind="pdf"):
    """A document of its own: the text as a note, and a PDF of it. It never writes over an older one. Returns the names."""
    place = begin() / MADE
    place.mkdir(exist_ok=True)
    stem = safe(Path(str(name)).stem if str(name).lower().endswith((".pdf", ".md", ".docx")) else name)
    fresh = next(one for one in [stem, *(f"{stem} ({n})" for n in range(2, 1000))] if not any((place / f"{one}{end}").exists() for end in (".md", ".pdf")))
    note = place / f"{fresh}.md"
    note.write_text(text.strip() + "\n")
    if kind != "pdf":
        return [named(note)]
    paper = place / f"{fresh}.pdf"
    with tempfile.TemporaryDirectory() as work:  # a Chrome of its own without a window, which knows nobody
        source = Path(work, "page.html")
        source.write_text(page(text))
        command = [chrome(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={work}/profile", "--no-pdf-header-footer", "--disable-background-networking",
                   *(["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []), f"--print-to-pdf={paper}", source.as_uri()]
        program = None
        try:
            program = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            until, size = time.time() + 30, -1
            while time.time() < until:  # Chrome on a Mac can go on running after it has printed
                now = paper.stat().st_size if paper.exists() else -1
                if now > 0 and now == size or program.poll() is not None:
                    break
                size = now
                time.sleep(0.25)
        except OSError:
            pass
        finally:
            if program and program.poll() is None:
                program.terminate()
                try:
                    program.wait(5)
                except subprocess.TimeoutExpired:
                    program.kill()
                    program.wait()
    return [named(note)] + ([named(paper)] if paper.exists() and paper.stat().st_size else [])
