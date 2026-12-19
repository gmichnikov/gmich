import os
import unittest

from flask import Flask

from app import db
from app.projects.watch_now.core.snapshots import capture_snapshot, snapshot_games
from app.projects.watch_now.models import WatchNowSnapshot

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_test_app():
    app = Flask(
        __name__,
        template_folder=os.path.join(ROOT, "app", "templates"),
    )
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret"
    db.init_app(app)
    return app


def _payload():
    return {
        "events": [
            {
                "id": "9",
                "status": {
                    "clock": 0,
                    "displayClock": "0:00",
                    "period": 2,
                    "type": {"name": "STATUS_IN_PROGRESS", "state": "in"},
                },
                "competitions": [
                    {
                        "competitors": [
                            {
                                "homeAway": "home",
                                "score": "70",
                                "team": {
                                    "displayName": "Home",
                                    "id": "10",
                                    "conferenceId": 14,
                                },
                            },
                            {
                                "homeAway": "away",
                                "score": "70",
                                "team": {
                                    "displayName": "Away",
                                    "id": "11",
                                    "conferenceId": 12,
                                },
                            },
                        ]
                    }
                ],
            }
        ]
    }


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_snapshot_keeps_the_halved_college_score(self):
        def fetcher(key):
            return _payload() if key == "ncaam" else {"events": []}

        snapshot = capture_snapshot("  half weight looked wrong  ", 4, fetcher=fetcher)
        games = snapshot_games(snapshot)

        self.assertEqual(snapshot.note, "half weight looked wrong")
        self.assertEqual(snapshot.game_count, 1)
        self.assertEqual(snapshot.created_by_user_id, 4)
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0]["excitement"], 50)
        self.assertEqual(games[0]["baseExcitement"], 100)
        self.assertEqual(games[0]["conferenceFactor"], 0.5)
        self.assertEqual(games[0]["awayConferenceId"], 12)
        self.assertEqual(games[0]["homeTeamId"], 10)

    def test_later_board_changes_do_not_change_the_snapshot(self):
        def live(key):
            return _payload() if key == "ncaam" else {"events": []}

        def empty(key):
            return {"events": []}

        snapshot = capture_snapshot("", 4, fetcher=live)
        capture_snapshot("second", 4, fetcher=empty)

        frozen = snapshot_games(db.session.get(WatchNowSnapshot, snapshot.id))
        self.assertEqual(len(frozen), 1)
        self.assertEqual(frozen[0]["excitement"], 50)
        self.assertEqual(WatchNowSnapshot.query.count(), 2)
