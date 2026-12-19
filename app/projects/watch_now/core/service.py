"""Live-game snapshot stored in the database.

Each league has a last-fetch row and the games that were live on that fetch.
A successful fetch replaces that league's games. Finals disappear because they
are no longer in the new set. Nothing older than the current snapshot is kept.
The fetch timestamp is what keeps every Gunicorn worker on one ESPN call per
league per THROTTLE_SECONDS.
"""

import logging
import threading
from datetime import datetime, timezone

import requests

from app import db
from app.projects.watch_now.core.leagues import (
    LEAGUE_ORDER,
    LEAGUES,
    QUIET_BELOW,
    THROTTLE_SECONDS,
    conference_factor,
    scoreboard_url,
)
from app.projects.watch_now.core.parse import parse_scoreboard
from app.projects.watch_now.core.score import score_parts
from app.projects.watch_now.models import WatchNowFetchLog, WatchNowGame

logger = logging.getLogger(__name__)

# One worker can still serve overlapping requests. This keeps those requests
# from each deciding the snapshot is stale before either commits.
_lock = threading.Lock()


def _utcnow():
    return datetime.now(timezone.utc)


def _as_utc(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def fetch_scoreboard(league_key):
    league = LEAGUES[league_key]
    response = requests.get(
        scoreboard_url(league_key),
        params=league["params"],
        timeout=20,
        headers={"User-Agent": "gmich-watch-now"},
    )
    response.raise_for_status()
    return response.json()


def _should_fetch(log, now):
    if log is None:
        return True
    age = (now - _as_utc(log.last_fetched_at)).total_seconds()
    return age >= THROTTLE_SECONDS


def _score_parsed(game):
    margin = abs(game["homeScore"] - game["awayScore"])
    parts = score_parts(
        game["league"],
        margin,
        game["period"],
        game["clockSeconds"],
        game["statusName"],
    )
    factor = conference_factor(
        game["league"],
        game.get("homeConferenceId"),
        game.get("awayConferenceId"),
        game.get("homeTeamId"),
        game.get("awayTeamId"),
    )
    excitement = int(round(parts["excitement"] * factor))
    excitement = max(0, min(100, excitement))
    scored = dict(game)
    scored["baseExcitement"] = parts["excitement"]
    scored["conferenceFactor"] = factor
    scored["closeness"] = parts["closeness"]
    scored["urgency"] = parts["urgency"]
    scored["excitement"] = excitement
    scored["reason"] = parts["reason"]
    return scored


def _stamp(league_key, now, ok):
    log = WatchNowFetchLog.query.filter_by(league=league_key).first()
    if log is None:
        db.session.add(WatchNowFetchLog(league=league_key, last_fetched_at=now, ok=ok))
    else:
        log.last_fetched_at = now
        log.ok = ok


def _replace_games(league_key, games, now):
    WatchNowGame.query.filter_by(league=league_key).delete(synchronize_session=False)
    db.session.flush()
    for game in games:
        db.session.add(
            WatchNowGame(
                league=league_key,
                espn_event_id=game["espnEventId"],
                away_team=game["awayTeam"],
                home_team=game["homeTeam"],
                away_rank=game["awayRank"],
                home_rank=game["homeRank"],
                away_score=game["awayScore"],
                home_score=game["homeScore"],
                period=game["period"],
                clock_seconds=game["clockSeconds"],
                status_name=game["statusName"] or "",
                down=game["down"],
                distance=game["distance"],
                is_red_zone=game["isRedZone"],
                excitement=game["excitement"],
                reason=game["reason"],
                espn_url=game["espnUrl"] or "",
                updated_at=now,
                away_conference_id=game.get("awayConferenceId"),
                home_conference_id=game.get("homeConferenceId"),
                away_team_id=game.get("awayTeamId"),
                home_team_id=game.get("homeTeamId"),
                base_excitement=game.get("baseExcitement"),
                conference_factor=game.get("conferenceFactor"),
                closeness=game.get("closeness"),
                urgency=game.get("urgency"),
            )
        )


def _fetch_one(league_key, fetcher):
    now = _utcnow()
    try:
        payload = fetcher(league_key)
        games = [_score_parsed(game) for game in parse_scoreboard(league_key, payload)]
    except (requests.RequestException, ValueError, TypeError) as exc:
        logger.warning("watch_now: ESPN fetch failed for %s: %s", league_key, exc)
        _stamp(league_key, now, ok=False)
        db.session.commit()
        return

    _replace_games(league_key, games, now)
    _stamp(league_key, now, ok=True)
    db.session.commit()


def _age_label(moments):
    if not moments:
        return None
    oldest = min(_as_utc(moment) for moment in moments)
    minutes = int((_utcnow() - oldest).total_seconds() // 60)
    if minutes < 1:
        return "Updated just now"
    if minutes == 1:
        return "Updated 1 min ago"
    return f"Updated {minutes} min ago"


def _public(row):
    return {
        "league": row.league,
        "leagueLabel": LEAGUES[row.league]["label"],
        "awayTeam": row.away_team,
        "homeTeam": row.home_team,
        "awayRank": row.away_rank,
        "homeRank": row.home_rank,
        "awayScore": row.away_score,
        "homeScore": row.home_score,
        "excitement": row.excitement,
        "reason": row.reason,
        "espnUrl": row.espn_url,
    }


def board_from_cache():
    logs = {log.league: log for log in WatchNowFetchLog.query.all()}
    rows = WatchNowGame.query.all()

    games = []
    moments = []
    errors = []
    by_league = {key: [] for key in LEAGUE_ORDER}
    for row in rows:
        by_league.setdefault(row.league, []).append(row)
    for key in LEAGUE_ORDER:
        log = logs.get(key)
        if log is None:
            continue
        moments.append(log.last_fetched_at)
        if not log.ok:
            errors.append(LEAGUES[key]["label"])
        games.extend(_public(row) for row in by_league.get(key, []))

    return {
        "games": games,
        "updated": _age_label(moments),
        "errors": errors,
        "quietBelow": QUIET_BELOW,
    }


def refresh_board(fetcher=None, force=False):
    """Fetch any league older than the throttle, then return the live board.

    force=True skips the throttle. An admin snapshot uses that so the frozen
    moment is the board as of the click, including the scoring inputs.
    """
    fetcher = fetcher or fetch_scoreboard
    now = _utcnow()
    with _lock:
        for key in LEAGUE_ORDER:
            log = WatchNowFetchLog.query.filter_by(league=key).first()
            if not force and not _should_fetch(log, now):
                continue
            _fetch_one(key, fetcher)
        return board_from_cache()
