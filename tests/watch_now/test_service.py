import os
import unittest
from datetime import datetime, timezone

import requests
from flask import Flask

from app import db
from app.projects.watch_now.core.leagues import LEAGUE_ORDER
from app.projects.watch_now.core.service import refresh_board
from app.projects.watch_now.models import WatchNowFetchLog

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


def _college_payload(home_conference, away_conference):
    payload = _payload()
    competitors = payload["events"][0]["competitions"][0]["competitors"]
    competitors[0]["team"]["conferenceId"] = home_conference
    competitors[1]["team"]["conferenceId"] = away_conference
    payload["events"][0]["status"]["period"] = 2
    payload["events"][0]["status"]["clock"] = 0
    return payload


def _payload(state="in"):
    return {
        "events": [
            {
                "id": "9",
                "status": {
                    "clock": 0,
                    "displayClock": "0:00",
                    "period": 4,
                    "type": {"name": "STATUS_IN_PROGRESS", "state": state},
                },
                "competitions": [
                    {
                        "competitors": [
                            {
                                "homeAway": "home",
                                "score": "70",
                                "team": {"displayName": "Home"},
                            },
                            {
                                "homeAway": "away",
                                "score": "70",
                                "team": {"displayName": "Away"},
                            },
                        ]
                    }
                ],
            }
        ]
    }


class RefreshBoardTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_second_call_uses_the_snapshot(self):
        calls = []

        def fetcher(key):
            calls.append(key)
            return _payload() if key == "nba" else {"events": []}

        first = refresh_board(fetcher=fetcher)
        second = refresh_board(fetcher=fetcher)

        self.assertEqual(calls, list(LEAGUE_ORDER))
        self.assertEqual(len(first["games"]), 1)
        self.assertEqual(first["games"][0]["excitement"], 100)
        self.assertEqual(first["games"][0]["leagueLabel"], "NBA")
        self.assertEqual(second["games"], first["games"])
        self.assertEqual(first["updated"], "Updated just now")
        self.assertNotIn("down", first["games"][0])

    def test_failed_league_keeps_the_previous_games(self):
        def ok(key):
            return _payload() if key == "nhl" else {"events": []}

        def fail_nhl(key):
            if key == "nhl":
                raise requests.ConnectionError("down")
            return {"events": []}

        refresh_board(fetcher=ok)
        log = WatchNowFetchLog.query.filter_by(league="nhl").one()
        log.last_fetched_at = datetime(2000, 1, 1)
        db.session.commit()

        board = refresh_board(fetcher=fail_nhl)
        nhl_games = [game for game in board["games"] if game["league"] == "nhl"]
        self.assertEqual(len(nhl_games), 1)
        self.assertIn("NHL", board["errors"])

    def test_other_college_conferences_are_halved(self):
        def fetcher(key):
            if key == "ncaam":
                return _college_payload(14, 12)
            return {"events": []}

        board = refresh_board(fetcher=fetcher)
        game = next(game for game in board["games"] if game["league"] == "ncaam")
        self.assertEqual(game["excitement"], 50)

    def test_a_power_conference_game_is_not_halved(self):
        def fetcher(key):
            if key == "ncaam":
                return _college_payload(7, 14)
            return {"events": []}

        board = refresh_board(fetcher=fetcher)
        game = next(game for game in board["games"] if game["league"] == "ncaam")
        self.assertEqual(game["excitement"], 100)

    def test_finals_are_not_stored(self):
        def fetcher(key):
            return _payload(state="post") if key == "nba" else {"events": []}

        board = refresh_board(fetcher=fetcher)
        self.assertEqual(board["games"], [])
        self.assertEqual(board["errors"], [])

    def test_a_game_that_ends_is_removed(self):
        calls = {"n": 0}

        def fetcher(key):
            if key != "nba":
                return {"events": []}
            calls["n"] += 1
            return _payload(state="in" if calls["n"] == 1 else "post")

        first = refresh_board(fetcher=fetcher)
        self.assertEqual(len(first["games"]), 1)

        log = WatchNowFetchLog.query.filter_by(league="nba").one()
        log.last_fetched_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        db.session.commit()

        second = refresh_board(fetcher=fetcher)
        self.assertEqual(second["games"], [])
