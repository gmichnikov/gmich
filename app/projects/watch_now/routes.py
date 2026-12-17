import logging

from flask import Blueprint, jsonify, render_template

from app.projects.watch_now.core.leagues import sport_groups
from app.projects.watch_now.core.service import refresh_board
from app.utils.logging import log_project_visit

logger = logging.getLogger(__name__)

watch_now_bp = Blueprint(
    "watch_now",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/watch-now/static",
    url_prefix="/watch-now",
)


@watch_now_bp.route("/")
def index():
    log_project_visit("watch_now", "Watch Now")
    return render_template(
        "watch_now/index.html",
        board=refresh_board(),
        sports=sport_groups(),
    )


@watch_now_bp.route("/api/games")
def api_games():
    return jsonify(refresh_board())
