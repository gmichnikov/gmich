import os
import unittest
from datetime import datetime, timedelta, timezone

from flask import Flask
from sqlalchemy.pool import StaticPool

from app import db
from app.core.ops_log import (
    clear_recent_requests,
    current_rss_mb,
    init_app,
    parse_recent_requests,
    prune_old_rows,
    recent_requests,
    record_memory_sample,
    remember_request,
)
from app.core.ops_models import OpsError, OpsMemorySample

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _create_test_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "app", "templates"))
    app.config["TESTING"] = True
    app.config["PROPAGATE_EXCEPTIONS"] = False
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool,
    }
    app.config["SECRET_KEY"] = "test-secret"
    db.init_app(app)
    init_app(app)

    @app.route("/boom")
    def boom():
        raise RuntimeError("kaboom")

    @app.route("/ok")
    def ok():
        return "ok"

    return app


class OpsLogTest(unittest.TestCase):
    def setUp(self):
        self.app = _create_test_app()
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()
        clear_recent_requests()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_current_rss_is_positive(self):
        rss = current_rss_mb()
        self.assertIsNotNone(rss)
        self.assertGreater(rss, 0)

    def test_recent_requests_skip_static_and_keep_limit(self):
        remember_request("GET", "/static/css/styles.css", 200, 1)
        for index in range(15):
            remember_request("GET", f"/page-{index}", 200, 3)
        paths = [item["path"] for item in recent_requests()]
        self.assertEqual(len(paths), 12)
        self.assertNotIn("/static/css/styles.css", paths)
        self.assertEqual(paths[0], "/page-3")
        self.assertEqual(paths[-1], "/page-14")

    def test_memory_sample_stores_recent_paths(self):
        remember_request("GET", "/jbl/", 200, 12)
        sample = record_memory_sample(rss_mb=271.5)
        self.assertEqual(sample.rss_mb, 271.5)
        stored = parse_recent_requests(sample.recent_requests)
        self.assertEqual(stored[-1]["path"], "/jbl/")

    def test_uncaught_error_is_saved_with_recent_paths(self):
        self.client.get("/ok")
        response = self.client.get("/boom")
        self.assertEqual(response.status_code, 500)
        error = OpsError.query.one()
        self.assertEqual(error.path, "/boom")
        self.assertEqual(error.error_type, "RuntimeError")
        self.assertIn("kaboom", error.message)
        paths = [item["path"] for item in parse_recent_requests(error.recent_requests)]
        self.assertIn("/ok", paths)

    def test_prune_drops_rows_older_than_retention(self):
        old = datetime.now(timezone.utc) - timedelta(days=15)
        db.session.add(
            OpsMemorySample(sampled_at=old, dyno="web.1", rss_mb=200, recent_requests="[]")
        )
        db.session.add(
            OpsError(
                occurred_at=old,
                dyno="web.1",
                path="/old",
                error_type="RuntimeError",
                message="old",
            )
        )
        db.session.commit()
        prune_old_rows()
        db.session.commit()
        self.assertEqual(OpsMemorySample.query.count(), 0)
        self.assertEqual(OpsError.query.count(), 0)
