"""Fetch Chatham HS schedules, keep the last good copy, and seed default teams."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

from flask import current_app

from app import db
from app.projects.chatham_hs.client import ChathamHsClient
from app.projects.chatham_hs.constants import DEFAULT_TEAMS, SKIP_EVENT_TYPES
from app.projects.chatham_hs.models import ChathamHsEvent, ChathamHsFetchRun, ChathamHsTeam
from app.projects.chatham_hs.parse import ScheduleFetchError, parse_printview
from app.projects.chatham_hs.season import in_season

EXPORT_FILENAME = "chatham_hs_schedule.json"
EXPORT_VERSION = 1


def _utcnow():
    return datetime.now(timezone.utc)


def ensure_default_teams():
    """Insert the two varsity basketball teams if they are not already stored."""
    created = 0
    for spec in DEFAULT_TEAMS:
        team = ChathamHsTeam.query.filter_by(source_team_id=spec["source_team_id"]).first()
        if team is None:
            db.session.add(ChathamHsTeam(**spec))
            created += 1
    if created:
        db.session.commit()
    return created


def enabled_teams():
    ensure_default_teams()
    return (
        ChathamHsTeam.query.filter_by(enabled=True)
        .order_by(ChathamHsTeam.sport, ChathamHsTeam.name)
        .all()
    )


def team_lookup(teams):
    return {
        team.source_team_id: {
            "name": team.name,
            "activity_prefix": team.activity_prefix,
        }
        for team in teams
    }


def keep_event(event):
    return (event.get("event_type") or "") not in SKIP_EVENT_TYPES


def latest_run():
    return ChathamHsFetchRun.query.order_by(ChathamHsFetchRun.started_at.desc()).first()


def stored_events():
    return (
        ChathamHsEvent.query.join(ChathamHsTeam)
        .order_by(
            ChathamHsEvent.event_date,
            ChathamHsEvent.starts_at,
            ChathamHsTeam.name,
            ChathamHsEvent.id,
        )
        .all()
    )


def run_pull(trigger="cli", client=None, today=None):
    """Fetch enabled teams and replace their saved events after a good parse."""
    today = today or date.today()
    teams = enabled_teams()
    run = ChathamHsFetchRun(trigger=trigger, status="running", team_count=len(teams))
    db.session.add(run)
    db.session.commit()

    if not teams:
        return _finish(run, "failed", "No enabled Chatham HS teams are stored.")

    attempted_at = _utcnow()
    for team in teams:
        team.last_attempt_at = attempted_at
    db.session.commit()

    try:
        html = (client or ChathamHsClient()).fetch_printview(
            [team.source_team_id for team in teams]
        )
        run.request_count = 1
        payload = parse_printview(
            html,
            team_ids=[team.source_team_id for team in teams],
            teams=team_lookup(teams),
        )
        kept = [event for event in payload["events"] if keep_event(event)]
        _validate_kept_events(teams, kept)
        _replace_events(teams, kept, attempted_at)
    except Exception as exc:
        message = str(exc) or exc.__class__.__name__
        for team in teams:
            team.last_status = "failed"
            team.last_error = message
        db.session.commit()
        return _finish(run, "failed", message)

    saved_count = ChathamHsEvent.query.count()
    in_season_count = sum(1 for team in teams if in_season(team, today))
    message = (
        f"Saved {saved_count} events for {len(teams)} teams"
        f" ({in_season_count} in season on {today.isoformat()})."
    )
    return _finish(run, "ok", message, event_count=saved_count)


def export_path():
    return Path(current_app.instance_path) / EXPORT_FILENAME


def schedule_payload():
    teams = enabled_teams()
    events = stored_events()
    return {
        "version": EXPORT_VERSION,
        "exported_at": _utcnow().isoformat(),
        "teams": [
            {
                "source_team_id": team.source_team_id,
                "name": team.name,
            }
            for team in teams
        ],
        "events": [_event_to_dict(event) for event in events],
    }


def write_schedule_file(path=None):
    path = Path(path) if path else export_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schedule_payload(), indent=2) + "\n")
    return path


def import_schedule(payload, trigger="upload"):
    """Replace saved events from an uploaded schedule file."""
    teams = enabled_teams()
    run = ChathamHsFetchRun(trigger=trigger, status="running", team_count=len(teams))
    db.session.add(run)
    db.session.commit()

    try:
        events = _events_from_payload(payload)
        kept = [event for event in events if keep_event(event)]
        _validate_kept_events(teams, kept)
        saved_at = _utcnow()
        for team in teams:
            team.last_attempt_at = saved_at
        _replace_events(teams, kept, saved_at)
    except Exception as exc:
        message = str(exc) or exc.__class__.__name__
        for team in teams:
            team.last_status = "failed"
            team.last_error = message
        db.session.commit()
        return _finish(run, "failed", message)

    saved_count = ChathamHsEvent.query.count()
    message = f"Imported {saved_count} events for {len(teams)} teams."
    return _finish(run, "ok", message, event_count=saved_count)


def _event_to_dict(event):
    starts_at = event.starts_at.isoformat() if event.starts_at else None
    return {
        "source_event_id": event.source_event_id,
        "team_id": event.team.source_team_id,
        "team_name": event.team.name,
        "activity": event.activity,
        "event_type": event.event_type,
        "date": event.event_date.isoformat(),
        "time_raw": event.time_raw,
        "starts_at": starts_at,
        "opponent": event.opponent,
        "event_title": event.event_title,
        "home_away": event.home_away,
        "location": event.location,
        "bus_depart": event.bus_depart,
    }


def _events_from_payload(payload):
    if not isinstance(payload, dict):
        raise ScheduleFetchError("Schedule file must be a JSON object.")
    if payload.get("version") != EXPORT_VERSION:
        raise ScheduleFetchError("Schedule file version is missing or unsupported.")
    events = payload.get("events")
    if not isinstance(events, list) or not events:
        raise ScheduleFetchError("Schedule file has no events.")
    return events


def _validate_kept_events(teams, events):
    by_team = {team.source_team_id: [] for team in teams}
    for event in events:
        team_id = event.get("team_id")
        if team_id not in by_team:
            raise ScheduleFetchError(
                f"Parsed event did not match an enabled team: {event.get('activity')!r}"
            )
        if not event.get("source_event_id"):
            raise ScheduleFetchError("Parsed event is missing a DigitalSports event ID.")
        by_team[team_id].append(event)

    missing = [
        team.name for team in teams if not by_team.get(team.source_team_id)
    ]
    if missing:
        raise ScheduleFetchError(
            "Schedule response had no saved events for: " + ", ".join(missing)
        )


def _replace_events(teams, events, saved_at):
    teams_by_source = {team.source_team_id: team for team in teams}
    team_ids = [team.id for team in teams]
    ChathamHsEvent.query.filter(ChathamHsEvent.team_id.in_(team_ids)).delete(
        synchronize_session=False
    )

    counts = {team.id: 0 for team in teams}
    for event in events:
        team = teams_by_source[event["team_id"]]
        starts_at = _parse_starts_at(event.get("starts_at"))
        db.session.add(
            ChathamHsEvent(
                team_id=team.id,
                source_event_id=str(event["source_event_id"]),
                activity=event["activity"],
                event_type=event["event_type"],
                event_date=date.fromisoformat(event["date"]),
                time_raw=event.get("time_raw"),
                starts_at=starts_at,
                opponent=event.get("opponent"),
                event_title=event.get("event_title"),
                home_away=event["home_away"],
                location=event.get("location"),
                bus_depart=event.get("bus_depart"),
                updated_at=saved_at,
            )
        )
        counts[team.id] += 1

    for team in teams:
        team.last_success_at = saved_at
        team.last_status = "ok"
        team.last_error = None
        team.event_count = counts[team.id]
        team.updated_at = saved_at
    db.session.commit()


def _parse_starts_at(value):
    if not value:
        return None
    return datetime.fromisoformat(value)


def _finish(run, status, message, event_count=0):
    run.status = status
    run.finished_at = _utcnow()
    run.message = message
    run.event_count = event_count if status == "ok" else ChathamHsEvent.query.count()
    db.session.commit()
    return run
