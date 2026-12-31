"""Google Calendar template links for YMCA registration reminders."""

from datetime import timedelta, timezone
from urllib.parse import urlencode

from app.projects.madison_ymca.constants import CALENDAR_EVENT_MINUTES, EASTERN


def _as_eastern(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=EASTERN)
    return value.astimezone(EASTERN)


def registration_calendar_url(session):
    opens_at = _as_eastern(session.registration_opens_at)
    if opens_at is None or not session.signup_url:
        return None

    ends_at = opens_at + timedelta(minutes=CALENDAR_EVENT_MINUTES)
    start_utc = opens_at.astimezone(timezone.utc)
    end_utc = ends_at.astimezone(timezone.utc)
    class_when = session.date_label
    if session.time_raw:
        class_when = f"{class_when}, {session.time_raw}"
    details = (
        f"Register for {session.name} ({class_when}).\n\n"
        f"{session.signup_url}"
    )
    params = {
        "action": "TEMPLATE",
        "text": f"Register for {session.name}",
        "dates": (
            f"{start_utc.strftime('%Y%m%dT%H%M%SZ')}/"
            f"{end_utc.strftime('%Y%m%dT%H%M%SZ')}"
        ),
        "details": details,
    }
    if session.studio:
        params["location"] = session.studio
    return "https://calendar.google.com/calendar/render?" + urlencode(params)
