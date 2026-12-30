import os
import unittest
from datetime import date
from pathlib import Path

from flask import Flask

from app import db
from app.projects.chatham_hs.ingest import (
    import_schedule,
    run_pull,
    schedule_payload,
    stored_events,
    write_schedule_file,
)
from app.projects.chatham_hs.models import ChathamHsEvent, ChathamHsTeam
from app.projects.chatham_hs.parse import ScheduleFetchError
from app.projects.chatham_hs.season import in_season

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIXTURES = Path(__file__).parent / "fixtures"


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret"
    db.init_app(app)
    return app


class FakeClient:
    def __init__(self, html=None, error=None):
        self.html = html
        self.error = error
        self.calls = []

    def fetch_printview(self, team_ids):
        self.calls.append(list(team_ids))
        if self.error:
            raise self.error
        return self.html


class SeasonTest(unittest.TestCase):
    def test_basketball_window_wraps_the_year(self):
        team = ChathamHsTeam(
            season_start_month=12,
            season_start_day=1,
            season_end_month=3,
            season_end_day=15,
        )
        self.assertTrue(in_season(team, date(2026, 12, 1)))
        self.assertTrue(in_season(team, date(2027, 3, 15)))
        self.assertFalse(in_season(team, date(2026, 11, 30)))
        self.assertFalse(in_season(team, date(2027, 3, 16)))


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.html = (FIXTURES / "printview_basketball.html").read_text()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_successful_pull_saves_games_and_tournaments_without_scrimmages(self):
        run = run_pull(client=FakeClient(self.html), today=date(2026, 12, 30))
        self.assertEqual(run.status, "ok")
        events = stored_events()
        self.assertEqual(len(events), 55)
        self.assertFalse(any(event.event_type == "scrimmage" for event in events))
        self.assertTrue(any(event.opponent == "Delbarton School" for event in events))
        self.assertTrue(
            any(event.event_title == "Morris County Tournament Qualifying Round" for event in events)
        )
        teams = {team.source_team_id: team for team in ChathamHsTeam.query.all()}
        self.assertEqual(teams[1296961].event_count, 26)
        self.assertEqual(teams[1296964].event_count, 29)

    def test_failed_pull_keeps_last_good_events(self):
        first = run_pull(client=FakeClient(self.html), today=date(2026, 12, 30))
        self.assertEqual(first.status, "ok")
        self.assertEqual(ChathamHsEvent.query.count(), 55)

        failed = run_pull(
            client=FakeClient(error=ScheduleFetchError("Cloudflare blocked the schedule fetch.")),
            today=date(2026, 12, 31),
        )
        self.assertEqual(failed.status, "failed")
        self.assertEqual(ChathamHsEvent.query.count(), 55)
        self.assertTrue(any(event.opponent == "Delbarton School" for event in stored_events()))
        team = ChathamHsTeam.query.filter_by(source_team_id=1296961).first()
        self.assertEqual(team.last_status, "failed")
        self.assertIn("Cloudflare", team.last_error)

    def test_export_and_import_round_trip(self):
        run_pull(client=FakeClient(self.html), today=date(2026, 12, 30))
        path = Path(self.app.instance_path) / "chatham_hs_schedule.json"
        written = write_schedule_file(path)
        self.assertTrue(written.exists())
        payload = schedule_payload()
        self.assertEqual(len(payload["events"]), 55)

        ChathamHsEvent.query.delete()
        db.session.commit()
        self.assertEqual(ChathamHsEvent.query.count(), 0)

        imported = import_schedule(payload)
        self.assertEqual(imported.status, "ok")
        self.assertEqual(ChathamHsEvent.query.count(), 55)
        self.assertTrue(any(event.opponent == "Delbarton School" for event in stored_events()))

    def test_bad_import_keeps_last_good_events(self):
        run_pull(client=FakeClient(self.html), today=date(2026, 12, 30))
        failed = import_schedule({"version": 1, "events": []})
        self.assertEqual(failed.status, "failed")
        self.assertEqual(ChathamHsEvent.query.count(), 55)
