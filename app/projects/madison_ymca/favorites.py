"""Favorite class names for allowlisted Madison YMCA users."""

from app import db
from app.projects.madison_ymca.models import MadisonYmcaFavorite
from app.projects.madison_ymca.parse import normalize_class_name

WEEKDAY_CHOICES = (
    (0, "Mon"),
    (1, "Tue"),
    (2, "Wed"),
    (3, "Thu"),
    (4, "Fri"),
    (5, "Sat"),
    (6, "Sun"),
)


def favorites_for_user(user_id):
    return (
        MadisonYmcaFavorite.query.filter_by(user_id=user_id)
        .order_by(MadisonYmcaFavorite.name)
        .all()
    )


def favorite_names_for_user(user_id):
    return {row.name_normalized for row in favorites_for_user(user_id)}


def parse_remind_weekdays(values):
    days = set()
    for value in values or []:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if 0 <= day <= 6:
            days.add(day)
    return sorted(days)


def format_remind_weekdays(days):
    return ",".join(str(day) for day in parse_remind_weekdays(days))


def remind_weekdays_for(favorite):
    if favorite is None:
        return []
    raw = favorite.remind_weekdays or ""
    return parse_remind_weekdays(raw.split(",") if raw else [])


def favorite_for_user(user_id, name):
    display_name = normalize_class_name(name)
    normalized = display_name.casefold()
    if not normalized:
        return None
    return MadisonYmcaFavorite.query.filter_by(
        user_id=user_id, name_normalized=normalized
    ).first()


def toggle_favorite(user_id, name):
    display_name = normalize_class_name(name)
    normalized = display_name.casefold()
    if not normalized:
        return False

    existing = MadisonYmcaFavorite.query.filter_by(
        user_id=user_id, name_normalized=normalized
    ).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return False

    db.session.add(
        MadisonYmcaFavorite(
            user_id=user_id,
            name=display_name,
            name_normalized=normalized,
            remind_weekdays="",
        )
    )
    db.session.commit()
    return True


def set_remind_weekdays(user_id, name, weekdays):
    favorite = favorite_for_user(user_id, name)
    if favorite is None:
        return None
    favorite.remind_weekdays = format_remind_weekdays(weekdays)
    db.session.commit()
    return favorite
