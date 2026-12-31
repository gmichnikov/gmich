"""Favorite class names for allowlisted Madison YMCA users."""

from app import db
from app.projects.madison_ymca.models import MadisonYmcaFavorite
from app.projects.madison_ymca.parse import normalize_class_name


def favorites_for_user(user_id):
    return (
        MadisonYmcaFavorite.query.filter_by(user_id=user_id)
        .order_by(MadisonYmcaFavorite.name)
        .all()
    )


def favorite_names_for_user(user_id):
    return {row.name_normalized for row in favorites_for_user(user_id)}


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
        )
    )
    db.session.commit()
    return True
