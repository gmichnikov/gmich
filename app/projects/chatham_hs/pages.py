"""Queries and filters for the public Chatham HS schedule page."""

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.projects.chatham_hs.models import ChathamHsEvent, ChathamHsFetchRun, ChathamHsTeam

EASTERN = ZoneInfo("America/New_York")
WHEN_CHOICES = ("future", "all", "past")
TEAM_CHOICES = ("all", "boys", "girls")
OPPONENT_SUFFIX_RE = re.compile(r"\s+(High School|School)$", re.IGNORECASE)
SPORT_EMOJI = {
    "Basketball": "🏀",
    "Baseball": "⚾",
    "Softball": "🥎",
    "Soccer": "⚽",
    "Football": "🏈",
    "Lacrosse": "🥍",
    "Volleyball": "🏐",
    "Tennis": "🎾",
    "Golf": "⛳",
    "Ice Hockey": "🏒",
    "Field Hockey": "🏑",
    "Wrestling": "🤼",
    "Swimming": "🏊",
    "Bowling": "🎳",
}


def eastern_today(now=None):
    current = now or datetime.now(EASTERN)
    if current.tzinfo is None:
        current = current.replace(tzinfo=EASTERN)
    return current.astimezone(EASTERN).date()


def normalize_when(value):
    wanted = (value or "future").strip().lower()
    return wanted if wanted in WHEN_CHOICES else "future"


def normalize_team(value):
    wanted = (value or "all").strip().lower()
    return wanted if wanted in TEAM_CHOICES else "all"


def short_opponent(name):
    text = (name or "").strip()
    if not text:
        return "TBA"
    shortened = OPPONENT_SUFFIX_RE.sub("", text).strip()
    return shortened or text


def sport_emoji(sport):
    return SPORT_EMOJI.get(sport or "", "")


def team_label(team):
    emoji = sport_emoji(team.sport)
    gender = (team.gender or "").strip()
    if emoji and gender:
        return f"{emoji} {gender}"
    if emoji:
        return emoji
    return team.name


def latest_run():
    return ChathamHsFetchRun.query.order_by(ChathamHsFetchRun.started_at.desc()).first()


def latest_success_run():
    return (
        ChathamHsFetchRun.query.filter_by(status="ok")
        .order_by(ChathamHsFetchRun.started_at.desc())
        .first()
    )


def format_updated_at(run):
    if run is None:
        return None
    stamp = run.finished_at or run.started_at
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    local = stamp.astimezone(EASTERN)
    return local.strftime("%b %-d, %-I:%M %p ET")


def filtered_events(when="future", team="all", today=None):
    when = normalize_when(when)
    team = normalize_team(team)
    today = today or eastern_today()

    query = ChathamHsEvent.query.join(ChathamHsTeam).filter(ChathamHsTeam.enabled.is_(True))
    if team == "boys":
        query = query.filter(ChathamHsTeam.gender == "Boys")
    elif team == "girls":
        query = query.filter(ChathamHsTeam.gender == "Girls")

    if when == "future":
        query = query.filter(ChathamHsEvent.event_date >= today)
        query = query.order_by(
            ChathamHsEvent.event_date,
            ChathamHsEvent.starts_at,
            ChathamHsTeam.name,
            ChathamHsEvent.id,
        )
    elif when == "past":
        query = query.filter(ChathamHsEvent.event_date < today)
        query = query.order_by(
            ChathamHsEvent.event_date.desc(),
            ChathamHsEvent.starts_at.desc(),
            ChathamHsTeam.name,
            ChathamHsEvent.id,
        )
    else:
        query = query.order_by(
            ChathamHsEvent.event_date,
            ChathamHsEvent.starts_at,
            ChathamHsTeam.name,
            ChathamHsEvent.id,
        )
    return query.all()


def group_events_by_date(events):
    groups = []
    current = None
    for event in events:
        if current is None or current["date"] != event.event_date:
            current = {"date": event.event_date, "events": []}
            groups.append(current)
        current["events"].append(event)
    return groups
