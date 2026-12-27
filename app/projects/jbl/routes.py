"""Public JBL check page. Login is not required."""

from flask import Blueprint, render_template

from app.projects.jbl.constants import (
    FETCH_LAST_DAY,
    LEAGUE_NAMES,
    RECENT_GAMES_LIMIT,
    fetch_season_open,
)
from app.projects.jbl.models import JblFetchRun, JblGame, JblLeagueState, JblStanding
from app.utils.logging import log_project_visit

jbl_bp = Blueprint(
    "jbl",
    __name__,
    url_prefix="/jbl",
    template_folder="templates",
    static_folder="static",
    static_url_path="/jbl/static",
)


def _latest_finished_run():
    return (
        JblFetchRun.query.filter(JblFetchRun.status != "running")
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )


def _latest_success_run():
    return (
        JblFetchRun.query.filter(JblFetchRun.status.in_(["success", "partial"]))
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )


@jbl_bp.route("/")
def index():
    log_project_visit("jbl", "JBL")
    states = {row.league: row for row in JblLeagueState.query.all()}
    leagues = []
    for name in LEAGUE_NAMES:
        state = states.get(name)
        leagues.append(
            {
                "name": name,
                "status": state.last_status if state else "never",
                "stale": True if state is None else state.stale,
                "game_count": state.game_count if state else 0,
                "played_count": state.played_count if state else 0,
                "team_count": state.team_count if state else 0,
                "last_success_at": state.last_success_at if state else None,
                "last_error": state.last_error if state else None,
            }
        )

    recent_games = (
        JblGame.query.filter_by(is_placeholder=False, is_played=True)
        .order_by(JblGame.starts_at.desc())
        .limit(RECENT_GAMES_LIMIT)
        .all()
    )
    return render_template(
        "jbl/index.html",
        last_run=_latest_finished_run(),
        last_success=_latest_success_run(),
        leagues=leagues,
        recent_games=recent_games,
        game_count=JblGame.query.filter_by(is_placeholder=False).count(),
        played_count=JblGame.query.filter_by(is_placeholder=False, is_played=True).count(),
        standing_count=JblStanding.query.count(),
        placeholder_count=JblGame.query.filter_by(is_placeholder=True).count(),
        fetch_open=fetch_season_open(),
        fetch_last_day=FETCH_LAST_DAY,
    )
