"""Fetch JBL data slowly, validate it, and keep the last good league copies."""

import logging
from datetime import datetime, timedelta, timezone

from app import db
from app.projects.jbl.client import JblClient
from app.projects.jbl.constants import (
    LEAGUE_NAMES,
    LEAGUE_TRIGGER,
    MAX_PAGE_ATTEMPTS,
    MAX_RESULTS_ATTEMPTS,
    MIN_RERUN_HOURS,
    STALE_RUNNING_HOURS,
    fetch_season_open,
)
from app.projects.jbl.models import JblFetchRun, JblGame, JblLeagueState, JblStanding
from app.projects.jbl.notify import notify_admin_failure
from app.projects.jbl.parse import (
    game_key,
    page_failure_clues,
    parse_results,
    parse_schedule,
    parse_standings,
)
from app.projects.jbl.validate import standings_mismatches

logger = logging.getLogger(__name__)


def _utcnow():
    return datetime.now(timezone.utc)


def _as_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def latest_run():
    return (
        JblFetchRun.query.filter(JblFetchRun.status.notin_(["skipped", "stopped"]))
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )


def latest_full_run():
    return (
        JblFetchRun.query.filter(
            JblFetchRun.status.notin_(["skipped", "stopped"]),
            JblFetchRun.trigger != LEAGUE_TRIGGER,
        )
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )


def has_saved_games():
    return db.session.query(JblGame.id).first() is not None


def rerun_blocked(now=None):
    run = latest_full_run()
    if run is None or not has_saved_games():
        return False
    current = _as_utc(now or _utcnow())
    started = _as_utc(run.started_at)
    return current - started < timedelta(hours=MIN_RERUN_HOURS)


def resolve_league(name):
    wanted = (name or "").strip().lower()
    for league in LEAGUE_NAMES:
        if league.lower() == wanted:
            return league
    return None


def active_run(now=None):
    run = (
        JblFetchRun.query.filter_by(status="running")
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )
    if run is None:
        return None
    current = _as_utc(now or _utcnow())
    started = _as_utc(run.started_at)
    if current - started >= timedelta(hours=STALE_RUNNING_HOURS):
        run.status = "failed"
        run.finished_at = current
        run.message = "Fetch was marked failed after staying in progress too long."
        db.session.commit()
        return None
    return run


def _league_state(league):
    state = JblLeagueState.query.filter_by(league=league).first()
    if state is None:
        state = JblLeagueState(league=league)
        db.session.add(state)
        db.session.flush()
    return state


def _ensure_league_states():
    for name in LEAGUE_NAMES:
        _league_state(name)


def _schedule_lookup(schedule_rows):
    lookup = {}
    for row in schedule_rows:
        if row["is_placeholder"]:
            continue
        lookup[game_key(row["starts_at"], row["home_team"], row["away_team"])] = row
    return lookup


def _stored_game_lookup(league):
    lookup = {}
    games = JblGame.query.filter_by(league=league, is_placeholder=False).all()
    for game in games:
        lookup[game_key(game.starts_at, game.home_team, game.away_team)] = {
            "game_number": game.game_number,
            "location": game.location,
            "sub_site": game.sub_site,
        }
    return lookup


def _join_results(results, lookup):
    joined = []
    missing = 0
    for game in results:
        extra = lookup.get(game_key(game["starts_at"], game["home_team"], game["away_team"]))
        if extra is None:
            missing += 1
        joined.append(
            {
                **game,
                "game_number": extra["game_number"] if extra else None,
                "location": extra["location"] if extra else None,
                "sub_site": extra["sub_site"] if extra else None,
                "is_placeholder": False,
            }
        )
    return joined, missing


def _replace_league(league, games, standings_rows, now):
    JblGame.query.filter(
        JblGame.league == league,
        JblGame.is_placeholder.is_(False),
    ).delete(synchronize_session=False)
    JblStanding.query.filter_by(league=league).delete(synchronize_session=False)

    for game in games:
        db.session.add(
            JblGame(
                league=league,
                division=game["division"],
                game_number=game.get("game_number"),
                starts_at=game["starts_at"],
                home_team=game["home_team"],
                away_team=game["away_team"],
                home_score=game["home_score"],
                away_score=game["away_score"],
                location=game.get("location"),
                sub_site=game.get("sub_site"),
                is_played=game["is_played"],
                is_placeholder=False,
                updated_at=now,
            )
        )
    for row in standings_rows:
        db.session.add(
            JblStanding(
                league=league,
                team=row["team"],
                wins=row["wins"],
                losses=row["losses"],
                ties=row["ties"],
                points=row["points"],
                points_for=row["points_for"],
                points_against=row["points_against"],
                updated_at=now,
            )
        )

    state = _league_state(league)
    state.last_success_at = now
    state.last_attempt_at = now
    state.last_status = "ok"
    state.last_error = None
    state.game_count = len(games)
    state.played_count = sum(1 for game in games if game["is_played"])
    state.team_count = len(standings_rows)
    state.stale = False


def _mark_league_failed(league, error, now):
    state = _league_state(league)
    state.last_attempt_at = now
    state.last_status = "failed"
    state.last_error = error
    state.stale = True


def _save_placeholders(schedule_rows, now):
    JblGame.query.filter_by(is_placeholder=True).delete(synchronize_session=False)
    for row in schedule_rows:
        if not row["is_placeholder"]:
            continue
        home = row["home_team"] or f"(placeholder {row['game_number']})"
        away = row["away_team"] or "TBA"
        db.session.add(
            JblGame(
                league=row.get("league"),
                division=row["division"] or "",
                game_number=row["game_number"],
                starts_at=row["starts_at"],
                home_team=home,
                away_team=away,
                home_score=None,
                away_score=None,
                location=row.get("location"),
                sub_site=row.get("sub_site"),
                is_played=False,
                is_placeholder=True,
                updated_at=now,
            )
        )


def _union_results(pulls):
    union = {}
    for pull in pulls:
        for game in pull:
            union[game_key(game["starts_at"], game["home_team"], game["away_team"])] = game
    return list(union.values())


def _fetch_parsed_page(fetch, parse, label):
    last_error = None
    last_html = None
    for attempt in range(MAX_PAGE_ATTEMPTS):
        try:
            last_html = fetch()
            return parse(last_html)
        except Exception as exc:
            last_error = exc
            logger.info("%s attempt %s failed: %s", label, attempt + 1, exc)
    if last_html is None:
        raise ValueError(str(last_error) if last_error else f"{label} fetch failed")
    raise ValueError(f"{last_error} ({page_failure_clues(last_html)})")


def _fetch_verified_league(client, league, league_standings):
    last_error = "Results pull failed"
    clean_pulls = []
    for _attempt in range(MAX_RESULTS_ATTEMPTS):
        try:
            html = client.fetch_results(league)
            rows = parse_results(html)
        except Exception as exc:
            last_error = str(exc)
            continue
        clean_pulls.append(rows)
        union = _union_results(clean_pulls)
        mismatches = standings_mismatches(union, league_standings)
        if not mismatches:
            return union, None
        preview = ", ".join(mismatches[:6])
        extra = "" if len(mismatches) <= 6 else f" and {len(mismatches) - 6} more"
        last_error = f"Standings mismatch for {preview}{extra}"
    if not clean_pulls:
        return None, last_error
    return None, last_error


def run_pull(trigger="cli", force=False, client=None, today=None, notify=True, league=None):
    """Run one paced JBL ingest. Returns the finished JblFetchRun."""
    now = _utcnow()
    target_league = None
    if league:
        target_league = resolve_league(league)
        if target_league is None:
            return JblFetchRun(
                started_at=now,
                finished_at=now,
                status="failed",
                trigger=LEAGUE_TRIGGER,
                message=f"Unknown league: {league}",
            )
        trigger = LEAGUE_TRIGGER

    if not fetch_season_open(today):
        return JblFetchRun(
            started_at=now,
            finished_at=now,
            status="stopped",
            trigger=trigger,
            message="JBL fetches stopped after March 31, 2027.",
        )

    if active_run(now):
        return JblFetchRun(
            started_at=now,
            finished_at=now,
            status="skipped",
            trigger=trigger,
            message="Skipped. A JBL fetch is already running.",
        )

    if not target_league and not force and rerun_blocked(now):
        return JblFetchRun(
            started_at=now,
            finished_at=now,
            status="skipped",
            trigger=trigger,
            message=f"Skipped. A fetch already ran in the last {MIN_RERUN_HOURS} hours.",
        )

    leagues_to_pull = [target_league] if target_league else list(LEAGUE_NAMES)
    client = client or JblClient()
    run = JblFetchRun(started_at=now, status="running", trigger=trigger)
    db.session.add(run)
    db.session.commit()
    _ensure_league_states()
    db.session.commit()

    failed = []
    schedule_rows = None
    try:
        standings_rows = _fetch_parsed_page(
            lambda: client.fetch_standings(leagues_to_pull),
            parse_standings,
            "Standings",
        )
        if not target_league:
            schedule_rows = _fetch_parsed_page(
                client.fetch_schedule,
                parse_schedule,
                "Schedule",
            )
    except Exception as exc:
        run.finished_at = _utcnow()
        run.status = "failed"
        run.request_count = client.request_count
        if target_league:
            run.message = f"Standings fetch failed: {exc}"
        else:
            run.message = f"Standings or schedule fetch failed: {exc}"
        db.session.commit()
        if notify:
            notify_admin_failure(run, [], updated_any_league=False)
        return run

    standings_by_league = {}
    for row in standings_rows:
        standings_by_league.setdefault(row["league"], []).append(row)
    if target_league:
        lookup = _stored_game_lookup(target_league)
    else:
        lookup = _schedule_lookup(schedule_rows)

    ok_count = 0
    for current_league in leagues_to_pull:
        attempt_at = _utcnow()
        league_standings = standings_by_league.get(current_league) or []
        if not league_standings:
            _mark_league_failed(current_league, "Official standings were missing", attempt_at)
            failed.append(f"{current_league}: official standings were missing")
            db.session.commit()
            continue
        results, error = _fetch_verified_league(client, current_league, league_standings)
        if results is None:
            _mark_league_failed(current_league, error, attempt_at)
            failed.append(f"{current_league}: {error}")
            db.session.commit()
            continue
        joined, missing = _join_results(results, lookup)
        if missing:
            logger.info("%s games in %s had no schedule match", missing, current_league)
        _replace_league(current_league, joined, league_standings, attempt_at)
        ok_count += 1
        db.session.commit()

    if schedule_rows is not None:
        _save_placeholders(schedule_rows, _utcnow())
    run.finished_at = _utcnow()
    run.request_count = client.request_count
    run.leagues_ok = ok_count
    run.leagues_failed = len(failed)
    if failed and ok_count:
        run.status = "partial"
        run.message = "Some leagues failed validation. Last good data was kept for those leagues."
    elif failed:
        run.status = "failed"
        run.message = "No league passed validation."
    else:
        run.status = "success"
        if target_league:
            run.message = f"Saved {target_league}."
        else:
            run.message = f"Saved {ok_count} leagues."
    db.session.commit()

    if failed and notify:
        notify_admin_failure(run, failed)
    return run
