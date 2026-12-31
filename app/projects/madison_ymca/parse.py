"""Parse GroupEx Pro schedule JSON into normalized session dicts."""

import html
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser

from app.projects.madison_ymca.constants import EASTERN, REGISTRATION_FALLBACK_HOURS

DATE_LABEL_FORMAT = "%A, %B %d, %Y"
TIME_START_RE = re.compile(r"^\s*(\d{1,2}:\d{2}\s*[ap]m)", re.IGNORECASE)
TIME_END_RE = re.compile(
    r"-\s*(\d{1,2}:\d{2}\s*[ap]m)\s*$",
    re.IGNORECASE,
)
START_INFO_RE = re.compile(
    r"(\d{1,2}/\d{1,2}/\d{4})\s+at\s+(\d{1,2}:\d{2}\s*[ap]m)",
    re.IGNORECASE,
)
CANCELED_PREFIX = "CANCELED:"
TAG_RE = re.compile(r"<[^>]+>")


class ScheduleFetchError(Exception):
    """The GroupEx Pro payload could not be used."""


class _AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.anchors.append(dict(attrs))


def clean_text(value):
    text = html.unescape(value or "").replace("\xa0", " ")
    text = TAG_RE.sub(" ", text)
    return " ".join(text.split())


def normalize_class_name(value):
    name = clean_text(value)
    if name.upper().startswith(CANCELED_PREFIX):
        name = name[len(CANCELED_PREFIX) :].strip()
    return name


def parse_date_label(label):
    try:
        return datetime.strptime(clean_text(label), DATE_LABEL_FORMAT).date()
    except ValueError as exc:
        raise ScheduleFetchError(f"Unrecognized date label: {label}") from exc


def date_label_for(day):
    return f"{day.strftime('%A, %B')} {day.day}, {day.year}"


def parse_clock(day, clock_text):
    match = TIME_START_RE.match(clock_text or "")
    if not match:
        match = re.match(r"^\s*(\d{1,2}:\d{2}\s*[ap]m)", clock_text or "", re.IGNORECASE)
    if not match:
        return None
    clock = match.group(1).upper().replace(" ", "")
    try:
        parsed = datetime.strptime(clock, "%I:%M%p")
    except ValueError:
        return None
    return datetime(
        day.year, day.month, day.day, parsed.hour, parsed.minute, tzinfo=EASTERN
    )


def parse_end_clock(day, time_raw, starts_at=None):
    match = TIME_END_RE.search(time_raw or "")
    if not match:
        return None
    ends_at = parse_clock(day, match.group(1))
    if ends_at is None:
        return None
    if starts_at is not None and ends_at <= starts_at:
        ends_at = ends_at + timedelta(days=1)
    return ends_at


def parse_start_info(value):
    match = START_INFO_RE.search(value or "")
    if not match:
        return None
    try:
        day = datetime.strptime(match.group(1), "%m/%d/%Y").date()
    except ValueError:
        return None
    return parse_clock(day, match.group(2))


def _anchors(html_blob):
    parser = _AnchorParser()
    parser.feed(html_blob or "")
    return parser.anchors


def _attr(anchor, *names):
    for name in names:
        if name in anchor and anchor[name] not in (None, ""):
            return anchor[name]
        lower = name.lower()
        if lower in anchor and anchor[lower] not in (None, ""):
            return anchor[lower]
    return None


def parse_row(row):
    if not isinstance(row, (list, tuple)) or len(row) < 10:
        raise ScheduleFetchError("Schedule row is missing expected fields.")

    date_label = clean_text(row[0])
    session_date = parse_date_label(date_label)
    time_raw = clean_text(row[1])
    raw_name = clean_text(row[2])
    canceled = raw_name.upper().startswith(CANCELED_PREFIX)
    name = normalize_class_name(raw_name)
    if not name:
        raise ScheduleFetchError("Schedule row is missing a class name.")

    anchors = _anchors(row[9] if len(row) > 9 else "")
    desc = next((item for item in anchors if _attr(item, "class") == "descGXP"), {})
    signup = next((item for item in anchors if _attr(item, "class") == "signUpGXP"), {})
    class_id = _attr(desc, "alt") or _attr(signup, "alt")
    unique_id = _attr(signup, "data-uniqueId", "data-uniqueid") or _attr(
        desc, "data-uniqueId", "data-uniqueid"
    )
    if not unique_id:
        unique_id = f"{class_id or name}-{session_date.isoformat()}-{time_raw}"

    starts_at = parse_clock(session_date, time_raw)
    registration_not_yet = (_attr(signup, "data-info") or "") == "notYet"
    registration_opens_at = parse_start_info(_attr(signup, "start-info"))
    if registration_opens_at is None and starts_at is not None and signup:
        registration_opens_at = starts_at - timedelta(hours=REGISTRATION_FALLBACK_HOURS)

    duration = row[7]
    try:
        duration_min = int(duration) if duration not in (None, "") else None
    except (TypeError, ValueError):
        duration_min = None

    signup_url = _attr(signup, "href")
    if signup_url and signup_url.startswith("javascript:"):
        signup_url = None

    return {
        "unique_id": str(unique_id),
        "class_id": str(class_id) if class_id else None,
        "name": name,
        "name_normalized": name.casefold(),
        "canceled": canceled,
        "session_date": session_date,
        "date_label": date_label,
        "time_raw": time_raw,
        "starts_at": starts_at,
        "duration_min": duration_min,
        "studio": clean_text(row[4]) or None,
        "category": clean_text(row[5]) or None,
        "instructor": clean_text(row[6]) or None,
        "location": clean_text(row[8]) or None,
        "signup_url": signup_url,
        "registration_opens_at": registration_opens_at,
        "registration_not_yet": bool(signup) and registration_not_yet and not canceled,
    }


def parse_schedule(payload, start_date, days=14):
    if not isinstance(payload, dict):
        raise ScheduleFetchError("Schedule response was not a JSON object.")
    rows = payload.get("aaData")
    if not isinstance(rows, list):
        raise ScheduleFetchError("Schedule response did not include aaData.")

    target_dates = {start_date + timedelta(days=offset) for offset in range(days)}
    sessions = []
    seen = set()
    for row in rows:
        parsed = parse_row(row)
        if parsed["session_date"] not in target_dates:
            continue
        if parsed["unique_id"] in seen:
            continue
        seen.add(parsed["unique_id"])
        sessions.append(parsed)

    sessions.sort(
        key=lambda item: (
            item["session_date"],
            item["starts_at"] or datetime.min.replace(tzinfo=EASTERN),
            item["name"],
            item["unique_id"],
        )
    )
    return sessions
