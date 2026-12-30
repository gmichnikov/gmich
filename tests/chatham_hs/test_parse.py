import unittest
from pathlib import Path

from app.projects.chatham_hs.parse import ScheduleFetchError, parse_printview

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name):
    return (FIXTURES / name).read_text()


class ParsePrintViewTest(unittest.TestCase):
    def test_basketball_fixture_has_both_varsity_schedules(self):
        payload = parse_printview(
            _read("printview_basketball.html"), team_ids=[1296961, 1296964]
        )
        events = payload["events"]
        self.assertEqual(payload["event_count"], 59)
        self.assertEqual(len(events), 59)
        self.assertTrue(payload["as_of"])

        boys = [event for event in events if event["team_id"] == 1296961]
        girls = [event for event in events if event["team_id"] == 1296964]
        self.assertEqual(len(boys), 28)
        self.assertEqual(len(girls), 31)

        delbarton = next(
            event
            for event in boys
            if event["date"] == "2026-12-17" and event["opponent"] == "Delbarton School"
        )
        self.assertEqual(delbarton["home_away"], "home")
        self.assertEqual(delbarton["location"], "Chatham High School - Main Gym")
        self.assertEqual(delbarton["source_event_id"], "7457303")

        millburn = next(event for event in boys if event["opponent"] == "Millburn High School")
        self.assertEqual(millburn["home_away"], "away")
        self.assertEqual(millburn["bus_depart"], "2:45 PM")

        westfield = next(event for event in boys if event["opponent"] == "Westfield High School")
        self.assertEqual(westfield["location"], "Saint Elizabeth University - Saint Joseph Gymnasium")
        self.assertEqual(westfield["bus_depart"], "2:45 PM")

        classic = next(
            event
            for event in boys
            if event["date"] == "2026-12-26" and event["opponent"] == "Cranford High School"
        )
        self.assertEqual(classic["event_title"], "Cougar Classic")

        tournament = next(
            event
            for event in girls
            if event["event_type"] == "tournament"
            and event["event_title"] == "Morris County Tournament Qualifying Round"
        )
        self.assertEqual(tournament["opponent"], "TBA")
        self.assertTrue(tournament["source_event_id"])

        opponents = {event["opponent"] for event in events}
        self.assertNotIn("Lower Merion High School", opponents)
        self.assertIn("Union Catholic Regional High School", opponents)

    def test_cloudflare_challenge_is_rejected(self):
        html = """
        <html><head><title>Just a moment...</title></head>
        <body>challenge-platform</body></html>
        """
        with self.assertRaises(ScheduleFetchError):
            parse_printview(html, team_ids=[1296961])

    def test_cloudflare_jsd_script_on_real_page_is_not_blocked(self):
        html = _read("printview_basketball.html") + (
            "<script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script>"
        )
        payload = parse_printview(html, team_ids=[1296961, 1296964])
        self.assertEqual(payload["event_count"], 59)
