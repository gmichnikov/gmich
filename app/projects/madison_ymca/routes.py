"""Madison YMCA schedule pages, favorites, and admin allowlist."""

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from sqlalchemy import func

from app import db
from app.core.admin import admin_required
from app.models import LogEntry, User
from app.projects.madison_ymca.access import is_allowlisted
from app.projects.madison_ymca.constants import SOURCE_SCHEDULE_URL
from app.projects.madison_ymca.favorites import (
    WEEKDAY_CHOICES,
    favorites_for_user,
    parse_remind_weekdays,
    remind_weekdays_for,
    set_remind_weekdays,
    toggle_favorite,
)
from app.projects.madison_ymca.ingest import eastern_today
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaFavorite,
    MadisonYmcaSession,
)
from app.projects.madison_ymca.pages import (
    day_views,
    group_rows_by_day,
    parse_all_days,
    parse_day,
    session_view,
    sessions_for_class,
    sessions_in_window,
)
from app.projects.madison_ymca.parse import clean_text, normalize_class_name
from app.utils.logging import log_project_visit

madison_ymca_bp = Blueprint(
    "madison_ymca",
    __name__,
    url_prefix="/madison-ymca",
    template_folder="templates",
    static_folder="static",
    static_url_path="/madison-ymca/static",
)
madison_ymca_bp.add_app_template_filter(clean_text, "ymca_text")


def _favorite_context():
    can_favorite = is_allowlisted()
    favorites = favorites_for_user(current_user.id) if can_favorite else []
    return {
        "can_favorite": can_favorite,
        "favorites": favorites,
        "favorite_names": {row.name_normalized for row in favorites},
        "weekday_choices": WEEKDAY_CHOICES,
        "remind_weekdays_by_name": {
            row.name_normalized: remind_weekdays_for(row) for row in favorites
        },
    }


def _redirect_back():
    target = request.form.get("next") or request.referrer
    if target and target.startswith("/"):
        return redirect(target)
    if target and request.host_url and target.startswith(request.host_url):
        return redirect(target)
    return redirect(url_for("madison_ymca.index"))


def _schedule_filters(can_favorite):
    today = eastern_today()
    date_value = request.args.get("date")
    all_days = parse_all_days(date_value)
    day = None if all_days else parse_day(date_value, today=today)
    show = "favorites" if can_favorite and request.args.get("show") == "favorites" else "all"
    return today, day, all_days, show


def _has_canceled(rows):
    return any(row["session"].canceled for row in rows)


def _name_query():
    return (request.args.get("q") or "").strip()


def _hide_canceled():
    return request.args.get("hide_canceled") == "1"


def _layout(all_days):
    if all_days and request.args.get("layout") == "calendar":
        return "calendar"
    return "list"


@madison_ymca_bp.route("/")
def index():
    log_project_visit("madison_ymca", "Madison YMCA")
    context = _favorite_context()
    today, day, all_days, show = _schedule_filters(context["can_favorite"])
    names = context["favorite_names"] if show == "favorites" else None
    sessions = sessions_in_window(names=names, day=day)
    rows = [session_view(session) for session in sessions]
    layout = _layout(all_days)
    return render_template(
        "madison_ymca/index.html",
        day=day,
        today=today,
        all_days=all_days,
        show=show,
        days=day_views(today),
        rows=rows,
        day_groups=group_rows_by_day(rows) if layout == "calendar" else [],
        stored_count=MadisonYmcaSession.query.count(),
        source_url=SOURCE_SCHEDULE_URL,
        hide_ended_today=(not all_days and day == today),
        view="schedule",
        name_query=_name_query(),
        hide_canceled=_hide_canceled(),
        has_canceled=_has_canceled(rows),
        layout=layout,
        **context,
    )


@madison_ymca_bp.route("/favorites")
@login_required
def favorites():
    if not is_allowlisted():
        abort(403)
    return redirect(url_for("madison_ymca.index", show="favorites", date="all"))


@madison_ymca_bp.route("/email-settings")
@login_required
def email_settings():
    if not is_allowlisted():
        abort(403)
    log_project_visit("madison_ymca", "Madison YMCA")
    context = _favorite_context()
    return render_template(
        "madison_ymca/email_settings.html",
        source_url=SOURCE_SCHEDULE_URL,
        **context,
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
    today = eastern_today()
    date_value = request.args.get("date")
    all_days = not date_value or parse_all_days(date_value)
    day = None if all_days else parse_day(date_value, today=today)
    sessions = sessions_for_class(name)
    if day is not None:
        sessions = [session for session in sessions if session.session_date == day]
    context = _favorite_context()
    display_name = stored_sessions[0].name if stored_sessions else name
    rows = [session_view(session) for session in sessions]
    layout = _layout(all_days)
    return render_template(
        "madison_ymca/class.html",
        name=display_name,
        name_normalized=display_name.casefold(),
        day=day,
        today=today,
        days=day_views(today),
        rows=rows,
        day_groups=group_rows_by_day(rows) if layout == "calendar" else [],
        stored_count=MadisonYmcaSession.query.count(),
        source_url=SOURCE_SCHEDULE_URL,
        view="class",
        show="all",
        all_days=all_days,
        hide_ended_today=(not all_days and day == today),
        hide_canceled=_hide_canceled(),
        has_canceled=_has_canceled(rows),
        layout=layout,
        **context,
    )


@madison_ymca_bp.route("/favorites/toggle", methods=["POST"])
@login_required
def toggle_favorite_route():
    if not is_allowlisted():
        abort(403)
    name = request.form.get("name")
    if not normalize_class_name(name):
        abort(400)
    toggle_favorite(current_user.id, name)
    return _redirect_back()


@madison_ymca_bp.route("/favorites/reminders", methods=["POST"])
@login_required
def save_favorite_reminders():
    if not is_allowlisted():
        abort(403)
    name = request.form.get("name")
    if not normalize_class_name(name):
        abort(400)
    favorite = set_remind_weekdays(
        current_user.id,
        name,
        parse_remind_weekdays(request.form.getlist("weekday")),
    )
    if favorite is None:
        abort(404)
    return _redirect_back()


@madison_ymca_bp.route("/admin", methods=["GET", "POST"])
@login_required
@admin_required
def admin_allowlist():
    allowlisted_ids = {row.user_id for row in MadisonYmcaAllowlist.query.all()}
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        user = db.session.get(User, user_id) if user_id else None
        if user is None:
            flash("User not found.", "error")
        elif user.id in allowlisted_ids:
            flash("That user is already allowlisted.", "error")
        else:
            db.session.add(
                MadisonYmcaAllowlist(
                    user_id=user.id,
                    created_by_user_id=current_user.id,
                )
            )
            db.session.add(
                LogEntry(
                    project="admin",
                    category="Madison YMCA Allowlist",
                    actor_id=current_user.id,
                    description=(
                        f"{current_user.email} allowlisted {user.email} for Madison YMCA"
                    ),
                )
            )
            db.session.commit()
            flash(f"{user.email} can favorite Madison YMCA classes.", "success")
        return redirect(url_for("madison_ymca.admin_allowlist"))

    available_users = [
        user
        for user in User.query.order_by(User.email).all()
        if user.id not in allowlisted_ids
    ]
    allowlisted = (
        MadisonYmcaAllowlist.query.order_by(MadisonYmcaAllowlist.created_at.desc()).all()
    )
    favorite_counts = dict(
        db.session.query(
            MadisonYmcaFavorite.user_id, func.count(MadisonYmcaFavorite.id)
        )
        .group_by(MadisonYmcaFavorite.user_id)
        .all()
    )
    return render_template(
        "madison_ymca/admin.html",
        available_users=available_users,
        allowlisted=allowlisted,
        favorite_counts=favorite_counts,
    )


@madison_ymca_bp.route("/admin/<int:allowlist_id>/remove", methods=["POST"])
@login_required
@admin_required
def admin_remove_allowlist(allowlist_id):
    row = db.session.get(MadisonYmcaAllowlist, allowlist_id)
    if row is None:
        abort(404)
    email = row.user.email if row.user else f"user {row.user_id}"
    db.session.delete(row)
    db.session.add(
        LogEntry(
            project="admin",
            category="Madison YMCA Allowlist",
            actor_id=current_user.id,
            description=(
                f"{current_user.email} removed {email} from the Madison YMCA allowlist"
            ),
        )
    )
    db.session.commit()
    flash(
        f"{email} can no longer favorite classes or receive YMCA emails. Saved favorites were kept.",
        "success",
    )
    return redirect(url_for("madison_ymca.admin_allowlist"))
