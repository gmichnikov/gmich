"""Query helpers for the public Madison YMCA schedule pages."""

from datetime import datetime, timedelta

from app.projects.madison_ymca.calendar import registration_calendar_url
from app.projects.madison_ymca.constants import EASTERN, WINDOW_DAYS
from app.projects.madison_ymca.ingest import eastern_today, window_dates
from app.projects.madison_ymca.models import MadisonYmcaSession
from app.projects.madison_ymca.parse import normalize_class_name, parse_end_clock


def _now_eastern(now=None):
    current = now or datetime.now(EASTERN)
    if current.tzinfo is None:
        return current.replace(tzinfo=EASTERN)
    return current.astimezone(EASTERN)


def _as_eastern(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=EASTERN)
    return value.astimezone(EASTERN)


def parse_day(value, today=None):
    today = today or eastern_today()
    allowed = set(window_dates(today))
    if not value:
        return today
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return today
    if day not in allowed:
        return today
    return day


def parse_all_days(value):
    return (value or "").strip().lower() == "all"


def session_ends_at(session):
    starts_at = _as_eastern(session.starts_at)
    if starts_at is not None and session.duration_min:
        return starts_at + timedelta(minutes=session.duration_min)
    return parse_end_clock(session.session_date, session.time_raw, starts_at)


def session_has_ended(session, now=None):
    ends_at = session_ends_at(session)
    if ends_at is None:
        return False
    return ends_at <= _now_eastern(now)


def visible_sessions(sessions, now=None):
    today = _now_eastern(now).date()
    return [
        session
        for session in sessions
        if session.session_date != today or not session_has_ended(session, now=now)
    ]


def sessions_on_day(day, now=None):
    sessions = (
        MadisonYmcaSession.query.filter_by(session_date=day)
        .order_by(
            MadisonYmcaSession.starts_at,
            MadisonYmcaSession.name,
            MadisonYmcaSession.id,
        )
        .all()
    )
    return visible_sessions(sessions, now=now)


def sessions_for_class(name, now=None, include_ended=False):
    normalized = normalize_class_name(name).casefold()
    if not normalized:
        return []
    start, end = window_dates()[0], window_dates()[-1]
    sessions = (
        MadisonYmcaSession.query.filter(
            MadisonYmcaSession.name_normalized == normalized,
            MadisonYmcaSession.session_date >= start,
            MadisonYmcaSession.session_date <= end,
        )
        .order_by(
            MadisonYmcaSession.session_date,
            MadisonYmcaSession.starts_at,
            MadisonYmcaSession.id,
        )
        .all()
    )
    if include_ended:
        return sessions
    return visible_sessions(sessions, now=now)


def sessions_in_window(now=None, names=None, day=None):
    if names is not None and not names:
        return []
    start, end = window_dates()[0], window_dates()[-1]
    query = MadisonYmcaSession.query.filter(
        MadisonYmcaSession.session_date >= start,
        MadisonYmcaSession.session_date <= end,
    )
    if day is not None:
        query = query.filter(MadisonYmcaSession.session_date == day)
    if names is not None:
        query = query.filter(MadisonYmcaSession.name_normalized.in_(list(names)))
    sessions = query.order_by(
        MadisonYmcaSession.session_date,
        MadisonYmcaSession.starts_at,
        MadisonYmcaSession.name,
        MadisonYmcaSession.id,
    ).all()
    return visible_sessions(sessions, now=now)


def sessions_for_favorites(name_normalized_set, now=None, day=None):
    return sessions_in_window(now=now, names=name_normalized_set, day=day)


def class_names():
    rows = (
        MadisonYmcaSession.query.with_entities(MadisonYmcaSession.name)
        .distinct()
        .order_by(MadisonYmcaSession.name)
        .all()
    )
    return [row[0] for row in rows]


def registration_is_upcoming(session, now=None):
    if session.canceled or not session.signup_url:
        return False
    opens_at = _as_eastern(session.registration_opens_at)
    if opens_at is None:
        return bool(session.registration_not_yet)
    return opens_at > _now_eastern(now)


def registration_is_open(session, now=None):
    if session.canceled or not session.signup_url:
        return False
    return not registration_is_upcoming(session, now=now)


def format_opens_at(session):
    opens_at = _as_eastern(session.registration_opens_at)
    if opens_at is None:
        return None
    hour = opens_at.strftime("%I:%M%p").lstrip("0").lower()
    return f"{opens_at.strftime('%a %-m/%-d')} {hour}"


def session_view(session, now=None):
    upcoming = registration_is_upcoming(session, now=now)
    return {
        "session": session,
        "show_calendar": upcoming,
        "show_register": registration_is_open(session, now=now),
        "opens_label": format_opens_at(session) if upcoming else None,
        "calendar_url": registration_calendar_url(session) if upcoming else None,
    }


def group_rows_by_day(rows):
    groups = []
    current = None
    for row in rows:
        session_day = row["session"].session_date
        if current is None or current["date"] != session_day:
            current = {
                "date": session_day,
                "label": session_day.strftime("%A, %B %-d"),
                "rows": [],
            }
            groups.append(current)
        current["rows"].append(row)
    return groups


def day_views(today=None):
    today = today or eastern_today()
    days = []
    for day in window_dates(today, WINDOW_DAYS):
        days.append(
            {
                "date": day,
                "iso": day.isoformat(),
                "label": day.strftime("%a %-m/%-d"),
                "is_today": day == today,
            }
        )
    return days
