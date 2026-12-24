"""Second look: compares what you are writing with the other windows you have open, and tells you when they disagree.

This file finds the facts and compares them, without a model and without touching the screen. It knows dates, times, amounts, counts and
codes such as flight numbers, and it only speaks up when both sides are about the same thing. What it can't judge it hands on as unclear.
"""
import datetime
import re
from dataclasses import dataclass, field

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
NUMBERS = {word: n for n, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
MONTH = "|".join(f"{m}|{m[:3]}" for m in MONTHS) + "|sept"
DAY = "|".join(DAYS)
CURRENCY = {"$": "$", "usd": "$", "dollars": "$", "€": "€", "eur": "€", "euros": "€", "£": "£", "gbp": "£", "pounds": "£", "₹": "₹", "rs": "₹", "inr": "₹", "rupees": "₹"}
UNITS = "|".join(map(re.escape, sorted(CURRENCY, key=len, reverse=True)))

FACTS = {
    "day": [re.compile(rf"(?:(?P<name>{DAY}),? (?:the )?)?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{MONTH})\b\.?(?:,? (?P<y>20\d\d))?", re.I),
            re.compile(rf"(?:(?P<name>{DAY}),? )?\b(?P<m>{MONTH})\.? (?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)(?:,? (?P<y>20\d\d))?", re.I),
            re.compile(r"(?P<y>20\d\d)-(?P<m>\d\d)-(?P<d>\d\d)"),
            re.compile(rf"\b(?P<name>{DAY})\b(?!s)", re.I),
            re.compile(r"\b(?P<near>today|tonight|tomorrow)\b", re.I)],
    "time": [re.compile(r"\b(?P<h>\d{1,2})(?:[:.](?P<n>\d\d))?\s?(?P<half>am|pm|a\.m\.|p\.m\.)(?!\w)", re.I),
             re.compile(r"\b(?P<h>[01]?\d|2[0-3]):(?P<n>[0-5]\d)\b"),
             re.compile(r"\bat (?P<h>\d{1,2}|" + "|".join(list(NUMBERS)[1:]) + r")\b(?! ?(?:[%$€£₹/]|\w+ (?:each|per)))(?! (?:people|guests|" + MONTH + r")\b)(?![.,:]\d)", re.I),
             re.compile(r"\bhalf past (?P<past>" + "|".join(list(NUMBERS)[1:]) + r")\b", re.I),
             re.compile(r"\b(?P<word>noon|midnight)\b", re.I)],
    "amount": [re.compile(rf"(?P<unit>{UNITS})\.?\s?(?P<n>\d[\d,]*(?:\.\d+)?)(?P<k>k\b)?", re.I),
               re.compile(rf"\b(?P<n>\d[\d,]*(?:\.\d+)?)(?P<k>k)?\s?(?P<unit>{UNITS})(?!\w)", re.I)],
    "code": [re.compile(r"\b(?P<letters>[A-Z]{2,3})[ -]?(?P<digits>\d{3,5})\b")],
    "count": [re.compile(r"(?<![\d,.])\b(?P<n>\d{1,3}(?:,\d{3})+|\d{1,6}|" + "|".join(list(NUMBERS)[2:]) + r") (?P<noun>[a-z]{4,})\b", re.I)],
}
NOT_COUNTED = {"minutes", "minute", "hours", "hour", "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december", "more", "other", "times",
               "rupees", "dollars", "euros", "pounds", "percent", "kilometres", "miles"}

# Words that say nothing about what a sentence is about
EMPTY = set("""the and for with you your our are was were will would could can may might have has had this that these those them they there here then than from into about
but not all any some its it's i'm i'll i've we'll we're let let's please thanks thank hello dear best regards see look looking forward know just also only very much
next last week month year day date time today tomorrow tonight morning afternoon evening late early don't doesn't forget remind reminder sure still back get got take
comes come say said says send sent need needs want make made look what when where who how why which because before after until during per each every off out over under
please confirm understand home leave leaves again book booked paid pay cost costs""".split())

CHANGES = re.compile(r"\b(instead|move (?:it|the|this|that|our|to)|moved|reschedul\w+|postpon\w+|change\w*|rather than|no longer|used to|not on|not at|another|other|cheaper|quoted|return|or)\b|\?", re.I)
ATTACHED = re.compile(r"\b(?:(?:i've|i have|i) (?:also )?attach(?:ed)?|(?:is|are) attached|attached (?:is|are|you'll|please|the|to this)|see (?:the )?attach(?:ed|ment)|please find (?:the )?attached)", re.I)
FILE = re.compile(r"\S\.(?:pdf|docx?|xlsx?|pptx?|png|jpe?g|heic|zip|csv|txt|pages|numbers|key|mov|mp4)\b", re.I)


# A sentence that adds up, or says what the writer does around an event, can rightly differ from the line about the event itself.
SUMS = re.compile(r"\b(together|altogether|in total|in all|both|sum|half|share|left over|have [^ ]+ left|works? out|per|each|only)\b", re.I)
OWN_PLANS = re.compile(r"\b(?:i|we|you)(?:'ll|'m|'re|’ll|’m|’re)?(?: \w+){0,3}? (?:leav\w+|arriv\w+|com(?:e|ing)|driv\w+|get\w*|repl(?:y|ied|ying)|pay\w*|land\w*|there|home|early)\b", re.I)
PAST = re.compile(r"\b(last|previous|earlier|usual\w*|ago)\b", re.I)
NEWER = re.compile(r"\b(moved?|postponed|rescheduled|changed?|now|instead|new (?:date|time|price|total))\b", re.I)
ZONE = re.compile(r"\b(?:[A-Z][a-z]+ time|GMT|UTC|CET|IST|[ECMP]S?T)\b|\bfor us in\b")
DEADLINE = re.compile(r"\b(by|until|till|due|latest|deadline|valid)\b", re.I)  # anything earlier is fine
CLAUSE = re.compile(r"[;:]\s|\s[–—]\s|\b(?:before|after|until|so that|so|but|while|when)\b", re.I)
IN_LISTS = re.compile(CLAUSE.pattern + r"|,\s(?!20\d\d)", re.I)  # "Departs 06:45, arrives 09:30"


@dataclass
class Fact:
    kind: str
    said: str  # exactly as written
    values: list  # every meaning it can have
    context: str = ""  # the sentence or line that it is in
    about: dict = field(default_factory=dict)  # the words that say what it is about, and how close they are
    clause: set = field(default_factory=set)  # those in the same part of the sentence
    part: str = ""  # that part of the sentence


@dataclass
class Conflict:
    kind: str
    yours: str  # the sentence in the draft
    theirs: str  # the line in the other window
    window: str
    your_value: str = ""
    their_value: str = ""
    sure: bool = True


def meaning(kind, found, today):
    """What a match can mean. A list, because "3" can be 3 am or 3 pm."""
    given = {key: value.lower() for key, value in found.groupdict().items() if value}
    if kind == "day":
        name = DAYS.index(given["name"]) if "name" in given else None
        if near := given.get("near"):
            date = today + datetime.timedelta(days=near == "tomorrow")
            return [(date, date.weekday())]
        if "d" not in given:
            return [(None, name)]
        month = int(given["m"]) if given["m"].isdigit() else next(n for n, m in enumerate(MONTHS, 1) if m.startswith(given["m"][:3]))
        try:
            date = datetime.date(int(given.get("y", today.year)), month, int(given["d"]))
            if "y" not in given and date < today - datetime.timedelta(days=60):
                date = date.replace(year=date.year + 1)  # in December, "14 January" is the coming one
        except ValueError:
            return []
        return [(date, name)]
    if kind == "time":
        if "word" in given:
            return [12 * 60 if given["word"] == "noon" else 0]
        hour, minute = given.get("h") or given["past"], int(given.get("n", 30 if "past" in given else 0))
        hour = NUMBERS[hour] if hour in NUMBERS else int(hour)
        if hour > 23:
            return []
        if "half" in given:
            return [hour % 12 * 60 + minute + (720 if given["half"][0] == "p" else 0)]
        return [hour * 60 + minute] + ([hour % 12 * 60 + 720 + minute] if 0 < hour < 12 and (len(given.get("h", "1")) == 1 or "past" in given) else [])
    if kind == "amount":
        number = given["n"].replace(",", "")
        return [(CURRENCY[given["unit"]], float(number) * (1000 if "k" in given else 1))]
    if kind == "code":
        return [(given["letters"], given["digits"])]
    noun = given["noun"]
    if noun in NOT_COUNTED or noun in DAYS or noun in EMPTY:
        return []
    return [(noun.rstrip("s"), NUMBERS[given["n"]] if given["n"] in NUMBERS else int(given["n"].replace(",", "")))]


def agree(kind, mine, theirs):
    """True or False, or None when the two can't be compared, such as dollars with euros."""
    if kind == "day":
        for date, name in mine:
            for other, other_name in theirs:
                if date and other:
                    same = date == other
                else:
                    a, b = date.weekday() if date else name, other.weekday() if other else other_name
                    same = a == b
                if same:
                    return True
        return False
    if kind == "time":
        return bool(set(mine) & set(theirs))
    pairs = [(a[1], b[1]) for a in mine for b in theirs if a[0] == b[0]]
    return None if not pairs else any(a == b for a, b in pairs)


def one_slip(mine, theirs):
    """Whether two numbers differ the way typing goes wrong: one digit, or two digits swapped."""
    a, b = str(mine), str(theirs)
    wrong = [n for n in range(len(a)) if a[n] != b[n]] if len(a) == len(b) and len(a) > 1 else []
    return len(wrong) == 1 or len(wrong) == 2 and wrong[1] == wrong[0] + 1 and a[wrong[0]] == b[wrong[1]] and a[wrong[1]] == b[wrong[0]]


def looks_like_a_slip(kind, mine, theirs):
    """People often write another number on purpose: a share, a second trip, the day before. A slip leaves a value that is almost the same."""
    if kind == "day":
        for date, _ in mine:
            for other, _ in theirs:
                if date and other and (date.day == other.day or date.month == other.month and abs((date - other).days) in (7, 10)):
                    return True  # the wrong month, a week off, or the wrong first digit
        return False
    if kind == "time":
        return any(a != b and (a % 60 == b % 60 and abs(a - b) == 60 or a // 60 == b // 60 and abs(a - b) >= 20 and one_slip(f"{a % 60:02}", f"{b % 60:02}")) for a in mine for b in theirs)
    if kind == "amount":
        return any(a[0] == b[0] and one_slip(round(a[1] * 100), round(b[1] * 100)) and (a[1] >= 100 or sorted(str(a[1])) == sorted(str(b[1]))) for a in mine for b in theirs)
    return any(a[0] == b[0] and one_slip(a[1], b[1]) for a in mine for b in theirs)


def about(text):
    """The words that say what a text is about."""
    words = re.findall(r"[^\W\d_][\w'’]{2,}", text)
    skip = EMPTY | set(DAYS) | set(MONTHS) | {m[:3] for m in MONTHS} | set(NUMBERS) | {"noon", "midnight", "half", "past"}
    return {re.sub(r"(?:ing|es|s|ed)$", "", w.lower()) if len(w) > 4 else w.lower() for w in words if w.lower().replace("’", "'") not in skip}


def facts(text, today, clauses=CLAUSE):
    """The facts in one sentence or line."""
    found, taken = [], []
    for kind, patterns in FACTS.items():
        for pattern in patterns:
            for match in pattern.finditer(text):
                if any(match.start() < end and start < match.end() for start, end in taken):
                    continue
                values = meaning(kind, match, today)
                if values:
                    taken.append(match.span())
                    start = max((cut.end() for cut in clauses.finditer(text, 0, match.start())), default=0)
                    end = next((cut.start() for cut in clauses.finditer(text, match.end())), len(text))
                    part = about(text[start:end]) or about(text[:end])  # "Total due: $5" says what it is before the colon
                    if kind == "count":
                        part = part - about(match["noun"])  # that both count members says nothing about which members
                    found.append(Fact(kind, match[0].strip(), values, text.strip(), clause=part, part=text[start:end]))
    return found


def sentences(text):
    return [part.strip() for line in text.splitlines() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if part.strip()]


def of_window(text, today):
    """The facts in a window. A line also counts as being about what stands right above it, as in a list, though less so."""
    lines, found, day = [line.strip() for line in text.splitlines() if line.strip()], [], None
    topics = [about(line) for line in lines]
    title = topics[0] if topics else set()
    for number, line in enumerate(lines):
        here = facts(line, today, IN_LISTS)
        heading = len(here) == 1 and here[0].kind == "day" and here[0].said == line.strip(" ,:")
        if heading:
            before = [number - 1] if day is None else []  # the line above belongs to the day above
            day = here[0]  # what follows is on this day, as in a calendar
            near = [w for n in (*before, number + 1, number + 2) if 0 <= n < len(lines) for w in topics[n]]
            day.about = dict.fromkeys(near, 0.5)
            found.append(day)
            continue
        for fact in here:
            if number and not topics[number]:  # "Date: 5 May" is about what the window and the line above are about
                fact.about = dict.fromkeys(title | topics[number - 1], 1.0)
                found.append(fact)
                continue
            fact.about = {**{w: 0.5 for near in (number - 1, number + 1) if 0 <= near < len(lines) for w in topics[near]}, **{w: 1.0 for w in topics[number]}}
            if NEWER.search(line):  # what was said earlier about the same thing no longer holds
                found = [f for f in found if f.kind != fact.kind or not f.clause & topics[number]]
            found.append(fact)
        if day and here and not any(f.kind == "day" for f in here):
            found.append(Fact("day", day.said, day.values, line, {w: 1.0 for w in topics[number]}, topics[number]))
    return found


def compare(draft, windows, today=None, around=""):
    """What the draft says that the other windows contradict. Those with sure=False need someone who understands the text.
    around is the rest of the window that the draft is in, where an attachment would show."""
    today = today or datetime.date.today()
    found = []
    words = {window: about(text) for window, text in windows.items()}
    others = [(window, fact) for window, text in windows.items() for fact in of_window(text, today)]
    for sentence in sentences(draft):
        mine, topic = facts(sentence, today), about(sentence)
        for fact in mine:  # a weekday that the date is not on
            for date, name in fact.values if fact.kind == "day" else ():
                if date and name is not None and date.weekday() != name:
                    said = f"{date.day} {MONTHS[date.month - 1].title()} {date.year} is a {DAYS[date.weekday()].title()}"
                    found.append(Conflict("day", sentence, said, "the calendar", fact.said, said))
        if CHANGES.search(sentence):
            continue  # it proposes something new, so of course it differs
        for kind in dict.fromkeys(fact.kind for fact in mine):
            own = [fact for fact in mine if fact.kind == kind]
            rated = []
            for window, fact in others:
                if fact.kind == kind and (same := [agree(kind, f.values, fact.values) for f in own]) and any(s is not None for s in same):
                    link = sum(fact.about.get(word, 0) for word in topic - (about(fact.said) if kind == "count" else set())) + (kind == "count")
                    rated.append((link, any(same), window, fact))
            if not rated:
                continue
            best = max(link for link, *_ in rated)
            if best < 1 or any(same for link, same, *_ in rated if link >= min(best, 2)):
                continue
            clause = set().union(*(fact.clause for fact in own))
            # Best is the line that is about nothing but what the draft talks about, such as "Departs 06:45" for "the flight departs at 7:45".
            exact = lambda fact: bool(fact.clause) and fact.clause <= clause
            link, _, window, other = max(rated, key=lambda r: (r[0] >= 1 and exact(r[3]), r[0], len(clause & r[3].clause)))
            agrees_elsewhere = any(same for link, same, *_ in rated if link >= 1)
            part = " ".join(fact.part for fact in own)
            close = len(clause & set(other.about)) >= 2 or exact(other) and len(topic & words[window]) >= 2
            excused = (PAST.search(part) or kind in ("amount", "count") and SUMS.search(part) and not SUMS.search(other.context)
                       or kind in ("day", "time") and OWN_PLANS.search(part) or kind == "day" and DEADLINE.search(other.context) and not DEADLINE.search(sentence)
                       or kind == "time" and ZONE.search(other.context))
            if not any(c.yours == sentence and c.theirs == other.context for c in found):
                found.append(Conflict(kind, sentence, other.context, window, own[0].said, other.said, sure=bool(link >= 1 and close and looks_like_a_slip(kind, own[0].values, other.values) and not excused and not agrees_elsewhere)))
    if ATTACHED.search(draft) and not FILE.search(f"{draft}\n{around}"):
        found.append(Conflict("attachment", next(s for s in sentences(draft) if ATTACHED.search(s)), "Nothing is attached", "your draft"))
    return found
