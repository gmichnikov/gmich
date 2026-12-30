import unittest
from unittest.mock import Mock

from app.projects.chatham_hs.client import ChathamHsClient
from app.projects.chatham_hs.parse import ScheduleFetchError


class ClientTest(unittest.TestCase):
    def test_cloudflare_403_is_rejected(self):
        response = Mock()
        response.status_code = 403
        response.headers = {"cf-mitigated": "challenge"}
        response.text = "<html>Just a moment...</html>"
        session = Mock()
        session.get.return_value = response

        with self.assertRaises(ScheduleFetchError):
            ChathamHsClient(session=session).fetch_printview([1296961])

    def test_successful_fetch_returns_html(self):
        response = Mock()
        response.status_code = 200
        response.headers = {}
        response.text = '<table id="resultsTable"></table>'
        response.raise_for_status = Mock()
        session = Mock()
        session.get.return_value = response

        html = ChathamHsClient(session=session).fetch_printview([1296961, 1296964])
        self.assertIn("resultsTable", html)
        session.get.assert_called_once()
        kwargs = session.get.call_args.kwargs
        self.assertEqual(kwargs["params"]["selIds"], "1296961,1296964")
        self.assertIn("Chrome", kwargs["headers"]["User-Agent"])
