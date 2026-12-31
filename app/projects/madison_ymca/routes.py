"""Public Madison YMCA schedule pages. Login is not required."""

from flask import Blueprint, abort, render_template, request

from app.projects.madison_ymca.constants import SOURCE_SCHEDULE_URL
from app.projects.madison_ymca.ingest import eastern_today
from app.projects.madison_ymca.models import MadisonYmcaSession
from app.projects.madison_ymca.pages import (
    day_views,
    parse_day,
    session_view,
    sessions_for_class,
    sessions_on_day,
)
from app.projects.madison_ymca.parse import normalize_class_name
from app.utils.logging import log_project_visit

madison_ymca_bp = Blueprint(
    "madison_ymca",
    __name__,
    url_prefix="/madison-ymca",
    template_folder="templates",
    static_folder="static",
    static_url_path="/madison-ymca/static",
)


@madison_ymca_bp.route("/")
def index():
    log_project_visit("madison_ymca", "Madison YMCA")
    today = eastern_today()
    day = parse_day(request.args.get("date"), today=today)
    sessions = sessions_on_day(day)
    return render_template(
        "madison_ymca/index.html",
        day=day,
        today=today,
        days=day_views(today),
        rows=[session_view(session) for session in sessions],
        stored_count=MadisonYmcaSession.query.count(),
        source_url=SOURCE_SCHEDULE_URL,
        hide_ended_today=day == today,
    )


@madison_ymca_bp.route("/class")
def class_schedule():
    log_project_visit("madison_ymca", "Madison YMCA")
    name = normalize_class_name(request.args.get("name"))
    if not name:
        abort(404)
    stored_sessions = sessions_for_class(name, include_ended=True)
    if not stored_sessions and MadisonYmcaSession.query.count():
        abort(404)
    sessions = sessions_for_class(name)
    today = eastern_today()
    return render_template(
        "madison_ymca/class.html",
        name=stored_sessions[0].name if stored_sessions else name,
        days=day_views(today),
        rows=[session_view(session) for session in sessions],
        stored_count=MadisonYmcaSession.query.count(),
        source_url=SOURCE_SCHEDULE_URL,
    )
