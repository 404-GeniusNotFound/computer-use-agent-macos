"""Draws how-it-works.svg, the README animation, from the same run index.html plays.

python3 docs/langgraph/make_svg.py
"""

import json
import re
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
page = (HERE / "index.html").read_text()
steps = json.loads((HERE / "scenarios.js").read_text().split("=", 1)[1])["room"]["steps"]
at = {k: (int(x), int(y)) for k, x, y in re.findall(r"(\w+):\[(\d+),(\d+)\]", page.split("const AT=")[1].split(";")[0])}
edges = json.loads(page.split("const EDGES=")[1].split(";\n")[0])

SECONDS, n = 2.4, len(steps)
total = SECONDS * n
frames, body = [], []


def shown(name, on):
    """Keyframes that show something during the given steps and hide it in all others."""
    stops, last = [], None
    for i in range(n):
        now = int(i in on)
        if now != last:
            stops.append(f"{100 * i / n:.3f}%{{opacity:{now}}}")
        last = now
    stops.append(f"100%{{opacity:{last}}}")
    frames.append(f"@keyframes {name}{{{''.join(stops)}}}.{name}{{animation:{name} {total}s step-end infinite}}")


def when(name, on, markup, still=False):
    shown(name, on)
    body.append(f'<g class="{name}{"" if still else " hide"}">{markup}</g>')


body.append('<rect class="card" x="1" y="1" width="998" height="478" rx="18"/>')
body.append('<g transform="translate(24 28)">')
body += [f'<path class="edge" d="{d}" marker-end="url(#tip)"/>' for d in edges.values()]
for key, d in edges.items():
    on = {i for i in range(1, n) if f"{steps[i - 1]['node']}>{steps[i]['node']}" == key}
    if on:
        when("e" + key.replace(">", "-"), on, f'<path class="edge-on" d="{d}"/>')
for name, (x, y) in at.items():
    box = f'x="{x - 58}" y="{y - 23}" width="116" height="46" rx="12"'
    body.append(f'<rect class="box" {box}/>')
    for mood in ("on", "good", "bad", "wait"):
        on = {i for i, s in enumerate(steps) if s["node"] == name and s.get("mood", "on") == mood}
        if on:
            when(f"n-{name}-{mood}", on, f'<rect class="{mood}" {box}/>')
    body.append(f'<text class="name" x="{x}" y="{y + 6}">{name}</text>')
body.append("</g>")
for i, s in enumerate(steps):
    when(f"s{i}", {i}, f'<text x="26" y="400" class="lead">{s["node"]}</text><text x="26" y="430" class="say">{escape(s["say"])}</text>', still=i == n - 1)
body.append(f'<rect class="track" x="26" y="450" width="548" height="4" rx="2"/><rect class="bar" x="26" y="450" width="548" height="4" rx="2"/>')

body.append('<g transform="translate(612 28)"><rect class="web" width="364" height="240" rx="12"/><path class="edge" d="M0 40H364"/>'
            '<text x="16" y="26" class="small">Goal: Book room 2</text><text x="20" y="78" class="h">Study rooms</text>'
            '<text x="20" y="106" class="p">Room 2 is free at 4 pm.</text>')
for label, x, w in (("Show price", 20, 112), ("Book room 2", 146, 126)):
    key = label.split()[0].lower()
    body.append(f'<rect class="ctl" x="{x}" y="124" width="{w}" height="36" rx="8"/>')
    when(f"aim-{key}", {i for i, s in enumerate(steps) if s.get("aim") == label}, f'<rect class="aim" x="{x - 3}" y="121" width="{w + 6}" height="42" rx="10"/>')
    when(f"press-{key}", {i for i, s in enumerate(steps) if s.get("press") == label}, f'<rect class="on" x="{x}" y="124" width="{w}" height="36" rx="8"/>')
    body.append(f'<text class="btn" x="{x + w / 2}" y="147">{label}</text>')
when("ask", {i for i, s in enumerate(steps) if s.get("ask")}, '<rect class="wait" x="20" y="180" width="324" height="40" rx="9"/><text x="34" y="205" class="p">Allow this click?   A person says yes</text>')
when("proof", {i for i, s in enumerate(steps) if s.get("proof")}, '<rect class="good" x="14" y="184" width="222" height="32" rx="7"/>', still=True)
when("booked", {i for i, s in enumerate(steps) if s["page"] == "booked"}, '<text x="24" y="205" class="p">Room 2 is booked for you</text>', still=True)
body.append("</g>")
for i in range(n):
    lines = [s["log"] for s in steps[max(0, i - 5):i + 1]]
    when(f"l{i}", {i}, "".join(f'<text x="614" y="{304 + 26 * k}" class="log{" now" if k == len(lines) - 1 else ""}">{escape(t)}</text>' for k, t in enumerate(lines)), still=i == n - 1)

light = "--card:#fff;--ink:#0d2536;--soft:#4d6678;--line:#c9d8e3;--blue:#0a6ebd;--blue-bg:#dceefb;--good:#14794a;--good-bg:#d9f2e4;--bad:#b3372b;--bad-bg:#fbe3df;--wait:#8a5a00;--wait-bg:#fdeecb"
dark = "--card:#12242f;--ink:#e6f0f6;--soft:#9db4c3;--line:#2c4454;--blue:#6bbcf5;--blue-bg:#123c59;--good:#6fd6a2;--good-bg:#123f2c;--bad:#ff9d90;--bad-bg:#4a211c;--wait:#f5c866;--wait-bg:#45340f"
css = f"""svg{{{light}}}@media (prefers-color-scheme:dark){{svg{{{dark}}}}}
text{{fill:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",sans-serif}}
.card,.web,.box,.ctl{{fill:var(--card);stroke:var(--line);stroke-width:2}}.ctl{{stroke:var(--soft);stroke-width:1.2}}
.edge{{fill:none;stroke:var(--line);stroke-width:2}}.edge-on{{fill:none;stroke:var(--blue);stroke-width:4}}
.on{{fill:var(--blue-bg);stroke:var(--blue);stroke-width:2}}.good{{fill:var(--good-bg);stroke:var(--good);stroke-width:2}}
.bad{{fill:var(--bad-bg);stroke:var(--bad);stroke-width:2}}.wait{{fill:var(--wait-bg);stroke:var(--wait);stroke-width:2}}
.aim{{fill:none;stroke:var(--blue);stroke-width:3}}.name{{font-size:17px;font-weight:600;text-anchor:middle}}.btn{{font-size:15px;text-anchor:middle}}
.lead{{font-size:20px;font-weight:700;fill:var(--blue)}}.say{{font-size:18px}}.small{{font-size:14px;fill:var(--soft)}}.h{{font-size:21px;font-weight:700}}.p{{font-size:16px}}
.log{{font:14px ui-monospace,SFMono-Regular,Menlo,monospace;fill:var(--soft)}}.now{{fill:var(--ink);font-weight:600}}
.track{{fill:var(--line)}}.bar{{fill:var(--blue);transform-origin:26px 0;animation:bar {total}s linear infinite}}@keyframes bar{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
{''.join(frames)}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.hide{{opacity:0}}}}"""
(HERE / "how-it-works.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 480" role="img" aria-labelledby="t"><title id="t">The agent books a room: a click that does nothing is caught and retried, '
    f'then a person approves the booking, and the result is checked on the page.</title><style>{css}</style><defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" '
    f'markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--soft)"/></marker></defs>{"".join(body)}</svg>\n')
