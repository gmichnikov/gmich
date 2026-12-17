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

    __table_args__ = (
        db.UniqueConstraint("league", "espn_event_id", name="uq_watch_now_game_league_event"),
    )

    def __repr__(self):
        return f"<WatchNowGame {self.league} {self.away_team} @ {self.home_team}>"
