"""Registration-open reminder emails for watched Madison YMCA favorites."""

import logging
from datetime import datetime, timedelta, timezone
from html import escape

from app import db
from app.models import User
from app.projects.madison_ymca.digest import site_schedule_url
from app.projects.madison_ymca.favorites import remind_weekdays_for
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaFavorite,
    MadisonYmcaReminderSend,
    MadisonYmcaSession,
)
from app.projects.madison_ymca.pages import (
    _as_eastern,
    _now_eastern,
    registration_is_open,
    session_has_ended,
)
from app.projects.madison_ymca.parse import clean_text
from app.utils.email_service import send_email

logger = logging.getLogger(__name__)

LOOKBACK_MINUTES = 30


def recently_opened(session, now=None, lookback_minutes=LOOKBACK_MINUTES):
    opens_at = _as_eastern(session.registration_opens_at)
    if opens_at is None:
        return False
    current = _now_eastern(now)
    return current - timedelta(minutes=lookback_minutes) <= opens_at <= current


def _session_summary(session):
    bits = [
        session.session_date.strftime("%a %-m/%-d"),
        session.time_raw,
    ]
    studio = clean_text(session.studio)
    instructor = clean_text(session.instructor)
    if studio:
        bits.append(studio)
    if instructor:
        bits.append(instructor)
    return " · ".join(bits)


def build_reminder_email(user, sessions):
    greeting = user.short_name or user.full_name or "there"
    schedule_url = site_schedule_url()
    count = len(sessions)
    if count == 1:
        subject = "Madison YMCA registration is open"
        intro = "Registration is open for a favorite class."
    else:
        subject = "Madison YMCA registration is open"
        intro = f"Registration is open for {count} favorite classes."
    text_parts = [f"Hi {greeting},", "", intro, ""]
    html_parts = [f"<p>Hi {escape(greeting)},</p>", f"<p>{escape(intro)}</p><ul>"]
    for session in sessions:
        summary = _session_summary(session)
        text_parts.append(session.name)
        text_parts.append(summary)
        if session.signup_url:
            text_parts.append(f"  Register: {session.signup_url}")
        text_parts.append("")
        html_parts.append(f"<li><strong>{escape(session.name)}</strong><br>{escape(summary)}")
        if session.signup_url:
            html_parts.append(
                f'<br><a href="{escape(session.signup_url)}">Register</a>'
            )
        html_parts.append("</li>")
    html_parts.append("</ul>")
    text_parts.append(f"See the schedule: {schedule_url}")
    html_parts.append(f'<p><a href="{escape(schedule_url)}">See the schedule</a></p>')
    return subject, "\n".join(text_parts).strip() + "\n", "".join(html_parts)


def _already_sent(user_id, session_unique_id):
    row = MadisonYmcaReminderSend.query.filter_by(
        user_id=user_id, session_unique_id=session_unique_id
    ).first()
    return row is not None and row.status == "sent"


def _record_send(user_id, session_unique_id, status, error_summary=None):
    row = MadisonYmcaReminderSend.query.filter_by(
        user_id=user_id, session_unique_id=session_unique_id
    ).first()
    now = datetime.now(timezone.utc)
    if row is None:
        row = MadisonYmcaReminderSend(
            user_id=user_id, session_unique_id=session_unique_id
        )
        db.session.add(row)
    row.status = status
    row.error_summary = error_summary
    row.sent_at = now if status == "sent" else None
    db.session.commit()
    return row


def _candidate_sessions(now=None):
    current = _now_eastern(now)
    sessions = (
        MadisonYmcaSession.query.filter(
            MadisonYmcaSession.canceled.is_(False),
            MadisonYmcaSession.signup_url.isnot(None),
            MadisonYmcaSession.registration_opens_at.isnot(None),
        )
        .order_by(
            MadisonYmcaSession.starts_at,
            MadisonYmcaSession.name,
            MadisonYmcaSession.id,
        )
        .all()
    )
    return [
        session
        for session in sessions
        if recently_opened(session, now=current)
        and registration_is_open(session, now=current)
        and not session_has_ended(session, now=current)
    ]


def send_registration_reminders(now=None, dry_run=False):
    current = _now_eastern(now)
    result = {
        "sent": 0,
        "skipped": 0,
        "failed": 0,
        "dry_run": dry_run,
        "messages": [],
    }
    opened = _candidate_sessions(now=current)
    if not opened:
        result["messages"].append("No favorite registrations opened recently.")
        return result

    allowlisted = MadisonYmcaAllowlist.query.order_by(MadisonYmcaAllowlist.user_id).all()
    for entry in allowlisted:
        user = db.session.get(User, entry.user_id)
        if user is None or not user.email:
            result["skipped"] += 1
            continue
        favorites = {
            row.name_normalized: row
            for row in MadisonYmcaFavorite.query.filter_by(user_id=user.id).all()
        }
        due = []
        for session in opened:
            favorite = favorites.get(session.name_normalized)
            if favorite is None:
                continue
            weekdays = remind_weekdays_for(favorite)
            if session.session_date.weekday() not in weekdays:
                continue
            if _already_sent(user.id, session.unique_id):
                continue
            due.append(session)
        if not due:
            result["skipped"] += 1
            continue
        subject, text_content, html_content = build_reminder_email(user, due)
        if dry_run:
            result["sent"] += 1
            result["messages"].append(f"Would send to {user.email}: {subject}")
            result["messages"].append(text_content)
            continue
        try:
            send_email(user.email, subject, text_content, html_content=html_content)
        except Exception as exc:
            logger.exception("Madison YMCA reminder failed for %s", user.email)
            for session in due:
                _record_send(user.id, session.unique_id, "failed", str(exc)[:500])
            result["failed"] += 1
            result["messages"].append(f"Failed to send to {user.email}.")
            continue
        for session in due:
            _record_send(user.id, session.unique_id, "sent")
        result["sent"] += 1
        result["messages"].append(f"Sent reminder to {user.email}.")
    return result
