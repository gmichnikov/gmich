import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app import db
from app.models import User
from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.favorites import set_remind_weekdays
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaFavorite,
    MadisonYmcaReminderSend,
    MadisonYmcaSession,
)
from app.projects.madison_ymca.reminders import send_registration_reminders
from app.projects.madison_ymca.routes import madison_ymca_bp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NOW = datetime(2026, 12, 30, 16, 5, tzinfo=EASTERN)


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


class _User:
    def __init__(self, user_id, email):
        self.id = user_id
        self.email = email
        self.is_admin = False
        self.is_authenticated = True
        self.is_active = True
        self.is_anonymous = False

    def get_id(self):
        return str(self.id)


USERS = {"2": _User(2, "member@example.com")}


def _create_tables():
    User.__table__.create(db.engine)
    MadisonYmcaSession.__table__.create(db.engine)
    MadisonYmcaAllowlist.__table__.create(db.engine)
    MadisonYmcaFavorite.__table__.create(db.engine)
    MadisonYmcaReminderSend.__table__.create(db.engine)


def _drop_tables():
    MadisonYmcaReminderSend.__table__.drop(db.engine)
    MadisonYmcaFavorite.__table__.drop(db.engine)
    MadisonYmcaAllowlist.__table__.drop(db.engine)
    MadisonYmcaSession.__table__.drop(db.engine)
    User.__table__.drop(db.engine)


def _add_user(user_id, email):
    user = User(
        id=user_id,
        email=email,
        full_name=email.split("@")[0].title(),
        short_name=email.split("@")[0].title(),
    )
    db.session.add(user)
    db.session.commit()
    return user


def _add_session(**kwargs):
    values = {
        "unique_id": "1",
        "name": "Adult & Family Basketball",
        "name_normalized": "adult & family basketball",
        "canceled": False,
        "session_date": date(2027, 1, 1),
        "date_label": "Friday, January 1, 2027",
        "time_raw": "4:00pm-6:30pm",
        "starts_at": datetime(2027, 1, 1, 16, 0, tzinfo=EASTERN),
        "duration_min": 150,
        "studio": "FC Gymnasium - Court 1",
        "category": "Gymnasium Schedule",
        "instructor": "Staff",
        "location": "General",
        "signup_url": "https://groupexpro.com/gxp/reservations/schedule/index/1/01/01/2027",
        "registration_opens_at": datetime(2026, 12, 30, 16, 0, tzinfo=EASTERN),
        "registration_not_yet": False,
    }
    values.update(kwargs)
    db.session.add(MadisonYmcaSession(**values))
    db.session.commit()


class MadisonYmcaReminderTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        _create_tables()
        _add_user(2, "member@example.com")
        db.session.add(MadisonYmcaAllowlist(user_id=2))
        db.session.add(
            MadisonYmcaFavorite(
                user_id=2,
                name="Adult & Family Basketball",
                name_normalized="adult & family basketball",
            )
        )
        db.session.commit()
        _add_session()
        _add_session(
            unique_id="2",
            session_date=date(2027, 1, 2),
            date_label="Saturday, January 2, 2027",
            time_raw="9:00am-9:45am",
            starts_at=datetime(2027, 1, 2, 9, 0, tzinfo=EASTERN),
            duration_min=45,
            signup_url="https://groupexpro.com/gxp/reservations/schedule/index/2/01/02/2027",
            registration_opens_at=datetime(2026, 12, 31, 9, 0, tzinfo=EASTERN),
        )

    def tearDown(self):
        db.session.remove()
        _drop_tables()
        self.ctx.pop()

    def _login(self):
        with self.client.session_transaction() as session:
            session["_user_id"] = "2"
            session["_fresh"] = True

    def test_no_selected_days_does_not_send(self):
        with patch("app.projects.madison_ymca.reminders.send_email") as send_email:
            result = send_registration_reminders(now=NOW)
        self.assertEqual(result["sent"], 0)
        send_email.assert_not_called()
        self.assertEqual(MadisonYmcaReminderSend.query.count(), 0)

    def test_matching_weekday_sends_once_and_skips_other_days(self):
        set_remind_weekdays(2, "Adult & Family Basketball", [4])
        with patch("app.projects.madison_ymca.reminders.send_email") as send_email:
            first = send_registration_reminders(now=NOW)
            second = send_registration_reminders(now=NOW)

        self.assertEqual(first["sent"], 1)
        self.assertEqual(second["sent"], 0)
        self.assertEqual(send_email.call_count, 1)
        to_email, subject, text_content = send_email.call_args[0][:3]
        self.assertEqual(to_email, "member@example.com")
        self.assertIn("registration is open", subject)
        self.assertIn("Fri 1/1", text_content)
        self.assertIn("Register:", text_content)
        self.assertNotIn("Sat 1/2", text_content)
        self.assertEqual(
            MadisonYmcaReminderSend.query.filter_by(status="sent").count(), 1
        )

    def test_combined_email_when_two_watched_sessions_open_together(self):
        set_remind_weekdays(2, "Adult & Family Basketball", [4, 5])
        session = MadisonYmcaSession.query.filter_by(unique_id="2").one()
        session.registration_opens_at = datetime(2026, 12, 30, 16, 0, tzinfo=EASTERN)
        db.session.commit()
        with patch("app.projects.madison_ymca.reminders.send_email") as send_email:
            result = send_registration_reminders(now=NOW)

        self.assertEqual(result["sent"], 1)
        send_email.assert_called_once()
        text_content = send_email.call_args[0][2]
        self.assertIn("Fri 1/1", text_content)
        self.assertIn("Sat 1/2", text_content)
        self.assertEqual(MadisonYmcaReminderSend.query.count(), 2)

    def test_canceled_and_unsigned_sessions_are_skipped(self):
        set_remind_weekdays(2, "Adult & Family Basketball", [4])
        session = MadisonYmcaSession.query.filter_by(unique_id="1").one()
        session.canceled = True
        db.session.commit()
        with patch("app.projects.madison_ymca.reminders.send_email") as send_email:
            result = send_registration_reminders(now=NOW)
        self.assertEqual(result["sent"], 0)
        send_email.assert_not_called()

    @patch("app.projects.madison_ymca.pages._now_eastern", return_value=NOW)
    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.log_project_visit")
    def test_favorites_page_can_save_reminder_days(
        self, _log, _today, _pages_today, _ingest_today, _now
    ):
        self._login()
        schedule = self.client.get("/madison-ymca/?show=favorites&date=all")
        self.assertEqual(schedule.status_code, 200)
        self.assertIn(b"Email reminder settings", schedule.data)
        self.assertNotIn(b"Remind me when registration opens", schedule.data)

        page = self.client.get("/madison-ymca/email-settings")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Email reminder settings", page.data)
        self.assertIn(b"Adult &amp; Family Basketball", page.data)
        self.assertIn(b"Remind me when registration opens", page.data)

        saved = self.client.post(
            "/madison-ymca/favorites/reminders",
            data={
                "name": "Adult & Family Basketball",
                "weekday": ["4", "5"],
                "next": "/madison-ymca/email-settings",
            },
            follow_redirects=True,
        )
        self.assertEqual(saved.status_code, 200)
        favorite = MadisonYmcaFavorite.query.filter_by(user_id=2).one()
        self.assertEqual(favorite.remind_weekdays, "4,5")
        self.assertIn(b"ymca-remind-day-on", saved.data)
