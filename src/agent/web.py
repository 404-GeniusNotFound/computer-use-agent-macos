"""Chrome for version 2 of the agent: one lasting connection that reads and works web pages.

It sees what a person sees: controls inside frames and web components, tabs that a link opened, and the small
windows in which a page asks "Are you sure?". The scripts run apart from the page's own, so a page can't change them.
"""
import base64
import ctypes
import itertools
import json
import math
import mimetypes
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chrome_host  # noqa: E402
from perception.chrome_cdp import MinimalWebSocketClient  # noqa: E402

WORLD = "mac-agent"
PATIENCE = 8  # seconds for one answer from Chrome

READ = r"""
(() => {
  const PICK = 'a[href],button,input,select,textarea,summary,[contenteditable=""],[contenteditable=true],[role=button],[role=link],[role=textbox],[role=searchbox],' +
    '[role=combobox],[role=option],[role=tab],[role=checkbox],[role=radio],[role=switch],[role=menuitem],[role=menuitemcheckbox],[role=menuitemradio],[role=treeitem],[role=gridcell],[role=listitem],[role=row],[role=slider]';
  const LIMIT = 120, marks = [], extra = [];
  globalThis.__marks = [];
  const tidy = text => (text || '').replace(/\s+/g, ' ').trim();
  const holds = (outer, inner) => { for (let n = inner; n; n = n.parentNode || n.host) if (n === outer) return true; return false; };
  const byId = (el, ids) => ids.split(/\s+/).map(id => el.getRootNode().getElementById?.(id)?.innerText || '').join(' ');
  const nameIn = label => {  // a label often goes around its field, and then the choices in the field are not part of the name
    if (!label?.querySelector('select,textarea')) return label?.innerText;
    const copy = label.cloneNode(true);
    copy.querySelectorAll('select,textarea').forEach(field => field.remove());
    return copy.textContent;
  };
  const whole = el => {  // a name that is cut short on the page often has the rest in its title
    const shown = tidy(el.innerText), start = shown.replace(/\s*(\.\.\.|…)$/, '');
    return start && start !== shown && tidy(el.title).startsWith(start) ? el.title : shown;
  };
  const labelOf = el => tidy(nameIn(el.labels?.[0]) || el.ariaLabel || (el.getAttribute('aria-labelledby') && byId(el, el.getAttribute('aria-labelledby'))) ||
    (el.tagName === 'SELECT' ? '' : whole(el)) || el.placeholder || el.title || (/^(submit|button|reset)$/.test(el.type) && el.value) ||
    el.querySelector('img[alt]:not([alt=""])')?.alt || el.querySelector('svg title')?.textContent || el.name).slice(0, 160);
  const valueOf = el => {
    if (/^(checkbox|radio)$/.test(el.type)) return el.checked ? 'on' : 'off';
    if (el.ariaChecked && el.ariaChecked !== 'null') return el.ariaChecked === 'true' ? 'on' : 'off';
    if (el.tagName === 'SELECT') return tidy(el.selectedOptions[0]?.text) + ' (choices: ' + [...el.options].slice(0, 20).map(o => tidy(o.text)).join(' | ') + (el.options.length > 20 ? ' ...' : '') + ')';
    if (/^(submit|button|reset)$/.test(el.type)) return '';
    if (el.ariaSelected === 'true') return 'selected';
    if (el.ariaExpanded === 'true') return 'open';
    return String(el.value ?? (el.isContentEditable ? el.innerText : '') ?? '').slice(0, 200);
  };
  const words = root => {
    const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let out = '', node;
    while (out.length < 1500 && (node = nodes.nextNode())) if (node.data.trim() && !/^(SCRIPT|STYLE)$/.test(node.parentElement?.tagName)) out += tidy(node.data) + '\n';
    return out.trim();
  };
  // Code editors draw their text themselves and keep a field that is almost too small to see for the keys. What the person sees is the area with the text cursor around it.
  const drawn = (el, own, view) => {
    if (!el.matches('textarea,[role=textbox],[contenteditable]') || el.readOnly) return null;
    const at = (x, y) => (el.getRootNode().elementFromPoint ? el.getRootNode() : view.document).elementFromPoint(x, y);
    if (own.width >= 3 && own.height >= 3) {  // or it is an ordinary one, unless it lies out of sight behind the drawn text
      const top = at(own.left + own.width / 2, own.top + own.height / 2);
      if (el.isContentEditable || !top || holds(el, top) || holds(top, el)) return null;
    }
    let around = own.width < 3 || own.height < 3 ? el : el.parentElement;
    for (let up = 0; up < 8 && around; up++, around = around.parentElement) {
      const r = around.getBoundingClientRect();
      if (r.width < 80 || r.height < 16 || around === view.document.body) continue;
      let area = [at(own.left + 5, own.top + 5), at(r.left + r.width / 2, r.top + r.height / 2)].find(one => one && one !== el && holds(around, one) && view.getComputedStyle(one).cursor === 'text');
      if (!area) return null;
      while (area !== around && area.parentElement && view.getComputedStyle(area.parentElement).cursor === 'text') area = area.parentElement;
      return area;
    }
    return null;
  };
  // Drawing sites often build their tools and colours from plain boxes, which only say in a title what they are.
  const paints = [...document.querySelectorAll('canvas')].some(c => c.clientWidth > 200 && c.clientHeight > 150);
  const SMALL = '[title],[aria-label],[data-color],[data-tooltip]';
  const small = (el, r) => paints && el.matches(SMALL) && r.width >= 8 && r.height >= 8 && r.width <= 72 && r.height <= 72 && !el.closest(PICK) && !el.querySelector(PICK) && !el.querySelector(SMALL);
  const walk = (root, dx, dy, view) => {
    for (const el of root.querySelectorAll('*')) {
      if (marks.length >= LIMIT) return;
      if (el.shadowRoot) { extra.push(words(el.shadowRoot)); walk(el.shadowRoot, dx, dy, view); }
      let r = el.getBoundingClientRect();
      const area = drawn(el, r, view);
      if (area) r = area.getBoundingClientRect();
      if (r.width < 3 || r.height < 3 || r.top >= view.innerHeight || r.bottom <= 0 || r.left >= view.innerWidth || r.right <= 0) continue;
      if (el.tagName === 'IFRAME') {
        let inside = null;
        try { inside = el.contentDocument; } catch {}
        if (inside?.body) { extra.push('(In a frame) ' + inside.body.innerText.slice(0, 1500)); walk(inside, dx + r.left + el.clientLeft, dy + r.top + el.clientTop, el.contentWindow); }
        continue;
      }
      if (area) {
        const lines = area.innerText.replace(/\u00a0/g, ' ').trim();
        marks.push({role: 'textbox', label: labelOf(el).split(/[.;]/)[0].slice(0, 60) || 'Editor', value: lines.slice(0, 1500), kind: 'drawn', index: globalThis.__marks.length});
        globalThis.__marks.push({el, dx, dy, area});
        continue;
      }
      const listed = el.matches(PICK), style = view.getComputedStyle(el);
      const tool = !listed && small(el, r);
      if (!listed && !tool && !(style.cursor === 'pointer' && el.innerText && el.innerText.length < 120 && view.getComputedStyle(el.parentElement || el).cursor !== 'pointer' &&
          !el.closest(PICK) && !el.querySelector(PICK) && !(el.tagName === 'LABEL' && el.control))) continue;
      if (style.visibility === 'hidden' || style.opacity === '0' && el.type !== 'checkbox' && el.type !== 'radio' || el.disabled || el.ariaDisabled === 'true') continue;
      if (el.type === 'password' || el.type === 'hidden' || el.type === 'file' || /cc-|one-time-code/.test(el.autocomplete || '')) continue;
      const box = el.getClientRects()[0] || r, x = box.left + box.width / 2, y = box.top + box.height / 2;
      const top = (el.getRootNode().elementFromPoint ? el.getRootNode() : view.document).elementFromPoint(x, y);
      if (top && !holds(el, top) && !holds(top, el) && !(el.labels?.[0] && holds(el.labels[0], top))) continue;
      const label = labelOf(el) || (tool ? tidy(el.dataset.tooltip || 'colour ' + el.dataset.color) : ''), value = tool && /\b(selected|active|checked)\b/.test(el.className) ? 'selected' : valueOf(el);
      marks.push({role: listed ? el.getAttribute('role') || el.tagName.toLowerCase() : 'button', label, value: value === label && !el.isContentEditable ? '' : value,
                  kind: el.type || '', index: globalThis.__marks.length});
      globalThis.__marks.push({el, dx, dy});
    }
  };
  walk(document, 0, 0, window);
  const all = document.body ? document.body.innerText : '';
  let text = all;
  if (all.length > 3000) {
    const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let out = '', started = false, node, line = null, gap = '';
    while (out.length < 3000 && (node = nodes.nextNode())) {
      if (node.nodeType === 1) { if (node.tagName === 'BR') line = null; continue; }
      const parent = node.parentElement;
      if (!node.data.trim()) { gap = ' '; continue; }
      if (!parent || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(parent.tagName)) continue;
      const r = parent.getBoundingClientRect();
      if (!r.width || !r.height || !started && r.bottom <= 0) continue;
      if (parent.checkVisibility && !parent.checkVisibility({visibilityProperty: true})) continue;
      started = true;
      let block = parent;  // a link in the middle of a sentence does not start a new line
      while (block.parentElement && getComputedStyle(block).display.startsWith('inline')) block = block.parentElement;
      out += (block === line ? gap : '\n') + node.data.replace(/\s+/g, ' ');
      line = block;
      gap = '';
    }
    text = out.trim() + '\n(' + (node ? 'Part of a long page. Scroll for more.' : 'The end of a long page.') + ')';
  } else if (document.scrollingElement?.scrollHeight > innerHeight + 4) text += '\n(This is all the text on the page. Scroll only to reach a control further down.)';
  for (const el of [...document.querySelectorAll('a[title]')].slice(0, 200)) {
    const shown = tidy(el.innerText), full = tidy(whole(el));
    if (full !== shown && full.length < 300) text = text.replace(shown, () => full);
  }
  return {url: location.href, title: document.title, text: [text, ...extra.filter(Boolean)].join('\n').slice(0, 6000), marks,
    focus: document.activeElement && document.activeElement !== document.body ? [...document.querySelectorAll(document.activeElement.tagName)].indexOf(document.activeElement) + document.activeElement.tagName : '',
    busy: document.readyState !== 'complete' || [...document.querySelectorAll('[aria-busy=true],[role=progressbar],progress')].some(e => e.getClientRects().length)};
})()"""

# Where to press a control now, which may not be where it was when the page was read.
AIM = r"""
(index => {
  const {el: field, dx, dy, area} = globalThis.__marks?.[index] || {}, el = area || field;
  if (!el || !el.isConnected) return {gone: true};
  const view = el.ownerDocument.defaultView;
  let r = el.getClientRects()[0] || el.getBoundingClientRect();
  if (r.top < 0 || r.bottom > view.innerHeight || r.left < 0 || r.right > view.innerWidth) {
    el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
    r = el.getClientRects()[0] || el.getBoundingClientRect();
  }
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const top = (el.getRootNode().elementFromPoint ? el.getRootNode() : view.document).elementFromPoint(x, y);
  const holds = (outer, inner) => { for (let n = inner; n; n = n.parentNode || n.host) if (n === outer) return true; return false; };
  const covered = top && !holds(el, top) && !holds(top, el) && !(el.labels?.[0] && holds(el.labels[0], top));
  return {x: x + dx, y: y + dy, covered: covered ? (top.innerText || top.ariaLabel || top.tagName).slice(0, 60) : ''};
})(INDEX)"""

# Fields that do not take ordinary typing: lists of choices, dates, times, colours and sliders. Returns false for all others.
SET = r"""
((index, text) => {
  const el = globalThis.__marks?.[index]?.el, same = s => s.replace(/\s+/g, ' ').trim().toLowerCase();
  if (!el) return false;
  if (el.tagName === 'SELECT') {
    const options = [...el.options], found = options.find(o => same(o.text) === same(text)) || options.filter(o => same(o.text).includes(same(text)))[0];
    if (!found) return 'There is no such choice.';
    el.value = found.value;
  } else if (/^(date|time|month|week|datetime-local|color|range)$/.test(el.type)) {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, text);
    if (!el.value) return 'That is not how this field wants it. A date is 2026-12-31, and a time is 18:30.';
  } else {
    el.focus();
    if (el.select) el.select(); else if (el.isContentEditable) el.ownerDocument.getSelection().selectAllChildren(el);
    return false;
  }
  el.dispatchEvent(new Event('input', {bubbles: true}));
  el.dispatchEvent(new Event('change', {bubbles: true}));
  return true;
})(INDEX, TEXT)"""

# Text typed into a code editor gets extra spaces at the start of its lines. Pasted text stays as it is, but some editors take only a real paste.
PASTE = r"""
(text => {
  let field = document.activeElement;
  while (field?.shadowRoot?.activeElement) field = field.shadowRoot.activeElement;
  const clipboardData = new DataTransfer();
  clipboardData.setData('text/plain', text);
  field?.dispatchEvent(new ClipboardEvent('paste', {clipboardData, bubbles: true, cancelable: true}));
})(TEXT)"""

# Whether a drawn editor shows how the text begins, and nothing else before it.
SHOWS = r"""
((index, text, before) => {
  const {area} = globalThis.__marks?.[index] || {}, tidy = s => s.replace(/\s+/g, ''), now = tidy(area?.isConnected ? area.innerText : '');
  return now === tidy(text) || now.startsWith(tidy(text).slice(0, 40)) && !now.startsWith(tidy(before));
})(INDEX, TEXT, BEFORE)"""

# Scrolls the part of the page that can scroll, which in a chat or a mailbox is not the page itself.
MOVE = r"""
(where => {
  let part = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
  while (part && !(part.scrollHeight > part.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(part).overflowY))) part = part.parentElement;
  // The browser gives the overflow of the body to the whole page, unless the html element has its own. Then the body itself can't be scrolled.
  if (!part || part === document.body && getComputedStyle(document.documentElement).overflowY === 'visible') part = document.scrollingElement;
  const far = {down: part.scrollTop + part.clientHeight * 0.8, up: part.scrollTop - part.clientHeight * 0.8, top: 0, bottom: part.scrollHeight};
  part.scrollTo({top: far[where], behavior: 'instant'});
})(WHERE)"""


# Where words stand on the whole page, also in parts that are folded up, and the page moved to the first of them.
FIND = r"""
(wanted => {
  const tidy = s => s.replace(/\s+/g, ' ').trim(), blocks = [], seen = new Set();
  const inline = el => /^(A|ABBR|B|CODE|EM|I|MARK|SMALL|SPAN|STRONG|SUB|SUP|U)$/.test(el.tagName);
  const walk = root => {
    const nodes = (root.ownerDocument || document).createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let node = nodes.nextNode(); node && blocks.length < 20000; node = nodes.nextNode()) {
      if (node.nodeType === 1) { if (node.shadowRoot) walk(node.shadowRoot); continue; }
      let el = node.parentElement;
      if (!node.data.trim() || !el || el.closest('script,style,noscript,template')) continue;
      while (inline(el) && el.parentElement) el = el.parentElement;
      if (!seen.has(el)) { seen.add(el); blocks.push(el); }
    }
  };
  walk(document.body || document.documentElement);
  let first = null;
  const found = wanted.map(word => {
    const low = tidy(word).toLowerCase(), hits = [];
    for (const el of blocks) {
      const own = tidy(el.textContent), at = own.toLowerCase().indexOf(low);
      if (at < 0 || hits.some(hit => hit.el.contains(el) || el.contains(hit.el))) continue;
      let around = el, text = own;  // a heading or a cell says little without what stands beside it
      while (text.length < 80 && around.parentElement && around.parentElement !== document.body && tidy(around.parentElement.textContent).length < 400) { around = around.parentElement; text = tidy(around.innerText || ''); if (!text.toLowerCase().includes(low)) text = tidy(around.textContent); }
      const place = Math.max(0, text.toLowerCase().indexOf(low)), start = Math.max(0, place - 150);
      const shown = el.checkVisibility ? el.checkVisibility({visibilityProperty: true}) : true;
      hits.push({el, text: text.slice(start, place + 300), shown});
      if (hits.length === 4) break;
    }
    hits.sort((a, b) => b.shown - a.shown);
    if (!first && hits[0]?.shown) first = hits[0].el;
    return {word, hits: hits.slice(0, 3).map(({text, shown}) => ({text, shown}))};
  });
  first?.scrollIntoView({block: 'center', behavior: 'instant'});
  return found;
})(WORDS)"""


def to_front(process):
    """Bring an app to the front by its number, since two Chromes have the same name. It needs the permission to control apps."""
    services = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    pointer = ctypes.c_void_p
    services.AXUIElementCreateApplication.restype, services.AXUIElementCreateApplication.argtypes = pointer, [ctypes.c_int32]
    services.AXUIElementSetMessagingTimeout.argtypes = [pointer, ctypes.c_float]
    services.AXUIElementSetAttributeValue.argtypes = [pointer, pointer, pointer]
    core.CFStringCreateWithCString.restype, core.CFStringCreateWithCString.argtypes = pointer, [pointer, ctypes.c_char_p, ctypes.c_uint32]
    core.CFRelease.argtypes = [pointer]
    app, name = services.AXUIElementCreateApplication(process), core.CFStringCreateWithCString(None, b"AXFrontmost", 0x08000100)
    services.AXUIElementSetMessagingTimeout(app, 0.5)
    done = services.AXUIElementSetAttributeValue(app, name, pointer.in_dll(core, "kCFBooleanTrue")) == 0
    core.CFRelease(name)
    core.CFRelease(app)
    return done


# The place to draw on: the largest canvas or drawing that can be seen, or else the whole window. With what stands at the given points, given in percent of it.
AREA = """((points) => {
  const seen = e => {
    let {left, top, right, bottom} = e.getBoundingClientRect();
    [left, top, right, bottom] = [Math.max(left, 0), Math.max(top, 0), Math.min(right, innerWidth), Math.min(bottom, innerHeight)];
    for (let n = e.parentElement; n; n = n.parentElement) if (getComputedStyle(n).overflow !== 'visible') {
      const r = n.getBoundingClientRect();
      [left, top, right, bottom] = [Math.max(left, r.left), Math.max(top, r.top), Math.min(right, r.right), Math.min(bottom, r.bottom)];
    }
    return {left, top, width: right - left, height: bottom - top};
  };
  const all = root => [...root.querySelectorAll('*')].flatMap(e => [e, ...(e.shadowRoot ? all(e.shadowRoot) : [])]);
  const size = r => Math.max(r.width, 0) * Math.max(r.height, 0);
  let area = {left: 0, top: 0, width: innerWidth, height: innerHeight}, kind = 'the page', best = innerWidth * innerHeight / 25;
  for (const e of all(document)) if (e.matches('canvas, svg') && e.checkVisibility({visibilityProperty: true, opacityProperty: true}) && size(seen(e)) > best * 1.001) {
    area = seen(e); kind = e.tagName.toLowerCase(); best = size(area);
  }
  const blocked = points.map(([px, py]) => {
    const x = area.left + area.width * px / 100, y = area.top + area.height * py / 100;
    let e = document.elementFromPoint(x, y), inner;
    while (e?.shadowRoot && (inner = e.shadowRoot.elementFromPoint(x, y)) && inner !== e) e = inner;
    const control = e?.closest('button, a[href], input, select, textarea, [role=button], [role=menuitem], [role=link], [role=dialog]');
    return control ? (control.ariaLabel || control.innerText || control.title || control.tagName).trim().slice(0, 60) : '';
  });
  return {...area, kind, blocked};
})(POINTS)"""


def through(points, curved, step):
    """The way of the pointer: straight from point to point, or in a smooth curve through all of them."""
    if len(points) < 2:
        return points
    if curved and len(points) > 2:
        closed = points[0] == points[-1]
        around = [points[-2] if closed else points[0], *points, points[1] if closed else points[-1]]
        way = [points[0]]
        for p0, p1, p2, p3 in zip(around, around[1:], around[2:], around[3:]):
            parts = max(2, round(math.dist(p1, p2) / step))
            for t in (n / parts for n in range(1, parts + 1)):
                way.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0, p1, p2, p3)))
        return way
    way = [points[0]]
    for a, b in zip(points, points[1:]):
        parts = max(1, round(math.dist(a, b) / step))
        way += [(a[0] + (b[0] - a[0]) * n / parts, a[1] + (b[1] - a[1]) * n / parts) for n in range(1, parts + 1)]
    return way


def pixels(png):
    """The rows of a small picture from Chrome, as brightness and colour of each point. Only the kinds of PNG that Chrome writes."""
    place, data, wide, high, kind = 8, b"", 0, 0, 2
    while place < len(png):
        size, name = struct.unpack(">I4s", png[place:place + 8])
        body = png[place + 8:place + 8 + size]
        if name == b"IHDR":
            wide, high, _, kind = struct.unpack(">IIBB", body[:10])
        elif name == b"IDAT":
            data += body
        place += size + 12
    data, each = zlib.decompress(data), {2: 3, 6: 4}[kind]
    rows, last = [], bytearray(wide * each)
    for y in range(high):
        start = y * (wide * each + 1)
        how, row = data[start], bytearray(data[start + 1:start + 1 + wide * each])
        for i in range(len(row)):
            left, up, corner = row[i - each] if i >= each else 0, last[i], last[i - each] if i >= each else 0
            if how == 4:
                guess = left + up - corner
                near = min((abs(guess - left), 0, left), (abs(guess - up), 1, up), (abs(guess - corner), 2, corner))[2]
            else:
                near = (0, left, up, (left + up) // 2)[how]
            row[i] = (row[i] + near) & 255
        rows.append([tuple(row[i:i + 3]) for i in range(0, len(row), each)])
        last = row
    return rows


def far(one, other):
    """How different two colours are."""
    return sum(abs(a - b) for a, b in zip(one, other))


def ground_of(rows):
    """The colour that most of a picture has."""
    count = {}
    for row in rows:
        for point in row:
            count[point] = count.get(point, 0) + 1
    return max(count, key=count.get)


def rubbed(before, after, areas):
    """After erasing: how much of what was drawn in the areas is left, from 0 to 1, and the part around them that lost something, in percent of the picture."""
    ground, high, wide = ground_of(before), len(before), len(before[0])
    was = left = 0
    lost = []
    for y, (old, new) in enumerate(zip(before, after)):
        for x, (one, other) in enumerate(zip(old, new)):
            if one == other == ground or far(one, ground) < 60:
                continue
            px, py = 100 * (x + 0.5) / wide, 100 * (y + 0.5) / high
            if any(a <= px <= c and b <= py <= d for a, b, c, d in areas):
                was, left = was + 1, left + (far(other, ground) >= 60)
            elif far(other, ground) < 60:
                lost.append((px, py))
    around = [round(edge(point[side] for point in lost)) for edge in (min, max) for side in (0, 1)] if len(lost) > 3 else []
    return left / was if was else None, around


def rubbed_out(before, after, drawn, numbers):
    """After rubbing out some of its own strokes: which of these can still be seen, and which of the others were damaged."""
    ground, high, wide = ground_of(before), len(before), len(before[0])
    ways = {n: through([tuple(point) for point in stroke["points"]], stroke.get("curved"), 0.5) for n, stroke in drawn.items()}

    def ink(rows, x, y):
        column, row = min(wide - 1, int(x * wide / 100)), min(high - 1, int(y * high / 100))
        return any(far(one, ground) >= 60 for line in rows[max(0, row - 1):row + 2] for one in line[max(0, column - 1):column + 2])
    kept = [point for n, way in ways.items() if n not in numbers for point in way]
    left = []
    for n in numbers:
        alone = [point for point in ways[n] if all(math.dist(point, other) > 2 for other in kept)]
        if sum(ink(after, *point) for point in alone) > len(alone) / 20:
            left.append(n)
    return left, [n for n, way in ways.items() if n not in numbers and any(ink(before, *point) and not ink(after, *point) for point in way)]


def sketch(rows, columns=64, lines=26):
    """A picture in letters, so that a model that gets no pictures can tell what is drawn: . is the ground, and each other colour has a letter."""
    names = {"k": (0, 0, 0), "w": (255, 255, 255), "g": (128, 128, 128), "r": (220, 30, 30), "o": (255, 140, 0), "y": (250, 220, 40), "G": (30, 150, 60),
             "b": (40, 80, 220), "c": (60, 190, 220), "p": (140, 60, 190), "m": (240, 90, 170), "n": (130, 80, 40)}
    ground = ground_of(rows)
    drawn = []
    for line in range(lines):
        text = ""
        for column in range(columns):
            cell = [rows[y][x] for y in range(line * len(rows) // lines, max((line + 1) * len(rows) // lines, line * len(rows) // lines + 1))
                    for x in range(column * len(rows[0]) // columns, max((column + 1) * len(rows[0]) // columns, column * len(rows[0]) // columns + 1))]
            point = max(cell, key=lambda one: far(one, ground))
            text += "." if far(point, ground) < 60 else min(names, key=lambda name: far(names[name], point))
        drawn.append(text)
    return drawn


class ChromeError(RuntimeError):
    pass


class Gone(ChromeError):
    """The page or the frame went away while it was being used, which is normal when a page changes."""


# Whether the cursor is in something that is written in. Anywhere else a key could press a button or be a shortcut, such as # for deleting in Gmail.
TAKES_TEXT = """(() => { let e = document.activeElement; while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
    return !!e && (e.isContentEditable || e.matches('textarea, input:not([type=button], [type=submit], [type=reset], [type=image], [type=file], [type=checkbox], [type=radio])')); })()"""


# The fields of a page that take a file. They are often hidden behind a button of the site's own.
TAKES_FILES = r"""(() => {
  const found = [], tidy = text => (text || '').replace(/\s+/g, ' ').trim();
  const walk = root => { for (const el of root.querySelectorAll('*')) { if (el.matches('input[type=file]') && !el.disabled) found.push(el); if (el.shadowRoot) walk(el.shadowRoot); } };
  walk(document);
  globalThis.__files = found;
  return found.map(el => {
    let name = [el.ariaLabel, ...[...(el.labels || [])].map(l => l.innerText), el.title].map(tidy).find(Boolean) || '', at = el;
    while (!name && (at = at.parentElement) && at !== document.body) name = tidy(at.innerText).slice(0, 80);
    return {name: tidy(name || el.name || el.id).slice(0, 80), accept: el.accept, has: [...el.files].map(f => f.name).join(', ')};
  });
})()"""
GIVE_FILE = r"""((index, name, kind) => {
  const el = globalThis.__files?.[index], parts = globalThis.__parts || [];
  globalThis.__parts = [];
  if (!el || !el.isConnected) return '';
  const given = new DataTransfer();
  given.items.add(new File([Uint8Array.from(atob(parts.join('')), c => c.charCodeAt(0))], name, {type: kind}));
  el.files = given.files;
  for (const event of ['input', 'change']) el.dispatchEvent(new Event(event, {bubbles: true, composed: true}));
  return name;
})(INDEX, NAME, KIND)"""


class Page:
    """A tab, or a frame from another site inside one."""

    def __init__(self, session, target, parent=None):
        self.session, self.target, self.parent = session, target["targetId"], parent
        self.title, self.opener = target.get("title", ""), target.get("openerId")
        self.context, self.loading, self.dialog = None, False, None
        self.typed = False  # something was written in it, so it may ask before it is left
        self.guarded = self.wants_file = False  # no window of macOS to choose a file comes up while it works, and whether a button wanted one
        self.strokes = "", {}  # the address, and what it drew there by number


# The keys that move, confirm or add a slide: the name that Chrome uses, its code, its number and the text it types.
# None of them deletes, and none sends anything in an editor.
KEYS = {**{name: (name, name, number, "") for name, number in (("Tab", 9), ("Escape", 27), ("PageUp", 33), ("PageDown", 34), ("End", 35), ("Home", 36),
                                                               ("ArrowLeft", 37), ("ArrowUp", 38), ("ArrowRight", 39), ("ArrowDown", 40))},
        "Enter": ("Enter", "Enter", 13, "\r"), "M": ("m", "KeyM", 77, "")}
ALLOWED_KEYS = sorted({*KEYS, "Shift+Tab", "Ctrl+M"} - {"M"})
OPEN_DIALOG = "[...document.querySelectorAll('[role=dialog],[role=alertdialog]')].some(d => d.checkVisibility({visibilityProperty: true, opacityProperty: true}))"


class Chrome:
    shared = False  # True for the Chrome that the person uses too

    def __init__(self, port):
        self.port, self.link = port, None
        self.opened = 0.0  # when a page opened another tab
        self.quiet = False  # True: Chrome is never brought to the front, because the person is working in another window
        self.numbers, self.news = itertools.count(1), threading.Condition()
        self.sending = threading.Lock()
        self.answers, self.pages, self.current = {}, {}, None
        self.stuck = set()  # sessions of pages that gave no answer

    # The connection

    def running(self):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=1) as reply:
                return json.load(reply)["webSocketDebuggerUrl"]
        except (OSError, ValueError, KeyError):
            return None

    def connect(self):
        """Connect if needed. False means that Chrome is not running."""
        if self.link:
            return True
        address = self.running()
        if not address:
            return False
        link = MinimalWebSocketClient(address, timeout=3)
        link.connect()
        link.sock.settimeout(None)
        self.answers, self.pages, self.current, self.link = {}, {}, None, link
        threading.Thread(target=self.listen, args=(link,), daemon=True).start()
        self.send("Target.setAutoAttach", autoAttach=True, waitForDebuggerOnStart=False, flatten=True)
        if any(one["type"] == "page" for one in self.send("Target.getTargets")["targetInfos"]):  # Chrome can run without a window
            with self.news:
                self.news.wait_for(lambda: self.tabs(), timeout=3)
        self.pick_visible()
        return True

    def listen(self, link):
        try:
            while True:
                message = json.loads(link.recv_text())
                with self.news:
                    if "id" in message:
                        if message["id"] in self.answers:  # someone is still waiting for it
                            self.answers[message["id"]] = message
                    else:
                        self.note(message["method"], message.get("params", {}), message.get("sessionId"))
                    self.news.notify_all()
        except (OSError, ValueError, AttributeError):
            pass
        with self.news:
            if self.link is link:
                self.link = None
            self.news.notify_all()

    def note(self, event, given, session):
        """Something happened in Chrome. Runs on the listening thread, so it must not wait for an answer."""
        page = self.pages.get(session)
        if event == "Target.attachedToTarget":
            target = given["targetInfo"]
            if target["type"] not in ("page", "iframe") or target["url"].startswith(("devtools:", "chrome-extension:")):
                return
            new = Page(given["sessionId"], target, page)
            self.pages[new.session] = new
            for method, more in (("Page.enable", {}), ("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": False, "flatten": True})):
                self.post(method, more, new.session)
            if self.shared and target["type"] == "page":  # a tab behind another one stands still otherwise: it draws nothing, and many sites wait to be seen
                self.post("Emulation.setFocusEmulationEnabled", {"enabled": True}, new.session)
            now = self.pages.get(self.current)
            if target["type"] == "page" and (now is None or new.opener == now.target):  # a link opened a new tab, so follow it
                self.current = new.session
        elif event == "Target.detachedFromTarget":
            old = self.pages.pop(given["sessionId"], None)
            if old and self.current == old.session:
                tabs = self.tabs()
                self.current = next((p.session for p in tabs if p.target == old.opener), tabs[-1].session if tabs else None)
        elif page and event == "Page.javascriptDialogOpening":
            page.dialog = given
        elif page and event == "Page.javascriptDialogClosed":
            page.dialog = None
        elif page and event == "Page.fileChooserOpened":
            page.wants_file = True
        elif page and event == "Page.windowOpen":
            self.opened = time.time()
        elif page and event == "Page.frameNavigated" and not given["frame"].get("parentId"):
            page.typed = False
            page.context, page.title = None, given["frame"].get("name") or page.title
        elif page and event in ("Page.frameStartedLoading", "Page.frameStoppedLoading") and given["frameId"] == page.target:
            page.loading = event == "Page.frameStartedLoading"

    def post(self, method, given, session=None):
        link, number = self.link, next(self.numbers)
        if not link:
            raise Gone("Chrome was closed.")
        message = {"id": number, "method": method, "params": given}
        if session:
            message["sessionId"] = session
        with self.sending:
            link.send_text(json.dumps(message))
        return number

    def send(self, method, session=None, stop_at_dialog=False, **given):
        """One request and its answer. With stop_at_dialog, a window that the page opened meanwhile counts as an answer."""
        with self.news:
            page, link = self.pages.get(session), self.link
            try:
                number = self.post(method, given, session)
            except OSError:
                raise Gone("Chrome was closed.") from None
            self.answers[number] = None
            try:
                done = self.news.wait_for(lambda: self.answers[number] or self.link is not link or session and session not in self.pages or
                                          stop_at_dialog and page.dialog, timeout=PATIENCE)
                answer = self.answers.pop(number)
            except KeyError:
                raise Gone("Chrome was closed.") from None
        if answer is None:
            if done and stop_at_dialog and page and page.dialog:
                return {}
            if done:
                raise Gone("The page was closed.")
            self.stuck.add(session)
            raise ChromeError("The page does not respond. Open its address once more with open_url.")
        if "error" in answer:
            said = answer["error"].get("message", "")
            raise (Gone if "context" in said or "Session" in said or "destroyed" in said else ChromeError)(said)
        return answer["result"]

    # Tabs

    def tabs(self):
        return [page for page in self.pages.values() if page.parent is None]

    def pick_visible(self):
        """The tab that is in front, which may not be the one used last."""
        for page in self.tabs():
            try:
                if not page.dialog and self.run("document.visibilityState", page) == "visible" and self.run("document.hasFocus()", page):
                    self.current = page.session
                    return
            except ChromeError:
                pass

    def show(self):
        """Bring the page it was working on back to the front."""
        self.pick_visible()
        if not self.quiet:
            self.raise_page()

    @property
    def page(self):
        page = self.pages.get(self.current)
        if page is None:
            raise Gone("No page is open.")
        return page

    # Reading

    def run(self, code, page):
        """Run one of our own scripts in a page, out of reach of the page's scripts."""
        if page.context is None:
            frame = self.send("Page.getFrameTree", page.session)["frameTree"]["frame"]["id"]
            page.context = self.send("Page.createIsolatedWorld", page.session, frameId=frame, worldName=WORLD)["executionContextId"]
        try:
            answer = self.send("Runtime.evaluate", page.session, expression=code, contextId=page.context, returnByValue=True)
        except Gone:
            page.context = None
            raise
        if "exceptionDetails" in answer:
            raise ChromeError(answer["exceptionDetails"].get("exception", {}).get("description", "The page could not be read.")[:200])
        return answer["result"].get("value")

    def look(self):
        for attempt in range(3):
            page = self.page
            if page.dialog:
                return self.look_at_dialog(page)
            try:
                seen = self.run(READ, page)
                break
            except Gone:  # it moved to another page in between
                if attempt == 2:
                    raise
                time.sleep(0.05)
        page.title, seen["busy"] = seen["title"], seen["busy"] or page.loading
        seen["loading"] = page.loading
        for mark in seen["marks"]:
            mark["page"] = page.session
        for frame in [p for p in self.pages.values() if p.parent and self.top(p) is page]:
            try:
                inside = self.run(READ, frame)
            except ChromeError:
                continue
            if inside["marks"] or inside["text"]:
                seen["text"] += f"\n(In a frame) {inside['text'][:1500]}"
                seen["marks"] += [{**mark, "page": frame.session} for mark in inside["marks"]]
        seen["marks"] += [{"role": "browser tab", "label": tab.title[:90] or "Untitled", "value": "", "page": tab.session, "tab": True}
                          for tab in self.tabs() if tab is not page][:8]
        return seen

    @staticmethod
    def look_at_dialog(page):
        """alert(), confirm() and the like stop the page, so they are shown as a screen of their own."""
        kind, said = page.dialog["type"], page.dialog["message"]
        if kind == "beforeunload":
            buttons = [("Leave and discard changes", True), ("Stay on the page", False)]
        else:  # the message is part of the button's name, so that "OK" to a risky question gets asked about
            buttons = [("OK" if kind == "alert" else f"OK: {said[:80]}", True)] + ([] if kind == "alert" else [("Cancel", False)])
        return {"url": page.dialog["url"], "title": "The page shows a message", "text": said, "marks": [
            {"role": "button", "label": label, "value": "", "page": page.session, "accept": accept} for label, accept in buttons]}

    def top(self, page):
        while page.parent:
            page = page.parent
        return page

    # Acting

    def aim(self, mark):
        """The point to press, in the tab's own coordinates."""
        page = self.pages.get(mark["page"])
        if page is None:
            raise Gone("That part of the page has gone.")
        spot = self.run(AIM.replace("INDEX", str(mark["index"])), page)
        if spot.get("gone"):
            raise ChromeError(f"'{mark['label']}' has gone.")
        if spot["covered"]:
            raise ChromeError(f"'{mark['label']}' is behind something else: {spot['covered']}")
        x, y = spot["x"], spot["y"]
        while page.parent:  # a frame from another site counts from its own corner
            owner = self.send("DOM.getFrameOwner", page.parent.session, frameId=page.target)
            corner = self.send("DOM.getBoxModel", page.parent.session, backendNodeId=owner["backendNodeId"])["model"]["content"]
            x, y, page = x + corner[0], y + corner[1], page.parent
        return page, x, y

    def process(self):
        """The number of this Chrome's main process."""
        try:
            told = self.send("SystemInfo.getProcessInfo")["processInfo"]
        except (ChromeError, KeyError):
            return 0
        return next((int(one["id"]) for one in told if one["type"] == "browser"), 0)

    def raise_page(self):
        """Bring the page it is working on to the front, and Chrome with it."""
        self.send("Page.bringToFront", self.page.session)
        if sys.platform == "darwin" and (process := self.process()):  # a Chrome that was started behind stays behind with that alone
            to_front(process)

    def place(self, mark):
        """Where a control is on the whole screen, for showing a cursor there. None for a tab or a dialog."""
        if "accept" in mark or mark.get("tab"):
            return None
        return self.on_screen(*self.aim(mark))

    def on_screen(self, page, x, y):
        left, top, wide, high, inner_wide, inner_high = self.run("[screenX, screenY, outerWidth, outerHeight, innerWidth, innerHeight]", page)
        return left + (wide - inner_wide) / 2 + x, top + high - inner_high + y

    def press(self, mark):
        if "accept" in mark:
            self.send("Page.handleJavaScriptDialog", mark["page"], accept=mark["accept"])
            return
        if mark.get("tab"):
            if not self.quiet:
                self.send("Page.bringToFront", mark["page"])
            self.current = mark["page"]
            return
        page, x, y = self.aim(mark)
        if not page.guarded:
            page.guarded = True
            self.send("Page.setInterceptFileChooserDialog", page.session, enabled=True)
        for kind, buttons in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
            self.send("Input.dispatchMouseEvent", page.session, stop_at_dialog=True, type=kind, x=x, y=y, button="none" if kind == "mouseMoved" else "left",
                      buttons=buttons, clickCount=0 if kind == "mouseMoved" else 1)

    def file_wanted(self):
        """Whether a press just now wanted to open the window for choosing a file."""
        wanted = [page for page in list(self.pages.values()) if page.wants_file]
        for page in wanted:
            page.wants_file = False
        return bool(wanted)

    def let_choose_files(self):
        """After a task the person can choose files in these pages again."""
        for page in list(self.pages.values()):
            if page.guarded:
                page.guarded = False
                try:
                    self.send("Page.setInterceptFileChooserDialog", page.session, enabled=False)
                except ChromeError:
                    pass

    def file_fields(self):
        """Where the page, or a frame in it, takes a file: [(page, number, what it says)]."""
        fields = []
        for page in list(self.pages.values()):
            top = page
            while top.parent:
                top = top.parent
            if top is self.page:
                fields += [(page, n, one) for n, one in enumerate(self.run(TAKES_FILES, page))]
        return fields

    def give_file(self, field, file):
        """Put a file into such a field, as if it had been dropped there. It goes in pieces, because one message to an extension can't be long."""
        page, number, _ = field
        text = base64.b64encode(file.read_bytes()).decode()
        self.run("globalThis.__parts = [], 0", page)
        for start in range(0, len(text), 400_000):
            self.run(f"globalThis.__parts.push('{text[start:start + 400_000]}')", page)
        page.typed = True
        given = GIVE_FILE.replace("INDEX", str(number)).replace("NAME", json.dumps(file.name)).replace("KIND", json.dumps(mimetypes.guess_type(file.name)[0] or "application/octet-stream"))
        if not self.run(given, page):
            raise ChromeError("The field for the file has gone.")

    def type(self, mark, text):
        page = self.pages.get(mark["page"])
        special = mark["role"] == "select" or mark.get("kind") in ("date", "time", "month", "week", "datetime-local", "color", "range")
        page.typed = True
        if not special:
            self.press(mark)
        if mark.get("kind") == "drawn":  # its own field holds only a part of the text, so all of it is chosen with the keys
            self.choose_all(page)
            self.run(PASTE.replace("TEXT", json.dumps(text)), page)
            shows = SHOWS.replace("BEFORE", json.dumps(mark["value"] or "\0")).replace("INDEX", str(mark["index"])).replace("TEXT", json.dumps(text))
            until = time.time() + 0.4
            while not (there := self.run(shows, page)) and time.time() < until:
                time.sleep(0.05)
            if there:
                return
            self.choose_all(page)
            for number, line in enumerate(text.split("\n")):
                if number:
                    self.send("Input.insertText", page.session, stop_at_dialog=True, text="\n")
                    self.keyboard([{"key": "Shift+Home"}])  # over the spaces that the editor put there by itself
                if line:
                    self.send("Input.insertText", page.session, stop_at_dialog=True, text=line)
            mac = sys.platform == "darwin"  # what is left behind the cursor are brackets that the editor closed by itself
            for key, number, held in (("ArrowDown" if mac else "End", 40 if mac else 35, 12 if mac else 10), ("Delete", 46, 0)):
                for kind in ("rawKeyDown", "keyUp"):
                    self.send("Input.dispatchKeyEvent", page.session, stop_at_dialog=True, type=kind, key=key, code=key, windowsVirtualKeyCode=number, modifiers=held)
            return
        done = self.run(SET.replace("INDEX", str(mark["index"])).replace("TEXT", json.dumps(text)), page)
        if isinstance(done, str):
            raise ChromeError(done)
        if not done:
            self.send("Input.insertText", page.session, stop_at_dialog=True, text=text)

    def drawing_area(self, points=()):
        return self.run(AREA.replace("POINTS", json.dumps(list(points))), self.page)

    def drawing(self):
        """What is on the drawing area now, in letters."""
        return sketch(self.picture())

    def step_aside(self, area):
        """Move the pointer off the drawing area. Some sites show the eraser or brush at it, which would count as drawn."""
        wide, high = self.run("[innerWidth, innerHeight]", self.page)
        middle = min(high - 1, max(0, area["top"] + area["height"] / 2)), min(wide - 1, max(0, area["left"] + area["width"] / 2))
        places = [(area["left"] - 8, middle[0]), (middle[1], area["top"] - 8), (area["left"] + area["width"] + 8, middle[0]), (middle[1], area["top"] + area["height"] + 8)]
        x, y = next(((x, y) for x, y in places if 0 <= x < wide and 0 <= y < high), (0, 0))
        self.send("Input.dispatchMouseEvent", self.page.session, stop_at_dialog=True, type="mouseMoved", x=x, y=y, button="none", buttons=0)
        time.sleep(0.15)

    def picture(self):
        area = self.drawing_area()
        self.step_aside(area)
        given = self.send("Page.captureScreenshot", self.page.session, format="png", clip={
            "x": area["left"], "y": area["top"], "width": area["width"], "height": area["height"], "scale": min(1, 512 / area["width"])}, captureBeyondViewport=False)
        return pixels(base64.b64decode(given["data"]))

    def drawn(self):
        """The strokes that it drew on this page, by number, to rub them out or draw them again later."""
        page, address = self.page, self.run("location.origin + location.pathname", self.page)
        if page.strokes[0] != address:
            page.strokes = address, {}
        return page.strokes[1]

    def rub_out(self, numbers, stopped=lambda: None):
        """Follow its own strokes with the eraser that is chosen on the page, a little to each side too."""
        drawn, before, area = self.drawn(), self.picture(), self.drawing_area()
        for shift in (0, 2, -2):
            wide, high = shift * 100 / area["width"], shift * 100 / area["height"]
            self.draw([{**drawn[n], "points": [[min(100, max(0, x + wide)), min(100, max(0, y + high))] for x, y in drawn[n]["points"]]} for n in numbers], stopped)
        time.sleep(0.3)
        left, hit = rubbed_out(before, self.picture(), drawn, numbers)
        for n in set(numbers) - set(left):
            del drawn[n]
        return left, hit

    def erase(self, areas, stopped=lambda: None):
        """Rub over whole areas [left, top, right, bottom], in percent, with the eraser that is chosen on the page. The lines are 4 points apart, closer than an eraser is wide."""
        before, high = self.picture(), self.drawing_area()["height"]
        for shift in (0, 2):
            strokes = []
            for left, top, right, bottom in areas:
                lines = max(1, math.ceil((bottom - top) / 100 * high / 4))
                heights = [min(bottom, top + (bottom - top) * n / lines + shift * 100 / high) for n in range(lines + 1)]
                strokes.append({"points": [[x, y] for n, y in enumerate(heights) for x in ((left, right) if n % 2 == 0 else (right, left))]})
            self.draw(strokes, stopped, 40)
            time.sleep(0.3)
            after = self.picture()
            rest, around = rubbed(before, after, areas)
            if not rest or rest > 0.9:  # done, or it isn't the eraser
                break
        return rest, around

    def draw(self, strokes, stopped=lambda: None, step=6):
        """Move the pointer with the button held down, once for each stroke. The points are in percent of the drawing area."""
        page, area = self.page, self.drawing_area([stroke["points"][0] for stroke in strokes])
        if name := next(filter(None, area["blocked"]), ""):
            raise ChromeError(f"Nothing was drawn: a stroke would begin on '{name}', which is a control over the drawing area. Begin somewhere else, or use press for it.")
        ways = [through([(area["left"] + area["width"] * x / 100, area["top"] + area["height"] * y / 100) for x, y in stroke["points"]], stroke.get("curved"), 1) for stroke in strokes]
        step = max(step, sum(map(len, ways)) / 900)  # Chrome takes one move for each picture it paints
        corners = {(area["left"] + area["width"] * x / 100, area["top"] + area["height"] * y / 100) for stroke in strokes for x, y in stroke["points"]}
        for way in ways:
            way = [point for n, point in enumerate(way) if not n % round(step) or n == len(way) - 1 or tuple(point) in corners]
            stopped()
            moves = [("mouseMoved", way[0], 0), ("mousePressed", way[0], 1), *(("mouseMoved", point, 1) for point in way[1:]), ("mouseReleased", way[-1], 0)]
            for kind, (x, y), held in moves:
                self.send("Input.dispatchMouseEvent", page.session, stop_at_dialog=True, type=kind, x=x, y=y, button="left" if held or kind == "mouseReleased" else "none",
                          buttons=held, clickCount=1 if kind in ("mousePressed", "mouseReleased") else 0)

    def choose_all(self, page):
        for kind in ("rawKeyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", page.session, stop_at_dialog=True, type=kind, key="a", code="KeyA", windowsVirtualKeyCode=65,
                      modifiers=4 if sys.platform == "darwin" else 2, **({"commands": ["selectAll"]} if kind == "rawKeyDown" else {}))

    def secret_field(self):
        """The name of the field that the cursor is in, 'password' for all that is secret, '' in a frame that can't be seen into, and None if it is in none."""
        return self.run("""(() => { let e = document.activeElement; while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
            if (!e || e === document.body) return null;
            if (e.tagName === 'IFRAME') return '';
            if (e.type === 'password' || /cc-|one-time-code/.test(e.autocomplete || '')) return 'password';
            return [e.ariaLabel, e.placeholder, e.name, e.id, ...[...(e.labels || [])].map(l => l.innerText)].filter(Boolean).join(' ') || ' '; })()""", self.page)

    def keyboard(self, items, may_type=None):
        """Keys and text for an editor that draws its own page, such as Google Slides, where there are no fields to type into.
        With may_type, each text is typed letter by letter, because some cells, as in the tables of Desmos, take no text in one piece. It is
        given the name of the field first, since a Tab may have led anywhere."""
        page = self.page
        page.typed = True
        for item in items:
            if self.run(OPEN_DIALOG, page):  # Return could send an invitation there
                raise ChromeError("A window is open on the page. Close it first, with its own button.")
            if "text" in item and may_type:
                if not self.run(TAKES_TEXT, page) or not may_type(self.secret_field()):
                    raise ChromeError("Stopped before typing the rest: the cursor is not in a field that may be written in here. Use press and type instead.")
                for letter in item["text"]:
                    for kind, more in (("keyDown", {"text": letter}), ("keyUp", {})):
                        self.send("Input.dispatchKeyEvent", page.session, stop_at_dialog=True, type=kind, key=letter, windowsVirtualKeyCode=ord(letter) if letter.isdigit() else 0, **more)
            elif "text" in item:
                self.send("Input.insertText", page.session, stop_at_dialog=True, text=item["text"])
            else:
                *held, name = item["key"].split("+")
                key, code, number, text = KEYS[name]
                modifiers = sum({"Ctrl": 2, "Shift": 8}[one] for one in held)
                self.send("Input.dispatchKeyEvent", page.session, stop_at_dialog=True, type="keyDown" if text else "rawKeyDown", key=key, code=code,
                          windowsVirtualKeyCode=number, modifiers=modifiers, **({"text": text} if text else {}))
                self.send("Input.dispatchKeyEvent", page.session, stop_at_dialog=True, type="keyUp", key=key, code=code, windowsVirtualKeyCode=number, modifiers=modifiers)
            time.sleep(0.08)  # the editor redraws after each one

    def enter(self):
        for kind in ("keyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", self.page.session, stop_at_dialog=True, type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13,
                      **({"text": "\r"} if kind == "keyDown" else {}))

    def open(self, url):
        if self.current not in self.pages:  # Chrome on a Mac goes on running after its last window was closed
            self.send("Target.createTarget", url=url, background=self.quiet)
            with self.news:
                self.news.wait_for(lambda: self.current in self.pages, timeout=PATIENCE)
            return
        page = self.page
        if self.quiet and self.may_ask_to_leave(page):
            # "Leave page?" would bring Chrome to the front. So the page stays as it is, and the new one gets a window of its own, as a tab behind another stands still.
            target = self.send("Target.createTarget", url=url, background=True, newWindow=True)["targetId"]
            with self.news:
                self.news.wait_for(lambda: any(one.target == target for one in self.tabs()), timeout=PATIENCE)
                self.current = next((one.session for one in self.tabs() if one.target == target), self.current)
            return
        answer = self.send("Page.navigate", page.session, stop_at_dialog=True, url=url)
        if answer.get("errorText") and answer["errorText"] != "net::ERR_ABORTED":  # aborted means that it became a download
            raise ChromeError(f"{url} could not be opened ({answer['errorText'].removeprefix('net::ERR_').replace('_', ' ').lower()}).")

    def may_ask_to_leave(self, page):
        """A page can only ask that after something was pressed or typed in it."""
        try:
            return bool(self.run("navigator.userActivation?.hasBeenActive", page))
        except ChromeError:
            return False

    def find(self, words):
        """Where words stand on the page: [{word, hits: [{text, shown}]}]. The page moves to the first one."""
        return self.run(FIND.replace("WORDS", json.dumps(words)), self.page)

    def move(self, direction):
        page = self.page
        if direction != "back":
            self.run(MOVE.replace("WHERE", json.dumps(direction)), page)
            return
        history = self.send("Page.getNavigationHistory", page.session)
        if not history["currentIndex"]:
            raise ChromeError("There is no page before this one.")
        self.send("Page.navigateToHistoryEntry", page.session, stop_at_dialog=True, entryId=history["entries"][history["currentIndex"] - 1]["id"])

    def close(self):
        link, self.link = self.link, None
        if link:
            link.close()


class OwnTab(Chrome):
    """A tab in the Chrome that the person uses every day, where they are signed in. Only the tab that it opened itself is ever
    connected to, and the tabs that its own pages open: the others are not listed, read or changed.

    With Mac Agent's extension in that Chrome, nobody is asked again: the person allowed it by adding it. Without it, Chrome allows this
    when it is turned on in chrome://inspect/#remote-debugging, and asks them again for every connection, so after each start of Mac Agent."""
    shared = True
    FILE = Path.home() / "Library/Application Support/Google/Chrome/DevToolsActivePort"

    def __init__(self):
        super().__init__(None)
        self.target = None  # its tab, to come back to when the connection was lost
        self.asking = None  # the connection that waits for the person to click Allow
        self.cancelled = lambda: None  # the person clicked Cancel in Chrome's own notice about the extension
        self.log = lambda line: None

    def running(self):
        """The address, or None if it is not turned on. A PermissionError means that macOS keeps Chrome's files closed. Chrome leaves the file behind when it closes, so the port is tried too."""
        try:
            port, path = self.FILE.read_text().split()[:2]
            socket.create_connection(("127.0.0.1", int(port)), timeout=1).close()
        except PermissionError:
            raise
        except (OSError, ValueError):
            return None
        return f"ws://127.0.0.1:{port}{path}"

    def connect(self):
        """Without the extension a new connection makes Chrome ask the person, so only ask() makes one."""
        return bool(self.link) or self.through_extension()

    def through_extension(self):
        try:
            link = chrome_host.Link()
        except OSError:
            return False
        self.use(link)
        self.log("[chrome] connected through the extension")
        return True

    def use(self, link):
        self.answers, self.pages, self.current, self.link = {}, {}, None, link
        threading.Thread(target=self.listen, args=(link,), daemon=True).start()

    def listen(self, link):
        super().listen(link)
        self.log("[chrome] the connection has ended")

    def note(self, event, given, session):
        super().note(event, given, session)
        if event == "Target.detachedFromTarget" and given.get("reason") == "canceled_by_user":
            threading.Thread(target=self.cancelled, daemon=True).start()

    def process(self):
        return getattr(self.link, "process", 0) or super().process()

    def ask(self, seconds=150):
        """Connect. Chrome shows its question meanwhile. False means that nobody clicked Allow."""
        address = self.running()
        if not address:
            return False
        link = MinimalWebSocketClient(address, timeout=seconds)
        self.asking = link
        try:
            link.connect()
        except OSError as error:
            link.close()
            self.log(f"[chrome] not let in: {error}")
            return False
        finally:
            self.asking = None
        link.sock.settimeout(None)
        self.use(link)
        self.log("[chrome] the person clicked Allow")
        return True

    def listener(self):
        """The number of the process of that Chrome, also before it lets us in. 0 if it can't be found."""
        try:
            port = self.FILE.read_text().split()[0]
            found = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True, timeout=5, check=False).stdout.split()
        except (OSError, IndexError, subprocess.SubprocessError):
            return 0
        return int(found[0]) if found else 0

    def stop_asking(self):
        """Wait no longer for the click, because the person stopped the task."""
        link = self.asking
        if link and link.sock:
            try:
                link.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # it has just ended by itself

    def open(self, url):
        if self.current not in self.pages:
            try:
                self.current = self.target and self.send("Target.attachToTarget", targetId=self.target, flatten=True)["sessionId"]
            except ChromeError:
                self.current = None  # the person closed it
            with self.news:
                self.news.wait_for(lambda: self.current in self.pages, timeout=PATIENCE if self.current else 0)
        # After "Leave page?" Chrome would come to the front, and what was written there would be lost. The address goes straight into the
        # new tab: when an empty one was sent on at once, it often never answered again.
        if self.current not in self.pages or self.current in self.stuck or self.quiet and self.page.typed:
            self.join(self.send("Target.createTarget", url=url, background=self.quiet)["targetId"])
            return
        quiet, self.quiet = self.quiet, False  # no window of its own: it stays among the person's tabs
        try:
            super().open(url)
        finally:
            self.quiet = quiet
        self.target = self.page.target

    def join(self, target):
        """Connect to one more tab, and work there from now on."""
        session = self.send("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        with self.news:
            self.news.wait_for(lambda: session in self.pages, timeout=PATIENCE)
        self.current, self.target = session, target

    def look(self):
        """A link may have opened a new tab. Chrome tells only that this happened, so the tab is looked up by the one that opened it."""
        if self.opened:
            mine = {page.target for page in self.tabs()}
            new = [one["targetId"] for one in self.send("Target.getTargets")["targetInfos"]
                   if one["type"] == "page" and one.get("openerId") in mine and one["targetId"] not in mine]
            if new:
                self.opened = 0.0
                for target in new:
                    self.join(target)
            elif time.time() - self.opened > 3:
                self.opened = 0.0
        return super().look()

    def pick_visible(self):
        """Its own tab, whichever one the person looks at."""
