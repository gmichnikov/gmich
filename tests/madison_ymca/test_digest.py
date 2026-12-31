import os
import unittest
from datetime import date, datetime
from unittest.mock import patch

from flask import Flask

from app import db
from app.models import User
from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.digest import send_weekly_digests
from app.projects.madison_ymca.models import (
    MadisonYmcaAllowlist,
    MadisonYmcaDigestSend,
    MadisonYmcaFavorite,
    MadisonYmcaSession,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WEDNESDAY = datetime(2026, 12, 30, 8, 0, tzinfo=EASTERN)
THURSDAY = datetime(2026, 12, 31, 8, 0, tzinfo=EASTERN)


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret"
    db.init_app(app)
    return app


def _create_tables():
    User.__table__.create(db.engine)
    MadisonYmcaSession.__table__.create(db.engine)
    MadisonYmcaAllowlist.__table__.create(db.engine)
    MadisonYmcaFavorite.__table__.create(db.engine)
    MadisonYmcaDigestSend.__table__.create(db.engine)


def _drop_tables():
    MadisonYmcaDigestSend.__table__.drop(db.engine)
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
        "signup_url": "https://groupexpro.com/gxp/reservations/schedule/index/1/12/31/2026",
        "registration_opens_at": datetime(2026, 12, 29, 18, 0, tzinfo=EASTERN),
        "registration_not_yet": False,
    }
    values.update(kwargs)
    db.session.add(MadisonYmcaSession(**values))
    db.session.commit()


class MadisonYmcaDigestTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        _create_tables()
        _add_user(2, "member@example.com")
        _add_user(3, "nofaves@example.com")
        db.session.add(MadisonYmcaAllowlist(user_id=2))
        db.session.add(MadisonYmcaAllowlist(user_id=3))
        db.session.add(
            MadisonYmcaFavorite(
                user_id=2, name="Lap Swim", name_normalized="lap swim"
            )
        )
        db.session.add(
            MadisonYmcaFavorite(user_id=2, name="Yoga", name_normalized="yoga")
        )
        db.session.commit()
        _add_session()
        _add_session(
            unique_id="2",
            name="Yoga",
            name_normalized="yoga",
            canceled=True,
            time_raw="8:00am-8:55am",
            starts_at=datetime(2026, 12, 31, 8, 0, tzinfo=EASTERN),
            duration_min=55,
            signup_url=None,
        )
        _add_session(
            unique_id="3",
            name="Yoga",
            name_normalized="yoga",
            time_raw="9:00am-9:55am",
            starts_at=datetime(2026, 12, 31, 9, 0, tzinfo=EASTERN),
            duration_min=55,
            registration_opens_at=datetime(2026, 12, 31, 7, 0, tzinfo=EASTERN),
            registration_not_yet=True,
        )

    def tearDown(self):
        db.session.remove()
        _drop_tables()
        self.ctx.pop()

    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    def test_non_wednesday_does_not_send(self, _today):
        with patch("app.projects.madison_ymca.digest.send_email") as send_email:
            result = send_weekly_digests(now=THURSDAY)
        self.assertEqual(result["sent"], 0)
        send_email.assert_not_called()
        self.assertEqual(MadisonYmcaDigestSend.query.count(), 0)

    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 30))
    @patch("app.projects.madison_ymca.pages._now_eastern", return_value=WEDNESDAY)
    def test_wednesday_digest_sends_once_and_skips_canceled(self, _now, _pages_today, _ingest_today):
        with patch("app.projects.madison_ymca.digest.send_email") as send_email:
            first = send_weekly_digests(now=WEDNESDAY)
            second = send_weekly_digests(now=WEDNESDAY)

        self.assertEqual(first["sent"], 1)
        self.assertEqual(second["sent"], 0)
        self.assertEqual(send_email.call_count, 1)
        to_email, subject, text_content = send_email.call_args[0][:3]
        self.assertEqual(to_email, "member@example.com")
        self.assertIn("Madison YMCA favorites", subject)
        self.assertIn("Lap Swim", text_content)
        self.assertIn("Register:", text_content)
        self.assertIn("Yoga", text_content)
        self.assertIn("Registration opens", text_content)
        self.assertIn("Add reminder:", text_content)
        self.assertNotIn("8:00am-8:55am", text_content)
        self.assertIn("/madison-ymca/?show=favorites&date=all", text_content)
        self.assertEqual(MadisonYmcaDigestSend.query.filter_by(status="sent").count(), 1)

    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 31))
    @patch("app.projects.madison_ymca.pages.eastern_today", return_value=date(2026, 12, 31))
    @patch("app.projects.madison_ymca.pages._now_eastern", return_value=THURSDAY)
    def test_force_sends_on_a_non_wednesday(self, _now, _pages_today, _ingest_today):
        with patch("app.projects.madison_ymca.digest.send_email") as send_email:
            result = send_weekly_digests(now=THURSDAY, force=True)
        self.assertEqual(result["sent"], 1)
        send_email.assert_called_once()

    @patch("app.projects.madison_ymca.ingest.eastern_today", return_value=date(2026, 12, 30))
    def test_removed_allowlist_user_is_not_emailed(self, _today):
        MadisonYmcaAllowlist.query.filter_by(user_id=2).delete()
        db.session.commit()
        with patch("app.projects.madison_ymca.digest.send_email") as send_email:
            result = send_weekly_digests(now=WEDNESDAY, force=True)
        self.assertEqual(result["sent"], 0)
        send_email.assert_not_called()
