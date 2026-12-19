"""Admin snapshots of the live board, kept so rankings can be reviewed later."""

from app import db
from app.projects.watch_now.core.leagues import LEAGUES
from app.projects.watch_now.core.service import refresh_board
from app.projects.watch_now.models import WatchNowGame, WatchNowSnapshot, WatchNowSnapshotGame

FORMULA_VERSION = "v1"
NOTE_LIMIT = 280


def _clean_note(note):
    text = (note or "").strip()
    if not text:
        return None
    return text[:NOTE_LIMIT]


def capture_snapshot(note, user_id, fetcher=None):
    """Refresh the live board, then freeze every current game."""
    refresh_board(fetcher=fetcher, force=True)
    rows = WatchNowGame.query.order_by(WatchNowGame.excitement.desc()).all()
    snapshot = WatchNowSnapshot(
        note=_clean_note(note),
        formula_version=FORMULA_VERSION,
        game_count=len(rows),
        created_by_user_id=user_id,
    )
    db.session.add(snapshot)
    db.session.flush()
    for row in rows:
        db.session.add(_copy_game(snapshot.id, row))
    db.session.commit()
    return snapshot


def list_snapshots():
    return WatchNowSnapshot.query.order_by(WatchNowSnapshot.captured_at.desc()).all()


def get_snapshot(snapshot_id):
    return db.session.get(WatchNowSnapshot, snapshot_id)


def snapshot_games(snapshot):
    games = sorted(snapshot.games, key=lambda game: (-game.excitement, game.league, game.id))
    return [_review_game(game) for game in games]


def _copy_game(snapshot_id, row):
    return WatchNowSnapshotGame(
        snapshot_id=snapshot_id,
        league=row.league,
        espn_event_id=row.espn_event_id,
        away_team=row.away_team,
        home_team=row.home_team,
        away_rank=row.away_rank,
        home_rank=row.home_rank,
        away_score=row.away_score,
        home_score=row.home_score,
        period=row.period,
        clock_seconds=row.clock_seconds,
        status_name=row.status_name or "",
        down=row.down,
        distance=row.distance,
        is_red_zone=row.is_red_zone,
        excitement=row.excitement,
        reason=row.reason,
        espn_url=row.espn_url or "",
        away_conference_id=row.away_conference_id,
        home_conference_id=row.home_conference_id,
        away_team_id=row.away_team_id,
        home_team_id=row.home_team_id,
        base_excitement=row.base_excitement,
        conference_factor=row.conference_factor,
        closeness=row.closeness,
        urgency=row.urgency,
    )


def _review_game(game):
    league = LEAGUES.get(game.league) or {}
    return {
        "league": game.league,
        "leagueLabel": league.get("label") or game.league,
        "awayTeam": game.away_team,
        "homeTeam": game.home_team,
        "awayRank": game.away_rank,
        "homeRank": game.home_rank,
        "awayScore": game.away_score,
        "homeScore": game.home_score,
        "period": game.period,
        "clockSeconds": game.clock_seconds,
        "statusName": game.status_name,
        "down": game.down,
        "distance": game.distance,
        "isRedZone": game.is_red_zone,
        "excitement": game.excitement,
        "reason": game.reason,
        "espnUrl": game.espn_url,
        "awayConferenceId": game.away_conference_id,
        "homeConferenceId": game.home_conference_id,
        "awayTeamId": game.away_team_id,
        "homeTeamId": game.home_team_id,
        "baseExcitement": game.base_excitement,
        "conferenceFactor": game.conference_factor,
        "closeness": game.closeness,
        "urgency": game.urgency,
    }
