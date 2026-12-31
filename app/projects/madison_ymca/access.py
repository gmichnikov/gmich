"""Allowlist checks for Madison YMCA favorites."""

from flask_login import current_user

from app.projects.madison_ymca.models import MadisonYmcaAllowlist


def is_allowlisted(user=None):
    user = current_user if user is None else user
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return MadisonYmcaAllowlist.query.filter_by(user_id=user.id).first() is not None
