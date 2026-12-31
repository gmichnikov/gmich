"""Fetch the YMCA schedule and keep the last good 14-day copy."""

from datetime import datetime, timedelta, timezone

from app import db
from app.projects.madison_ymca.client import MadisonYmcaClient
from app.projects.madison_ymca.constants import EASTERN, WINDOW_DAYS
from app.projects.madison_ymca.models import MadisonYmcaFetchRun, MadisonYmcaSession
from app.projects.madison_ymca.notify import notify_admin_failure
from app.projects.madison_ymca.parse import ScheduleFetchError, parse_schedule


def _utcnow():
    return datetime.now(timezone.utc)


def eastern_today(now=None):
    current = now or datetime.now(EASTERN)
    if current.tzinfo is None:
        current = current.replace(tzinfo=EASTERN)
    return current.astimezone(EASTERN).date()


def window_dates(today=None, days=WINDOW_DAYS):
    start = today or eastern_today()
    return [start + timedelta(days=offset) for offset in range(days)]


def latest_run():
    return MadisonYmcaFetchRun.query.order_by(MadisonYmcaFetchRun.started_at.desc()).first()


def latest_success_run():
    return (
        MadisonYmcaFetchRun.query.filter_by(status="ok")
        .order_by(MadisonYmcaFetchRun.started_at.desc())
        .first()
    )


def stored_sessions():
    return (
        MadisonYmcaSession.query.order_by(
            MadisonYmcaSession.session_date,
            MadisonYmcaSession.starts_at,
            MadisonYmcaSession.name,
            MadisonYmcaSession.id,
        ).all()
    )


def _finish(run, status, message, session_count=0):
    run.status = status
    run.message = message
    run.session_count = session_count
    run.finished_at = _utcnow()
    db.session.commit()
    if status != "ok":
        notify_admin_failure(run)
    return run


def _replace_sessions(sessions):
    MadisonYmcaSession.query.delete()
    saved_at = _utcnow()
    for item in sessions:
        db.session.add(
            MadisonYmcaSession(
                unique_id=item["unique_id"],
                class_id=item["class_id"],
                name=item["name"],
                name_normalized=item["name_normalized"],
                canceled=item["canceled"],
                session_date=item["session_date"],
                date_label=item["date_label"],
                time_raw=item["time_raw"],
                starts_at=item["starts_at"],
                duration_min=item["duration_min"],
                studio=item["studio"],
                category=item["category"],
                instructor=item["instructor"],
                location=item["location"],
                signup_url=item["signup_url"],
                registration_opens_at=item["registration_opens_at"],
                registration_not_yet=item["registration_not_yet"],
                updated_at=saved_at,
            )
        )
    db.session.commit()


def run_pull(trigger="cli", client=None, today=None):
    """Fetch 14 days of classes and replace the saved copy after a good parse."""
    start = today or eastern_today()
    run = MadisonYmcaFetchRun(trigger=trigger, status="running")
    db.session.add(run)
    db.session.commit()

    fetcher = client or MadisonYmcaClient()
    run_id = run.id
    try:
        payload = fetcher.fetch_schedule(start, days=WINDOW_DAYS)
        run.request_count = getattr(fetcher, "request_count", 1)
        sessions = parse_schedule(payload, start, days=WINDOW_DAYS)
        if not sessions:
            raise ScheduleFetchError("Schedule fetch returned no classes for the next 14 days.")
        _replace_sessions(sessions)
    except Exception as exc:
        db.session.rollback()
        run = db.session.get(MadisonYmcaFetchRun, run_id)
        message = str(exc) or exc.__class__.__name__
        return _finish(run, "failed", message)

    saved_count = MadisonYmcaSession.query.count()
    message = (
        f"Saved {saved_count} classes from {start.isoformat()} "
        f"through {(start + timedelta(days=WINDOW_DAYS - 1)).isoformat()}."
    )
    return _finish(run, "ok", message, session_count=saved_count)
