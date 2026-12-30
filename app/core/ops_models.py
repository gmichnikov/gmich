"""Stored web memory samples and request errors."""

from datetime import datetime, timezone

from app import db


def _utcnow():
    return datetime.now(timezone.utc)


class OpsMemorySample(db.Model):
    """One memory reading from a running process."""

    __tablename__ = "ops_memory_sample"

    id = db.Column(db.Integer, primary_key=True)
    sampled_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    dyno = db.Column(db.String(64), nullable=False, default="local", index=True)
    rss_mb = db.Column(db.Float, nullable=False)
    recent_requests = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<OpsMemorySample {self.sampled_at} {self.dyno} {self.rss_mb}MB>"


class OpsError(db.Model):
    """One uncaught request error."""

    __tablename__ = "ops_error"

    id = db.Column(db.Integer, primary_key=True)
    occurred_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    dyno = db.Column(db.String(64), nullable=False, default="local", index=True)
    method = db.Column(db.String(12), nullable=True)
    path = db.Column(db.String(300), nullable=True)
    status = db.Column(db.Integer, nullable=False, default=500)
    error_type = db.Column(db.String(120), nullable=True)
    message = db.Column(db.Text, nullable=True)
    traceback = db.Column(db.Text, nullable=True)
    recent_requests = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<OpsError {self.occurred_at} {self.path} {self.error_type}>"
