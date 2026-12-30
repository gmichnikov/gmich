"""Public Chatham HS schedule page. Login is not required."""

from flask import Blueprint, render_template, request

from app.projects.chatham_hs.constants import SOURCE_SCHEDULE_URL
from app.projects.chatham_hs.models import ChathamHsEvent
from app.projects.chatham_hs.pages import (
    filtered_events,
    format_updated_at,
    group_events_by_date,
    latest_run,
    latest_success_run,
    normalize_team,
    normalize_when,
    short_opponent,
    team_label,
)
from app.utils.logging import log_project_visit

chatham_hs_bp = Blueprint(
    "chatham_hs",
    __name__,
    url_prefix="/chatham-hs",
    template_folder="templates",
    static_folder="static",
    static_url_path="/chatham-hs/static",
)
chatham_hs_bp.add_app_template_filter(short_opponent, "chatham_hs_opponent")
chatham_hs_bp.add_app_template_filter(team_label, "chatham_hs_team")


@chatham_hs_bp.route("/")
def index():
    log_project_visit("chatham_hs", "Chatham HS")
    when = normalize_when(request.args.get("when"))
    team = normalize_team(request.args.get("team"))
    events = filtered_events(when=when, team=team)
    last_run = latest_run()
    last_success = latest_success_run()
    stale = bool(last_run and last_run.status != "ok" and last_success)
    return render_template(
        "chatham_hs/index.html",
        when=when,
        team=team,
        days=group_events_by_date(events),
        event_count=len(events),
        stored_count=ChathamHsEvent.query.count(),
        updated_at=format_updated_at(last_success),
        stale=stale,
        last_error=last_run.message if stale else None,
        source_url=SOURCE_SCHEDULE_URL,
    )
