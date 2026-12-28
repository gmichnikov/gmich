import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.projects.jbl.notify import notify_admin_failure


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.run = SimpleNamespace(
            status="failed",
            message="Standings or schedule fetch failed: Standings table had no teams",
        )

    @patch.dict(os.environ, {"ADMIN_EMAIL": "admin@example.com"})
    @patch("app.projects.jbl.notify.send_email")
    def test_early_abort_email_does_not_claim_leagues_went_stale(self, send_email):
        self.assertTrue(
            notify_admin_failure(self.run, [], updated_any_league=False)
        )
        body = send_email.call_args.args[2]
        self.assertIn("stopped before any league was updated", body)
        self.assertNotIn("Leagues that stayed stale", body)

    @patch.dict(os.environ, {"ADMIN_EMAIL": "admin@example.com"})
    @patch("app.projects.jbl.notify.send_email")
    def test_league_failure_email_lists_stale_leagues(self, send_email):
        self.assertTrue(
            notify_admin_failure(self.run, ["B6 - Silver: standings mismatch"])
        )
        body = send_email.call_args.args[2]
        self.assertIn("Leagues that stayed stale", body)
        self.assertIn("B6 - Silver: standings mismatch", body)
