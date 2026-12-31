"""Wednesday favorite-class digest emails for Madison YMCA."""

import logging
import os
from datetime import datetime, timezone
from html import escape

from app import db
from app.models import User
from app.projects.madison_ymca.calendar import registration_calendar_url
from app.projects.madison_ymca.favorites import favorites_for_user
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaDigestSend,
)
from app.projects.madison_ymca.pages import (
    _now_eastern,
    format_opens_at,
    registration_is_open,
    registration_is_upcoming,
    sessions_for_favorites,
)
from app.projects.madison_ymca.parse import clean_text
from app.utils.email_service import send_email

logger = logging.getLogger(__name__)

WEDNESDAY = 2


def digest_date(now=None):
    return _now_eastern(now).date()


def is_wednesday(now=None):
    return digest_date(now).weekday() == WEDNESDAY


def site_schedule_url():
    base = (os.getenv("BASE_URL") or "https://gregmichnikov.com").rstrip("/")
    return f"{base}/madison-ymca/?show=favorites&date=all"


def upcoming_favorite_groups(user_id, now=None):
    favorites = favorites_for_user(user_id)
    if not favorites:
        return []
    sessions = [
        session
        for session in sessions_for_favorites(
            {row.name_normalized for row in favorites}, now=now
        )
        if not session.canceled
    ]
    grouped = {row.name_normalized: [] for row in favorites}
    for session in sessions:
        grouped.setdefault(session.name_normalized, []).append(session)
    groups = []
    for favorite in favorites:
        rows = grouped.get(favorite.name_normalized) or []
        if rows:
            groups.append({"name": favorite.name, "sessions": rows})
    return groups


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


def _session_text_lines(session, now=None):
    lines = [_session_summary(session)]
    if registration_is_upcoming(session, now=now):
        opens = format_opens_at(session)
        if opens:
            lines.append(f"  Registration opens {opens}")
        calendar_url = registration_calendar_url(session)
        if calendar_url:
            lines.append(f"  Add reminder: {calendar_url}")
    elif registration_is_open(session, now=now) and session.signup_url:
        lines.append(f"  Register: {session.signup_url}")
    return lines


def _session_html(session, now=None):
    parts = [escape(_session_summary(session))]
    if registration_is_upcoming(session, now=now):
        opens = format_opens_at(session)
        if opens:
            parts.append(f"Registration opens {escape(opens)}")
        calendar_url = registration_calendar_url(session)
        if calendar_url:
            parts.append(f'<a href="{escape(calendar_url)}">Add reminder to calendar</a>')
    elif registration_is_open(session, now=now) and session.signup_url:
        parts.append(f'<a href="{escape(session.signup_url)}">Register</a>')
    return "<li>" + "<br>".join(parts) + "</li>"


def build_digest_email(user, groups, now=None):
    greeting = user.short_name or user.full_name or "there"
    schedule_url = site_schedule_url()
    text_parts = [
        f"Hi {greeting},",
        "",
        "Here are your favorite Madison YMCA classes for the next 14 days.",
        "",
    ]
    html_parts = [
        f"<p>Hi {escape(greeting)},</p>",
        "<p>Here are your favorite Madison YMCA classes for the next 14 days.</p>",
    ]
    for group in groups:
        text_parts.append(group["name"])
        html_parts.append(f"<h3>{escape(group['name'])}</h3><ul>")
        for session in group["sessions"]:
            text_parts.extend(_session_text_lines(session, now=now))
            html_parts.append(_session_html(session, now=now))
        text_parts.append("")
        html_parts.append("</ul>")
    text_parts.append(f"See the schedule: {schedule_url}")
    html_parts.append(f'<p><a href="{escape(schedule_url)}">See the schedule</a></p>')
    subject = "Madison YMCA favorites for the next 14 days"
    return subject, "\n".join(text_parts).strip() + "\n", "".join(html_parts)


def _already_sent(user_id, day):
    row = MadisonYmcaDigestSend.query.filter_by(user_id=user_id, digest_date=day).first()
    return row is not None and row.status == "sent"


def _record_send(user_id, day, status, error_summary=None):
    row = MadisonYmcaDigestSend.query.filter_by(user_id=user_id, digest_date=day).first()
    now = datetime.now(timezone.utc)
    if row is None:
        row = MadisonYmcaDigestSend(user_id=user_id, digest_date=day)
        db.session.add(row)
    row.status = status
    row.error_summary = error_summary
    row.sent_at = now if status == "sent" else None
    db.session.commit()
    return row


def send_weekly_digests(now=None, force=False, dry_run=False):
    current = _now_eastern(now)
    day = current.date()
    result = {
        "digest_date": day,
        "wednesday": is_wednesday(current),
        "sent": 0,
        "skipped": 0,
        "failed": 0,
        "dry_run": dry_run,
        "messages": [],
    }
    if not force and not result["wednesday"]:
        result["messages"].append(
            f"Skipping digest: {day.isoformat()} is not Wednesday Eastern."
        )
        return result

    allowlisted = MadisonYmcaAllowlist.query.order_by(MadisonYmcaAllowlist.user_id).all()
    for entry in allowlisted:
        user = db.session.get(User, entry.user_id)
        if user is None or not user.email:
            result["skipped"] += 1
            continue
        if _already_sent(user.id, day):
            result["skipped"] += 1
            result["messages"].append(
                f"Already sent to {user.email} for {day.isoformat()}."
            )
            continue
        groups = upcoming_favorite_groups(user.id, now=current)
        if not groups:
            result["skipped"] += 1
            result["messages"].append(f"No upcoming favorites for {user.email}.")
            continue
        subject, text_content, html_content = build_digest_email(
            user, groups, now=current
        )
        if dry_run:
            result["sent"] += 1
            result["messages"].append(f"Would send to {user.email}: {subject}")
            result["messages"].append(text_content)
            continue
        try:
            send_email(user.email, subject, text_content, html_content=html_content)
        except Exception as exc:
            logger.exception("Madison YMCA digest failed for %s", user.email)
            _record_send(user.id, day, "failed", str(exc)[:500])
            result["failed"] += 1
            result["messages"].append(f"Failed to send to {user.email}.")
            continue
        _record_send(user.id, day, "sent")
        result["sent"] += 1
        result["messages"].append(f"Sent digest to {user.email}.")
    return result
