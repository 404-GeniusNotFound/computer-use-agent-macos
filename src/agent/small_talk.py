"""Answers a greeting, a thank you or "what time is it?" at once. Gemini needs two to three seconds for the same.

Only whole sentences that are nothing else are answered here. "Hi, open Notes" goes to Gemini.
"""
import re
import time

HELP = "What can I do for you?"
GREETING = r"(?:hi+|hello|hey+|hiya|namaste|good (?:morning|afternoon|evening))(?: (?:there|again|gemini|mac agent|agent|mac|buddy))?"
END = r"(?: (?:today|now|right now|please|gemini|mac agent|agent|buddy))?"
# Each pattern must match all that was said, after a greeting in front of it is taken off
REPLIES = [
    (r"how are you(?: doing)?|how is it going|hows it going|whats up|how do you do", f"I'm doing well, thank you. {HELP}"),
    (r"(?:thanks?|thank you)(?: you)?(?: (?:so|very) much| a lot)?(?: that is all| thats all)?|that is all|thats all", "You're welcome."),
    (r"bye(?: bye)?|goodbye|see you(?: later)?", "Bye!"),
    (r"good night", "Good night!"),
    (r"can you hear me|do you hear me|are you there|are you listening", "Yes, I'm here."),
    (r"who are you|what are you|whats your name|what is your name", "I'm Mac Agent. I do things on this Mac for you, with Gemini."),
    (r"what can you do|what do you do|how can you help(?: me)?", "I can use your apps and websites for you: find something out, fill in a form, write a note or work something out. Just tell me what you need."),
    (r"nice|great|cool|perfect|awesome|good job|well done|very good", "Glad to help."),
]


def reply(text, now=None):
    """What to say, or '' when this needs more than small talk."""
    said = " ".join(re.findall(r"[a-z]+", text.lower().replace("'", "").replace("\u2019", "")))
    greeting = re.match(rf"{GREETING}(?= |$)", said)
    rest = said[greeting.end():].strip() if greeting else said
    if re.search(r"\d", text):
        return ""
    if greeting and not rest:
        part = re.search(r"good (morning|afternoon|evening)", greeting[0])
        return f"{'Good ' + part[1] if part else 'Hi'}! {HELP}"
    for pattern, answer in REPLIES:
        if re.fullmatch(rf"(?:{pattern}){END}", rest):
            return f"Hi! {answer}" if greeting else answer
    now = now or time.localtime()
    if re.fullmatch(rf"(?:whats|what is) the time{END}|what time is it{END}", rest):
        return f"It's {now.tm_hour % 12 or 12}:{now.tm_min:02d} {'AM' if now.tm_hour < 12 else 'PM'}."
    if re.fullmatch(rf"(?:whats|what is) (?:the date|todays date|the date today)|what day is (?:it|today){END}", rest):
        return f"It's {time.strftime('%A', now)}, {now.tm_mday} {time.strftime('%B %Y', now)}."
    return ""
