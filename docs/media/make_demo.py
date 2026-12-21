"""Draws demo.svg, the README animation: four everyday tasks on a Mac.

python3 docs/media/make_demo.py
"""

from html import escape
from pathlib import Path

SCENE, COUNT = 8.5, 4
TOTAL = SCENE * COUNT
css, out, moves, clicks = [], [], [], []
uid = 0


def pct(t):
    return f"{100 * max(0, min(t, TOTAL)) / TOTAL:.3f}%"


def name(prefix):
    global uid
    uid += 1
    return f"{prefix}{uid}"


def show(markup, start, stop, still=False, rise=0, fade=.2):
    """Draw something that is visible only between two moments."""
    n, move = name("s"), f"transform:translateY({rise}px);" if rise else ""
    rest = "transform:none;" if rise else ""
    css.append(f"@keyframes {n}{{0%,{pct(start)}{{opacity:0;{move}}}{pct(start + fade)},{pct(stop)}{{opacity:1;{rest}}}{pct(stop + fade)},100%{{opacity:0;{rest}}}}}.{n}{{animation:{n} {TOTAL}s ease-out infinite}}")
    out.append(f'<g class="{n}{"" if still else " hide"}">{markup}</g>')


def typed(x, y, text, width, start, seconds, stop, cls, still=False):
    """Text that appears one letter at a time."""
    n = name("t")
    css.append(f"@keyframes {n}{{0%,{pct(start)}{{transform:scaleX(0);animation-timing-function:steps({len(text)})}}{pct(start + seconds)},{pct(stop)}{{transform:scaleX(1);animation-timing-function:step-end}}{pct(stop + .1)},100%{{transform:scaleX(0)}}}}"
               f".{n}{{transform-origin:{x}px 0;animation:{n} {TOTAL}s linear infinite}}")
    out.append(f'<clipPath id="{n}"><rect class="{n}" x="{x}" y="{y - 24}" width="{width + 4}" height="34"/></clipPath>'
               f'<text x="{x}" y="{y}" class="{cls}{"" if still else " hide"}" textLength="{width}" clip-path="url(#{n})">{escape(text)}</text>')


def spoken(x, y, text, width, start, seconds, stop, cls, still=False):
    """Words that appear one at a time, as speech is recognised."""
    words, spans = text.split(" "), []
    for k, word in enumerate(words):
        n, t = name("v"), start + seconds * (k + 1) / len(words)
        css.append(f"@keyframes {n}{{0%,{pct(t)}{{fill-opacity:0}}{pct(t + .12)},{pct(stop)}{{fill-opacity:1}}{pct(stop + .1)},100%{{fill-opacity:0}}}}.{n}{{animation:{n} {TOTAL}s linear infinite}}")
        spans.append(f'<tspan class="{n}">{escape(word)}{" " if k < len(words) - 1 else ""}</tspan>')
    out.append(f'<text x="{x}" y="{y}" class="{cls}{"" if still else " hide"}" textLength="{width}">{"".join(spans)}</text>')


def go(t, x, y, click=True):
    """Glide the cursor to a point, arriving at time t, and click there."""
    moves.append((t - .6, None, None))
    moves.append((t, x, y))
    if click:
        clicks.append((t + .05, x, y))


def mark(number, x, y, w, h, start, stop, still=False):
    """The numbered box the agent puts on a control it has found."""
    show(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" class="mark"/><rect x="{x - 9}" y="{y - 11}" width="22" height="20" rx="6" fill="#ffd45c"/>'
         f'<text x="{x + 2}" y="{y + 4}" class="num">{number}</text>', start, stop, still)


def window(start, stop, body, still=False):
    show(f'<g transform="translate(200 122)"><rect width="600" height="376" rx="13" fill="#000" opacity=".22" transform="translate(0 8)"/>{body}</g>', start, stop, still, rise=24)


DOTS = "".join(f'<circle cx="{18 + 18 * i}" cy="17" r="5.500" fill="{c}"/>' for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")))
DOCK = {"finder": 338, "music": 402, "camera": 466, "chat": 530, "chrome": 594}

out.append('<rect width="1000" height="600" rx="18" fill="url(#sky)"/><path d="M0 420C200 330 330 480 540 400S860 290 1000 370V582a18 18 0 0 1-18 18H18a18 18 0 0 1-18-18z" fill="#0a4f92" opacity=".5"/>'
           '<path d="M0 500C220 430 420 545 640 470S900 415 1000 455V582a18 18 0 0 1-18 18H18a18 18 0 0 1-18-18z" fill="#083a6e" opacity=".6"/>'
           '<path d="M18 0H982a18 18 0 0 1 18 18V30H0V18A18 18 0 0 1 18 0z" fill="#06233f" opacity=".72"/><text x="24" y="20" class="menu b">Computer-use agent</text><text x="976" y="20" class="menu" text-anchor="end">Mon 2:30 pm</text>'
           '<rect x="324" y="522" width="338" height="66" rx="18" fill="#eaf4fc" opacity=".3"/>')


def icon(key, scene, art):
    n, x = name("h"), DOCK[key]
    if scene is None:
        out.append(f'<g transform="translate({x} 532)">{art}</g>')
        return
    t = scene * SCENE + 2.75
    css.append(f"@keyframes {n}{{0%,{pct(t)}{{transform:none}}{pct(t + .2)}{{transform:translateY(-15px)}}{pct(t + .45)}{{transform:none}}{pct(t + .62)}{{transform:translateY(-6px)}}{pct(t + .8)},100%{{transform:none}}}}.{n}{{animation:{n} {TOTAL}s ease-in-out infinite}}")
    out.append(f'<g class="{n}"><g transform="translate({x} 532)">{art}</g></g>')


TILE = '<rect width="46" height="46" rx="11" fill="{}"/>'
icon("finder", None, TILE.format("#2f8fe6") + '<path d="M14 16v6M32 16v6M12 30c6 6 16 6 22 0" class="ln"/>')
icon("music", 0, TILE.format("#141b1f") + '<circle cx="23" cy="23" r="15" fill="#25c15f"/><path d="M14 19c6-2 13-1 18 2M15 24c5-1.500 11-1 15 1.500M16 29c4-1 8-.500 12 1.500" fill="none" stroke="#141b1f" stroke-width="2.600" stroke-linecap="round"/>')
icon("camera", 1, TILE.format("#e9eef2") + '<rect x="9" y="15" width="28" height="19" rx="5" fill="#33434f"/><path d="M17 15l2.500-4h7l2.500 4" fill="#33434f"/><circle cx="23" cy="24.500" r="6" fill="#8fc9f5"/>')
icon("chat", 2, TILE.format("#27b45c") + '<path d="M23 11a12 12 0 0 0-10.400 18L11 35l6.200-1.600A12 12 0 1 0 23 11z" fill="none" stroke="#fff" stroke-width="2.800"/><path d="M18.500 20.500h9M18.500 25h6" class="ln" style="stroke-width:2.400"/>')
icon("chrome", 3, TILE.format("#fff") + '<circle cx="23" cy="23" r="16" fill="#3fae5a"/><path d="M23 23L9.100 15A16 16 0 0 1 36.900 15z" fill="#e5493a"/><path d="M23 23L36.900 15A16 16 0 0 1 23 39z" fill="#f6c431"/><circle cx="23" cy="23" r="8" fill="#fff"/><circle cx="23" cy="23" r="6" fill="#2f7de1"/>')

moves.append((0, 860, 300))


def scene(i, task, width, app, check):
    """The parts every task shares: the request, opening the app, and the final check."""
    a, still = i * SCENE, i == 0
    end = a + SCENE - .35
    show('<rect x="200" y="44" width="600" height="56" rx="28" fill="#0b1620" stroke="#35506a" stroke-width="1.500"/><circle cx="229" cy="72" r="18" fill="#e2453b"/>'
         '<rect x="224.500" y="61" width="9" height="14" rx="4.500" fill="#fff"/><path d="M220.500 71a8.500 8.500 0 0 0 17 0M229 79.500V83" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>', a + .05, end, still)
    show("".join(f'<rect class="bar b{k}" x="{257 + 8 * k}" y="58" width="4.500" height="28" rx="2.250" fill="#54d3f0"/>' for k in range(5)), a + .15, a + 2.0)
    show("".join(f'<rect x="{257 + 8 * k}" y="69" width="4.500" height="6" rx="2.250" fill="#4d6a7c"/>' for k in range(5)), a + 2.0, end, still)
    spoken(306, 79, task, width, a + .4, 1.5, end, "task", still)
    go(a + 2.6, DOCK[app] + 23, 556)
    show(f'<rect x="656" y="54" width="134" height="36" rx="18" fill="#0f5b38"/><path d="M672 72l5 5 10-11" class="ln" style="stroke:#9af0c0"/><text x="696" y="78" class="ok">{escape(check)}</text>', a + 6.75, end, still)
    return a, a + 3.05, a + SCENE - .35


# 1. Music
a, o, z = scene(0, 'Open Spotify and play "Morning Raga"', 338, "music", "Playing")
window(o, z, f'<rect width="600" height="376" rx="13" fill="#12181b"/><path d="M0 34V13A13 13 0 0 1 13 0H587a13 13 0 0 1 13 13V34z" fill="#242d31"/>{DOTS}'
       '<rect x="16" y="50" width="130" height="250" rx="8" fill="#1c2427"/><text x="30" y="80" class="w b">Your library</text><rect x="30" y="98" width="96" height="10" rx="5" fill="#39464c"/><rect x="30" y="122" width="76" height="10" rx="5" fill="#39464c"/><rect x="30" y="146" width="88" height="10" rx="5" fill="#39464c"/>'
       '<rect x="164" y="50" width="420" height="38" rx="19" fill="#2c373c"/><rect x="0" y="312" width="600" height="64" fill="#1c2427"/><rect x="180" y="341" width="300" height="5" rx="2.500" fill="#46555c"/>', True)
show('<text x="386" y="197" class="g">Search</text>', o + .1, a + 4.3)
typed(386, 197, "Morning Raga", 104, a + 4.35, .7, z, "w", True)
show('<rect x="364" y="226" width="420" height="72" rx="8" fill="#242d31"/><rect x="376" y="238" width="48" height="48" rx="6" fill="#e08a3c"/><path d="M388 270c8-18 16-18 24 0" fill="none" stroke="#fff" stroke-width="3"/><text x="438" y="258" class="w b">Morning Raga</text><text x="438" y="280" class="g">Example song</text><circle cx="752" cy="262" r="19" fill="#25c15f"/>', a + 5.1, z, True)
show('<path d="M746 252v20l16-10z" fill="#12181b"/>', a + 5.1, a + 6.1)
show('<path d="M746 253v18M758 253v18" stroke="#12181b" stroke-width="5"/>', a + 6.1, z, True)
mark(1, 364, 170, 420, 42, o + .25, a + 4.3)
mark(2, 730, 240, 44, 44, a + 5.2, a + 6.1)
go(a + 4.2, 470, 194)
go(a + 6.0, 752, 264)
n = name("p")
css.append(f"@keyframes {n}{{0%,{pct(a + 6.1)}{{transform:scaleX(0)}}{pct(z)}{{transform:scaleX(.4)}}{pct(z + .1)},100%{{transform:scaleX(0)}}}}.{n}{{transform-origin:380px 0;transform:scaleX(.3);animation:{n} {TOTAL}s linear infinite}}")
show(f'<rect class="{n}" x="380" y="463" width="300" height="5" rx="2.500" fill="#25c15f"/><circle cx="352" cy="465" r="13" fill="#fff"/><path d="M348 459v12M356 459v12" stroke="#12181b" stroke-width="3.500"/>', a + 6.1, z, True)

# 2. Camera
a, o, z = scene(1, "Record a video of me", 194, "camera", "Recording")
window(o, z, f'<rect width="600" height="376" rx="13" fill="#d9e2e9"/>{DOTS}<text x="300" y="22" class="t" text-anchor="middle">Photo Booth</text><path d="M12 36H588V300H12z" fill="#5a7f97"/><path d="M12 220C160 170 300 250 588 180V300H12z" fill="#4a6b81"/>'
       '<path d="M190 300c0-62 46-86 110-86s110 24 110 86z" fill="#1f4e79"/><circle cx="300" cy="150" r="54" fill="#d9a078"/><path d="M246 146c0-46 26-64 56-64s54 20 52 62c-14-6-22-18-26-32-20 18-50 26-82 34z" fill="#2a1d18"/><path d="M280 172c12 11 28 11 40 0" fill="none" stroke="#7a4028" stroke-width="4" stroke-linecap="round"/><circle cx="282" cy="150" r="4" fill="#2a1d18"/><circle cx="320" cy="150" r="4" fill="#2a1d18"/>'
       '<circle cx="140" cy="338" r="21" fill="#fff" stroke="#9fb0bc" stroke-width="2"/><circle cx="140" cy="338" r="13" fill="#e23b30"/>')
mark(1, 314, 434, 52, 52, o + .3, a + 4.7)
go(a + 4.6, 340, 462)
show('<rect x="333" y="453" width="14" height="14" rx="2" fill="#fff"/><rect x="224" y="172" width="104" height="32" rx="8" fill="#0b1620" opacity=".75"/><circle cx="242" cy="188" r="7" fill="#ff4b3e" class="blink"/>', a + 4.75, z)
for k in range(4):
    show(f'<text x="258" y="194" class="w b">0:0{k}</text>', a + 4.75 + k, min(a + 5.7 + k, z), fade=.02)

# 3. Message
a, o, z = scene(2, "Text Asha on WhatsApp: I'll reach by 6", 340, "chat", "Sent")
window(o, z, f'<rect width="600" height="376" rx="13" fill="#efe9e0"/><path d="M0 363V13A13 13 0 0 1 13 0H200V376H13a13 13 0 0 1-13-13z" fill="#fff"/>{DOTS}<text x="18" y="60" class="t b" style="font-size:18px">Chats</text>'
       + "".join(f'<circle cx="38" cy="{104 + 58 * k}" r="19" fill="{c}"/><text x="38" y="{110 + 58 * k}" class="w b" text-anchor="middle">{p[0]}</text><text x="68" y="{101 + 58 * k}" class="t b">{p}</text><rect x="68" y="{110 + 58 * k}" width="{w}" height="7" rx="3.500" fill="#d5dde2"/>' for k, (p, c, w) in enumerate((("Ravi", "#7a6bd0", 92), ("Asha", "#d9663f", 74), ("Family", "#2f8f8a", 100)))))
mark(1, 206, 260, 188, 50, o + .25, a + 4.3)
go(a + 4.2, 300, 286)
show('<rect x="200" y="256" width="200" height="58" fill="#0f8f4c" opacity=".12"/><path d="M400 122H787a13 13 0 0 1 13 13V172H400z" fill="#fff"/><text x="420" y="154" class="t b" style="font-size:17px">Asha</text><path d="M400 440H800V485a13 13 0 0 1-13 13H400z" fill="#fff"/><rect x="414" y="449" width="320" height="38" rx="19" fill="#eef2f4"/><circle cx="766" cy="468" r="18" fill="#27b45c"/><path d="M759 460l16 8-16 8 3-8z" fill="#fff"/>'
     '<rect x="414" y="192" width="176" height="40" rx="10" fill="#fff"/><text x="428" y="218" class="t">When are you coming?</text>', a + 4.3, z)
typed(432, 474, "I'll reach by 6", 108, a + 4.75, .8, a + 6.2, "t")
mark(2, 744, 446, 44, 44, a + 4.6, a + 6.2)
go(a + 6.1, 766, 470)
show('<rect x="626" y="250" width="158" height="42" rx="10" fill="#cdf3d3"/><text x="640" y="276" class="t">I\'ll reach by 6</text><path d="M750 272l4 4 8-9M757 274l2 2 8-9" fill="none" stroke="#3a8fd0" stroke-width="2"/>', a + 6.2, z, rise=10)

# 4. Hotel
a, o, z = scene(3, "Book a hotel in Mysuru for Saturday", 314, "chrome", "Opened")
window(o, z, f'<rect width="600" height="376" rx="13" fill="#fff"/><path d="M0 66V13A13 13 0 0 1 13 0H587a13 13 0 0 1 13 13V66z" fill="#d9e6ef"/>{DOTS}<rect x="78" y="7" width="132" height="24" rx="7" fill="#fff"/><text x="92" y="24" class="s">Find a hotel</text><rect x="14" y="37" width="572" height="23" rx="11" fill="#fff"/><text x="30" y="53" class="s">hotels.example</text>')
show('<rect x="222" y="206" width="210" height="42" rx="8" class="field"/><text x="236" y="232" class="g2">City</text><rect x="442" y="206" width="170" height="42" rx="8" class="field"/><text x="456" y="232" class="t">Sat, 1 night</text><rect x="622" y="206" width="156" height="42" rx="8" fill="#0a6ebd"/><text x="700" y="233" class="w b" text-anchor="middle">Search</text>', o + .1, a + 6.2)
show('<rect x="232" y="214" width="60" height="26" fill="#fff"/>', a + 3.95, a + 6.2, fade=.02)
typed(236, 232, "Mysuru", 54, a + 4.0, .45, a + 6.2, "t")
mark(1, 222, 206, 210, 42, o + .2, a + 3.9)
go(a + 3.85, 330, 230)
mark(2, 622, 206, 156, 42, a + 4.3, a + 5.1)
go(a + 5.0, 700, 230)
card = lambda y, title, price, c: f'<rect x="222" y="{y}" width="556" height="82" rx="10" class="field"/><rect x="232" y="{y + 10}" width="84" height="62" rx="7" fill="{c}"/><path d="M246 {y + 62}v-26l28-14 28 14v26z" fill="#fff" opacity=".85"/><text x="332" y="{y + 36}" class="t b" style="font-size:17px">{title}</text><text x="332" y="{y + 60}" class="g2">{price}</text><rect x="672" y="{y + 22}" width="92" height="38" rx="8" fill="#0a6ebd"/><text x="718" y="{y + 47}" class="w b" text-anchor="middle">Book</text>'
show(card(266, "Lakeview Stay", "Free breakfast", "#4f9d8f") + card(358, "Palace Road Inn", "Near the station", "#c98a4b"), a + 5.15, a + 6.2)
mark(3, 670, 286, 96, 42, a + 5.3, a + 6.2)
go(a + 6.1, 718, 308)
show('<text x="232" y="236" class="t b" style="font-size:24px">Lakeview Stay, Mysuru</text><text x="232" y="268" class="t">Saturday, 1 night, 1 room</text><rect x="232" y="292" width="536" height="42" rx="8" class="field"/><text x="246" y="318" class="g2">Guest name</text><rect x="232" y="346" width="536" height="42" rx="8" class="field"/><text x="246" y="372" class="g2">Phone</text>', a + 6.3, z)

# Cursor: hold still between moves
frames, last = [], (860, 300)
for t, x, y in sorted(moves, key=lambda m: m[0]):
    if x is not None:
        last = (x, y)
    frames.append(f"{pct(t)}{{transform:translate({last[0]}px,{last[1]}px)}}")
css.append(f"@keyframes cur{{{''.join(frames)}100%{{transform:translate(860px,300px)}}}}.cur{{transform:translate(800px,330px);animation:cur {TOTAL}s cubic-bezier(.45,.05,.25,1) infinite}}")
for t, x, y in clicks:
    n = name("k")
    css.append(f"@keyframes {n}{{0%,{pct(t)}{{transform:scale(.2);opacity:0}}{pct(t + .05)}{{opacity:1}}{pct(t + .5)},100%{{transform:scale(1);opacity:0}}}}.{n}{{transform-origin:{x}px {y}px;animation:{n} {TOTAL}s ease-out infinite}}")
    out.append(f'<circle cx="{x}" cy="{y}" r="25" class="ring hide {n}"/>')
out.append('<g class="cur"><path d="M0 0V25L6 19.500L10 29L14.500 27L10.500 18H19z" fill="#0b1620" stroke="#fff" stroke-width="1.800" stroke-linejoin="round"/></g>')

style = """text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}
.menu{font-size:13px;fill:#eaf4fc}.b{font-weight:700}.ln{fill:none;stroke:#fff;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}.task{font-size:20px;font-weight:600;fill:#fff}
.w{font-size:15px;fill:#fff}.g{font-size:15px;fill:#a9b8bf}.g2{font-size:15px;fill:#566b79}.t{font-size:15px;fill:#13232e}.s{font-size:13px;fill:#3b5263}.ok{font-size:17px;font-weight:600;fill:#fff}
.field{fill:#fff;stroke:#9fb0bc;stroke-width:1.500}.mark{fill:#ffd45c;fill-opacity:.14;stroke:#ffd45c;stroke-width:3}.num{font-size:14px;font-weight:800;fill:#3a2c00;text-anchor:middle}
.ring{fill:#ffd45c;fill-opacity:.4;stroke:#ffd45c;stroke-width:3}.bar{transform-box:fill-box;transform-origin:center;animation:wave .62s ease-in-out infinite alternate}@keyframes wave{from{transform:scaleY(.22)}to{transform:scaleY(1)}}.b1{animation-delay:-.21s}.b2{animation-delay:-.44s}.b3{animation-delay:-.13s}.b4{animation-delay:-.33s}
@keyframes blink{50%{opacity:.25}}.blink{animation:blink 1s ease-in-out infinite}
""" + "".join(css) + "\n@media (prefers-reduced-motion:reduce){*{animation:none!important}.hide{opacity:0}}"
Path(__file__).with_name("demo.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 600" role="img" aria-labelledby="t"><title id="t">Four tasks on a Mac: playing a song in Spotify, recording a video, sending a WhatsApp message and starting a hotel booking in Chrome.</title>'
    f'<style>{style}</style><defs><linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1c86cf"/><stop offset="1" stop-color="#0b4a8a"/></linearGradient></defs>{"".join(out)}</svg>\n')
