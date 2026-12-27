"""Stored JBL games, standings, league status, and fetch runs."""

from datetime import datetime, timezone

from app import db


def _utcnow():
    return datetime.now(timezone.utc)


class JblFetchRun(db.Model):
    """One nightly or CLI pull of JBL data."""

    __tablename__ = "jbl_fetch_run"

    id = db.Column(db.Integer, primary_key=True)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="running", index=True)
    trigger = db.Column(db.String(24), nullable=False, default="cli")
    request_count = db.Column(db.Integer, nullable=False, default=0)
    leagues_ok = db.Column(db.Integer, nullable=False, default=0)
    leagues_failed = db.Column(db.Integer, nullable=False, default=0)
    message = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<JblFetchRun {self.id} {self.status}>"


class JblLeagueState(db.Model):
    """Last good save and last attempt for one JBL league."""

    __tablename__ = "jbl_league_state"

    id = db.Column(db.Integer, primary_key=True)
    league = db.Column(db.String(32), nullable=False, unique=True, index=True)
    last_success_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_attempt_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_status = db.Column(db.String(24), nullable=False, default="never")
    last_error = db.Column(db.Text, nullable=True)
    game_count = db.Column(db.Integer, nullable=False, default=0)
    played_count = db.Column(db.Integer, nullable=False, default=0)
    team_count = db.Column(db.Integer, nullable=False, default=0)
    stale = db.Column(db.Boolean, nullable=False, default=True)

    def __repr__(self):
        return f"<JblLeagueState {self.league} {self.last_status}>"


class JblStanding(db.Model):
    """Official JBL standing row for one team."""

    __tablename__ = "jbl_standing"

    id = db.Column(db.Integer, primary_key=True)
    league = db.Column(db.String(32), nullable=False, index=True)
    team = db.Column(db.String(120), nullable=False)
    wins = db.Column(db.Integer, nullable=False, default=0)
    losses = db.Column(db.Integer, nullable=False, default=0)
    ties = db.Column(db.Integer, nullable=False, default=0)
    points = db.Column(db.Integer, nullable=False, default=0)
    points_for = db.Column(db.Integer, nullable=False, default=0)
    points_against = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        db.UniqueConstraint("league", "team", name="uq_jbl_standing_league_team"),
    )

    def __repr__(self):
        return f"<JblStanding {self.team} {self.wins}-{self.losses}>"


class JblGame(db.Model):
    """One JBL game, joined from results and schedule when both exist."""

    __tablename__ = "jbl_game"

    id = db.Column(db.Integer, primary_key=True)
    league = db.Column(db.String(32), nullable=True, index=True)
    division = db.Column(db.String(24), nullable=False, index=True)
    game_number = db.Column(db.Integer, nullable=True, index=True)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    home_team = db.Column(db.String(120), nullable=False, default="")
    away_team = db.Column(db.String(120), nullable=False, default="")
    home_score = db.Column(db.Integer, nullable=True)
    away_score = db.Column(db.Integer, nullable=True)
    location = db.Column(db.String(200), nullable=True)
    sub_site = db.Column(db.String(80), nullable=True)
    is_played = db.Column(db.Boolean, nullable=False, default=False)
    is_placeholder = db.Column(db.Boolean, nullable=False, default=False, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        db.UniqueConstraint(
            "starts_at",
            "home_team",
            "away_team",
            "division",
            name="uq_jbl_game_identity",
        ),
    )

    def __repr__(self):
        return f"<JblGame {self.division} {self.home_team} vs {self.away_team}>"
