from datetime import datetime, timezone

from app import db


def _utcnow():
    return datetime.now(timezone.utc)


class WatchNowFetchLog(db.Model):
    """Last ESPN fetch per league. Shared by every Gunicorn worker."""

    __tablename__ = "watch_now_fetch_log"

    id = db.Column(db.Integer, primary_key=True)
    league = db.Column(db.String(16), nullable=False, unique=True, index=True)
    last_fetched_at = db.Column(db.DateTime, nullable=False)
    ok = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f"<WatchNowFetchLog {self.league} ok={self.ok}>"


class WatchNowGame(db.Model):
    """Current live game. Rows are replaced on each successful fetch. No history."""

    __tablename__ = "watch_now_game"

    id = db.Column(db.Integer, primary_key=True)
    league = db.Column(db.String(16), nullable=False, index=True)
    espn_event_id = db.Column(db.String(32), nullable=False)
    away_team = db.Column(db.String(128), nullable=False)
    home_team = db.Column(db.String(128), nullable=False)
    away_rank = db.Column(db.Integer, nullable=True)
    home_rank = db.Column(db.Integer, nullable=True)
    away_score = db.Column(db.Integer, nullable=False)
    home_score = db.Column(db.Integer, nullable=False)
    period = db.Column(db.Integer, nullable=False)
    clock_seconds = db.Column(db.Float, nullable=True)
    status_name = db.Column(db.String(48), nullable=False, default="")
    down = db.Column(db.Integer, nullable=True)
    distance = db.Column(db.Integer, nullable=True)
    is_red_zone = db.Column(db.Boolean, nullable=True)
    excitement = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(180), nullable=False)
    espn_url = db.Column(db.String(300), nullable=False, default="")
    updated_at = db.Column(db.DateTime, nullable=False, default=_utcnow)
    # Scoring inputs kept so an admin snapshot can explain the number later.
    # Nullable because rows written before these columns exist stay readable.
    away_conference_id = db.Column(db.Integer, nullable=True)
    home_conference_id = db.Column(db.Integer, nullable=True)
    away_team_id = db.Column(db.Integer, nullable=True)
    home_team_id = db.Column(db.Integer, nullable=True)
    base_excitement = db.Column(db.Integer, nullable=True)
    conference_factor = db.Column(db.Float, nullable=True)
    closeness = db.Column(db.Float, nullable=True)
    urgency = db.Column(db.Float, nullable=True)

    __table_args__ = (
        db.UniqueConstraint("league", "espn_event_id", name="uq_watch_now_game_league_event"),
    )

    def __repr__(self):
        return f"<WatchNowGame {self.league} {self.away_team} @ {self.home_team}>"


class WatchNowSnapshot(db.Model):
    """One admin-saved moment of the live board, kept for later review."""

    __tablename__ = "watch_now_snapshot"

    id = db.Column(db.Integer, primary_key=True)
    captured_at = db.Column(db.DateTime, nullable=False, default=_utcnow, index=True)
    note = db.Column(db.String(280), nullable=True)
    formula_version = db.Column(db.String(40), nullable=False, default="v1")
    game_count = db.Column(db.Integer, nullable=False, default=0)
    created_by_user_id = db.Column(db.Integer, nullable=True)

    games = db.relationship(
        "WatchNowSnapshotGame",
        backref="snapshot",
        cascade="all, delete-orphan",
        lazy="select",
    )

    def __repr__(self):
        return f"<WatchNowSnapshot {self.id} games={self.game_count}>"


class WatchNowSnapshotGame(db.Model):
    """One game frozen inside a snapshot, including the scoring pieces."""

    __tablename__ = "watch_now_snapshot_game"

    id = db.Column(db.Integer, primary_key=True)
    snapshot_id = db.Column(
        db.Integer, db.ForeignKey("watch_now_snapshot.id"), nullable=False, index=True
    )
    league = db.Column(db.String(16), nullable=False)
    espn_event_id = db.Column(db.String(32), nullable=False)
    away_team = db.Column(db.String(128), nullable=False)
    home_team = db.Column(db.String(128), nullable=False)
    away_rank = db.Column(db.Integer, nullable=True)
    home_rank = db.Column(db.Integer, nullable=True)
    away_score = db.Column(db.Integer, nullable=False)
    home_score = db.Column(db.Integer, nullable=False)
    period = db.Column(db.Integer, nullable=False)
    clock_seconds = db.Column(db.Float, nullable=True)
    status_name = db.Column(db.String(48), nullable=False, default="")
    down = db.Column(db.Integer, nullable=True)
    distance = db.Column(db.Integer, nullable=True)
    is_red_zone = db.Column(db.Boolean, nullable=True)
    excitement = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(180), nullable=False)
    espn_url = db.Column(db.String(300), nullable=False, default="")
    away_conference_id = db.Column(db.Integer, nullable=True)
    home_conference_id = db.Column(db.Integer, nullable=True)
    away_team_id = db.Column(db.Integer, nullable=True)
    home_team_id = db.Column(db.Integer, nullable=True)
    base_excitement = db.Column(db.Integer, nullable=True)
    conference_factor = db.Column(db.Float, nullable=True)
    closeness = db.Column(db.Float, nullable=True)
    urgency = db.Column(db.Float, nullable=True)

    def __repr__(self):
        return f"<WatchNowSnapshotGame {self.league} {self.away_team} @ {self.home_team}>"
