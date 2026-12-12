import os
import unittest
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app.projects.njt.stations import station_for

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test-secret"
    app.config["GOOGLE_ADS_IDS"] = []
    app.config["WTF_CSRF_ENABLED"] = False
    CSRFProtect(app)
    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(_user_id):
        return None

    from app.projects.njt.routes import njt_bp

    app.register_blueprint(njt_bp)
    app.add_url_rule("/", endpoint="main.index", view_func=lambda: "home")
    app.add_url_rule("/login", endpoint="auth.login", view_func=lambda: "login")
    app.add_url_rule("/register", endpoint="auth.register", view_func=lambda: "register")
    return app


class NjtPageTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()

    @patch("app.projects.njt.routes.vehicle_positions", return_value={"626": {"train": "626"}, "2001": {"train": "2001"}})
    @patch("app.projects.njt.routes.log_project_visit")
    @patch("app.projects.njt.routes.live_board")
    @patch("app.projects.njt.routes.commute_day")
    @patch("app.projects.njt.routes.get_feed")
    def test_page_shows_both_lists_without_login(self, get_feed, commute_day, live_board, _log, _vehicles):
        get_feed.return_value = {
            "homes": {"nyp": ["CHATHAM", "SUMMIT"], "hoboken": ["CHATHAM", "GLADSTONE"]},
        }
        chatham = station_for(None, get_feed.return_value)
        commute_day.return_value = {
            "morning": [
                {
                    "train": "0626",
                    "depart": "7:17 AM",
                    "arrive": "8:03 AM",
                    "depart_minutes": 437,
                    "minutes": 46,
                    "departed": True,
                }
            ],
            "evening": [
                {
                    "train": "2001",
                    "depart": "3:26 PM",
                    "arrive": "4:08 PM",
                    "depart_minutes": 926,
                    "minutes": 42,
                    "departed": True,
                }
            ],
        }
        live_board.return_value = {
            "direction": "to_ny",
            "origin_name": "Chatham",
            "dest_name": "New York Penn Station",
            "trains": [
                {
                    "depart": "11:20 PM",
                    "arrive": "12:15 AM",
                    "train": "6680",
                    "destination": "New York",
                    "track": "1",
                    "line": "Morristown Line",
                    "status": "in 4 Min",
                    "minutes": 55,
                    "late": "",
                    "note": "",
                }
            ],
            "others": [],
            "messages": [],
        }
        response = self.client.get("/njt/")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("Leave Chatham, 6:00–10:00 AM", body)
        self.assertIn("Leave New York, 3:00–9:00 PM", body)
        self.assertIn("46 min", body)
        self.assertIn('href="/njt/train/0626?dest=nyp"', body)
        self.assertIn('href="/njt/train/2001?dest=nyp"', body)
        self.assertNotIn("/njt/train/6680", body)
        self.assertIn("Train 6680", body)
        self.assertIn("55 min", body)
        self.assertIn("Left", body)
        self.assertIn("Chatham → New York Penn Station", body)
        self.assertIn('href="/njt/?dest=hoboken"', body)
        self.assertIn("From", body)
        self.assertIn(">Chatham</option>", body)
        self.assertIn(">Summit</option>", body)

        hoboken = self.client.get("/njt/?dest=hoboken")
        self.assertEqual(hoboken.status_code, 200)
        hoboken_body = hoboken.get_data(as_text=True)
        self.assertIn("To Hoboken", hoboken_body)
        self.assertIn("Leave Hoboken, 3:00–9:00 PM", hoboken_body)
        self.assertIn("Chatham toward Hoboken", hoboken_body)
        when = commute_day.call_args.kwargs["now"]
        commute_day.assert_called_with(now=when, terminal="hoboken", home="CHATHAM", feed=get_feed.return_value)
        live_board.assert_called_with(when, terminal="hoboken", home=chatham)

        summit = self.client.get("/njt/?station=summit")
        summit_body = summit.get_data(as_text=True)
        self.assertIn("Leave Summit, 6:00–10:00 AM", summit_body)
        self.assertIn("To Summit", summit_body)
        self.assertIn("toward Summit", summit_body)
        self.assertIn("station=summit", summit_body)
        self.assertIn('value="summit" selected', summit_body)
        commute_day.assert_called_with(
            now=commute_day.call_args.kwargs["now"],
            terminal="nyp",
            home="SUMMIT",
            feed=get_feed.return_value,
        )

    @patch("app.projects.njt.routes.log_project_visit")
    @patch("app.projects.njt.routes.train_detail")
    @patch("app.projects.njt.routes.get_feed")
    def test_train_page_shows_position_and_stops(self, get_feed, train_detail, _log):
        get_feed.return_value = {"homes": {"nyp": ["CHATHAM", "SUMMIT"], "hoboken": ["CHATHAM"]}}
        train_detail.return_value = {
            "train": "6679",
            "position": {
                "train": "6679",
                "line": "Morristown Line",
                "direction": "Westbound",
                "next_stop": "Madison",
                "late": "2 min late",
                "updated": "",
                "lat": 40.74,
                "lon": -74.38,
            },
            "schedule": {
                "train": "6679",
                "destination": "Dover",
                "stops": [
                    {
                        "name": "Chatham",
                        "scheduled": "11:40 PM",
                        "estimated": "11:40 PM",
                        "departed": True,
                        "upcoming": False,
                        "status": "",
                    },
                    {
                        "name": "Madison",
                        "scheduled": "11:45 PM",
                        "estimated": "11:47 PM",
                        "departed": False,
                        "upcoming": True,
                        "status": "OnTime",
                    },
                ],
            },
        }
        response = self.client.get("/njt/train/6679?dest=hoboken")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("Next stop Madison", body)
        self.assertIn("2 min late", body)
        self.assertIn("openstreetmap.org", body)
        self.assertIn("To Dover", body)
        self.assertIn("Madison", body)
        self.assertIn('href="/njt/?dest=hoboken"', body)
        back = self.client.get("/njt/train/6679?dest=hoboken&station=summit")
        self.assertIn('href="/njt/?dest=hoboken&amp;station=summit"', back.get_data(as_text=True))
