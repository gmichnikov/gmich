import os
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db
from app.projects.jbl.ingest import run_pull
from app.projects.jbl.models import JblFetchRun, JblGame, JblLeagueState, JblStanding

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


EMPTY_STANDINGS_HTML = """
<table class="table table-bordered table-striped mbl_responsive exportTable">
</table>
"""


def _next_page(pages, fallback):
    if not pages:
        return fallback
    if len(pages) > 1:
        return pages.pop(0)
    return pages[0]


class FakeClient:
    def __init__(
        self,
        results_html,
        standings_html,
        schedule_html,
        standings_pages=None,
        schedule_pages=None,
    ):
        self.results_html = results_html
        self.standings_html = standings_html
        self.schedule_html = schedule_html
        self.standings_pages = list(standings_pages) if standings_pages else None
        self.schedule_pages = list(schedule_pages) if schedule_pages else None
        self.request_count = 0
        self.result_calls = 0
        self.standings_calls = 0
        self.schedule_calls = 0
        self.standings_leagues = []
        self.result_leagues = []

    def fetch_standings(self, leagues):
        self.request_count += 1
        self.standings_calls += 1
        self.standings_leagues.append(list(leagues))
        return _next_page(self.standings_pages, self.standings_html)

    def fetch_schedule(self):
        self.request_count += 1
        self.schedule_calls += 1
        return _next_page(self.schedule_pages, self.schedule_html)

    def fetch_results(self, league):
        self.request_count += 1
        self.result_calls += 1
        self.result_leagues.append(league)
        return self.results_html


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        self.results_html = (FIXTURES / "results_b6_silver.html").read_text()
        self.standings_html = (FIXTURES / "standings_b6_silver.html").read_text()
        self.schedule_html = (FIXTURES / "schedule_slice.html").read_text()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _client(self):
        return FakeClient(self.results_html, self.standings_html, self.schedule_html)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_successful_league_is_saved(self):
        run = run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "success")
        self.assertEqual(JblGame.query.filter_by(is_placeholder=False).count(), 196)
        self.assertEqual(JblStanding.query.count(), 28)
        state = JblLeagueState.query.filter_by(league="B6 - Silver").one()
        self.assertFalse(state.stale)
        self.assertEqual(state.played_count, 63)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_failed_league_keeps_previous_games(self):
        run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        bad_results = """
        <table>
          <tr><th>League</th><th>Home Team</th><th>Visiting Team</th><th>Date & Time</th></tr>
          <tr><td>B6S-W</td><td>Mendham B6S-W (62)</td><td>Morristown Maroon B6S-W (50)</td><td>12-03-2026 06:15 PM</td></tr>
        </table>
        """
        client = FakeClient(bad_results, self.standings_html, self.schedule_html)
        run = run_pull(client=client, force=True, notify=False, today=date(2026, 12, 27))
        self.assertEqual(run.status, "failed")
        self.assertEqual(JblGame.query.filter_by(is_placeholder=False).count(), 196)
        state = JblLeagueState.query.filter_by(league="B6 - Silver").one()
        self.assertTrue(state.stale)

    def test_fetch_stops_after_march_2027(self):
        client = self._client()
        run = run_pull(client=client, notify=False, today=date(2027, 4, 1))
        self.assertEqual(run.status, "stopped")
        self.assertEqual(client.request_count, 0)
        self.assertEqual(JblGame.query.count(), 0)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_rerun_within_six_hours_is_skipped(self):
        run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        client = self._client()
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "skipped")
        self.assertEqual(client.request_count, 0)

    @patch("app.projects.jbl.ingest.notify_admin_failure")
    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_failed_run_emails_admin(self, notify):
        bad_results = """
        <table>
          <tr><th>League</th><th>Home Team</th><th>Visiting Team</th><th>Date & Time</th></tr>
          <tr><td>B6S-W</td><td>(0)</td><td>Mendham B6S-W (0)</td><td>12-03-2026 06:15 PM</td></tr>
        </table>
        """
        client = FakeClient(bad_results, self.standings_html, self.schedule_html)
        run = run_pull(client=client, notify=True, today=date(2026, 12, 26))
        self.assertEqual(run.status, "failed")
        notify.assert_called_once()
        self.assertTrue(notify.call_args.kwargs.get("updated_any_league", True))

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_standings_retry_succeeds_on_second_response(self):
        client = FakeClient(
            self.results_html,
            self.standings_html,
            self.schedule_html,
            standings_pages=[EMPTY_STANDINGS_HTML, self.standings_html],
        )
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "success")
        self.assertEqual(client.standings_calls, 2)
        self.assertEqual(JblStanding.query.count(), 28)

    @patch("app.projects.jbl.ingest.notify_admin_failure")
    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_empty_standings_fail_after_retry_with_clues(self, notify):
        client = FakeClient(
            self.results_html,
            self.standings_html,
            self.schedule_html,
            standings_pages=[EMPTY_STANDINGS_HTML],
        )
        run = run_pull(client=client, notify=True, today=date(2026, 12, 26))
        self.assertEqual(run.status, "failed")
        self.assertEqual(client.standings_calls, 2)
        self.assertEqual(client.schedule_calls, 0)
        self.assertIn("Standings table had no teams", run.message)
        self.assertIn("page length", run.message)
        self.assertIn("export table rows 0", run.message)
        notify.assert_called_once()
        self.assertFalse(notify.call_args.kwargs["updated_any_league"])
        state = JblLeagueState.query.filter_by(league="B6 - Silver").one()
        self.assertEqual(state.last_status, "never")
        self.assertTrue(state.stale)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_schedule_retry_succeeds_on_second_response(self):
        client = FakeClient(
            self.results_html,
            self.standings_html,
            self.schedule_html,
            schedule_pages=["<html>no schedule</html>", self.schedule_html],
        )
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "success")
        self.assertEqual(client.schedule_calls, 2)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver", "B4 - Gold"])
    def test_league_pull_updates_only_that_league(self):
        client = self._client()
        run = run_pull(
            client=client,
            notify=False,
            today=date(2026, 12, 26),
            league="b6 - silver",
        )
        self.assertEqual(run.status, "success")
        self.assertEqual(run.trigger, "league")
        self.assertEqual(run.message, "Saved B6 - Silver.")
        self.assertEqual(client.standings_leagues, [["B6 - Silver"]])
        self.assertEqual(client.result_leagues, ["B6 - Silver"])
        self.assertEqual(client.schedule_calls, 0)
        self.assertEqual(JblStanding.query.filter_by(league="B6 - Silver").count(), 28)
        self.assertEqual(JblStanding.query.filter_by(league="B4 - Gold").count(), 0)
        other = JblLeagueState.query.filter_by(league="B4 - Gold").one()
        self.assertEqual(other.last_status, "never")

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_league_pull_is_allowed_within_six_hours_of_full_pull(self):
        run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        client = self._client()
        run = run_pull(
            client=client,
            notify=False,
            today=date(2026, 12, 26),
            league="B6 - Silver",
        )
        self.assertEqual(run.status, "success")
        self.assertEqual(client.result_calls, 1)
        self.assertEqual(client.schedule_calls, 0)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_league_pull_keeps_stored_gyms_without_fetching_schedule(self):
        run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        game = JblGame.query.filter_by(is_placeholder=False).first()
        game.location = "Stored Gym"
        game.sub_site = "Court 1"
        game.game_number = 4242
        db.session.commit()
        starts_at = game.starts_at
        home_team = game.home_team
        away_team = game.away_team
        db.session.expunge_all()

        client = FakeClient(
            self.results_html,
            self.standings_html,
            "<html>schedule should not be fetched</html>",
        )
        run = run_pull(
            client=client,
            notify=False,
            today=date(2026, 12, 26),
            league="B6 - Silver",
        )
        self.assertEqual(run.status, "success")
        self.assertEqual(client.schedule_calls, 0)
        refreshed = JblGame.query.filter_by(
            starts_at=starts_at,
            home_team=home_team,
            away_team=away_team,
        ).one()
        self.assertEqual(refreshed.location, "Stored Gym")
        self.assertEqual(refreshed.sub_site, "Court 1")
        self.assertEqual(refreshed.game_number, 4242)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_league_pull_does_not_block_later_full_pull(self):
        run_pull(
            client=self._client(),
            notify=False,
            today=date(2026, 12, 26),
            league="B6 - Silver",
        )
        client = self._client()
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "success")
        self.assertEqual(client.result_calls, 1)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_recent_league_pull_does_not_extend_full_pull_lock(self):
        first = run_pull(client=self._client(), notify=False, today=date(2026, 12, 26))
        first.started_at = datetime.now(timezone.utc) - timedelta(hours=7)
        db.session.commit()
        run_pull(
            client=self._client(),
            notify=False,
            today=date(2026, 12, 26),
            league="B6 - Silver",
        )
        client = self._client()
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26))
        self.assertEqual(run.status, "success")
        self.assertEqual(client.result_calls, 1)

    def test_unknown_league_is_rejected(self):
        client = self._client()
        run = run_pull(
            client=client,
            notify=False,
            today=date(2026, 12, 26),
            league="B6 Silver",
        )
        self.assertEqual(run.status, "failed")
        self.assertIn("Unknown league", run.message)
        self.assertEqual(client.request_count, 0)

    @patch("app.projects.jbl.ingest.LEAGUE_NAMES", ["B6 - Silver"])
    def test_pull_skips_when_another_fetch_is_running(self):
        db.session.add(
            JblFetchRun(
                started_at=datetime.now(timezone.utc),
                status="running",
                trigger="cli",
            )
        )
        db.session.commit()
        client = self._client()
        run = run_pull(client=client, notify=False, today=date(2026, 12, 26), force=True)
        self.assertEqual(run.status, "skipped")
        self.assertIn("already running", run.message)
        self.assertEqual(client.request_count, 0)
