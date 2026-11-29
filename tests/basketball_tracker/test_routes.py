import os
import unittest

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from app import db, login_manager
from app.models import LogEntry, User
from app.projects.basketball_tracker.models import BasketballEvent, BasketballGame, BasketballTeam
from app.projects.basketball_tracker.routes import basketball_tracker

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_test_app():
    app = Flask(
        __name__,
        template_folder=os.path.join(ROOT, "app", "templates"),
    )
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["SECRET_KEY"] = "test-secret"
    app.config["GOOGLE_ADS_IDS"] = []
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "main.index"
    CSRFProtect(app)
    app.register_blueprint(basketball_tracker, url_prefix="/basketball-tracker")

    def home():
        return "home"

    app.add_url_rule("/home", endpoint="main.index", view_func=home)
    app.add_url_rule("/feedback", endpoint="main.feedback", view_func=home)
    app.add_url_rule("/profile", endpoint="auth.profile", view_func=home)
    app.add_url_rule("/logout", endpoint="auth.logout", view_func=home)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    return app


class BasketballTrackerRouteTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            user = User(
                email="coach@example.com",
                full_name="Coach",
                short_name="Coach",
                time_zone="UTC",
                email_verified=True,
            )
            user.set_password("pw")
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def _login(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.user_id)
            session["_fresh"] = True

    def test_start_game_and_track_one_team(self):
        self._login()
        created = self.client.post(
            "/basketball-tracker/games/create",
            data={
                "your_team_name": "Hawks",
                "opponent_name": "Eagles",
                "game_date": "2026-11-29",
            },
            follow_redirects=True,
        )
        self.assertEqual(created.status_code, 200)
        page = created.get_data(as_text=True)
        self.assertIn("Nov 29 · Eagles", page)
        self.assertIn('class="bbt-live"', page)
        self.assertIn("Bad pass", page)
        self.assertIn('data-sub="Mid-range"', page)
        self.assertIn('data-sub="Free Throw"', page)
        self.assertNotIn("period-display", page)
        self.assertNotIn("team2-toggle", page)
        self.assertNotIn("Off Reb", page)
        self.assertNotIn("Double dribble", page)

        with self.app.app_context():
            game = BasketballGame.query.one()
            game_id = game.id
            self.assertEqual(game.team1.name, "Hawks")
            self.assertEqual(game.team2.name, "Eagles")
            self.assertEqual(BasketballTeam.query.count(), 2)

        saved = self.client.post(
            f"/basketball-tracker/game/{game_id}/event",
            json={"event_category": "make", "event_subcategory": "Layup"},
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.get_json()["event"]["category"], "make")

        rejected = self.client.post(
            f"/basketball-tracker/game/{game_id}/event",
            json={"event_category": "make", "event_subcategory": "Close 2"},
        )
        self.assertEqual(rejected.status_code, 400)

        self.client.post(
            f"/basketball-tracker/game/{game_id}/event",
            json={"event_category": "miss", "event_subcategory": "Layup"},
        )
        self.client.post(
            f"/basketball-tracker/game/{game_id}/event",
            json={"event_category": "turnover", "event_subcategory": "Bad pass"},
        )

        stats = self.client.get(f"/basketball-tracker/game/{game_id}/stats")
        payload = stats.get_json()
        self.assertEqual(payload["game_label"], "Nov 29 · Eagles")
        self.assertIsNone(payload["opponent"])
        layup = next(row for row in payload["your_team"]["shots"] if row["label"] == "Layup")
        self.assertEqual(layup["makes"], 1)
        self.assertEqual(layup["attempts"], 2)
        bad_pass = next(row for row in payload["your_team"]["turnovers"] if row["label"] == "Bad pass")
        self.assertEqual(bad_pass["count"], 1)

        with self.app.app_context():
            event = BasketballEvent.query.filter_by(event_category="make").one()
            self.assertEqual(event.team_id, BasketballGame.query.one().team1_id)
            self.assertEqual(event.period, 1)

        undone = self.client.delete(f"/basketball-tracker/game/{game_id}/event/undo")
        self.assertEqual(undone.status_code, 200)
        with self.app.app_context():
            self.assertEqual(BasketballEvent.query.count(), 2)

    def test_reuses_opponent_and_rejects_same_name(self):
        self._login()
        self.client.post(
            "/basketball-tracker/games/create",
            data={
                "your_team_name": "Hawks",
                "opponent_name": "Eagles",
                "game_date": "2026-11-29",
            },
        )
        self.client.post(
            "/basketball-tracker/games/create",
            data={
                "your_team_name": "Hawks",
                "opponent_name": "eagles",
                "game_date": "2026-11-30",
            },
        )
        with self.app.app_context():
            self.assertEqual(BasketballTeam.query.count(), 2)
            self.assertEqual(BasketballGame.query.count(), 2)

        same = self.client.post(
            "/basketball-tracker/games/create",
            data={
                "your_team_name": "Hawks",
                "opponent_name": "Hawks",
                "game_date": "2026-12-01",
            },
            follow_redirects=True,
        )
        self.assertIn("different name", same.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(BasketballGame.query.count(), 2)

    def test_games_list_uses_opponent_and_date(self):
        self._login()
        self.client.post(
            "/basketball-tracker/games/create",
            data={
                "your_team_name": "Hawks",
                "opponent_name": "Eagles",
                "game_date": "2025-03-02",
            },
        )
        listing = self.client.get("/basketball-tracker/")
        text = listing.get_data(as_text=True)
        self.assertIn("Mar 2, 2025", text)
        self.assertIn("Eagles", text)
        self.assertNotIn("Team 2", text)
