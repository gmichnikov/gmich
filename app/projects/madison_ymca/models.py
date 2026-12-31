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
