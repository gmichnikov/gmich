"""Stored Chatham HS teams, events, and fetch runs."""

from datetime import datetime, timezone

from app import db


def _utcnow():
    return datetime.now(timezone.utc)


class ChathamHsTeam(db.Model):
    """One DigitalSports team the app can fetch."""

    __tablename__ = "chatham_hs_team"

    id = db.Column(db.Integer, primary_key=True)
    source_team_id = db.Column(db.Integer, nullable=False, unique=True, index=True)
    name = db.Column(db.String(120), nullable=False)
    sport = db.Column(db.String(80), nullable=False)
    gender = db.Column(db.String(40), nullable=False)
    level = db.Column(db.String(40), nullable=False, default="Varsity")
    activity_prefix = db.Column(db.String(120), nullable=False)
    season_start_month = db.Column(db.Integer, nullable=False)
    season_start_day = db.Column(db.Integer, nullable=False)
    season_end_month = db.Column(db.Integer, nullable=False)
    season_end_day = db.Column(db.Integer, nullable=False)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    last_success_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_attempt_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_status = db.Column(db.String(24), nullable=False, default="never")
    last_error = db.Column(db.Text, nullable=True)
    event_count = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    def __repr__(self):
        return f"<ChathamHsTeam {self.source_team_id} {self.name}>"


class ChathamHsEvent(db.Model):
    """One saved game or tournament row."""

    __tablename__ = "chatham_hs_event"

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(
        db.Integer, db.ForeignKey("chatham_hs_team.id"), nullable=False, index=True
    )
    source_event_id = db.Column(db.String(32), nullable=False, index=True)
    activity = db.Column(db.String(160), nullable=False)
    event_type = db.Column(db.String(24), nullable=False, index=True)
    event_date = db.Column(db.Date, nullable=False, index=True)
    time_raw = db.Column(db.String(24), nullable=True)
    starts_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    opponent = db.Column(db.String(160), nullable=True)
    event_title = db.Column(db.String(160), nullable=True)
    home_away = db.Column(db.String(16), nullable=False)
    location = db.Column(db.String(200), nullable=True)
    bus_depart = db.Column(db.String(24), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    team = db.relationship("ChathamHsTeam", backref="events")

    __table_args__ = (
        db.UniqueConstraint(
            "team_id", "source_event_id", name="uq_chatham_hs_event_team_source"
        ),
    )

    def __repr__(self):
        return f"<ChathamHsEvent {self.event_date} {self.opponent}>"


class ChathamHsFetchRun(db.Model):
    """One CLI or later scheduled pull of Chatham HS schedules."""

    __tablename__ = "chatham_hs_fetch_run"

    id = db.Column(db.Integer, primary_key=True)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="running", index=True)
    trigger = db.Column(db.String(24), nullable=False, default="cli")
    request_count = db.Column(db.Integer, nullable=False, default=0)
    team_count = db.Column(db.Integer, nullable=False, default=0)
    event_count = db.Column(db.Integer, nullable=False, default=0)
    message = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<ChathamHsFetchRun {self.id} {self.status}>"
