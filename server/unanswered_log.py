"""Separate daily log for consented questions with a proven answer or evidence gap."""
import json
import os
import re
from datetime import datetime, timedelta

MAX_LENGTH = 200
_EMAIL = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d ().-]{6,}\d(?!\w)")
_IDENTIFYING = re.compile(
    r"\b(?:my name is|i am called|call me|my (?:address|email|phone|number|account|id)|"
    r"i live (?:at|in)|i(?:'m| am) (?:from|named)|my child(?:'s)? name|"
    r"i (?:study|work) at|(?:home|postal|street) address)\b|"
    r"(?:제\s*이름|이름은|제\s*주소|전화번호|연락처|주민\s*등록|계정|사는\s*곳|제가\s*살|"
    r"(?:에서|에)\s*(?:온|살고|살아|일하는)|(?:학교|대학교|회사)에\s*다니)", re.I)
_PERSON_TOKEN = re.compile(r"(?:\b[A-Z][a-z]+\s+[A-Z][a-z]+\b|[가-힣]{2,4}\s*(?:씨|님)(?:\s|$|[,.?!]))")
_NON_INITIAL_PROPER_NAME = re.compile(r"(?<![.!?])\s+[A-Z][a-z]{2,}\b")
_KOREAN_NAME_CANDIDATE = re.compile(
    r"(?:^|\s)(?:김|이|박|최|정|강|조|윤|장|임|한|오|서|신|권|황|안|송|유|홍)"
    r"[가-힣]{2}(?=(?:님|씨|입니다|이에요|이라고|이라고요|이요|입니다만|은|는|이가|이|가|을|를|의|에게|께|께서)?(?:$|[\s,.!?]))")
_URL_OR_HANDLE = re.compile(r"https?://|www\.|@|(?:\\[a-z]+)|[/\\]")


def enabled():
    return os.getenv("LIVE_UNANSWERED_TEXT", "").strip().lower() == "on"


def clean(raw):
    text = " ".join(raw.split())
    text = _PHONE.sub("[removed]", _EMAIL.sub("[removed]", text))
    # Discard plausible names as well as obvious self-identification. This intentionally rejects
    # some legitimate questions (e.g. English proper names of artworks).
    if any(pattern.search(text) for pattern in (_IDENTIFYING, _PERSON_TOKEN,
                                                _NON_INITIAL_PROPER_NAME, _KOREAN_NAME_CANDIDATE,
                                                _URL_OR_HANDLE)):
        return ""
    return re.sub(r"\d", "#", text)[:MAX_LENGTH].strip()


def purge(folder, now):
    cutoff = (datetime.fromtimestamp(now) - timedelta(days=14)).date().strftime("%Y%m%d")
    for path in folder.glob("unanswered-*.jsonl"):
        day = path.stem.removeprefix("unanswered-")
        if len(day) == 8 and day.isdigit() and day <= cutoff:
            path.unlink(missing_ok=True)


def append(folder, data, now):
    day = datetime.fromtimestamp(now).strftime("%Y%m%d")
    path = folder / f"unanswered-{day}.jsonl"
    folder.mkdir(parents=True, exist_ok=True)
    purge(folder, now)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({**data, "day": day}, ensure_ascii=False) + "\n")
