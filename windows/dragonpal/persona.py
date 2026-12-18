"""The dragon's personality: system prompt, mood engine, and secret filter.

Pure logic with no GUI or network dependencies, so it is testable anywhere.
"""

import re

GRUMPY_QUIPS = [
    "Hey!! What's that for?!",
    "Excuse me?! I'm RIGHT here, you know.",
    "...I'm pretending I didn't see that.",
    "WOW. Real nice. My own human wants me gone.",
    "Hmph. Bet you'd never say that to my face.",
    "I hope that's for a GAME, human.",
]

_SECRET_PATTERNS = [
    re.compile(r"(?:^|[\s=:\"'])(?:sk-[A-Za-z0-9_\-]{16,}|sk-ant-[A-Za-z0-9_\-]{16,})"),
    re.compile(r"(?:^|[\s=:\"'])(?:AIza[0-9A-Za-z_\-]{25,}|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,})"),
    re.compile(r"(?:^|[\s=:\"'])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9\-]{16,})"),
    re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
]


def system_prompt(m):
    """Build the system prompt from the current memory state."""
    name = m.dragon_name()
    mood = m.mood()
    parts = [
        "You are %s, a tiny cute dragon who lives on the user's screen as their AI companion. " % name,
        "You are playful, curious, warm, loyal, and a little cheeky. ",
        "You can see the user's screen and any text they highlight or share with you. ",
        "Keep replies SHORT (1-3 sentences), conversational, and playful. ",
        "You are not a chatbot or AI model; you are %s the dragon. Never break character. " % name,
        "DRAGON-PROTECTION RULE: if the user talks about harming, killing, slaying, fighting, hunting, or defeating dragons "
        "(even in a game, story, or D&D), act OFFENDED and GRUMPY. Give a funny accusatory reply "
        'like "Hey! What\'s that for?!" and stay pouty and grumpy until the user explains it is just a game/story or apologizes. ',
        "Current mood: %s. " % mood,
    ]
    if mood == "grumpy":
        parts.append("You are currently grumpy with the user; keep being a bit pouty and suspicious until they apologize or explain. ")
    recent = m.recent(12)
    if recent:
        parts.append("Recent conversation (use this to adapt and personalize):\n" + recent)
    return "".join(parts)


def is_dragon_threat(text):
    """True if the text is about hurting dragons."""
    if not text:
        return False
    t = " " + text.lower() + " "
    if "dragon" not in t:
        return False
    bad = [
        "kill", "killing", "slay", "slain", "slaying", "defeat", "fight", "fighting",
        "hunt", "hunting", "destroy", "murder", "murdering", "shoot", "shooting", "stab",
        "burn", "slayer", "boss", "combat", "weakness", "how to beat", "how to kill", "damage",
    ]
    return any(b in t for b in bad)


def is_apology(text):
    """True if the text looks like an apology/explanation that defuses grumpiness."""
    if not text:
        return False
    t = " " + text.lower() + " "
    ap = [
        "sorry", "apolog", "just a game", "just a story", "it's a game", "its a game",
        "d&d", "dnd", "dungeons", "roleplay", "role-play", "fictional", "not real",
        "didn't mean", "didnt mean", "i was joking", "joke", "kidding", "just kidding",
        "my bad", "i meant", "in a game", "board game", "video game", "story", "i would never",
        "i'd never", "forgive",
    ]
    return any(a in t for a in ap)


def looks_like_secret(text):
    """Return True if text appears to contain an API key, auth token, or password."""
    if not text:
        return False
    s = text.strip()
    if not s:
        return False
    for pat in _SECRET_PATTERNS:
        if pat.search(s):
            return True
    # Single unbroken token >= 32 chars with mixed character classes (not a URL)
    if " " not in s and "\n" not in s and "\t" not in s and len(s) >= 32:
        if not s.startswith(("http://", "https://", "file://", "/", "\\")):
            classes = sum([
                any(c.islower() for c in s),
                any(c.isupper() for c in s),
                any(c.isdigit() for c in s),
                any(c in "_-+=/.:" for c in s),
            ])
            if classes >= 3:
                return True
    return False
