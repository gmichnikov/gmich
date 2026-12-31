import unittest
from datetime import date, datetime
from urllib.parse import parse_qs, urlparse

from app.projects.madison_ymca.calendar import registration_calendar_url
from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.models import MadisonYmcaSession


class CalendarUrlTest(unittest.TestCase):
    def test_builds_fifteen_minute_google_calendar_link(self):
        session = MadisonYmcaSession(
            unique_id="1",
            name="Adult Pick Up Basketball",
            name_normalized="adult pick up basketball",
            session_date=date(2027, 1, 2),
            date_label="Saturday, January 2, 2027",
            time_raw="7:00am-8:45am",
            studio="FC Gymnasium - Court 1",
            signup_url="https://groupexpro.com/gxp/reservations/schedule/index/15444232/01/02/2027",
            registration_opens_at=datetime(2026, 12, 31, 7, 0, tzinfo=EASTERN),
        )
        url = registration_calendar_url(session)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc, "calendar.google.com")
        self.assertEqual(query["action"], ["TEMPLATE"])
        self.assertEqual(query["text"], ["Register for Adult Pick Up Basketball"])
        self.assertEqual(query["dates"], ["20261231T120000Z/20261231T121500Z"])
        self.assertIn(session.signup_url, query["details"][0])
        self.assertEqual(query["location"], ["FC Gymnasium - Court 1"])
