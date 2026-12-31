import os
import unittest
from datetime import date
from unittest.mock import patch

from flask import Flask

from app import db
from app.projects.madison_ymca.ingest import run_pull, stored_sessions
from app.projects.madison_ymca.models import MadisonYmcaFetchRun, MadisonYmcaSession
from app.projects.madison_ymca.parse import ScheduleFetchError
from tests.madison_ymca.test_parse import NOT_YET_HTML, OPEN_HTML, SWIM_HTML, _row

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret"
    db.init_app(app)
    return app


def _payload():
    return {
        "aaData": [
            _row(
                "Wednesday, December 30, 2026",
                "5:15am-7:15am",
                "Adult Pick Up Basketball",
                "FC Gymnasium - Court 1&nbsp;",
                "Gymnasium Schedule",
                "Staff",
                OPEN_HTML,
                duration=120,
            ),
            _row(
                "Saturday, January 2, 2027",
                "7:00am-8:45am",
                "Adult Pick Up Basketball",
                "FC Gymnasium - Court 1&nbsp;",
                "Gymnasium Schedule",
                "Staff",
                NOT_YET_HTML,
                duration=105,
            ),
            _row(
                "Wednesday, December 30, 2026",
                "6:00am-6:30am",
                "Lap Swim",
                "8-Lane Pool&nbsp;",
                "Pool Schedule",
                "6 Lanes Available",
                SWIM_HTML,
                duration=30,
            ),
        ]
    }


class FakeClient:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.request_count = 0
        self.calls = []

    def fetch_schedule(self, start_date, days=14):
        self.calls.append((start_date, days))
        self.request_count += 1
        if self.error:
            raise self.error
        return self.payload


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        MadisonYmcaFetchRun.__table__.create(db.engine)
        MadisonYmcaSession.__table__.create(db.engine)

    def tearDown(self):
        db.session.remove()
        MadisonYmcaSession.__table__.drop(db.engine)
        MadisonYmcaFetchRun.__table__.drop(db.engine)
        self.ctx.pop()

    def test_successful_pull_saves_window(self):
        run = run_pull(
            client=FakeClient(_payload()),
            today=date(2026, 12, 30),
        )
        self.assertEqual(run.status, "ok")
        sessions = stored_sessions()
        self.assertEqual(len(sessions), 3)
        self.assertEqual(sessions[0].name, "Adult Pick Up Basketball")
        self.assertEqual(sessions[0].starts_at.hour, 5)
        self.assertEqual(sessions[0].starts_at.minute, 15)

    @patch("app.projects.madison_ymca.ingest.notify_admin_failure")
    def test_failed_pull_keeps_last_good_copy(self, notify):
        first = run_pull(client=FakeClient(_payload()), today=date(2026, 12, 30))
        self.assertEqual(first.status, "ok")

        failed = run_pull(
            client=FakeClient(error=ScheduleFetchError("feed down")),
            today=date(2026, 12, 30),
        )
        self.assertEqual(failed.status, "failed")
        self.assertEqual(MadisonYmcaSession.query.count(), 3)
        notify.assert_called_once()
