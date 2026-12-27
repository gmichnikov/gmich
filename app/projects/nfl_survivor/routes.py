"""NFL Survivor pool routes."""

import os
from datetime import datetime, timedelta
from functools import wraps

import pytz
import requests
from flask import flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app import csrf, db
from app.models import User
from app.projects.nfl_survivor import nfl_survivor_bp
from app.projects.nfl_survivor.forms import (
    AddEntryForm,
    AdminSetPickForm,
    RenameEntryForm,
    SeasonForm,
    TeamSelectionForm,
)
from app.projects.nfl_survivor.log import log_nfl_survivor
from app.projects.nfl_survivor.models import (
    NflSurvivorEmailPref,
    NflSurvivorParticipant,
    NflSurvivorPick,
    NflSurvivorSeason,
    NflSurvivorSpread,
    NflSurvivorWeekSetting,
    NflSurvivorWeeklyResult,
)
from app.projects.nfl_survivor.results import (
    fetch_results_for_week as _fetch_results_for_week,
    update_weekly_results,
)
from app.projects.nfl_survivor.utils import (
    UTC,
    ACTIVE_ENTRY_SESSION_KEY,
    REMINDER_WEEKDAY_LABELS,
    PICK_SLOT_1,
    PICK_SLOT_2,
    build_entry_pick_history,
    build_week_pick_cell,
    calculate_game_week,
    clear_active_entry,
    default_entry_name_for_user,
    entry_log_description,
    auto_pick_reason_label,
    choose_last_game_auto_pick,
    entry_week_picks,
    format_week_choice_label,
    get_active_season,
    get_current_pick_week,
    get_user_entries,
    is_join_open,
    is_two_pick_week,
    is_week_picks_revealed,
    is_pick_correct,
    is_scheduled_spreads_day,
    is_team_kickoff_locked,
    is_week_pickable,
    last_game_auto_pick_info,
    load_nfl_teams,
    load_nfl_teams_as_dict,
    load_nfl_teams_as_pairs,
    map_team_names_to_ids,
    normalize_entry_name,
    parse_eastern_datetime,
    parse_reminder_weekday,
    participant_correct_picks_count,
    participant_is_eliminated,
    participant_wrong_picks_count,
    pick_slot_label,
    pick_slot_value,
    picks_by_slot,
    reminder_weekday_choices,
    required_pick_slots,
    resolve_active_entry,
    set_active_entry,
    teams_available_for_week,
    team_pick_choices,
    two_pick_enable_reason_label,
    two_pick_enable_status,
    two_pick_weeks_for_season,
    used_team_ids_for_slot,
    validate_entry_name,
    week_picks_complete,
)

EASTERN = pytz.timezone("US/Eastern")
PROJECT = "nfl_survivor"
NS_INLINE_ERROR_KEY = "ns_inline_error"


def _set_inline_error(message):
    session[NS_INLINE_ERROR_KEY] = message


def _pop_inline_error():
    return session.pop(NS_INLINE_ERROR_KEY, None)


NS_OPEN_ADD_ENTRY_KEY = "ns_open_add_entry"


def _set_open_add_entry():
    session[NS_OPEN_ADD_ENTRY_KEY] = True


def _pop_open_add_entry():
    return session.pop(NS_OPEN_ADD_ENTRY_KEY, False)


def _default_pool_url(season, user_entries):
    if not user_entries:
        return url_for("nfl_survivor.index")
    current_week = get_current_pick_week(season)
    if current_week > season.max_weeks:
        return url_for("nfl_survivor.view_picks")
    return url_for("nfl_survivor.pick")


def _post_join_redirect(season):
    user_entries = get_user_entries(season, current_user.id)
    if user_entries:
        return redirect(request.referrer or url_for("nfl_survivor.pick"))
    return redirect(url_for("nfl_survivor.index"))


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            _set_inline_error("You do not have permission to access this page.")
            return redirect(url_for("nfl_survivor.index"))
        return view(*args, **kwargs)

    return wrapped


def _season_context(season):
    user_entries = []
    active_entry = None
    if season and current_user.is_authenticated:
        user_entries = get_user_entries(season, current_user.id)
        active_entry = resolve_active_entry(season, current_user.id)

    return {
        "season": season,
        "user_entries": user_entries,
        "has_entries": bool(user_entries),
        "active_entry": active_entry,
        "show_entry_switcher": len(user_entries) > 1,
        "join_open": season and is_join_open(season),
    }


def _require_season():
    season = get_active_season()
    if not season:
        return None
    return season


def _require_active_entry(season):
    entry = resolve_active_entry(season, current_user.id)
    if not entry:
        return None
    return entry


def _get_owned_entry(season, participant_id):
    return NflSurvivorParticipant.query.filter_by(
        id=participant_id, season_id=season.id, user_id=current_user.id
    ).first()


def _participants_for_season(season):
    return (
        NflSurvivorParticipant.query.filter_by(season_id=season.id)
        .join(User)
        .order_by(NflSurvivorParticipant.display_name.asc())
        .all()
    )


def _participant_filter_kwargs():
    kwargs = {}
    if request.args.get("unpaid") == "1":
        kwargs["unpaid"] = 1
    if request.args.get("needs_pick") == "1":
        kwargs["needs_pick"] = 1
    return kwargs


def _apply_payment_updates(season, participants):
    paid_ids = {int(value) for value in request.form.getlist("paid")}
    changes = []
    for participant in participants:
        new_paid = participant.id in paid_ids
        if participant.has_paid == new_paid:
            continue
        participant.has_paid = new_paid
        changes.append(
            f'{participant.display_name}: {"paid" if new_paid else "unpaid"}'
        )

    if changes:
        log_nfl_survivor(
            "Payments",
            (
                f"{current_user.full_name} updated payment status "
                f"({season.name}): {', '.join(changes)}"
            ),
        )
        db.session.commit()
        flash("Payment status updated.")
    else:
        flash("No changes to save.")


def _parse_pick_slot(raw_slot, season, week):
    try:
        slot = int(raw_slot)
    except (TypeError, ValueError):
        slot = PICK_SLOT_1
    if slot not in required_pick_slots(season, week):
        return None
    return slot


def _slot_pick_form(season, week, slot, available_teams, existing_pick=None):
    form = TeamSelectionForm()
    form.team_choice.choices = team_pick_choices(season, week, available_teams)
    form.week.data = str(week)
    form.slot.data = str(slot)
    two_pick = is_two_pick_week(season, week)
    label = pick_slot_label(slot, two_pick=two_pick)
    if existing_pick:
        form.team_choice.data = existing_pick.team
        form.submit.label.text = f"Update {label.lower()}" if two_pick else "Update pick"
        form.team_choice.label.text = "Change to"
    elif two_pick:
        form.submit.label.text = f"Submit {label.lower()}"
        form.team_choice.label.text = label
    return form


def _spread_favored_class(spread_value):
    if spread_value <= -8:
        return "ns-spread-favored-3"
    if spread_value <= -5:
        return "ns-spread-favored-2"
    if spread_value <= -0.5:
        return "ns-spread-favored-1"
    return ""


@nfl_survivor_bp.app_template_filter("ns_spread_class")
def ns_spread_class_filter(spread_value):
    return _spread_favored_class(spread_value)


@nfl_survivor_bp.context_processor
def nfl_survivor_template_context():
    ctx = {
        "ns_inline_error": _pop_inline_error(),
        "ns_open_add_entry": _pop_open_add_entry(),
        "pool_home_url": url_for("nfl_survivor.index"),
        "show_unpaid_banner": False,
        "show_add_entry": False,
        "add_entry_form": None,
        "show_email_reminders": False,
        "email_reminder_value": "",
        "email_reminder_choices": reminder_weekday_choices(),
    }
    season = get_active_season()
    if season and current_user.is_authenticated:
        user_entries = get_user_entries(season, current_user.id)
        active_entry = resolve_active_entry(season, current_user.id)
        ctx["pool_home_url"] = _default_pool_url(season, user_entries)
        ctx["show_unpaid_banner"] = (
            active_entry is not None and not active_entry.has_paid
        )
        if user_entries:
            pref = NflSurvivorEmailPref.query.filter_by(
                user_id=current_user.id
            ).first()
            ctx["show_email_reminders"] = True
            weekday = pref.reminder_weekday if pref else None
            ctx["email_reminder_value"] = "" if weekday is None else str(weekday)
        if is_join_open(season) and user_entries:
            add_entry_form = AddEntryForm()
            add_entry_form.display_name.data = default_entry_name_for_user(
                season, current_user
            )
            ctx["add_entry_form"] = add_entry_form
            ctx["show_add_entry"] = True
    return ctx


@nfl_survivor_bp.route("/")
@login_required
def index():
    season = get_active_season()
    ctx = _season_context(season)
    if season and ctx["has_entries"]:
        return redirect(_default_pool_url(season, ctx["user_entries"]))

    add_entry_form = AddEntryForm()
    if season:
        add_entry_form.display_name.data = default_entry_name_for_user(
            season, current_user
        )
    return render_template(
        "nfl_survivor/index.html",
        add_entry_form=add_entry_form,
        **ctx,
    )


@nfl_survivor_bp.route("/join", methods=["POST"])
@login_required
def join():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    if not is_join_open(season):
        return redirect(url_for("nfl_survivor.index"))

    form = AddEntryForm()
    if not form.validate_on_submit():
        _set_inline_error("Could not add entry.")
        if get_user_entries(season, current_user.id):
            _set_open_add_entry()
        return _post_join_redirect(season)

    raw_name = normalize_entry_name(form.display_name.data)
    display_name = raw_name or default_entry_name_for_user(season, current_user)
    display_name, error = validate_entry_name(season.id, display_name)
    if error:
        _set_inline_error(error)
        if get_user_entries(season, current_user.id):
            _set_open_add_entry()
        return _post_join_redirect(season)

    entry = NflSurvivorParticipant(
        season_id=season.id,
        user_id=current_user.id,
        display_name=display_name,
    )
    db.session.add(entry)
    db.session.flush()
    set_active_entry(entry.id)
    log_nfl_survivor(
        "Join",
        (
            f"{current_user.full_name} added {entry_log_description(entry)} "
            f"to {season.name}"
        ),
    )
    db.session.commit()
    return redirect(url_for("nfl_survivor.pick"))


@nfl_survivor_bp.route("/email-reminders", methods=["POST"])
@login_required
def email_reminders():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))
    if not get_user_entries(season, current_user.id):
        return redirect(url_for("nfl_survivor.index"))

    try:
        weekday = parse_reminder_weekday(request.form.get("reminder_weekday", ""))
    except ValueError:
        _set_inline_error("Choose a valid reminder day.")
        return redirect(request.referrer or url_for("nfl_survivor.pick"))

    pref = NflSurvivorEmailPref.query.filter_by(user_id=current_user.id).first()
    previous = pref.reminder_weekday if pref else None
    if pref is None:
        pref = NflSurvivorEmailPref(user_id=current_user.id)
        db.session.add(pref)
    pref.reminder_weekday = weekday

    if previous != weekday:
        if weekday is None:
            change = "turned off email reminders"
        else:
            change = f"set email reminders to {REMINDER_WEEKDAY_LABELS[weekday]}"
        log_nfl_survivor(
            "Email Reminders",
            f"{current_user.full_name} {change} ({season.name})",
        )
    db.session.commit()
    return redirect(request.referrer or url_for("nfl_survivor.pick"))


@nfl_survivor_bp.route("/switch-entry", methods=["POST"])
@login_required
def switch_entry():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    try:
        participant_id = int(request.form.get("participant_id", ""))
    except (TypeError, ValueError):
        return redirect(request.referrer or url_for("nfl_survivor.index"))

    entry = _get_owned_entry(season, participant_id)
    if not entry:
        return redirect(request.referrer or url_for("nfl_survivor.index"))

    set_active_entry(entry.id)
    return redirect(request.referrer or url_for("nfl_survivor.pick"))


@nfl_survivor_bp.route("/entry/<int:participant_id>/rename", methods=["POST"])
@admin_required
def rename_entry(participant_id):
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    entry = NflSurvivorParticipant.query.filter_by(
        id=participant_id, season_id=season.id
    ).first()
    if not entry:
        flash("Entry not found.")
        return redirect(url_for("nfl_survivor.admin_view_participants"))

    form = RenameEntryForm()
    if not form.validate_on_submit():
        flash("Could not rename entry.")
        return redirect(url_for("nfl_survivor.admin_view_participants"))

    display_name, error = validate_entry_name(
        season.id, form.display_name.data, exclude_participant_id=entry.id
    )
    if error:
        flash(error)
        return redirect(url_for("nfl_survivor.admin_view_participants"))

    old_name = entry.display_name
    entry.display_name = display_name
    log_nfl_survivor(
        "Rename Entry",
        (
            f'{current_user.full_name} renamed entry "{old_name}" to "{display_name}" '
            f"({entry.user.full_name}, {season.name})"
        ),
    )
    db.session.commit()
    flash(f'Entry renamed to "{display_name}".')
    return redirect(url_for("nfl_survivor.admin_view_participants"))


@nfl_survivor_bp.route("/pick", methods=["GET", "POST"])
@login_required
def pick():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))
    entry = _require_active_entry(season)
    if not entry:
        return redirect(url_for("nfl_survivor.index"))

    current_week = get_current_pick_week(season)
    if current_week > season.max_weeks:
        return redirect(url_for("nfl_survivor.view_picks"))

    entry_eliminated = participant_is_eliminated(entry)

    try:
        selected_week = int(request.args.get("week", current_week))
    except (TypeError, ValueError):
        selected_week = current_week
    if selected_week < current_week or selected_week > season.max_weeks:
        selected_week = current_week

    previous_picks = NflSurvivorPick.query.filter_by(
        participant_id=entry.id
    ).all()
    team_lookup = load_nfl_teams_as_dict()
    two_pick = is_two_pick_week(season, selected_week)
    required_slots = required_pick_slots(season, selected_week)

    form = TeamSelectionForm()
    if request.method == "POST":
        try:
            posted_week = int(request.form.get("week", selected_week))
        except (TypeError, ValueError):
            posted_week = selected_week
        posted_slot = _parse_pick_slot(
            request.form.get("slot", PICK_SLOT_1), season, posted_week
        ) or PICK_SLOT_1
        posted_used = used_team_ids_for_slot(
            previous_picks, posted_week, posted_slot
        )
        form.team_choice.choices = team_pick_choices(
            season,
            posted_week,
            teams_available_for_week(season, posted_week, posted_used),
        )

    if form.validate_on_submit() and not entry_eliminated:
        week_num = int(form.week.data)
        slot = _parse_pick_slot(form.slot.data, season, week_num)
        if slot is None:
            _set_inline_error("That pick slot is not valid for this week.")
            return redirect(url_for("nfl_survivor.pick", week=week_num))

        used_ids = used_team_ids_for_slot(previous_picks, week_num, slot)
        allowed_teams = teams_available_for_week(season, week_num, used_ids)
        allowed_ids = {t[0] for t in allowed_teams}

        if form.team_choice.data not in allowed_ids:
            _set_inline_error("That team is not available for this week.")
            return redirect(url_for("nfl_survivor.pick", week=week_num))

        if not is_week_pickable(season, week_num):
            _set_inline_error("That week's pick deadline has passed.")
            return redirect(url_for("nfl_survivor.pick", week=week_num))

        if is_team_kickoff_locked(season, week_num, form.team_choice.data):
            _set_inline_error("That team's game has already started.")
            return redirect(url_for("nfl_survivor.pick", week=week_num))

        existing_pick = NflSurvivorPick.query.filter_by(
            participant_id=entry.id, week=week_num, slot=slot
        ).first()
        slot_label = pick_slot_label(slot, two_pick=is_two_pick_week(season, week_num))
        if existing_pick and is_team_kickoff_locked(
            season, week_num, existing_pick.team
        ):
            _set_inline_error(
                f"Your {slot_label.lower()} for this week is locked — that game has started."
            )
            return redirect(url_for("nfl_survivor.pick", week=week_num))

        team_lookup_for_log = load_nfl_teams_as_dict()
        team_name = team_lookup_for_log.get(
            form.team_choice.data, form.team_choice.data
        )
        slot_phrase = (
            f" {slot_label.lower()}" if is_two_pick_week(season, week_num) else " pick"
        )
        if existing_pick:
            old_team_name = team_lookup_for_log.get(
                existing_pick.team, existing_pick.team
            )
            if existing_pick.team != form.team_choice.data:
                pick_description = (
                    f"{current_user.full_name} changed week {week_num}{slot_phrase} from "
                    f"{old_team_name} to {team_name} for {entry_log_description(entry)} "
                    f"({season.name})"
                )
            else:
                pick_description = (
                    f"{current_user.full_name} kept week {week_num}{slot_phrase}: "
                    f"{team_name} for {entry_log_description(entry)} ({season.name})"
                )
            existing_pick.team = form.team_choice.data
        else:
            db.session.add(
                NflSurvivorPick(
                    season_id=season.id,
                    participant_id=entry.id,
                    week=week_num,
                    slot=slot,
                    team=form.team_choice.data,
                )
            )
            pick_description = (
                f"{current_user.full_name} picked {team_name} for week {week_num}"
                f"{slot_phrase} for {entry_log_description(entry)} ({season.name})"
            )

        log_nfl_survivor("Pick", pick_description)
        db.session.commit()
        return redirect(url_for("nfl_survivor.pick", week=week_num))

    week_closed = not is_week_pickable(season, selected_week)
    week_picks = picks_by_slot(
        [pick for pick in previous_picks if pick.week == selected_week]
    )
    slot_cards = []
    any_open_submit = False
    any_updating = False
    for slot in required_slots:
        existing_pick = week_picks.get(slot)
        pick_locked = (
            existing_pick is not None
            and is_team_kickoff_locked(season, selected_week, existing_pick.team)
        )
        used_ids = used_team_ids_for_slot(previous_picks, selected_week, slot)
        available_teams = teams_available_for_week(
            season, selected_week, used_ids
        )
        slot_form = _slot_pick_form(
            season,
            selected_week,
            slot,
            available_teams,
            existing_pick=existing_pick,
        )
        updating_pick = (
            existing_pick is not None
            and not pick_locked
            and not week_closed
            and not entry_eliminated
        )
        can_submit = (
            not pick_locked and not week_closed and not entry_eliminated
        )
        if can_submit:
            any_open_submit = True
        if updating_pick:
            any_updating = True
        slot_cards.append(
            {
                "slot": slot,
                "label": pick_slot_label(slot, two_pick=two_pick),
                "form": slot_form,
                "existing_pick": existing_pick,
                "picked_team": (
                    team_lookup.get(existing_pick.team, existing_pick.team)
                    if existing_pick
                    else None
                ),
                "pick_locked": pick_locked,
                "available_teams": available_teams,
                "updating_pick": updating_pick,
                "can_submit": can_submit,
            }
        )

    spreads = (
        NflSurvivorSpread.query.filter_by(season_id=season.id, week=selected_week)
        .order_by(NflSurvivorSpread.game_time)
        .all()
    )
    for spread in spreads:
        game_time = spread.game_time
        if game_time.tzinfo is None:
            game_time = UTC.localize(game_time)
        spread.game_time = game_time.astimezone(EASTERN)

    last_updated = (
        db.session.query(db.func.max(NflSurvivorSpread.update_time))
        .filter_by(season_id=season.id, week=selected_week)
        .scalar()
    )
    last_updated_time = None
    if last_updated:
        if last_updated.tzinfo is None:
            last_updated = UTC.localize(last_updated)
        last_updated_time = last_updated.astimezone(EASTERN)

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/pick.html",
        spreads=spreads,
        last_updated_time=last_updated_time,
        current_week=current_week,
        selected_week=selected_week,
        week_closed=week_closed,
        team_lookup=team_lookup,
        entry_eliminated=entry_eliminated,
        two_pick=two_pick,
        slot_cards=slot_cards,
        week_picks_complete=week_picks_complete(week_picks, season, selected_week),
        any_open_submit=any_open_submit,
        any_updating=any_updating,
        **ctx,
    )


@nfl_survivor_bp.route("/your-picks")
@login_required
def your_picks():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))
    entry = _require_active_entry(season)
    if not entry:
        return redirect(url_for("nfl_survivor.index"))

    pick_history = build_entry_pick_history(season, entry)
    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/your_picks.html",
        pick_history=pick_history,
        **ctx,
    )


@nfl_survivor_bp.route("/view-picks")
@login_required
def view_picks():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))
    if not _require_active_entry(season):
        return redirect(url_for("nfl_survivor.index"))

    current_week = get_current_pick_week(season)
    participants = _participants_for_season(season)
    team_lookup = load_nfl_teams_as_dict()

    wrong_picks_count = {}
    correct_picks_count = {}
    for participant in participants:
        wrong_picks_count[participant.id] = participant_wrong_picks_count(participant)
        correct_picks_count[participant.id] = participant_correct_picks_count(
            participant
        )

    sorted_participants = sorted(
        participants,
        key=lambda participant: (
            wrong_picks_count.get(participant.id, 0),
            -correct_picks_count.get(participant.id, 0),
            participant.display_name.lower(),
        ),
    )

    all_picks = {}
    two_pick_weeks = two_pick_weeks_for_season(season)
    last_possible = min(max(current_week, 1), season.max_weeks)
    for week in range(1, last_possible + 1):
        if not is_week_picks_revealed(season, week):
            continue
        all_picks[week] = {}
        picks_for_week = NflSurvivorPick.query.filter_by(
            season_id=season.id, week=week
        ).all()
        picks_by_entry = {}
        for pick in picks_for_week:
            picks_by_entry.setdefault(pick.participant_id, []).append(pick)
        two_pick = week in two_pick_weeks
        for participant in participants:
            all_picks[week][participant.id] = build_week_pick_cell(
                picks_by_entry.get(participant.id, []),
                team_lookup,
                two_pick=two_pick,
            )

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/view_picks.html",
        all_picks=all_picks,
        sorted_participants=sorted_participants,
        wrong_picks_count=wrong_picks_count,
        **ctx,
    )


@nfl_survivor_bp.route("/admin", methods=["GET", "POST"])
@admin_required
def admin():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    teams = load_nfl_teams()
    current_week = get_current_pick_week(season) - 1
    if current_week < 1:
        current_week = 1

    if request.method == "POST":
        for team in teams:
            team_id = team["id"]
            result = request.form.get(f"result_{team_id}")
            weekly_result = NflSurvivorWeeklyResult.query.filter_by(
                season_id=season.id, week=current_week, team=team_id
            ).first()
            if weekly_result:
                weekly_result.result = result
            else:
                db.session.add(
                    NflSurvivorWeeklyResult(
                        season_id=season.id,
                        week=current_week,
                        team=team_id,
                        result=result,
                    )
                )

        all_picks = NflSurvivorPick.query.filter_by(
            season_id=season.id, week=current_week
        ).all()
        for pick in all_picks:
            pick.is_correct = is_pick_correct(season.id, pick.team, current_week)

        log_nfl_survivor(
            "Set Results",
            f"{current_user.full_name} set results for week {current_week} ({season.name})",
        )
        db.session.commit()
        flash("Weekly results updated.")
        return redirect(url_for("nfl_survivor.view_picks"))

    existing_results = {
        result.team: result.result
        for result in NflSurvivorWeeklyResult.query.filter_by(
            season_id=season.id, week=current_week
        ).all()
    }
    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin.html",
        teams=teams,
        week=current_week,
        existing_results=existing_results,
        **ctx,
    )


@nfl_survivor_bp.route("/admin/set-pick", methods=["GET", "POST"])
@admin_required
def admin_set_pick():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    participants = _participants_for_season(season)
    form = AdminSetPickForm()
    form.participant_id.choices = [
        (p.id, p.display_name) for p in participants
    ]
    form.week.choices = [(str(w), str(w)) for w in range(1, season.max_weeks + 1)]
    form.slot.choices = [("1", "Pick 1"), ("2", "Pick 2")]
    form.team.choices = load_nfl_teams_as_pairs()

    if form.validate_on_submit():
        participant_id = form.participant_id.data
        week_num = int(form.week.data)
        slot = _parse_pick_slot(form.slot.data, season, week_num)
        participant = NflSurvivorParticipant.query.filter_by(
            id=participant_id, season_id=season.id
        ).first()
        if not participant:
            flash("Entry not found.")
            return redirect(url_for("nfl_survivor.admin_set_pick"))
        if slot is None:
            flash("Pick 2 is only available in a two-pick week.")
            return redirect(url_for("nfl_survivor.admin_set_pick"))

        existing_pick = NflSurvivorPick.query.filter_by(
            participant_id=participant_id, week=week_num, slot=slot
        ).first()
        other_slot_pick = NflSurvivorPick.query.filter_by(
            participant_id=participant_id,
            week=week_num,
            slot=PICK_SLOT_2 if slot == PICK_SLOT_1 else PICK_SLOT_1,
        ).first()
        if other_slot_pick and other_slot_pick.team == form.team.data:
            flash("That entry already has this team in the other pick slot.")
            return redirect(url_for("nfl_survivor.admin_set_pick"))

        team_lookup = load_nfl_teams_as_dict()
        team_name = team_lookup.get(form.team.data, form.team.data)
        entry_label = entry_log_description(participant)
        two_pick = is_two_pick_week(season, week_num)
        slot_label = pick_slot_label(slot, two_pick=two_pick)
        slot_phrase = f" {slot_label.lower()}" if two_pick else " pick"
        if existing_pick:
            old_team_name = team_lookup.get(existing_pick.team, existing_pick.team)
            if existing_pick.team != form.team.data:
                pick_description = (
                    f"Admin {current_user.full_name} changed{slot_phrase} for "
                    f"{entry_label} week {week_num} from {old_team_name} "
                    f"to {team_name} ({season.name})"
                )
            else:
                pick_description = (
                    f"Admin {current_user.full_name} set{slot_phrase} for "
                    f"{entry_label} week {week_num}: {team_name} ({season.name})"
                )
            existing_pick.team = form.team.data
        else:
            db.session.add(
                NflSurvivorPick(
                    season_id=season.id,
                    participant_id=participant_id,
                    week=week_num,
                    slot=slot,
                    team=form.team.data,
                )
            )
            pick_description = (
                f"Admin {current_user.full_name} set{slot_phrase} for "
                f"{entry_label} week {week_num}: {team_name} ({season.name})"
            )

        log_nfl_survivor("Pick", pick_description)
        db.session.commit()
        flash("Pick set successfully.")
        return redirect(url_for("nfl_survivor.admin_set_pick"))

    ctx = _season_context(season)
    return render_template("nfl_survivor/admin_set_pick.html", form=form, **ctx)


@nfl_survivor_bp.route("/admin/view-picks")
@admin_required
def admin_view_picks():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    current_week = get_current_pick_week(season)
    team_lookup = load_nfl_teams_as_dict()
    participants = _participants_for_season(season)
    picks_this_week = {}
    for pick in NflSurvivorPick.query.filter_by(
        season_id=season.id, week=current_week
    ).all():
        picks_this_week.setdefault(pick.participant_id, []).append(pick)
    two_pick = is_two_pick_week(season, current_week)

    picks = []
    for participant in participants:
        entry_picks = picks_this_week.get(participant.id, [])
        cell = build_week_pick_cell(entry_picks, team_lookup, two_pick=two_pick)
        eliminated = participant_is_eliminated(participant)
        needs_pick = not eliminated and not week_picks_complete(
            entry_picks, season, current_week
        )
        team_name = cell["team"] or "Not Picked"
        picks.append(
            {
                "name": participant.display_name,
                "email": participant.user.email,
                "team_name": team_name,
                "cell": cell,
                "is_correct": cell["is_correct"],
                "needs_pick": needs_pick,
                "eliminated": eliminated,
            }
        )

    picks.sort(key=lambda row: (not row["needs_pick"], row["name"].lower()))
    needs_pick_emails = sorted(
        {row["email"] for row in picks if row["needs_pick"] and row["email"]}
    )
    alive_count = sum(1 for row in picks if not row["eliminated"])

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_view_picks.html",
        picks=picks,
        week=current_week,
        two_pick=two_pick,
        alive_count=alive_count,
        needs_pick_count=sum(1 for row in picks if row["needs_pick"]),
        needs_pick_emails=needs_pick_emails,
        **ctx,
    )


def _parse_admin_week(season, raw_week):
    try:
        week = int(raw_week)
    except (TypeError, ValueError):
        return None
    if week < 1 or week > season.max_weeks:
        return None
    return week


def _default_admin_week(season):
    current_week = get_current_pick_week(season)
    return max(1, min(current_week, season.max_weeks))


def _admin_week_choices(season):
    return [
        {"week": week, "label": format_week_choice_label(season, week)}
        for week in range(1, season.max_weeks + 1)
    ]


def _auto_pick_preview(season, week):
    if is_two_pick_week(season, week):
        return {
            "two_pick_blocked": True,
            "last_game": {"found": False, "reason": "two_pick"},
            "rows": [],
            "assignments": [],
            "already_picked_count": 0,
            "eliminated_count": 0,
        }
    last_game = last_game_auto_pick_info(season, week)
    rows = []
    assignments = []
    already_picked_count = 0
    eliminated_count = 0
    two_pick_blocked = False
    for participant in _participants_for_season(season):
        if participant_is_eliminated(participant):
            eliminated_count += 1
            continue
        if _participant_made_pick_for_week(participant.id, week):
            already_picked_count += 1
            continue
        used = _get_previously_picked_team_names(participant.id, week)
        team_name, reason = choose_last_game_auto_pick(used, last_game)
        will_assign = team_name is not None
        row = {
            "participant": participant,
            "name": participant.display_name,
            "owner": participant.user.full_name or participant.user.email,
            "team_name": team_name,
            "reason": reason,
            "reason_label": auto_pick_reason_label(reason),
            "will_assign": will_assign,
        }
        rows.append(row)
        if will_assign:
            assignments.append(row)
    return {
        "last_game": last_game,
        "rows": rows,
        "assignments": assignments,
        "already_picked_count": already_picked_count,
        "eliminated_count": eliminated_count,
        "two_pick_blocked": two_pick_blocked,
    }


@nfl_survivor_bp.route("/admin/auto-pick", methods=["GET", "POST"])
@admin_required
def admin_auto_pick():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    if request.method == "POST":
        week_number = _parse_admin_week(
            season, request.form.get("week_number")
        )
        if week_number is None:
            flash("Choose a valid week.")
            return redirect(url_for("nfl_survivor.admin_auto_pick"))
        if request.form.get("confirm") != "ASSIGN":
            flash("Confirm auto picks from the preview before assigning.")
            return redirect(
                url_for("nfl_survivor.admin_auto_pick", week=week_number)
            )

        preview = _auto_pick_preview(season, week_number)
        if preview.get("two_pick_blocked"):
            flash(
                f"Week {week_number} is a two-pick week. Auto pick is off; "
                "everyone is expected to make both picks."
            )
            return redirect(
                url_for("nfl_survivor.admin_auto_pick", week=week_number)
            )
        name_to_id = map_team_names_to_ids()
        assigned = 0
        for row in preview["assignments"]:
            participant = row["participant"]
            team_id = name_to_id.get(row["team_name"])
            if not team_id:
                continue
            if _participant_made_pick_for_week(participant.id, week_number):
                continue
            db.session.add(
                NflSurvivorPick(
                    season_id=season.id,
                    participant_id=participant.id,
                    week=week_number,
                    slot=PICK_SLOT_1,
                    team=team_id,
                    is_correct=None,
                )
            )
            log_nfl_survivor(
                "Pick",
                f"Auto-pick: {current_user.full_name} assigned {row['team_name']} "
                f"({row['reason']}) to {entry_log_description(participant)} "
                f"for week {week_number} ({season.name})",
            )
            assigned += 1

        db.session.commit()
        if assigned:
            flash(
                f"Assigned last-game auto picks to {assigned} "
                f"{'entry' if assigned == 1 else 'entries'} for week {week_number}."
            )
        else:
            flash(f"Nothing to assign for week {week_number}.")
        return redirect(
            url_for("nfl_survivor.admin_auto_pick", week=week_number)
        )

    week_number = _parse_admin_week(season, request.args.get("week"))
    if week_number is None:
        week_number = _default_admin_week(season)

    preview = _auto_pick_preview(season, week_number)
    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_auto_pick.html",
        selected_week=week_number,
        week_choices=_admin_week_choices(season),
        last_game=preview["last_game"],
        preview_rows=preview["rows"],
        assignment_count=len(preview["assignments"]),
        already_picked_count=preview["already_picked_count"],
        eliminated_count=preview["eliminated_count"],
        two_pick_blocked=preview.get("two_pick_blocked", False),
        **ctx,
    )


@nfl_survivor_bp.route("/admin/auto-update", methods=["GET", "POST"])
@admin_required
def auto_update():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    if request.method == "POST":
        week_number = _parse_admin_week(season, request.form.get("week_number"))
        if week_number is None:
            flash("Choose a valid week.")
            return redirect(url_for("nfl_survivor.auto_update"))
        try:
            results = _fetch_results_for_week(season, week_number)
            _update_weekly_results(season, week_number, results)
            flash(f"Weekly results updated for week {week_number}.")
        except Exception as exc:
            log_nfl_survivor(
                "Auto Update",
                f"{current_user.full_name} auto-update failed for week "
                f"{week_number} ({season.name}): {exc}",
            )
            db.session.commit()
            flash(f"Error updating results: {exc}")
        return redirect(url_for("nfl_survivor.auto_update", week=week_number))

    week_number = _parse_admin_week(season, request.args.get("week"))
    if week_number is None:
        week_number = _default_admin_week(season)

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/auto_update.html",
        selected_week=week_number,
        week_choices=_admin_week_choices(season),
        **ctx,
    )


@nfl_survivor_bp.route("/admin/test-reminder", methods=["GET", "POST"])
@admin_required
def admin_test_reminder():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    if request.method == "POST":
        from app.projects.nfl_survivor.reminders import (
            load_reminder_season_data,
            send_user_reminder,
        )

        if not current_user.email_verified:
            flash("Verify your email before sending a test reminder.")
            return redirect(url_for("nfl_survivor.admin_test_reminder"))

        data = load_reminder_season_data(season)
        try:
            status = send_user_reminder(
                season, current_user, data, update_tracking=False
            )
        except Exception as exc:
            log_nfl_survivor(
                "Email Reminders",
                (
                    f"{current_user.full_name} test reminder failed "
                    f"({season.name}): {exc}"
                ),
            )
            db.session.commit()
            flash(f"Failed to send test reminder: {exc}")
            return redirect(url_for("nfl_survivor.admin_test_reminder"))

        if status == "sent":
            log_nfl_survivor(
                "Email Reminders",
                (
                    f"{current_user.full_name} sent a test reminder to "
                    f"{current_user.email} ({season.name})"
                ),
            )
            db.session.commit()
            flash(f"Test reminder sent to {current_user.email}.")
        elif status == "skipped_empty":
            flash(
                "Nothing to send — no alive entries, and any eliminated entries "
                "already got their notice."
            )
        elif status == "skipped_unverified":
            flash("Verify your email before sending a test reminder.")
        return redirect(url_for("nfl_survivor.admin_test_reminder"))

    ctx = _season_context(season)
    return render_template("nfl_survivor/admin_test_reminder.html", **ctx)


@nfl_survivor_bp.route("/admin/fetch-schedule")
@admin_required
def fetch_schedule():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    from app.projects.nfl_survivor.schedule import fetch_schedule_for_active_weeks

    try:
        total, weeks = fetch_schedule_for_active_weeks(
            season, actor_id=current_user.id, source="manual"
        )
        flash(f"Schedule updated for weeks {weeks} ({total} team rows).")
    except Exception as exc:
        log_nfl_survivor(
            "Fetch Schedule",
            f"Manual fetch schedule failed ({season.name}): {exc}",
        )
        db.session.commit()
        flash(f"Schedule fetch failed: {exc}")

    return redirect(url_for("nfl_survivor.pick"))


@nfl_survivor_bp.route("/admin/fetch-spreads")
@admin_required
def fetch_spreads():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))
    result = _fetch_spreads_data(season, manual=True)
    if isinstance(result, tuple):
        return result
    ctx = _season_context(season)
    return render_template("nfl_survivor/fetch_spreads.html", **result, **ctx)


@nfl_survivor_bp.route("/api/fetch-spreads", methods=["GET"])
@csrf.exempt
def api_fetch_spreads():
    api_key = request.headers.get("X-API-Key")
    expected_key = os.environ.get("NFL_SURVIVOR_CRON_API_KEY")
    if not expected_key or api_key != expected_key:
        return jsonify({"error": "Invalid API key"}), 401

    season = get_active_season()
    if not season:
        return jsonify({"error": "No active season"}), 404

    if not is_scheduled_spreads_day():
        log_nfl_survivor(
            "Fetch Spreads",
            "Cron fetch spreads skipped (not Tuesday or Thursday, US/Eastern)",
            actor_id=None,
        )
        db.session.commit()
        return jsonify(
            {
                "success": True,
                "skipped": True,
                "message": "Spreads fetch only runs on Tuesday and Thursday (US/Eastern).",
            }
        )

    result = _fetch_spreads_data(season, manual=False)
    if isinstance(result, tuple):
        body, status = result
        return jsonify(body), status
    return jsonify(
        {
            "success": True,
            "message": result["message"],
            "remaining_requests": result["remaining_requests"],
            "used_requests": result["used_requests"],
            "last_updated_time": result["last_updated_time"].isoformat(),
        }
    )


@nfl_survivor_bp.route("/admin/all-spreads")
@admin_required
def all_spreads():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    spreads = (
        NflSurvivorSpread.query.filter_by(season_id=season.id)
        .order_by(NflSurvivorSpread.week, NflSurvivorSpread.game_time)
        .all()
    )
    spreads_by_week = {}
    for spread in spreads:
        game_time = spread.game_time
        if game_time.tzinfo is None:
            game_time = UTC.localize(game_time)
        spread.game_time = game_time.astimezone(EASTERN)
        spreads_by_week.setdefault(spread.week, []).append(spread)

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/all_spreads.html", spreads_by_week=spreads_by_week, **ctx
    )


@nfl_survivor_bp.route("/admin/view-weekly-results")
@admin_required
def admin_view_weekly_results():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    team_dict = load_nfl_teams_as_dict()
    weekly_results = NflSurvivorWeeklyResult.query.filter_by(season_id=season.id).all()
    results_by_team = {}
    for result in weekly_results:
        team_name = team_dict.get(result.team, "Unknown Team")
        if team_name not in results_by_team:
            results_by_team[team_name] = {
                week: "" for week in range(1, season.max_weeks)
            }
        results_by_team[team_name][result.week] = result.result

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_view_weekly_results.html",
        results_by_team=dict(sorted(results_by_team.items())),
        max_weeks=season.max_weeks,
        **ctx,
    )


@nfl_survivor_bp.route("/admin/view-all-picks")
@admin_required
def admin_view_all_picks():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    participants = _participants_for_season(season)
    team_lookup = load_nfl_teams_as_dict()
    picks = NflSurvivorPick.query.filter_by(season_id=season.id).all()

    two_pick_weeks = two_pick_weeks_for_season(season)
    picks_by_entry_week = {}
    for pick in picks:
        picks_by_entry_week.setdefault(
            (pick.participant_id, pick.week), []
        ).append(pick)

    picks_by_entry = {}
    for participant in participants:
        week_cells = {}
        for week in range(1, season.max_weeks + 1):
            week_cells[week] = build_week_pick_cell(
                picks_by_entry_week.get((participant.id, week), []),
                team_lookup,
                two_pick=week in two_pick_weeks,
            )
        picks_by_entry[participant.display_name] = week_cells

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_view_all_picks.html",
        picks_by_user=picks_by_entry,
        two_pick_weeks=two_pick_weeks,
        max_weeks=season.max_weeks,
        **ctx,
    )


@nfl_survivor_bp.route("/admin/participants", methods=["GET", "POST"])
@admin_required
def admin_view_participants():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    participants = _participants_for_season(season)

    if request.method == "POST":
        _apply_payment_updates(season, participants)
        return redirect(
            url_for(
                "nfl_survivor.admin_view_participants",
                **_participant_filter_kwargs(),
            )
        )

    current_week = get_current_pick_week(season)
    rows = []
    for participant in participants:
        picks = NflSurvivorPick.query.filter_by(
            participant_id=participant.id
        ).all()
        wrong_picks = sum(1 for pick in picks if pick.is_correct is False)
        current_week_picks = [
            pick for pick in picks if pick.week == current_week
        ]
        needs_to_pick = wrong_picks < 2 and not week_picks_complete(
            current_week_picks, season, current_week
        )
        rows.append(
            {
                "id": participant.id,
                "name": participant.display_name,
                "owner": participant.user.full_name or participant.user.email,
                "email": participant.user.email,
                "picks_count": len(picks),
                "wrong_picks": wrong_picks,
                "needs_to_pick": needs_to_pick,
                "has_paid": participant.has_paid,
            }
        )

    paid_count = sum(1 for row in rows if row["has_paid"])
    unpaid_count = len(rows) - paid_count
    needs_pick_count = sum(1 for row in rows if row["needs_to_pick"])
    filter_kwargs = _participant_filter_kwargs()

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_view_participants.html",
        participants=rows,
        current_week=current_week,
        paid_count=paid_count,
        unpaid_count=unpaid_count,
        needs_pick_count=needs_pick_count,
        filter_unpaid=filter_kwargs.get("unpaid") == 1,
        filter_needs_pick=filter_kwargs.get("needs_pick") == 1,
        filter_kwargs=filter_kwargs,
        **ctx,
    )


@nfl_survivor_bp.route("/admin/payments", methods=["GET", "POST"])
@admin_required
def admin_payments():
    if request.method == "POST":
        return admin_view_participants()
    return redirect(url_for("nfl_survivor.admin_view_participants"))


@nfl_survivor_bp.route(
    "/admin/participants/<int:participant_id>/remove", methods=["GET", "POST"]
)
@admin_required
def admin_remove_participant(participant_id):
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    participant = NflSurvivorParticipant.query.filter_by(
        id=participant_id, season_id=season.id
    ).first()
    if not participant:
        flash("Participant not found in this season.")
        return redirect(url_for("nfl_survivor.admin_view_participants"))

    participant_name = participant.display_name
    picks = NflSurvivorPick.query.filter_by(participant_id=participant.id).all()
    picks_count = len(picks)

    if request.method == "POST":
        if request.form.get("confirm") != "REMOVE":
            flash('Type REMOVE exactly to confirm removal.')
            return redirect(
                url_for(
                    "nfl_survivor.admin_remove_participant",
                    participant_id=participant_id,
                )
            )

        if session.get(ACTIVE_ENTRY_SESSION_KEY) == participant.id:
            clear_active_entry()

        NflSurvivorPick.query.filter_by(participant_id=participant.id).delete()
        db.session.delete(participant)
        log_nfl_survivor(
            "Remove Participant",
            (
                f"{current_user.full_name} removed {entry_log_description(participant)} "
                f"from {season.name} ({picks_count} picks deleted)"
            ),
        )
        db.session.commit()
        flash(f"{participant_name} was removed from the pool.")
        return redirect(url_for("nfl_survivor.admin_view_participants"))

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_remove_participant.html",
        participant_name=participant_name,
        picks_count=picks_count,
        participant_id=participant_id,
        **ctx,
    )


def _two_pick_week_rows(season):
    current_week = get_current_pick_week(season)
    rows = []
    for week in range(1, season.max_weeks + 1):
        status = two_pick_enable_status(season, week)
        rows.append(
            {
                "week": week,
                "label": format_week_choice_label(season, week),
                "already_enabled": status["already_enabled"],
                "can_enable": status["can_enable"],
                "reason": status["reason"],
                "reason_label": two_pick_enable_reason_label(status["reason"]),
                "is_current": week == current_week,
            }
        )
    return rows


@nfl_survivor_bp.route("/admin/two-pick", methods=["GET", "POST"])
@admin_required
def admin_two_pick():
    season = _require_season()
    if not season:
        return redirect(url_for("nfl_survivor.index"))

    if request.method == "POST":
        week_number = _parse_admin_week(season, request.form.get("week_number"))
        if week_number is None:
            flash("Choose a valid week.")
            return redirect(url_for("nfl_survivor.admin_two_pick"))
        if request.form.get("confirm") != "ENABLE":
            flash("Confirm before turning on a two-pick week.")
            return redirect(url_for("nfl_survivor.admin_two_pick"))

        status = two_pick_enable_status(season, week_number)
        if status["already_enabled"]:
            flash(f"Week {week_number} is already a two-pick week.")
            return redirect(url_for("nfl_survivor.admin_two_pick"))
        if not status["can_enable"]:
            flash(
                two_pick_enable_reason_label(status["reason"])
                or f"Week {week_number} cannot be turned into a two-pick week."
            )
            return redirect(url_for("nfl_survivor.admin_two_pick"))

        setting = NflSurvivorWeekSetting.query.filter_by(
            season_id=season.id, week=week_number
        ).first()
        if setting is None:
            setting = NflSurvivorWeekSetting(
                season_id=season.id, week=week_number
            )
            db.session.add(setting)
        setting.two_pick = True
        setting.enabled_at = datetime.utcnow()
        log_nfl_survivor(
            "Two Pick Week",
            (
                f"{current_user.full_name} turned on two-pick for week "
                f"{week_number} ({season.name})"
            ),
        )
        db.session.commit()
        flash(
            f"Week {week_number} is now a two-pick week. "
            "This cannot be turned off."
        )
        return redirect(url_for("nfl_survivor.admin_two_pick"))

    ctx = _season_context(season)
    return render_template(
        "nfl_survivor/admin_two_pick.html",
        week_rows=_two_pick_week_rows(season),
        **ctx,
    )


@nfl_survivor_bp.route("/admin/seasons")
@admin_required
def admin_seasons():
    seasons = NflSurvivorSeason.query.order_by(NflSurvivorSeason.year.desc()).all()
    ctx = _season_context(get_active_season())
    return render_template("nfl_survivor/admin_seasons.html", seasons=seasons, **ctx)


@nfl_survivor_bp.route("/admin/seasons/new", methods=["GET", "POST"])
@admin_required
def admin_season_new():
    form = SeasonForm()
    if form.validate_on_submit():
        if form.is_active.data:
            NflSurvivorSeason.query.update({NflSurvivorSeason.is_active: False})

        season = NflSurvivorSeason(
            year=form.year.data,
            name=form.name.data,
            week_2_start=parse_eastern_datetime(form.week_2_start.data),
            espn_season_year=form.espn_season_year.data,
            max_weeks=form.max_weeks.data or 18,
            is_active=form.is_active.data,
        )
        db.session.add(season)
        log_nfl_survivor("Season", f"{current_user.full_name} created season {season.name}")
        db.session.commit()
        flash(f"Season {season.name} created.")
        return redirect(url_for("nfl_survivor.admin_seasons"))

    ctx = _season_context(get_active_season())
    return render_template("nfl_survivor/admin_season_form.html", form=form, **ctx)


def _fetch_spreads_data(season, manual=False):
    api_key = os.environ.get("ODDS_API_KEY")
    if not api_key:
        msg = "ODDS_API_KEY is not configured."
        if not manual:
            log_nfl_survivor("Fetch Spreads", f"Cron fetch spreads failed: {msg}", actor_id=None)
            db.session.commit()
        if manual:
            flash(msg)
            return redirect(url_for("nfl_survivor.index"))
        return {"error": msg}, 500

    current_week = get_current_pick_week(season)

    odds_response = requests.get(
        "https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds",
        params={
            "api_key": api_key,
            "bookmakers": "draftkings,fanduel",
            "markets": "spreads",
            "oddsFormat": "american",
            "dateFormat": "unix",
        },
        timeout=30,
    )

    if odds_response.status_code != 200:
        msg = (
            f"Failed to get odds: status {odds_response.status_code}, "
            f"body {odds_response.text}"
        )
        if not manual:
            log_nfl_survivor(
                "Fetch Spreads",
                f"Cron fetch spreads failed ({season.name}): {msg}",
                actor_id=None,
            )
            db.session.commit()
        if manual:
            flash(msg)
            return redirect(url_for("nfl_survivor.index"))
        return {"error": msg}, 500

    for game in odds_response.json():
        odds_id = game["id"]
        game_time_utc = datetime.fromtimestamp(game["commence_time"], UTC)
        home_team = game["home_team"]
        away_team = game["away_team"]

        draftkings_data = None
        fanduel_data = None
        for bookmaker in game["bookmakers"]:
            if bookmaker["key"] == "draftkings":
                draftkings_data = bookmaker
            elif bookmaker["key"] == "fanduel":
                fanduel_data = bookmaker
        spread_data = draftkings_data or fanduel_data
        if not spread_data:
            continue

        existing = NflSurvivorSpread.query.filter_by(
            season_id=season.id, odds_id=odds_id
        ).first()
        update_time = datetime.utcnow()
        week = calculate_game_week(season, game_time_utc)

        if existing:
            existing.update_time = update_time
            existing.game_time = game_time_utc.replace(tzinfo=None)
            existing.home_team = home_team
            existing.road_team = away_team
            existing.week = week
            for outcome in spread_data["markets"][0]["outcomes"]:
                if outcome["name"] == home_team:
                    existing.home_team_spread = outcome["point"]
                elif outcome["name"] == away_team:
                    existing.road_team_spread = outcome["point"]
        else:
            spread = NflSurvivorSpread(
                season_id=season.id,
                odds_id=odds_id,
                update_time=update_time,
                game_time=game_time_utc.replace(tzinfo=None),
                home_team=home_team,
                road_team=away_team,
                week=week,
                home_team_spread=0,
                road_team_spread=0,
            )
            for outcome in spread_data["markets"][0]["outcomes"]:
                if outcome["name"] == home_team:
                    spread.home_team_spread = outcome["point"]
                elif outcome["name"] == away_team:
                    spread.road_team_spread = outcome["point"]
            db.session.add(spread)

    log_nfl_survivor(
        "Fetch Spreads",
        f"{'Manual' if manual else 'Cron'} fetch spreads ({season.name})",
        actor_id=current_user.id if manual and current_user.is_authenticated else None,
    )
    db.session.commit()

    remaining_requests = odds_response.headers.get("x-requests-remaining")
    used_requests = odds_response.headers.get("x-requests-used")

    time_24_hours_ago = datetime.utcnow() - timedelta(hours=24)
    spreads = (
        NflSurvivorSpread.query.filter_by(season_id=season.id)
        .filter(NflSurvivorSpread.game_time > time_24_hours_ago)
        .order_by(NflSurvivorSpread.game_time)
        .all()
    )
    for spread in spreads:
        game_time = spread.game_time
        if game_time.tzinfo is None:
            game_time = UTC.localize(game_time)
        spread.game_time = game_time.astimezone(EASTERN)

    last_updated = (
        db.session.query(db.func.max(NflSurvivorSpread.update_time))
        .filter_by(season_id=season.id, week=current_week)
        .scalar()
    )
    if last_updated is None:
        max_week = (
            db.session.query(db.func.max(NflSurvivorSpread.week))
            .filter_by(season_id=season.id)
            .scalar()
        )
        if max_week:
            last_updated = (
                db.session.query(db.func.max(NflSurvivorSpread.update_time))
                .filter_by(season_id=season.id, week=max_week)
                .scalar()
            )
    last_updated_time = None
    if last_updated:
        if last_updated.tzinfo is None:
            last_updated = UTC.localize(last_updated)
        last_updated_time = last_updated.astimezone(EASTERN)

    payload = {
        "message": "Successfully fetched available spreads",
        "spreads": spreads,
        "last_updated_time": last_updated_time,
        "current_week": current_week,
        "remaining_requests": remaining_requests,
        "used_requests": used_requests,
    }
    return payload


def _update_weekly_results(season, week, results):
    actor_name = current_user.full_name if current_user.is_authenticated else None
    actor_id = current_user.id if current_user.is_authenticated else None
    return update_weekly_results(
        season,
        week,
        results,
        actor_name=actor_name,
        actor_id=actor_id,
        source="admin",
    )


def _participant_made_pick_for_week(participant_id, week):
    season = get_active_season()
    picks = NflSurvivorPick.query.filter_by(
        participant_id=participant_id, week=week
    ).all()
    if not season:
        return bool(picks)
    return week_picks_complete(picks, season, week)


def _get_previously_picked_team_names(participant_id, up_to_week):
    picks = NflSurvivorPick.query.filter(
        NflSurvivorPick.participant_id == participant_id,
        NflSurvivorPick.week < up_to_week,
    ).all()
    team_lookup = load_nfl_teams_as_dict()
    return [team_lookup.get(pick.team, pick.team) for pick in picks]
