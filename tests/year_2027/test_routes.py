import os
import subprocess
import unittest
from unittest.mock import patch

from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app.projects.year_2027.routes import year_2027_bp

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["SECRET_KEY"] = "test-secret"
    app.config["GOOGLE_ADS_IDS"] = []
    CSRFProtect(app)
    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return None

    @app.context_processor
    def inject_posthog():
        return dict(posthog_api_key="")

    app.register_blueprint(year_2027_bp)
    app.add_url_rule("/", endpoint="main.index", view_func=lambda: "home")
    app.add_url_rule("/login", endpoint="auth.login", view_func=lambda: "login")
    app.add_url_rule("/register", endpoint="auth.register", view_func=lambda: "register")
    return app


class TestYear2027Routes(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()

    @patch("app.projects.year_2027.routes.log_project_visit")
    def test_index_page(self, mock_log):
        response = self.client.get("/2027/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"2027", response.data)
        self.assertIn(b"y27-grid", response.data)
        self.assertIn(b"year_2027.js", response.data)
        self.assertNotIn(b"Hour complete", response.data)
        self.assertNotIn(b"Current hour", response.data)
        mock_log.assert_called_once_with("year_2027", "2027")

    def test_progress_javascript(self):
        result = subprocess.run(
            ["node", os.path.join(ROOT, "tests", "year_2027", "test_progress.js")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("year_2027 progress tests passed", result.stdout)
