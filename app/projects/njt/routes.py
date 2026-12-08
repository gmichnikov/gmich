"""Public NJT page. Login is not required to read the trains."""

import logging
from datetime import datetime

from flask import Blueprint, render_template, request

from app.projects.njt.live import LiveError, live_board
from app.projects.njt.schedule import EASTERN, ScheduleError, commute_day, terminal_for
from app.utils.logging import log_project_visit

logger = logging.getLogger(__name__)

njt_bp = Blueprint(
    "njt",
    __name__,
    url_prefix="/njt",
    template_folder="templates",
    static_folder="static",
    static_url_path="/njt/static",
)


@njt_bp.route("/")
def index():
    """Today's commute windows, plus the live board for the current direction."""
    log_project_visit("njt", "NJT")
    now = datetime.now(EASTERN)
    terminal = terminal_for(request.args.get("dest"))
    schedule_error = None
    try:
        day = commute_day(now=now, terminal=terminal["id"])
    except ScheduleError as exc:
        logger.exception("NJT timetable failed")
        day = {"morning": [], "evening": []}
        schedule_error = str(exc)

    live_error = None
    live = None
    try:
        live = live_board(now, terminal=terminal["id"])
    except LiveError as exc:
        logger.warning("NJT live board failed: %s", exc)
        live_error = str(exc)

    return render_template(
        "njt/index.html",
        today_label=now.strftime("%A, %B %-d"),
        terminal=terminal,
        morning=day["morning"],
        evening=day["evening"],
        schedule_error=schedule_error,
        live=live,
        live_error=live_error,
    )
