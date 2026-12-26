#!/usr/bin/env python3
"""The slides tool on a stand-in for Google Slides that has its traps: text lands before the old text unless that was deleted, select all
without the cursor in a box selects every box, and each word is drawn by itself. A real Google account is not needed.

    MAC_AGENT_HEADLESS=1 MAC_AGENT_CHROME_PROFILE=$(mktemp -d) MAC_AGENT_CHROME_PORT=9448 python3 tests/google_slides.py
"""
import os
import re
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["MAC_AGENT_LEARNED"] = os.path.join(tempfile.mkdtemp(), "learned.json")  # not what it has really learned here
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import agent_v2  # noqa: E402

PAGE = """<!doctype html><meta charset=utf-8><title>Untitled presentation</title>
<input class=docs-title-input value="Untitled presentation"><button id=slideLayoutMenuButton>Layout</button><button id=alignButton>Align</button><div class=docs-ruler-indent-start style="width:20px;height:9px"></div>
<div id=film></div><svg id=pages width=600 height=400></svg><div id=keys contenteditable style="opacity:.01;height:5px"></div>
<script>
const NS='http://www.w3.org/2000/svg', HINT=['Click to add title','Click to add text'];
let slides=[['p',['','']]], at=0, box=-1, writing=false, all=false, undo=[], next=1;
const keep=()=>undo.push(JSON.stringify([slides,at,box,writing]));
const el=(parent,tag,given={},text)=>{const n=parent.appendChild(document.createElementNS(NS,tag));for(const k in given)n.setAttribute(k,given[k]);if(text)n.textContent=text;return n};
function draw(){
  pages.replaceChildren();
  const s=el(pages,'g',{id:'editor-'+slides[at][0]});
  [1,0].forEach(i=>{ const text=slides[at][1][i]; if(text===null||text===undefined) return;   // the order on the page is not the order on the slide
    const g=el(s,'g',{id:`editor-${slides[at][0]}_i${i}`}); g.onmousedown=e=>{e.preventDefault(); if(PANEL){PANEL=false;pages.style.marginLeft='420px';return} // a side panel opens just then, and the slide moves away
      box=i;writing=text!=='';all=false;draw()};
    el(g,'rect',{x:20,y:20+i*150,width:500,height:100,fill:'#eee'});
    (text||HINT[i]).split('\\n').forEach((line,l)=>{ const c=el(el(g,'g',{id:g.id+'-paragraph-'+l}),'g',{class:'sketchy-text-content-text'}); line.split(' ').forEach((w,n)=>el(c,'text',{x:30+n*70,y:50+i*150+l*20},w)); }); });
  film.innerHTML=slides.map((x,n)=>`<span id="filmstrip-slide-${n}-${x[0]}">${n+1} </span>`).join('');
  document.querySelector('.docs-ruler-indent-start').style.display=writing?'':'none'; alignButton.style.display=box>=0&&!writing?'':'none'; slideLayoutMenuButton.style.display=box<0?'':'none';
}
keys.addEventListener('beforeinput',e=>{e.preventDefault(); if(e.inputType!=='insertText'||!writing||e.data==='\\r') return; keep(); if(TRAP){TRAP=false;return} slides[at][1][box]=e.data+slides[at][1][box]; all=false; draw()});
addEventListener('keydown',e=>{ if(e.target.tagName==='INPUT'){ if(e.key==='Enter') keys.focus(); return } const k=e.key, command=e.metaKey||e.ctrlKey&&k!=='m'; e.preventDefault();
  if(k==='Escape'){ if(writing) writing=false; else box=-1; all=false }
  else if(k==='Home'&&box<0) at=0; else if(k==='PageDown'&&box<0) at=Math.min(at+1,slides.length-1);
  else if(k==='m'&&e.ctrlKey){ slides.splice(at+1,0,['g'+(next++)+'_0_5',['','']]); at++; box=-1 }
  else if(k==='Enter'&&box>=0) writing=true;
  else if(k==='a'&&command) all=true;
  else if(k==='z'&&command&&undo.length) [slides,at,box,writing]=JSON.parse(undo.pop());
  else if(k==='Backspace'&&all){ keep(); if(writing) slides[at][1][box]=''; else slides[at][1]=[null,null]; all=false }
  draw(); if(document.activeElement!==keys) keys.focus() });
let TRAP=location.hash==='#trap', PANEL=location.hash==='#panel'; draw(); keys.focus();
</script>"""


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.encode())

    def log_message(self, *_):
        pass


class NoBrain:
    def start(self):
        pass

    close = start


def main():
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{site.server_port}/"
    agent_v2.PRESENTATION = re.compile(re.escape(base))
    asked, reply = [], ["yes"]
    agent = agent_v2.AgentV2(say=print, ask=lambda question: (asked.append(question), agent.answer(reply[0])), brain=NoBrain(), log=lambda line: None)

    def do(task, wrong=False, **given):
        began = time.time()
        text, failed = task.call("slides", given)
        print(f"{time.time() - began:5.2f} s  {str(given)[:110]}")
        assert failed == wrong, text
        return text

    def begin(request, address=""):
        agent.request = request
        task = agent_v2.Task(agent)
        if address:
            print(task.call("open_url", {"url": address})[0][:60].replace("\n", " "))
            asked.clear()  # it asks before it opens an address on this computer
        else:
            task.call("look", {})
        return task

    try:
        task = begin("Create a presentation about the planets", base)
        do(task, title="The Planets", slides=[{"slide": 1, "texts": ["The Planets", "Our solar system"]}, {"slide": 2, "texts": ["Inner planets", "Mercury\nVenus\nEarth and Mars"]},
                                             {"slide": 3, "texts": ["Outer planets", "Jupiter, Saturn"]}], then_say="Your presentation is ready.")
        assert task.result == (True, "Your presentation is ready."), task.result
        assert agent.tools.chrome.run("document.querySelector('input').value", agent.tools.chrome.page) == "The Planets"

        task = begin("Make the first title shorter")
        text = do(task, slides=[{"slide": 1}])
        assert "Slide 1: box 1: The Planets | box 2: Our solar system" in text, text
        text = do(task, slides=[{"slide": 1, "texts": ["Planets"]}, {"slide": 3, "texts": [None, "Jupiter\nSaturn\nUranus"]}])
        assert "Slide 1: box 1: Planets | box 2: Our solar system" in text and "Slide 3: box 1: Outer planets | box 2: Jupiter\nSaturn\nUranus" in text, text
        assert not asked, asked

        task = begin("Now add something")  # what someone else wrote is not replaced without a yes
        agent.on_slides.clear()
        reply[0] = "no"
        do(task, wrong=True, slides=[{"slide": 1, "texts": ["Sun"]}])
        assert "already says Planets" in asked[0], asked
        assert "box 1: Planets" in do(task, slides=[{"slide": 1}])

        text = do(task, slides=[{"slide": 1, "texts": [None, None, "A third box"]}], then_say="Done.")
        assert "NOT all right yet" in text and task.result is None, text
        assert task.call("finish", {"say": "Done.", "evidence": "Planets"})[1], "it may not say that it is done"

        reply[0] = "yes"
        task = begin("Create a presentation", base + "?again#trap")  # the first text gets lost on the way
        text = do(task, slides=[{"slide": 1, "texts": ["Lost", "Kept"]}], then_say="Done.")
        assert "NOT all right yet" in text and "box 2: Kept" in text and task.result is None, text
        do(task, slides=[{"slide": 1, "texts": ["Lost"]}], then_say="Done.")
        assert task.result == (True, "Done."), task.result

        agent_v2.LEARNS_SLIDES = True  # with the keyboard alone, and what the slide says is read back
        task = begin("Read it")
        text, failed = task.call("editor", {"items": [{"key": "Escape"}]})
        assert not failed and "box 1: Lost | box 2: Kept" in text, text
        agent_v2.LEARNS_SLIDES = False

        task = begin("Create a presentation", base + "?panel#panel")
        do(task, slides=[{"slide": 1, "texts": ["Water", "Kept"]}], then_say="Done.")
        assert task.result == (True, "Done."), task.result
        print("OK")
    finally:
        agent.close()


main()
