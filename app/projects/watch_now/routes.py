import logging

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.admin import admin_required
from app.projects.watch_now.core.leagues import sport_groups
from app.projects.watch_now.core.service import refresh_board
from app.projects.watch_now.core.snapshots import (
    capture_snapshot,
    get_snapshot,
    list_snapshots,
    snapshot_games,
)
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


def _admin_page():
    return current_user.is_authenticated and current_user.is_admin


@watch_now_bp.route("/")
def index():
    log_project_visit("watch_now", "Watch Now")
    return render_template(
        "watch_now/index.html",
        board=refresh_board(),
        sports=sport_groups(),
        can_snapshot=_admin_page(),
    )


@watch_now_bp.route("/api/games")
def api_games():
    return jsonify(refresh_board())


@watch_now_bp.route("/snapshots", methods=["GET", "POST"])
@login_required
@admin_required
def snapshots():
    if request.method == "POST":
        snapshot = capture_snapshot(request.form.get("note"), current_user.id)
        flash("Snapshot saved.")
        return redirect(url_for("watch_now.snapshot_detail", snapshot_id=snapshot.id))
    return render_template(
        "watch_now/snapshots.html",
        snapshots=list_snapshots(),
    )


@watch_now_bp.route("/snapshots/<int:snapshot_id>")
@login_required
@admin_required
def snapshot_detail(snapshot_id):
    snapshot = get_snapshot(snapshot_id)
    if snapshot is None:
        abort(404)
    return render_template(
        "watch_now/snapshot.html",
        snapshot=snapshot,
        games=snapshot_games(snapshot),
    )
