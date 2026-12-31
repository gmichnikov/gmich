import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app import db
from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.models import MadisonYmcaAllowlist, MadisonYmcaSession
from app.projects.madison_ymca.routes import madison_ymca_bp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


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
        return None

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


def _add_session(**kwargs):
    values = {
        "unique_id": "1",
        "class_id": "12537496",
        "name": "Adult Pick Up Basketball",
        "name_normalized": "adult pick up basketball",
        "canceled": False,
        "session_date": date(2026, 12, 30),
        "date_label": "Wednesday, December 30, 2026",
        "time_raw": "5:15am-7:15am",
        "starts_at": datetime(2026, 12, 30, 5, 15, tzinfo=EASTERN),
        "duration_min": 120,
        "studio": "FC Gymnasium - Court 1",
        "category": "Gymnasium Schedule",
        "instructor": "Staff",
        "location": "General",
        "signup_url": "https://groupexpro.com/gxp/reservations/schedule/index/12537496/12/30/2026",
        "registration_opens_at": datetime(2026, 12, 28, 5, 15, tzinfo=EASTERN),
        "registration_not_yet": False,
    }
    values.update(kwargs)
    session = MadisonYmcaSession(**values)
    db.session.add(session)
    db.session.commit()
    return session


class MadisonYmcaPageTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        with self.app.app_context():
            MadisonYmcaSession.__table__.create(db.engine)
            MadisonYmcaAllowlist.__table__.create(db.engine)

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            MadisonYmcaAllowlist.__table__.drop(db.engine)
            MadisonYmcaSession.__table__.drop(db.engine)

    @patch("app.projects.madison_ymca.routes.log_project_visit")
    def test_page_is_public_and_empty_without_data(self, _log):
        response = self.client.get("/madison-ymca/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"ymca-page", response.data)
        self.assertIn(b"No classes are stored yet.", response.data)

    @patch(
        "app.projects.madison_ymca.pages._now_eastern",
        return_value=datetime(2026, 12, 30, 12, 0, tzinfo=EASTERN),
    )
    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.routes.log_project_visit")
    def test_today_page_hides_ended_classes_and_keeps_later_ones(
        self, _log, _today, _pages_today, _ingest_today, _now
    ):
        with self.app.app_context():
            _add_session(
                time_raw="5:15am-7:15am",
                starts_at=datetime(2026, 12, 30, 5, 15, tzinfo=EASTERN),
                duration_min=120,
            )
            _add_session(
                unique_id="2",
                name="Yoga",
                name_normalized="yoga",
                time_raw="8:00am-8:55am",
                starts_at=datetime(2026, 12, 30, 8, 0, tzinfo=EASTERN),
                duration_min=55,
                registration_opens_at=datetime(2026, 12, 31, 8, 0, tzinfo=EASTERN),
                registration_not_yet=True,
                signup_url="https://groupexpro.com/gxp/reservations/schedule/index/1/12/30/2026",
            )
            _add_session(
                unique_id="3",
                name="BODYPUMP",
                name_normalized="bodypump",
                canceled=True,
                time_raw="9:00am-9:55am",
                starts_at=datetime(2026, 12, 30, 9, 0, tzinfo=EASTERN),
                duration_min=55,
                signup_url=None,
            )
            _add_session(
                unique_id="4",
                session_date=date(2026, 12, 31),
                date_label="Thursday, December 31, 2026",
                time_raw="7:00am-8:00am",
                starts_at=datetime(2026, 12, 31, 7, 0, tzinfo=EASTERN),
                duration_min=60,
            )
            _add_session(
                unique_id="5",
                name="Lap Swim",
                name_normalized="lap swim",
                time_raw="6:00pm-6:30pm",
                starts_at=datetime(2026, 12, 30, 18, 0, tzinfo=EASTERN),
                duration_min=30,
                signup_url=None,
            )
            _add_session(
                unique_id="6",
                name="Masters Swim",
                name_normalized="masters swim",
                time_raw="11:30am-12:30pm",
                starts_at=datetime(2026, 12, 30, 11, 30, tzinfo=EASTERN),
                duration_min=60,
                signup_url=None,
            )

        response = self.client.get("/madison-ymca/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b">All days</a>", response.data)
        self.assertNotIn(b"Adult Pick Up Basketball", response.data)
        self.assertNotIn(b"Yoga", response.data)
        self.assertNotIn(b"BODYPUMP", response.data)
        self.assertIn(b"Lap Swim", response.data)
        self.assertIn(b"Masters Swim", response.data)
        self.assertNotIn(b"Thursday, December 31, 2026", response.data)

        next_day = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertEqual(next_day.status_code, 200)
        self.assertIn(b"Adult Pick Up Basketball", next_day.data)

        all_days = self.client.get("/madison-ymca/?date=all")
        self.assertEqual(all_days.status_code, 200)
        self.assertIn(b"Lap Swim", all_days.data)
        self.assertIn(b"Adult Pick Up Basketball", all_days.data)
        self.assertIn(b"Wed 12/30", all_days.data)
        self.assertIn(b"Thu 12/31", all_days.data)

        class_page = self.client.get(
            "/madison-ymca/class?name=Adult+Pick+Up+Basketball"
        )
        self.assertEqual(class_page.status_code, 200)
        self.assertNotIn(b"Wed 12/30", class_page.data)
        self.assertIn(b"Thu 12/31", class_page.data)
        self.assertIn(
            b'href="/madison-ymca/class?name=Adult+Pick+Up+Basketball&amp;date=2026-12-31"',
            class_page.data,
        )
        self.assertNotIn(b'href="/madison-ymca/?date=2026-12-31"', class_page.data)

        class_day = self.client.get(
            "/madison-ymca/class?name=Adult+Pick+Up+Basketball&date=2026-12-31"
        )
        self.assertEqual(class_day.status_code, 200)
        self.assertIn(b"Adult Pick Up Basketball", class_day.data)
        self.assertIn(b"Sessions on Thursday, December 31.", class_day.data)
        self.assertNotIn(b"Lap Swim", class_day.data)
        self.assertNotIn(b"Yoga", class_day.data)

        class_calendar = self.client.get(
            "/madison-ymca/class?name=Adult+Pick+Up+Basketball&layout=calendar"
        )
        self.assertEqual(class_calendar.status_code, 200)
        self.assertIn(b"ymca-cal-card", class_calendar.data)
        self.assertIn(b"Thursday, December 31", class_calendar.data)
        self.assertIn(b">Calendar</a>", class_calendar.data)
        self.assertNotIn(b"ymca-session-actions", class_calendar.data)

        all_days_calendar = self.client.get("/madison-ymca/?date=all&layout=calendar")
        self.assertEqual(all_days_calendar.status_code, 200)
        self.assertIn(b"ymca-cal-day", all_days_calendar.data)
        self.assertIn(b"Wednesday, December 30", all_days_calendar.data)
        self.assertIn(b"Thursday, December 31", all_days_calendar.data)
        self.assertIn(b"Filter by class name", response.data)
        self.assertNotIn(b"Hide canceled classes", response.data)

        next_day_canceled = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertNotIn(b"Hide canceled classes", next_day_canceled.data)

        with self.app.app_context():
            _add_session(
                unique_id="7",
                name="Family Basketball",
                name_normalized="family basketball",
                canceled=True,
                session_date=date(2026, 12, 31),
                date_label="Thursday, December 31, 2026",
                time_raw="4:00pm-5:00pm",
                starts_at=datetime(2026, 12, 31, 16, 0, tzinfo=EASTERN),
                duration_min=60,
                signup_url=None,
            )

        canceled_day = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertIn(b"Hide canceled classes", canceled_day.data)
        self.assertIn(b"Family Basketball", canceled_day.data)
        self.assertIn(b'data-ymca-canceled="1"', canceled_day.data)

        with self.app.app_context():
            _add_session(
                unique_id="8",
                name="Yoga Flow",
                name_normalized="yoga flow",
                session_date=date(2026, 12, 31),
                date_label="Thursday, December 31, 2026",
                time_raw="5:00pm-6:00pm",
                starts_at=datetime(2026, 12, 31, 17, 0, tzinfo=EASTERN),
                duration_min=60,
                studio="Buttenheim",
                category="Group Exercise",
                instructor='Mindy Y.<span class="subbed" style="color: #CC0000;">(sub for Galina I.)</span>',
                signup_url=None,
            )

        sub_page = self.client.get("/madison-ymca/?date=2026-12-31")
        self.assertIn(b"Mindy Y. (sub for Galina I.)", sub_page.data)
        self.assertNotIn(b"<span class=\"subbed\"", sub_page.data)
        self.assertNotIn(b"&lt;span class=", sub_page.data)
