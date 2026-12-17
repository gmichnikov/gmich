"""Parse an ESPN scoreboard payload into live-game facts."""

import logging

from app.projects.watch_now.core.leagues import LEAGUES

logger = logging.getLogger(__name__)


def _score_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _rank(competitor):
    raw = competitor.get("curatedRank")
    if isinstance(raw, dict):
        raw = raw.get("current")
    try:
        rank = int(raw)
    except (TypeError, ValueError):
        return None
    if 1 <= rank <= 25:
        return rank
    return None


def _clock_seconds(status):
    clock = status.get("clock")
    if isinstance(clock, (int, float)) and not isinstance(clock, bool):
        return float(clock)
    display = status.get("displayClock") or ""
    if ":" not in display:
        return None
    minutes, _, seconds = display.partition(":")
    try:
        return int(minutes) * 60 + float(seconds)
    except ValueError:
        return None


def _team_int(competitor, field):
    raw = (competitor.get("team") or {}).get(field)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _conference_id(competitor):
    return _team_int(competitor, "conferenceId")


def _team_id(competitor):
    return _team_int(competitor, "id")


def _optional_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _espn_url(event, league):
    for link in event.get("links") or []:
        href = link.get("href") or ""
        rels = link.get("rel") or []
        if not href.startswith("http"):
            continue
        if "game" in rels or "summary" in rels or "/game/" in href or "/match/" in href:
            return href
    event_id = event.get("id")
    if not event_id:
        return ""
    kind = "match" if league.get("clock_up") else "game"
    return f"https://www.espn.com/{league['espn_slug']}/{kind}/_/gameId/{event_id}"


def parse_scoreboard(league_key, payload):
    """
    Return live games only (ESPN status state "in").

    Each dict has teams, score, period, clock, status name, football situation
    fields when ESPN sent them, and an ESPN url. Malformed events are skipped.
    """
    league = LEAGUES[league_key]
    games = []
    for event in (payload or {}).get("events") or []:
        try:
            status = event.get("status") or {}
            status_type = status.get("type") or {}
            if status_type.get("state") != "in":
                continue
            competition = (event.get("competitions") or [None])[0]
            if not competition:
                continue

            home = away = None
            for competitor in competition.get("competitors") or []:
                side = competitor.get("homeAway")
                if side == "home":
                    home = competitor
                elif side == "away":
                    away = competitor
            if not home or not away:
                continue

            home_score = _score_int(home.get("score"))
            away_score = _score_int(away.get("score"))
            if home_score is None or away_score is None:
                continue

            event_id = str(event.get("id") or "").strip()
            if not event_id:
                continue

            situation = competition.get("situation") or {}
            red_zone = situation.get("isRedZone")
            games.append(
                {
                    "league": league_key,
                    "espnEventId": event_id,
                    "awayTeam": (away.get("team") or {}).get("displayName") or "Away",
                    "homeTeam": (home.get("team") or {}).get("displayName") or "Home",
                    "awayRank": _rank(away),
                    "homeRank": _rank(home),
                    "awayConferenceId": _conference_id(away),
                    "homeConferenceId": _conference_id(home),
                    "awayTeamId": _team_id(away),
                    "homeTeamId": _team_id(home),
                    "awayScore": away_score,
                    "homeScore": home_score,
                    "period": int(status.get("period") or 1),
                    "clockSeconds": _clock_seconds(status),
                    "statusName": status_type.get("name") or "",
                    "down": _optional_int(situation.get("down")),
                    "distance": _optional_int(situation.get("distance")),
                    "isRedZone": bool(red_zone) if isinstance(red_zone, bool) else None,
                    "espnUrl": _espn_url(event, league),
                }
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning(
                "watch_now: skipping event %s — %s",
                event.get("id", "?"),
                exc,
            )
    return games
