"""Public NJT page. Login is not required to read the trains."""

import logging
from datetime import datetime

from flask import Blueprint, render_template, request

from app.projects.njt.live import (
    LiveError,
    live_board,
    mark_moving,
    train_detail,
    vehicle_positions,
)
from app.projects.njt.schedule import (
    EASTERN,
    ScheduleError,
    commute_day,
    get_feed,
    station_choices,
    terminal_for,
)
from app.projects.njt.stations import station_for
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
        feed = get_feed()
        home = station_for(request.args.get("station"), feed)
        stations = station_choices(feed, terminal["id"], home["name"])
        day = commute_day(now=now, terminal=terminal["id"], home=home["name"], feed=feed)
    except ScheduleError as exc:
        logger.exception("NJT timetable failed")
        home = station_for(None, None)
        stations = [home]
        day = {"morning": [], "evening": []}
        schedule_error = str(exc)

    live_error = None
    live = None
    try:
        live = live_board(now, terminal=terminal["id"], home=home)
    except LiveError as exc:
        logger.warning("NJT live board failed: %s", exc)
        live_error = str(exc)

    moving = set()
    try:
        moving = set(vehicle_positions(now))
    except LiveError as exc:
        logger.warning("NJT vehicle positions failed: %s", exc)
    mark_moving(day["morning"], moving)
    mark_moving(day["evening"], moving)
    if live:
        mark_moving(live.get("trains"), moving)
        mark_moving(live.get("others"), moving)

    return render_template(
        "njt/index.html",
        today_label=now.strftime("%A, %B %-d"),
        terminal=terminal,
        home=home,
        stations=stations,
        morning=day["morning"],
        evening=day["evening"],
        schedule_error=schedule_error,
        live=live,
        live_error=live_error,
        moving=moving,
    )


@njt_bp.route("/train/<train_id>")
def train(train_id):
    """Where one moving train is, and which stops it has already left."""
    log_project_visit("njt", "NJT train")
    terminal = terminal_for(request.args.get("dest"))
    try:
        home = station_for(request.args.get("station"), get_feed())
    except ScheduleError:
        logger.exception("NJT timetable failed")
        home = station_for(None, None)
    error = None
    detail = None
    try:
        detail = train_detail(train_id)
    except LiveError as exc:
        logger.warning("NJT train %s failed: %s", train_id, exc)
        error = str(exc)
    return render_template(
        "njt/train.html",
        terminal=terminal,
        home=home,
        train_id=(train_id or "").strip().upper(),
        detail=detail,
        error=error,
    )
