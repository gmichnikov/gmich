import unittest
from datetime import date, datetime

from app.projects.madison_ymca.constants import EASTERN
from app.projects.madison_ymca.parse import (
    ScheduleFetchError,
    clean_text,
    normalize_class_name,
    parse_end_clock,
    parse_schedule,
)


def _row(
    date_label,
    time_raw,
    name,
    studio,
    category,
    instructor,
    html,
    duration=45,
):
    return [
        date_label,
        time_raw,
        name,
        name,
        studio,
        category,
        instructor,
        duration,
        "General",
        html,
        "",
        "",
        "",
        "",
        "0",
        "no",
    ]


OPEN_HTML = (
    '<a data-date="12/30/2026" class="descGXP" alt="12537496" href="javascript://">Description</a><br>'
    '<a class="signUpGXP" data-info="" start-info="" data-windowClosed="no" '
    'data-uniqueId="12537496123026" alt="12537496" '
    'href="https://groupexpro.com/gxp/reservations/schedule/index/12537496/12/30/2026">Sign Up</a>'
)
NOT_YET_HTML = (
    '<a data-date="01/02/2027" class="descGXP" alt="15444232" href="javascript://">Description</a><br>'
    '<a class="signUpGXP" data-info="notYet" start-info="12/31/2026 at 7:00am" '
    'data-windowClosed="no" data-uniqueId="15444232010227" alt="15444232" '
    'href="https://groupexpro.com/gxp/reservations/schedule/index/15444232/01/02/2027">Sign Up</a>'
)
SWIM_HTML = (
    '<a data-date="12/30/2026" class="descGXP" alt="15335217" '
    'data-uniqueId="15335217123026" href="javascript://">Description</a>'
)
CANCELED_HTML = (
    '<a data-date="12/30/2026" class="descGXP" alt="11742062" '
    'data-uniqueId="11742062123026" href="javascript://">Description</a>'
)


class ParseScheduleTest(unittest.TestCase):
    def test_parse_end_clock_reads_the_range_end(self):
        ends_at = parse_end_clock(
            date(2026, 12, 30),
            "5:15am-7:15am",
            datetime(2026, 12, 30, 5, 15, tzinfo=EASTERN),
        )
        self.assertEqual(ends_at, datetime(2026, 12, 30, 7, 15, tzinfo=EASTERN))

    def test_normalize_strips_canceled_prefix_and_entities(self):
        self.assertEqual(
            normalize_class_name("CANCELED: Body &amp; Mind"),
            "Body & Mind",
        )

    def test_parses_signup_swim_canceled_and_drops_spillover(self):
        payload = {
            "aaData": [
                _row(
                    "Wednesday, December 30, 2026",
                    "5:15am-7:15am",
                    "Adult Pick Up Basketball",
                    "FC Gymnasium - Court 1&nbsp;",
                    "Gymnasium Schedule",
                    "Staff",
                    OPEN_HTML,
                    duration=120,
                ),
                _row(
                    "Saturday, January 2, 2027",
                    "7:00am-8:45am",
                    "Adult Pick Up Basketball",
                    "FC Gymnasium - Court 1&nbsp;",
                    "Gymnasium Schedule",
                    "Staff",
                    NOT_YET_HTML,
                    duration=105,
                ),
                _row(
                    "Wednesday, December 30, 2026",
                    "6:00am-6:30am",
                    "Lap Swim",
                    "8-Lane Pool&nbsp;",
                    "Pool Schedule",
                    "6 Lanes Available  .",
                    SWIM_HTML,
                    duration=30,
                ),
                _row(
                    "Wednesday, December 30, 2026",
                    "9:00am-9:55am",
                    "CANCELED: BODYPUMP",
                    "Rec Room&nbsp;",
                    "Group Exercise",
                    "Peggy P.",
                    CANCELED_HTML,
                    duration=55,
                ),
                _row(
                    "Wednesday, January 13, 2027",
                    "7:00am-8:00am",
                    "Yoga",
                    "Studio A",
                    "Group Exercise",
                    "Ann",
                    SWIM_HTML,
                ),
            ]
        }

        sessions = parse_schedule(payload, date(2026, 12, 30), days=14)
        names = [item["name"] for item in sessions]
        self.assertEqual(
            names,
            [
                "Adult Pick Up Basketball",
                "Lap Swim",
                "BODYPUMP",
                "Adult Pick Up Basketball",
            ],
        )

        basketball_today = sessions[0]
        self.assertEqual(basketball_today["studio"], "FC Gymnasium - Court 1")
        self.assertFalse(basketball_today["canceled"])
        self.assertFalse(basketball_today["registration_not_yet"])
        self.assertTrue(basketball_today["signup_url"].endswith("/12/30/2026"))
        self.assertEqual(
            basketball_today["starts_at"],
            datetime(2026, 12, 30, 5, 15, tzinfo=EASTERN),
        )

        later = sessions[3]
        self.assertTrue(later["registration_not_yet"])
        self.assertEqual(
            later["registration_opens_at"],
            datetime(2026, 12, 31, 7, 0, tzinfo=EASTERN),
        )

        swim = sessions[1]
        self.assertIsNone(swim["signup_url"])
        self.assertEqual(swim["instructor"], "6 Lanes Available .")

        canceled = sessions[2]
        self.assertTrue(canceled["canceled"])
        self.assertEqual(canceled["name_normalized"], "bodypump")

    def test_rejects_payload_without_rows(self):
        with self.assertRaises(ScheduleFetchError):
            parse_schedule({"nope": []}, date(2026, 12, 30))

    def test_clean_text_strips_substitute_instructor_html(self):
        raw = 'Mindy Y.<span class="subbed" style="color: #CC0000;">(sub for Galina I.)</span>'
        self.assertEqual(clean_text(raw), "Mindy Y. (sub for Galina I.)")

        sessions = parse_schedule(
            {
                "aaData": [
                    _row(
                        "Wednesday, December 30, 2026",
                        "6:00pm-6:55pm",
                        "Group Exercise",
                        "Buttenheim",
                        "Group Exercise",
                        raw,
                        OPEN_HTML,
                    )
                ]
            },
            date(2026, 12, 30),
        )
        self.assertEqual(sessions[0]["instructor"], "Mindy Y. (sub for Galina I.)")
