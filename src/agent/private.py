"""Hides keys, passwords, codes and card numbers in what is read from the screen, before any of it goes to Gemini.

It knows secrets by their shape and by the words next to them, so it can miss one that has neither. Close what is private before a task.
"""
import re

HIDDEN = "[hidden]"

# Written so that each pattern starts at a word that matters. With a wildcard in front, a long document would take minutes.
_NAME = (r"(?:(?:api|access|secret|private|signing|encryption|account)[ _-]?key|secret|token(?!s\b)|"
         r"pass(?:word|wd|code|phrase)|pwd|credential|(?-i:_(?:KEY|PASS|AUTH|PAT|PW)\b))[\w-]{0,30}")
_ENV_LINE = re.compile(r"(?m)^([ \t]*(?:export |set )?([\w.-]{1,100})[ \t]*=[ \t]*)(?!\[hidden)(\S.*)$")
_NAMED = re.compile(rf"""(?i)({_NAME}["']?\s*(?:=>|:=|[:=])\s*)(?!["']?\[hidden)((?:bearer |basic )?(?:"[^"\n]+"|'[^'\n]+'|[^\s"']+))""")
_ON_THE_NEXT_LINE = re.compile(rf"(?i)({_NAME}[ \t]*:?[ \t]*\n[ \t]*)(?=\S*\d)([^\s\[]\S{{7,}})(?=[ \t]*(?:\n|\Z))")
_SAID = re.compile(
    r"(?i)(\b(?:password|passcode|passphrase|pin(?! ?code)|otp|cv[vc]2?|(?:one[- ]time|verification|security|login|sign[- ]in|access|confirmation) (?:code|password))\b"
    r"(?: (?:for|to) [\w .-]{1,40}?)?(?: is:?|:| =)\s*)(?=[^\s]*\d)([^\s\[,]+)")
_CODE_FIRST = re.compile(r"(?i)\b\d{3}[ -]?\d{1,5}(?= is your\b)")
_KNOWN = re.compile(
    r"AIza[\w-]{16,}|\bAQ\.[\w-]{16,}|\bya29\.[\w.-]+|\bGOCSPX-[\w-]+|\b(?:sk|pk|rk|whsec)[-_][\w-]{16,}|\bgh[a-z]_\w{16,}|\bgithub_pat_\w+|\bglpat-[\w-]+|\bhf_\w{16,}|"
    r"\bnpm_\w{16,}|\bxox[a-z]-[\w-]+|\b(?:AKIA|ASIA)[A-Z0-9]{12,}|\beyJ[\w-]{8,}\.[\w-]+(?:\.[\w-]*)?|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)")
_IN_ADDRESS = re.compile(r"(\b[a-z][a-z0-9+.-]{0,20}://[^\s:/@]*:)(?!\[hidden)([^\s/@]+)(?=@)", re.I)
_IN_QUERY = re.compile(r"([?&#](?:[\w-]{0,40}(?:token|secret|password|key|sig|signature|code|auth)))=(?!\[hidden)([^\s&#\"]{6,})", re.I)
_RANDOM = re.compile(r"(?<![\w/+.%=-])[A-Za-z0-9_+/-]{32,}={0,2}(?!\w)")
_CARD = re.compile(r"(?<![\d.,-])[3-6](?:[ -]?\d){12,18}(?![\d-])")
_NAME_ONLY = re.compile(rf"(?i)(?:{_NAME}|\bcv[vc]2?\b|card number|\botp\b)\s*:?\s*$")
PRIVATE_FILE = re.compile(
    r"(?i)(?:^|[\s:/\\●•·*])(?:\.env(?:\.[\w.-]+)?|[\w-]+\.env|\.netrc|\.npmrc|\.pypirc|\.pgpass|id_(?:rsa|dsa|ecdsa|ed25519)|credentials(?:\.\w+)?|secrets?\.\w+|[\w.-]+\.(?:pem|p12|pfx|kdbx|ovpn))(?=$|[\s,)\]])")
_CONTENT = {"textarea", "statictext", "textfield", "cell", "row", "text", "textbox"}


def _env(found):
    return found[1] + HIDDEN if re.search(_NAME, found[2], re.I) else found[0]


def _random(found):
    text = found[0]
    mixed = re.search("[a-z]", text) and re.search("[A-Z]", text) and len(re.findall(r"\d", text)) >= 3
    return HIDDEN if mixed and text.count("/") < 3 else text


def _card(found):
    digits = [int(d) for d in re.sub(r"\D", "", found[0])][::-1]
    total = sum(d if place % 2 == 0 else sum(divmod(2 * d, 10)) for place, d in enumerate(digits))
    return HIDDEN if total % 10 == 0 else found[0]


def mask(text):
    """The text with every secret that can be recognised replaced. Doing it twice changes nothing more."""
    if not text:
        return text
    text = _KNOWN.sub(HIDDEN, text)
    text = _IN_ADDRESS.sub(rf"\1{HIDDEN}", text)
    text = _IN_QUERY.sub(rf"\1={HIDDEN}", text)
    text = _ENV_LINE.sub(_env, text)
    for pattern in (_NAMED, _ON_THE_NEXT_LINE, _SAID):
        text = pattern.sub(rf"\1{HIDDEN}", text)
    return _CARD.sub(_card, _RANDOM.sub(_random, _CODE_FIRST.sub(HIDDEN, text)))


def screen(seen):
    """A screen as the agent may know it. All that comes after works with this copy, so a secret can't reach a log or a saved task either."""
    private = PRIVATE_FILE.search(seen["title"])
    marks, before = [], ""
    for mark in seen["marks"]:
        mark, label, value = dict(mark), mark["label"], mark["value"]
        role = mark["role"].lower().replace(" ", "")
        if private and role in _CONTENT:
            mark["label"], mark["value"] = label if value and label != value else HIDDEN, HIDDEN if value else value
        elif role in _CONTENT and _NAME_ONLY.search(before) and re.fullmatch(r"(?=\S*\d)\S{6,}", value or label):
            mark["label"], mark["value"] = HIDDEN if label == value or not value else mask(label), HIDDEN if value else value
        else:
            mark["label"], mark["value"] = mask(label), HIDDEN if value and value != label and _NAME_ONLY.search(label) else mask(value)
        before = label
        marks.append(mark)
    return {**seen, "title": mask(seen["title"]), "text": HIDDEN if private and seen["text"] else mask(seen["text"]), "marks": marks}
