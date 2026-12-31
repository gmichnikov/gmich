"""Stored Madison YMCA sessions and fetch runs."""

from datetime import datetime, timezone

from app import db


def _utcnow():
    return datetime.now(timezone.utc)


class MadisonYmcaFetchRun(db.Model):
    """One CLI or scheduled pull of the YMCA class schedule."""

    __tablename__ = "madison_ymca_fetch_run"

    id = db.Column(db.Integer, primary_key=True)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="running", index=True)
    trigger = db.Column(db.String(24), nullable=False, default="cli")
    request_count = db.Column(db.Integer, nullable=False, default=0)
    session_count = db.Column(db.Integer, nullable=False, default=0)
    message = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<MadisonYmcaFetchRun {self.id} {self.status}>"


class MadisonYmcaSession(db.Model):
    """One saved class occurrence in the current 14-day window."""

    __tablename__ = "madison_ymca_session"

    id = db.Column(db.Integer, primary_key=True)
    unique_id = db.Column(db.String(32), nullable=False, unique=True, index=True)
    class_id = db.Column(db.String(32), nullable=True, index=True)
    name = db.Column(db.String(200), nullable=False)
    name_normalized = db.Column(db.String(200), nullable=False, index=True)
    canceled = db.Column(db.Boolean, nullable=False, default=False, index=True)
    session_date = db.Column(db.Date, nullable=False, index=True)
    date_label = db.Column(db.String(40), nullable=False)
    time_raw = db.Column(db.String(40), nullable=False)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    duration_min = db.Column(db.Integer, nullable=True)
    studio = db.Column(db.String(160), nullable=True)
    category = db.Column(db.String(80), nullable=True, index=True)
    instructor = db.Column(db.String(160), nullable=True)
    location = db.Column(db.String(80), nullable=True)
    signup_url = db.Column(db.String(300), nullable=True)
    registration_opens_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    registration_not_yet = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    def __repr__(self):
        return f"<MadisonYmcaSession {self.session_date} {self.name}>"


class MadisonYmcaAllowlist(db.Model):
    """Hub user allowed to favorite classes and receive YMCA emails."""

    __tablename__ = "madison_ymca_allowlist"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, unique=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    created_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    user = db.relationship("User", foreign_keys=[user_id])
    created_by = db.relationship("User", foreign_keys=[created_by_user_id])

    def __repr__(self):
        return f"<MadisonYmcaAllowlist {self.user_id}>"


class MadisonYmcaFavorite(db.Model):
    """One class name favorited by an allowlisted user."""

    __tablename__ = "madison_ymca_favorite"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    name_normalized = db.Column(db.String(200), nullable=False)
    remind_weekdays = db.Column(
        db.String(20), nullable=False, default="", server_default=""
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    user = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "name_normalized", name="uq_madison_ymca_favorite_user_name"
        ),
    )

    def __repr__(self):
        return f"<MadisonYmcaFavorite {self.user_id} {self.name}>"


class MadisonYmcaDigestSend(db.Model):
    """One Wednesday digest attempt for an allowlisted user."""

    __tablename__ = "madison_ymca_digest_send"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    digest_date = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="sent")
    error_summary = db.Column(db.String(500), nullable=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    user = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "digest_date", name="uq_madison_ymca_digest_send_user_date"
        ),
    )

    def __repr__(self):
        return f"<MadisonYmcaDigestSend {self.user_id} {self.digest_date} {self.status}>"


class MadisonYmcaReminderSend(db.Model):
    """One registration-open reminder attempt for a user and session."""

    __tablename__ = "madison_ymca_reminder_send"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    session_unique_id = db.Column(db.String(32), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="sent")
    error_summary = db.Column(db.String(500), nullable=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    user = db.relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "session_unique_id",
            name="uq_madison_ymca_reminder_send_user_session",
        ),
    )

    def __repr__(self):
        return (
            f"<MadisonYmcaReminderSend {self.user_id} "
            f"{self.session_unique_id} {self.status}>"
        )
