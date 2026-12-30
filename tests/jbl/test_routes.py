import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app import db
from app.projects.jbl.models import JblFetchRun, JblGame, JblLeagueState, JblStanding
from app.projects.jbl.routes import jbl_bp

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

    app.register_blueprint(jbl_bp)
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


def _add_game(**kwargs):
    values = {
        "league": "B6 - Silver",
        "division": "B6S-W",
        "starts_at": datetime(2027, 1, 2, 9, 0),
        "home_team": "Denville B6S-W",
        "away_team": "Chester B6S-W",
        "home_score": 0,
        "away_score": 0,
        "location": "Denville - Valleyview Middle School",
        "sub_site": "Gym",
        "is_played": False,
        "is_placeholder": False,
    }
    values.update(kwargs)
    db.session.add(JblGame(**values))


class JblPageTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @patch("app.projects.jbl.routes.log_project_visit")
    def test_home_page_is_public(self, _log):
        response = self.client.get("/jbl/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Youth basketball scores, schedules, and standings.", response.data)
        self.assertIn(b"No games are stored yet.", response.data)
        self.assertIn(b"jbl-page", response.data)

    @patch("app.projects.jbl.routes.log_project_visit")
    def test_home_page_routes_to_leagues_and_towns(self, _log):
        with self.app.app_context():
            db.session.add(
                JblFetchRun(
                    started_at=datetime(2026, 12, 27, 2, 36, tzinfo=timezone.utc),
                    finished_at=datetime(2026, 12, 27, 3, 16, tzinfo=timezone.utc),
                    status="success",
                    trigger="cli",
                    message="Saved 27 leagues.",
                )
            )
            _add_game(
                starts_at=datetime(2026, 12, 6, 10, 30),
                home_team="Old Unplayed Home",
                away_team="Old Unplayed Away",
            )
            _add_game(
                starts_at=datetime(2026, 12, 22, 19, 45),
                home_team="Morristown White B6B-W",
                away_team="Basking Ridge White B6B-W",
                home_score=19,
                away_score=38,
                is_played=True,
                division="B6B-W",
                league="B6 - Bronze",
            )
            _add_game()
            db.session.add(
                JblStanding(
                    league="B6 - Silver",
                    team="Chester B6S-W",
                    wins=4,
                    losses=1,
                    points=13,
                    points_for=223,
                    points_against=162,
                )
            )
            db.session.commit()

        response = self.client.get("/jbl/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Updated Dec 26, 10:16 PM ET.", response.data)
        self.assertNotIn(b"Next games", response.data)
        self.assertNotIn(b"Latest scores", response.data)
        self.assertIn(b"id=\"favorites\"", response.data)
        self.assertIn(b"Boys 6", response.data)
        self.assertIn(b"B6S-W", response.data)
        self.assertIn(b"jbl-division-grid", response.data)
        self.assertIn(b'href="#leagues"', response.data)
        self.assertIn(b'href="#towns"', response.data)
        self.assertIn(b"/jbl/leagues/b6s-w", response.data)
        self.assertIn(b"/jbl/towns/chester", response.data)
        self.assertIn(b"jbl-favorite-games", response.data)
        self.assertIn(b"jbl.js", response.data)

    def _seed_pages(self):
        with self.app.app_context():
            db.session.add(
                JblStanding(
                    league="B6 - Silver",
                    team="Denville B6S-W",
                    wins=5,
                    losses=0,
                    ties=0,
                    points=15,
                    points_for=240,
                    points_against=196,
                )
            )
            db.session.add(
                JblStanding(
                    league="B6 - Silver",
                    team="Chester B6S-W",
                    wins=4,
                    losses=1,
                    ties=0,
                    points=13,
                    points_for=223,
                    points_against=162,
                )
            )
            db.session.add(
                JblStanding(
                    league="B6 - Silver",
                    team="West Orange B6S-E",
                    wins=1,
                    losses=3,
                    ties=0,
                    points=5,
                    points_for=120,
                    points_against=150,
                )
            )
            _add_game()
            _add_game(
                starts_at=datetime(2026, 12, 22, 19, 45),
                home_team="Denville B6S-W",
                away_team="Chester B6S-W",
                home_score=41,
                away_score=38,
                is_played=True,
            )
            _add_game(
                starts_at=datetime(2026, 12, 21, 18, 0),
                home_team="West Orange B6S-E",
                away_team="Madison B6S-E",
                home_score=30,
                away_score=28,
                is_played=True,
                division="B6S-E",
                location="West Orange - Pleasantdale Elementary School",
                sub_site="Gym",
            )
            _add_game(
                starts_at=datetime(2027, 1, 3, 11, 0),
                home_team="West Orange B6S-E",
                away_team="Summit B6S-E",
                division="B6S-E",
                location="West Orange - Pleasantdale Elementary School",
                sub_site="Gym",
            )
            _add_game(
                starts_at=datetime(2027, 1, 4, 12, 0),
                home_team="Madison B6S-E",
                away_team="West Orange B6S-E",
                division="B6S-E",
                location="Madison - Central Avenue School",
                sub_site="Gym",
            )
            db.session.commit()

    @patch("app.projects.jbl.routes.log_project_visit")
    @patch("app.projects.jbl.pages.eastern_now_naive", return_value=datetime(2026, 12, 26, 22, 0))
    def test_league_team_and_town_pages(self, _now, _log):
        self._seed_pages()

        chooser = self.client.get("/jbl/leagues/b6-silver")
        self.assertEqual(chooser.status_code, 200)
        self.assertIn(b"Choose East or West.", chooser.data)
        self.assertIn(b"/jbl/leagues/b6s-e", chooser.data)
        self.assertIn(b"/jbl/leagues/b6s-w", chooser.data)
        self.assertNotIn(b"Denville B6S-W", chooser.data)
        self.assertNotIn(b"Copy refresh command", chooser.data)

        league = self.client.get("/jbl/leagues/b6s-w")
        self.assertEqual(league.status_code, 200)
        self.assertIn(b"B6S-W", league.data)
        self.assertIn(b"Denville B6S-W", league.data)
        self.assertIn(b"Upcoming games", league.data)
        self.assertNotIn(b"Copy refresh command", league.data)
        self.assertIn(b"jbl-compact-game", league.data)
        self.assertIn(b"jbl-compact-result", league.data)
        self.assertIn(b"jbl-score-win", league.data)
        self.assertIn(b'href="#standings"', league.data)
        self.assertIn(b'href="#upcoming"', league.data)
        self.assertIn(b'href="#results"', league.data)
        self.assertLess(league.data.find(b'id="results"'), league.data.find(b'id="upcoming"'))
        self.assertLess(league.data.find(b'href="#results"'), league.data.find(b'href="#upcoming"'))
        self.assertIn(b'id="upcoming"', league.data)
        self.assertNotIn(b'id="upcoming" open', league.data)
        self.assertIn(b'id="results" open', league.data)
        self.assertIn(b'data-jbl-fav-type="league"', league.data)
        self.assertIn(b'data-jbl-team="denville-b6s-w"', league.data)
        self.assertIn(b">Diff</button>", league.data)
        self.assertIn(b">SRS</button>", league.data)
        self.assertIn(b">Elo</button>", league.data)
        self.assertIn(b'class="jbl-table jbl-standings"', league.data)
        self.assertNotIn(b"/jbl/towns/denville", league.data)
        self.assertNotIn(b"/jbl/towns/chester", league.data)
        self.assertIn(b'data-jbl-sort-value="44"', league.data)
        self.assertIn(b"+44", league.data)
        self.assertIn(b">1516</td>", league.data)
        self.assertIn(b">1484</td>", league.data)
        denville_pos = league.data.find(b"Denville B6S-W")
        chester_pos = league.data.find(b"Chester B6S-W")
        self.assertLess(denville_pos, chester_pos)
        self.assertIn(b"41", league.data)
        self.assertNotIn(b"West Orange B6S-E", league.data)
        self.assertNotIn(b"Madison B6S-E", league.data)
        self.assertIn(b"/jbl/leagues/b6-silver", league.data)
        self.assertIn(b"Denville B6S-W <span class=\"jbl-record\">(5-0)</span>", league.data)
        self.assertIn(b"Chester B6S-W <span class=\"jbl-record\">(4-1)</span>", league.data)
        self.assertIn(b"Denville B6S-W <span class=\"jbl-record\">(1-0)</span>", league.data)
        self.assertIn(b"Chester B6S-W <span class=\"jbl-record\">(0-1)</span>", league.data)

        team = self.client.get("/jbl/teams/denville-b6s-w")
        self.assertEqual(team.status_code, 200)
        self.assertIn(b"5-0", team.data)
        self.assertIn(b"Chester B6S-W", team.data)
        self.assertIn(b'href="#upcoming"', team.data)
        self.assertIn(b'href="#results"', team.data)
        self.assertIn(b'href="#standings"', team.data)
        self.assertLess(team.data.find(b'id="results"'), team.data.find(b'id="upcoming"'))
        self.assertLess(team.data.find(b'href="#results"'), team.data.find(b'href="#upcoming"'))
        self.assertIn(b'id="standings"', team.data)
        self.assertIn(b">Diff</button>", team.data)
        self.assertIn(b'class="jbl-sort"', team.data)
        self.assertIn(b'id="upcoming" open', team.data)
        self.assertIn(b'data-jbl-fav-type="team"', team.data)
        self.assertIn(b'data-jbl-page="team"', team.data)
        self.assertIn(b"/jbl/leagues/b6s-w", team.data)
        self.assertIn(b"/jbl/towns/denville", team.data)
        self.assertIn(b"jbl-compact-game", team.data)
        self.assertIn(b"jbl-game-win", team.data)
        self.assertIn(b'aria-label="Won"', team.data)
        self.assertIn(b"jbl-team-self", team.data)
        self.assertNotIn(b"jbl-game-loss", team.data)

        chester = self.client.get("/jbl/teams/chester-b6s-w")
        self.assertEqual(chester.status_code, 200)
        self.assertIn(b"jbl-game-loss", chester.data)
        self.assertIn(b'aria-label="Lost"', chester.data)
        self.assertNotIn(b"jbl-game-win", chester.data)
        self.assertNotIn(b"jbl-game-win", league.data)

        town = self.client.get("/jbl/towns/west-orange")
        self.assertEqual(town.status_code, 200)
        self.assertIn(b"West Orange B6S-E", town.data)
        self.assertIn(b"/jbl/leagues/b6s-e", town.data)
        self.assertIn(b"1-3", town.data)
        self.assertIn(b"5 pts", town.data)
        self.assertIn(b"1st of 1", town.data)
        self.assertIn(b"Last:", town.data)
        self.assertIn(b"Madison B6S-E", town.data)
        self.assertIn(b"30-28", town.data)
        self.assertIn(b'data-jbl-fav-type="town"', town.data)
        self.assertIn(b'href="#teams"', town.data)
        self.assertIn(b'href="#gyms"', town.data)
        self.assertIn(b'href="#upcoming"', town.data)
        self.assertIn(b"Upcoming games", town.data)
        self.assertIn(b'href="/jbl/gyms/west-orange-pleasantdale-elementary-school"', town.data)
        self.assertIn(b"West Orange - Pleasantdale Elementary School", town.data)
        self.assertNotIn(b'href="/jbl/gyms/denville-valleyview-middle-school"', town.data)
        self.assertIn(b'data-jbl-town-filter="all"', town.data)
        self.assertIn(b'data-jbl-town-filter="home"', town.data)
        self.assertIn(b"Summit B6S-E", town.data)
        self.assertIn(b"West Orange B6S-E <span class=\"jbl-record\">(1-3)</span>", town.data)
        self.assertIn(b'data-jbl-in-town="1"', town.data)
        self.assertIn(b'data-jbl-in-town="0"', town.data)
        self.assertNotIn(b'class="jbl-town-game"', town.data)
        self.assertIn(b'class="jbl-game"', town.data)
        self.assertNotIn(b"Denville B6S-W", town.data)

        gym = self.client.get("/jbl/gyms/denville-valleyview-middle-school")
        self.assertEqual(gym.status_code, 200)
        self.assertIn(b"Denville - Valleyview Middle School", gym.data)
        self.assertIn(b"Denville B6S-W", gym.data)
        self.assertIn(b"Chester B6S-W", gym.data)
        self.assertIn(b"Upcoming games", gym.data)
        self.assertIn(b"Results", gym.data)
        self.assertIn(b'href="/jbl/towns/denville"', gym.data)
        self.assertNotIn(b'href="/jbl/towns/chester"', gym.data)
        self.assertIn(
            b'href="/jbl/gyms/denville-valleyview-middle-school"',
            league.data,
        )
        self.assertIn(
            "Denville - Valleyview Middle School</a> · Gym".encode(),
            league.data,
        )
        self.assertNotIn(b'href="/jbl/gyms/gym"', league.data)

        missing_gym = self.client.get("/jbl/gyms/not-a-gym")
        self.assertEqual(missing_gym.status_code, 404)

        missing = self.client.get("/jbl/leagues/not-a-league")
        self.assertEqual(missing.status_code, 404)

    @patch("app.projects.jbl.routes.log_project_visit")
    def test_admin_can_copy_league_refresh_command(self, _log):
        self._seed_pages()
        with self.client.session_transaction() as session:
            session["_user_id"] = "1"
            session["_fresh"] = True

        chooser = self.client.get("/jbl/leagues/b6-silver")
        self.assertEqual(chooser.status_code, 200)
        self.assertIn(b"Copy refresh command", chooser.data)
        self.assertIn(b'data-jbl-copy-league="B6 - Silver"', chooser.data)

        league = self.client.get("/jbl/leagues/b6s-w")
        self.assertEqual(league.status_code, 200)
        self.assertIn(b"Copy refresh command", league.data)
        self.assertIn(b'data-jbl-copy-league="B6 - Silver"', league.data)
        self.assertNotIn(b'data-jbl-copy-league="B6S-W"', league.data)

    @patch("app.projects.jbl.routes.log_project_visit")
    def test_status_page_is_public(self, _log):
        response = self.client.get("/jbl/status")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Nightly fetches run through March 31, 2027.", response.data)
        self.assertIn(b"No fetch has been saved yet.", response.data)
        self.assertIn(b"jbl-page", response.data)
