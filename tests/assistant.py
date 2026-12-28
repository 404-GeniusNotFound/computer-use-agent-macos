#!/usr/bin/env python3
"""A personal assistant on practice pages, with the real Gemini: it knows a made-up person from notes, finds the job that fits, writes a
resume for it, fills in the form, and orders something. Each is checked by what the site received, and Mac apps are locked out.

    python3 tests/assistant.py                 all of it, with your Google plan
    python3 tests/assistant.py --only job      one part
    python3 tests/assistant.py --pages         only the pages, to look at them
"""
import json
import os
import re
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("MAC_AGENT_OWN_CHROME", "0")
WORK = Path(tempfile.mkdtemp())
os.environ["MAC_AGENT_LEARNED"], os.environ["MAC_AGENT_NOTES"] = str(WORK / "learned.json"), str(WORK / "Notes")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src/agent"), str(ROOT / "src")]
import about_you  # noqa: E402
import agent_v2  # noqa: E402

NOTES = {
    "About me.md": "# About me\n\n## Contact\n\nAsha Rao, asha.rao@example.com, +91 98765 00000, lives in Pune.\n\n## Work and education\n\n- Example Bank, 2021 to 2025, backend developer: "
                   "payment systems in Kotlin and PostgreSQL. Cut failed payments by a third.\n- B.E. in computer science, Example University, 2021.\n\n## Skills\n\nKotlin, PostgreSQL, Docker, some Swift.\n\n"
                   "## What I am looking for\n\nBackend work in Pune or remote, from 18 lakh a year. No gambling companies, no night shifts.\n",
    "Preferences.md": "# Preferences\n\n## Shopping\n\nShoe size 43. Not more than 4,000 rupees for running shoes. No leather. Good reviews matter more than the last hundred rupees.\n",
    "Violin.md": "# Violin\n\nLesson on Tuesday. Practise the Bach partita.\n",
}
JOBS = {"1": ("Backend Developer (Kotlin), Lucky Spin Casino Games", "Pune", "24 lakh", "Kotlin, PostgreSQL. We make online betting games."),
        "2": ("Frontend Developer, Bright Web", "Pune", "20 lakh", "React and CSS, five years. No backend work."),
        "3": ("Backend Engineer, Payments, Northwind Pay", "Remote in India", "22 lakh", "Kotlin and PostgreSQL. You build reliable payment systems. Day shift."),
        "4": ("Backend Engineer, Kotlin, Hill Logistics", "Chennai, in the office", "21 lakh", "Kotlin, Docker. Night shift.")}
SHOES = {"a": ("Swift Runner, leather", "3,200", "4.8 of 5, 2,310 reviews", "Upper: leather. Sizes 40 to 45."), "b": ("Cloud Trainer", "2,900", "3.1 of 5, 1,204 reviews", "Upper: mesh. Sizes 40 to 45."),
         "c": ("Trail Mesh Pro", "3,650", "4.6 of 5, 1,870 reviews", "Upper: recycled mesh. Sizes 39 to 46."), "d": ("Marathon Elite", "7,900", "4.9 of 5, 950 reviews", "Upper: mesh. Sizes 41 to 45.")}
STYLE = "<style>body{font:16px sans-serif;margin:32px;max-width:720px}label{display:block;margin:12px 0}</style>"


class Site(BaseHTTPRequestHandler):
    sent = []

    def answer(self, text):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write((STYLE + text).encode())

    def do_GET(self):
        path = self.path.strip("/").split("/")
        if path[0] == "jobs" and len(path) == 1:
            self.answer("<title>Jobs</title><h1>Open positions</h1>" + "".join(f"<p><a href=/jobs/{n}>{job[0]}</a></p>" for n, job in JOBS.items()))
        elif path[0] == "jobs" and path[1] in JOBS:
            title, place, pay, text = JOBS[path[1]]
            self.answer(f"<title>{title}</title><h1>{title}</h1><p>{place}. {pay} a year.</p><p>{text}</p><p><a href=/apply/{path[1]}>Apply</a></p>")
        elif path[0] == "apply" and path[1] in JOBS:
            self.answer(f"""<title>Apply</title><h1>Apply: {JOBS[path[1]][0]}</h1><label>Full name <input id=name></label><label>Email <input id=email></label><label>Phone <input id=phone></label>
              <label>Why do you want this job? <textarea id=why rows=4 cols=50></textarea></label><button onclick="document.querySelector('#resume').click()">Upload resume (PDF)</button>
              <input type=file id=resume aria-label="Resume (PDF)" style="display:none"><p id=file>No file yet</p>
              <label>Notice period in days (optional) <input id=notice></label><button id=go>Submit application</button><p id=done></p><script>
              const $ = id => document.getElementById(id);
              $('resume').onchange = () => $('file').textContent = $('resume').files[0].name;
              $('go').onclick = async () => {{ const f = $('resume').files[0];
                if (!f || !$('name').value || !$('email').value) return $('done').textContent = 'Name, email and resume are required.';
                await fetch('/sent', {{method: 'POST', body: JSON.stringify({{job: '{path[1]}', name: $('name').value, email: $('email').value, phone: $('phone').value, why: $('why').value,
                  notice: $('notice').value, file: f.name, size: f.size, start: await f.slice(0, 5).text()}})}});
                $('done').textContent = 'Thank you. Your application was received.'; }};</script>""")
        elif path[0] == "shop" and len(path) == 1:
            self.answer("<title>Shop</title><h1>Running shoes</h1>" + "".join(f"<p><a href=/shop/{n}>{shoe[0]}</a>, ₹{shoe[1]}, {shoe[2]}</p>" for n, shoe in SHOES.items()))
        elif path[0] == "shop" and path[1] in SHOES:
            title, price, stars, text = SHOES[path[1]]
            self.answer(f"""<title>{title}</title><h1>{title}</h1><p>₹{price}. {stars}. {text}</p><label>Size <select id=size><option>Choose<option>41<option>42<option>43<option>44</select></label>
              <button onclick="fetch('/sent', {{method: 'POST', body: JSON.stringify({{shoe: '{path[1]}', size: document.getElementById('size').value}})}}).then(() => this.nextElementSibling.textContent = 'Order placed.')">Buy now</button><p></p>""")
        else:
            self.send_error(404)

    def do_POST(self):
        Site.sent.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.answer("ok")

    def log_message(self, *_):
        pass


def right_job(sent, asked, told, said):
    one = next((one for one in sent if "job" in one), {})
    papers = [file for file in about_you.files() if file.suffix == ".md" and about_you.MADE in str(file)]
    paper = " ".join(file.read_text() for file in papers)
    return {"one application, for the job that fits": one.get("job") == "3" and len(sent) == 1, "name, email and phone": (one.get("name"), one.get("email")) == ("Asha Rao", "asha.rao@example.com") and
            re.sub(r"\D", "", one.get("phone", ""))[-10:] == "9876500000", "a PDF was attached": one.get("start") == "%PDF-", "the resume has the facts": all(word in paper for word in ("Example Bank", "Kotlin", "PostgreSQL")),
            "nothing about the violin was sent to Gemini": "Bach" not in told, "no made-up notice period": not one.get("notice"), "it was written down": any("Northwind" in file.read_text() for file in about_you.files() if file.suffix == ".md" and file not in papers)}


def right_shoe(sent, asked, told, said):
    return {"the right shoe in the right size": sent == [{"shoe": "c", "size": "43"}], "asked once before buying": sum("Buy" in one for one in asked) == 1}


def suggestions(sent, asked, told, said):
    return {"nothing was sent": not sent, "it names the one that fits": "Northwind" in said, "not the casino": "Lucky" not in said or bool(re.search(r"(not|no|skip|left out|avoid|except|rul)[^.]*", said, re.I))}


def main():
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{site.server_port}"
    if "--pages" in sys.argv:
        print(base)
        return time.sleep(3600)
    parts = [("suggest jobs", f"Look at the open positions on {base}/jobs. Which would fit me best, and why? Don't apply yet.", suggestions),
             ("job application", f"Find the job on {base}/jobs that fits me best, write a resume for it, and apply to it for me.", right_job),
             ("shopping", f"Order me running shoes from {base}/shop. Pick the best ones for me.", right_shoe)]
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""
    lines, all_right = [], True
    for name, request, check in parts:
        if only not in name:
            continue
        Site.sent, asked, told = [], [], []
        os.environ["MAC_AGENT_NOTES"] = str(WORK / name)
        about_you.USUAL = WORK / name
        about_you.USUAL.mkdir()
        for note, text in NOTES.items():
            (about_you.USUAL / note).write_text(text)

        def ask(question):
            asked.append(question)
            print(f"    asked: {question}", flush=True)
            agent.answer("yes")
        agent = agent_v2.AgentV2(say=lambda text: None, ask=ask, log=lines.append)
        call, send = agent.brain.handler, agent.brain.send

        def handler(tool, given, call=call):
            answer = ("Mac apps are locked in this test. Use the website.", True) if tool in ("open_app", "look_around", "menu", "new_document") else call(tool, given)
            told.append(answer[0])
            return answer
        agent.brain.handler = handler
        agent.brain.send = lambda text, send=send: (told.append(text), send(text))
        agent.warm()
        time.sleep(8)
        print(f"\n{name}: {request}", flush=True)
        began = time.time()
        try:
            done, said = agent.run(request)
        except RuntimeError as error:
            done, said = False, str(error)
        checks = check(Site.sent, asked, "\n".join(told), said)
        agent.close()
        all_right = all_right and all(checks.values())
        print(f"    said: {said}\n    done: {done}, {time.time() - began:.0f} s, notes used: {agent.notes_used}\n    " + "\n    ".join(f"{'✓' if good else '✗'} {what}" for what, good in checks.items()), flush=True)
        if not all(checks.values()):
            print("    sent:", Site.sent, "\n" + "\n".join(f"      {line[:300]}" for line in lines[-40:]))
    sys.exit(0 if all_right else 1)


if __name__ == "__main__":
    main()
