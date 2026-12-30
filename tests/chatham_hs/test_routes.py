import io
import json
import os
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app import db
from app.projects.chatham_hs.models import ChathamHsEvent, ChathamHsFetchRun, ChathamHsTeam
from app.projects.chatham_hs.pages import short_opponent, team_label
from app.projects.chatham_hs.routes import chatham_hs_bp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class _AdminUser:
    is_authenticated = True
    is_active = True
    is_anonymous = False
    is_admin = True
    email = "admin@example.com"

    def get_id(self):
        return "1"


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["SECRET_KEY"] = "test-secret"
    app.config["GOOGLE_ADS_IDS"] = []
    db.init_app(app)
    CSRFProtect(app)
    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        if user_id == "1":
            return _AdminUser()
        return None

    app.register_blueprint(chatham_hs_bp)
    app.add_url_rule("/", endpoint="main.index", view_func=lambda: "home")
    app.add_url_rule("/login", endpoint="auth.login", view_func=lambda: "login")
    app.add_url_rule("/register", endpoint="auth.register", view_func=lambda: "register")
    app.add_url_rule("/feedback", endpoint="main.feedback", view_func=lambda: "feedback")
    app.add_url_rule("/profile", endpoint="auth.profile", view_func=lambda: "profile")
    app.add_url_rule("/logout", endpoint="auth.logout", view_func=lambda: "logout")
    for endpoint in (
        "admin.manage_users",
        "admin.reset_password",
        "admin.add_credits",
        "admin.view_all_signup_lists",
        "admin.view_swap_requests",
        "admin.view_logs",
        "admin.ops_log",
        "sports_schedule_admin.index",
        "admin.travel_log_tags",
        "betfake.admin_sync",
        "admin.helper_admin",
        "admin.kids_ai_allowlist",
        "camps.admin_dashboard",
    ):
        app.add_url_rule(
            f"/_test/{endpoint}",
            endpoint=endpoint,
            view_func=lambda: endpoint,
        )
    return app


def _add_team(source_team_id, name, gender):
    team = ChathamHsTeam(
        source_team_id=source_team_id,
        name=name,
        sport="Basketball",
        gender=gender,
        level="Varsity",
        activity_prefix=f"Basketball: {gender} Varsity",
        season_start_month=12,
        season_start_day=1,
        season_end_month=3,
        season_end_day=15,
        enabled=True,
    )
    db.session.add(team)
    db.session.flush()
    return team


def _add_event(team, source_event_id, event_date, opponent, home_away="home"):
    db.session.add(
        ChathamHsEvent(
            team_id=team.id,
            source_event_id=source_event_id,
            activity=f"Basketball: {team.gender} Varsity Game",
            event_type="game",
            event_date=event_date,
            time_raw="7:00PM",
            opponent=opponent,
            home_away=home_away,
            location="Chatham High School - Main Gym",
        )
    )


class ChathamHsPageTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @patch("app.projects.chatham_hs.routes.log_project_visit")
    def test_page_is_public_and_empty_without_data(self, _log):
        response = self.client.get("/chatham-hs/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"chatham-hs-page", response.data)
        self.assertIn(b"No games are stored yet.", response.data)

    @patch("app.projects.chatham_hs.routes.filtered_events")
    @patch("app.projects.chatham_hs.routes.log_project_visit")
    def test_default_filters_are_future_and_all_teams(self, _log, filtered_events):
        filtered_events.return_value = []
        with self.app.app_context():
            team = _add_team(1296961, "Boys Varsity Basketball", "Boys")
            _add_event(team, "1", date(2026, 12, 17), "Delbarton School")
            db.session.add(
                ChathamHsFetchRun(
                    started_at=datetime(2026, 12, 30, 18, 51, tzinfo=timezone.utc),
                    finished_at=datetime(2026, 12, 30, 18, 51, tzinfo=timezone.utc),
                    status="ok",
                    event_count=1,
                )
            )
            db.session.commit()

        response = self.client.get("/chatham-hs/")
        self.assertEqual(response.status_code, 200)
        filtered_events.assert_called_once_with(when="future", team="all")
        self.assertIn(b"Updated Dec 30, 1:51 PM ET.", response.data)
        self.assertIn(b">Source</a>", response.data)
        self.assertIn(b"chathamathletics.digitalsports.com/pages/calendar/schedule.php", response.data)

    @patch("app.projects.chatham_hs.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.chatham_hs.routes.log_project_visit")
    def test_filters_split_future_past_and_teams(self, _log, _today):
        with self.app.app_context():
            boys = _add_team(1296961, "Boys Varsity Basketball", "Boys")
            girls = _add_team(1296964, "Girls Varsity Basketball", "Girls")
            _add_event(boys, "past-boys", date(2026, 12, 17), "Delbarton School")
            _add_event(girls, "future-girls", date(2027, 1, 2), "Tappan Zee High School")
            db.session.commit()

        future = self.client.get("/chatham-hs/")
        self.assertIn(b"chatham-hs-table", future.data)
        self.assertIn("Tappan Zee".encode(), future.data)
        self.assertNotIn(b"Tappan Zee High School", future.data)
        self.assertNotIn(b"Delbarton", future.data)

        past = self.client.get("/chatham-hs/?when=past")
        self.assertIn(b"Delbarton", past.data)
        self.assertNotIn(b"Delbarton School", past.data)
        self.assertNotIn("Tappan Zee".encode(), past.data)

        girls_future = self.client.get("/chatham-hs/?team=girls")
        self.assertIn("Tappan Zee".encode(), girls_future.data)
        self.assertIn("🏀 Girls".encode(), girls_future.data)
        self.assertNotIn("🏀 Boys".encode(), girls_future.data)

        all_games = self.client.get("/chatham-hs/?when=all")
        self.assertIn(b"Delbarton", all_games.data)
        self.assertIn("Tappan Zee".encode(), all_games.data)
        self.assertNotIn(b">Bus<", all_games.data)
        self.assertNotIn(b"Upload schedule JSON", all_games.data)

    @patch("app.projects.chatham_hs.routes.log_project_visit")
    def test_admin_sees_upload_form(self, _log):
        with self.client.session_transaction() as session:
            session["_user_id"] = "1"
            session["_fresh"] = True
        response = self.client.get("/chatham-hs/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Upload schedule JSON", response.data)

    def test_anonymous_upload_is_rejected(self):
        response = self.client.post("/chatham-hs/upload")
        self.assertIn(response.status_code, (302, 401))
        with self.app.app_context():
            self.assertEqual(ChathamHsEvent.query.count(), 0)

    @patch("app.projects.chatham_hs.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.chatham_hs.routes.log_project_visit")
    def test_admin_upload_replaces_saved_games(self, _log, _today):
        with self.app.app_context():
            boys = _add_team(1296961, "Boys Varsity Basketball", "Boys")
            girls = _add_team(1296964, "Girls Varsity Basketball", "Girls")
            db.session.commit()
            payload = {
                "version": 1,
                "events": [
                    {
                        "source_event_id": "1",
                        "team_id": 1296961,
                        "activity": "Basketball: Boys Varsity Game",
                        "event_type": "game",
                        "date": "2027-01-04",
                        "time_raw": "7:00PM",
                        "starts_at": "2027-01-04T19:00:00-05:00",
                        "opponent": "Union Catholic Regional High School",
                        "event_title": None,
                        "home_away": "away",
                        "location": "Union Catholic",
                        "bus_depart": "4:00 PM",
                    },
                    {
                        "source_event_id": "2",
                        "team_id": 1296964,
                        "activity": "Basketball: Girls Varsity Game",
                        "event_type": "game",
                        "date": "2027-01-02",
                        "time_raw": "2:30PM",
                        "starts_at": "2027-01-02T14:30:00-05:00",
                        "opponent": "Tappan Zee High School",
                        "event_title": None,
                        "home_away": "home",
                        "location": "Demarest High School",
                        "bus_depart": "12:30 PM",
                    },
                ],
            }

        with self.client.session_transaction() as session:
            session["_user_id"] = "1"
            session["_fresh"] = True
        response = self.client.post(
            "/chatham-hs/upload",
            data={
                "schedule_file": (io.BytesIO(json.dumps(payload).encode()), "chatham_hs_schedule.json")
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Imported 2 events", response.data)
        self.assertIn("Tappan Zee".encode(), response.data)
        self.assertIn(b"Union Catholic", response.data)


class DisplayHelpersTest(unittest.TestCase):
    def test_short_opponent_drops_school_suffixes(self):
        self.assertEqual(short_opponent("Delbarton School"), "Delbarton")
        self.assertEqual(short_opponent("Madison High School"), "Madison")
        self.assertEqual(short_opponent("Hillsborough Athletics"), "Hillsborough Athletics")
        self.assertEqual(short_opponent("TBA NJ"), "TBA NJ")

    def test_team_label_uses_sport_emoji(self):
        team = ChathamHsTeam(name="Boys Varsity Basketball", sport="Basketball", gender="Boys")
        self.assertEqual(team_label(team), "🏀 Boys")
