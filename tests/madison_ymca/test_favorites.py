import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app import db
from app.models import LogEntry, User
from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaFavorite,
    MadisonYmcaSession,
)
from app.projects.madison_ymca.routes import madison_ymca_bp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_tables():
    User.__table__.create(db.engine)
    LogEntry.__table__.create(db.engine)
    MadisonYmcaSession.__table__.create(db.engine)
    MadisonYmcaAllowlist.__table__.create(db.engine)
    MadisonYmcaFavorite.__table__.create(db.engine)


def _drop_tables():
    MadisonYmcaFavorite.__table__.drop(db.engine)
    MadisonYmcaAllowlist.__table__.drop(db.engine)
    MadisonYmcaSession.__table__.drop(db.engine)
    LogEntry.__table__.drop(db.engine)
    User.__table__.drop(db.engine)


class _User:
    def __init__(self, user_id, email, is_admin=False):
        self.id = user_id
        self.email = email
        self.is_admin = is_admin
        self.is_authenticated = True
        self.is_active = True
        self.is_anonymous = False

    def get_id(self):
        return str(self.id)


USERS = {
    "1": _User(1, "admin@example.com", is_admin=True),
    "2": _User(2, "member@example.com"),
    "3": _User(3, "other@example.com"),
}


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
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        return USERS.get(user_id)

    app.register_blueprint(madison_ymca_bp)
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


def _add_user(user_id, email, is_admin=False):
    user = User(
        id=user_id,
        email=email,
        full_name=email.split("@")[0].title(),
        short_name=email.split("@")[0].title(),
        is_admin=is_admin,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _add_session(**kwargs):
    values = {
        "unique_id": "1",
        "name": "Lap Swim",
        "name_normalized": "lap swim",
        "canceled": False,
        "session_date": date(2026, 12, 31),
        "date_label": "Thursday, December 31, 2026",
        "time_raw": "6:00pm-6:30pm",
        "starts_at": datetime(2026, 12, 31, 18, 0, tzinfo=EASTERN),
        "duration_min": 30,
        "studio": "8-Lane Pool",
        "category": "Pool Schedule",
        "instructor": "Staff",
        "location": "General",
    }
    values.update(kwargs)
    db.session.add(MadisonYmcaSession(**values))
    db.session.commit()


class MadisonYmcaFavoriteTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        with self.app.app_context():
            _create_tables()
            _add_user(1, "admin@example.com", is_admin=True)
            _add_user(2, "member@example.com")
            _add_user(3, "other@example.com")
            _add_session()
            _add_session(
                unique_id="2",
                name="Yoga",
                name_normalized="yoga",
                time_raw="8:00am-8:55am",
                starts_at=datetime(2026, 12, 31, 8, 0, tzinfo=EASTERN),
                duration_min=55,
            )
            _add_session(
                unique_id="3",
                name="Lap Swim",
                name_normalized="lap swim",
                session_date=date(2027, 1, 1),
                date_label="Friday, January 1, 2027",
                time_raw="7:00am-7:30am",
                starts_at=datetime(2027, 1, 1, 7, 0, tzinfo=EASTERN),
                duration_min=30,
            )

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            _drop_tables()

    def _login(self, user_id):
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user_id)
            session["_fresh"] = True

    @patch("app.projects.madison_ymca.pages._now_eastern", return_value=datetime(2026, 12, 30, 12, 0, tzinfo=EASTERN))
    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.log_project_visit")
    def test_public_page_hides_favorite_controls(self, _log, _today, _pages_today, _ingest_today, _now):
        response = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"ymca-fav-btn", response.data)
        self.assertNotIn(b">Favorites</a>", response.data)
        self.assertNotIn(b">All Classes</a>", response.data)
        self.assertIn(b">All days</a>", response.data)

        self._login(3)
        signed_in = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertEqual(signed_in.status_code, 200)
        self.assertNotIn(b"ymca-fav-btn", signed_in.data)
        self.assertNotIn(b">Favorites</a>", signed_in.data)

    @patch("app.projects.madison_ymca.pages._now_eastern", return_value=datetime(2026, 12, 30, 12, 0, tzinfo=EASTERN))
    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.log_project_visit")
    def test_allowlisted_user_can_favorite_and_open_favorites_view(self, _log, _today, _pages_today, _ingest_today, _now):
        with self.app.app_context():
            db.session.add(MadisonYmcaAllowlist(user_id=2))
            db.session.commit()
        self._login(2)

        page = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertIn(b"ymca-fav-btn", page.data)
        self.assertIn(b">All Classes</a>", page.data)
        self.assertIn(b">Favorites</a>", page.data)
        self.assertIn(b">All days</a>", page.data)

        toggle = self.client.post(
            "/madison-ymca/favorites/toggle",
            data={"name": "Lap Swim", "next": "/madison-ymca/?date=2026-12-31&show=favorites"},
            follow_redirects=True,
        )
        self.assertEqual(toggle.status_code, 200)
        self.assertIn(b"Lap Swim", toggle.data)
        self.assertIn(b"ymca-fav-btn-on", toggle.data)
        self.assertNotIn(b"Yoga", toggle.data)
        self.assertNotIn(b"7:00am-7:30am", toggle.data)

        with self.app.app_context():
            self.assertEqual(MadisonYmcaFavorite.query.count(), 1)

        favorites = self.client.get("/madison-ymca/?show=favorites&date=all")
        self.assertEqual(favorites.status_code, 200)
        self.assertIn(b"Lap Swim", favorites.data)
        self.assertIn(b"Thu 12/31", favorites.data)
        self.assertIn(b"Fri 1/1", favorites.data)
        self.assertNotIn(b"Yoga", favorites.data)
        self.assertIn(b">Calendar</a>", favorites.data)

        favorites_calendar = self.client.get(
            "/madison-ymca/?show=favorites&date=all&layout=calendar"
        )
        self.assertEqual(favorites_calendar.status_code, 200)
        self.assertIn(b"ymca-cal-day", favorites_calendar.data)
        self.assertIn(b"Thursday, December 31", favorites_calendar.data)
        self.assertIn(b"Friday, January 1", favorites_calendar.data)
        self.assertNotIn(b"Yoga", favorites_calendar.data)

        redirected = self.client.get("/madison-ymca/favorites")
        self.assertEqual(redirected.status_code, 302)
        self.assertIn("show=favorites", redirected.headers["Location"])
        self.assertIn("date=all", redirected.headers["Location"])

    def test_admin_can_allowlist_and_remove_without_deleting_favorites(self):
        self._login(1)
        add = self.client.post(
            "/madison-ymca/admin",
            data={"user_id": 2},
            follow_redirects=True,
        )
        self.assertEqual(add.status_code, 200)
        self.assertIn(b"member@example.com", add.data)

        with self.app.app_context():
            row = MadisonYmcaAllowlist.query.filter_by(user_id=2).one()
            db.session.add(
                MadisonYmcaFavorite(
                    user_id=2, name="Lap Swim", name_normalized="lap swim"
                )
            )
            db.session.commit()
            allowlist_id = row.id

        remove = self.client.post(
            f"/madison-ymca/admin/{allowlist_id}/remove",
            follow_redirects=True,
        )
        self.assertEqual(remove.status_code, 200)
        with self.app.app_context():
            self.assertIsNone(MadisonYmcaAllowlist.query.filter_by(user_id=2).first())
            self.assertEqual(MadisonYmcaFavorite.query.filter_by(user_id=2).count(), 1)

        self._login(2)
        hidden = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertNotIn(b"ymca-fav-btn", hidden.data)
        denied = self.client.get("/madison-ymca/favorites")
        self.assertEqual(denied.status_code, 403)
        ignored = self.client.get("/madison-ymca/?show=favorites&date=2026-12-31")
        self.assertEqual(ignored.status_code, 200)
        self.assertIn(b"Yoga", ignored.data)
        self.assertIn(b"Lap Swim", ignored.data)
