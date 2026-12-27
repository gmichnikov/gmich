"""Queries and grouping for the public JBL home page."""

from datetime import datetime, time, timedelta, timezone

from app.projects.jbl.constants import eastern_now, eastern_now_naive
from app.projects.jbl.models import JblFetchRun, JblGame

RECENT_SCORE_DAYS = 2


def latest_success_run():
    return (
        JblFetchRun.query.filter(JblFetchRun.status.in_(["success", "partial"]))
        .order_by(JblFetchRun.started_at.desc())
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
    local = eastern_now(stamp)
    return local.strftime("%b %-d, %-I:%M %p ET")


def _real_games():
    return JblGame.query.filter_by(is_placeholder=False)


def next_slate(now=None):
    """Return the next Eastern date that still has games, plus those games."""
    current = eastern_now_naive(now)
    first = (
        _real_games()
        .filter(JblGame.starts_at >= current)
        .order_by(JblGame.starts_at.asc())
        .first()
    )
    if first is None:
        return None, []

    day = first.starts_at.date()
    start = datetime.combine(day, time.min)
    end = start + timedelta(days=1)
    games = (
        _real_games()
        .filter(
            JblGame.starts_at >= max(start, current),
            JblGame.starts_at < end,
        )
        .order_by(JblGame.starts_at.asc(), JblGame.division.asc(), JblGame.home_team.asc())
        .all()
    )
    return day, games


def recent_score_days(limit=RECENT_SCORE_DAYS):
    """Return the most recent played dates, newest first, with their games."""
    played = (
        _real_games()
        .filter_by(is_played=True)
        .order_by(JblGame.starts_at.desc())
        .all()
    )
    days = []
    by_day = {}
    for game in played:
        day = game.starts_at.date()
        if day not in by_day:
            if len(days) >= limit:
                break
            days.append(day)
            by_day[day] = []
        by_day[day].append(game)

    sections = []
    for day in days:
        games = sorted(
            by_day[day],
            key=lambda game: (game.starts_at, game.division, game.home_team),
            reverse=True,
        )
        sections.append({"day": day, "slots": group_games_by_time(games)})
    return sections


def group_games_by_time(games):
    slots = []
    current = None
    for game in games:
        label = game.starts_at.strftime("%-I:%M %p")
        if current is None or current["time"] != label:
            current = {"time": label, "games": []}
            slots.append(current)
        current["games"].append(game)
    return slots


def gym_label(game):
    parts = [part for part in (game.location, game.sub_site) if part]
    return " · ".join(parts)
