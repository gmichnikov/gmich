"""Public JBL pages. Login is not required."""

from flask import Blueprint, abort, render_template

from app.projects.jbl.constants import (
    FETCH_LAST_DAY,
    LEAGUE_NAMES,
    fetch_season_open,
)
from app.projects.jbl.home import (
    format_updated_at,
    gym_label,
    latest_success_run,
)
from app.projects.jbl.models import JblFetchRun, JblGame, JblLeagueState, JblStanding
from app.projects.jbl.pages import (
    all_towns,
    attach_current_records,
    attach_split_records,
    favorite_game_index,
    games_for_division,
    games_for_gym,
    games_for_team,
    gym_slug_map,
    split_games,
    standings_for_division,
    standing_for_team,
    gyms_for_town,
    towns_for_gym,
    town_cards,
    town_slug_map,
    upcoming_games_for_town,
)
from app.projects.jbl.places import (
    division_from_slug,
    division_slug,
    divisions_for_league,
    grouped_divisions,
    league_for_division,
    league_from_slug,
    league_slug,
    strip_division,
    team_slug,
    town_for_team,
    town_slug,
    gym_slug,
)
from app.utils.logging import log_project_visit

jbl_bp = Blueprint(
    "jbl",
    __name__,
    url_prefix="/jbl",
    template_folder="templates",
    static_folder="static",
    static_url_path="/jbl/static",
)
jbl_bp.add_app_template_filter(gym_label, "jbl_gym")
jbl_bp.add_app_template_filter(league_slug, "jbl_league_slug")
jbl_bp.add_app_template_filter(division_slug, "jbl_division_slug")
jbl_bp.add_app_template_filter(lambda team: strip_division(team)[1], "jbl_division")
jbl_bp.add_app_template_filter(team_slug, "jbl_team_slug")
jbl_bp.add_app_template_filter(town_for_team, "jbl_town")
jbl_bp.add_app_template_filter(lambda team: town_slug(town_for_team(team)), "jbl_town_slug")
jbl_bp.add_app_template_filter(town_slug, "jbl_town_slug_name")
jbl_bp.add_app_template_filter(gym_slug, "jbl_gym_slug")


def _latest_finished_run():
    return (
        JblFetchRun.query.filter(JblFetchRun.status != "running")
        .order_by(JblFetchRun.started_at.desc())
        .first()
    )


def _team_from_slug(slug):
    for row in JblStanding.query.all():
        if team_slug(row.team) == slug:
            return row.team
    return None


@jbl_bp.route("/")
def index():
    log_project_visit("jbl", "JBL")
    last_success = latest_success_run()
    return render_template(
        "jbl/index.html",
        updated_at=format_updated_at(last_success),
        division_groups=grouped_divisions(),
        towns=all_towns(),
        favorite_games=favorite_game_index(),
        fetch_open=fetch_season_open(),
        fetch_last_day=FETCH_LAST_DAY,
        has_data=JblGame.query.filter_by(is_placeholder=False).first() is not None,
    )


@jbl_bp.route("/leagues/<slug>")
def league(slug):
    division = division_from_slug(slug)
    if division is not None:
        log_project_visit("jbl", f"JBL {division}")
        division_games = games_for_division(division)
        games = attach_split_records(split_games(division_games), division_games)
        parent_league = league_for_division(division)
        sibling_divisions = divisions_for_league(parent_league)
        return render_template(
            "jbl/league.html",
            division=division,
            parent_league=parent_league,
            show_parent=len(sibling_divisions) > 1,
            standings=standings_for_division(division),
            upcoming_days=games["upcoming_days"],
            result_days=games["result_days"],
            unscored=games["unscored"],
        )

    name = league_from_slug(slug)
    if name is None:
        abort(404)
    divisions = divisions_for_league(name)
    if len(divisions) < 2:
        abort(404)
    log_project_visit("jbl", f"JBL {name}")
    return render_template(
        "jbl/league_chooser.html",
        league=name,
        divisions=divisions,
    )


@jbl_bp.route("/teams/<slug>")
def team(slug):
    name = _team_from_slug(slug)
    if name is None:
        abort(404)
    log_project_visit("jbl", f"JBL {name}")
    _base, division = strip_division(name)
    history = games_for_division(division) if division else games_for_team(name)
    games = attach_split_records(split_games(games_for_team(name)), history)
    return render_template(
        "jbl/team.html",
        team=name,
        division=division,
        standing=standing_for_team(name),
        standings=standings_for_division(division) if division else [],
        upcoming_days=games["upcoming_days"],
        result_days=games["result_days"],
        unscored=games["unscored"],
    )


@jbl_bp.route("/towns")
def towns():
    log_project_visit("jbl", "JBL towns")
    return render_template("jbl/towns.html", towns=all_towns())


@jbl_bp.route("/towns/<slug>")
def town(slug):
    name = town_slug_map().get(slug)
    if name is None:
        abort(404)
    log_project_visit("jbl", f"JBL {name}")
    upcoming_games = upcoming_games_for_town(name)
    attach_current_records([item["game"] for item in upcoming_games])
    return render_template(
        "jbl/town.html",
        town=name,
        cards=town_cards(name),
        gyms=gyms_for_town(name),
        upcoming_games=upcoming_games,
    )


@jbl_bp.route("/gyms/<slug>")
def gym(slug):
    name = gym_slug_map().get(slug)
    if name is None:
        abort(404)
    log_project_visit("jbl", f"JBL {name}")
    gym_games = games_for_gym(name)
    games = attach_split_records(split_games(gym_games), gym_games)
    return render_template(
        "jbl/gym.html",
        gym=name,
        towns=towns_for_gym(name),
        upcoming_days=games["upcoming_days"],
        result_days=games["result_days"],
        unscored=games["unscored"],
    )


@jbl_bp.route("/status")
def status():
    log_project_visit("jbl", "JBL status")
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
        .limit(40)
        .all()
    )
    last_success = latest_success_run()
    return render_template(
        "jbl/status.html",
        last_run=_latest_finished_run(),
        last_success=last_success,
        leagues=leagues,
        recent_games=recent_games,
        game_count=JblGame.query.filter_by(is_placeholder=False).count(),
        played_count=JblGame.query.filter_by(is_placeholder=False, is_played=True).count(),
        standing_count=JblStanding.query.count(),
        placeholder_count=JblGame.query.filter_by(is_placeholder=True).count(),
        fetch_open=fetch_season_open(),
        fetch_last_day=FETCH_LAST_DAY,
    )
