import io
import unittest
import zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.projects.njt.schedule import (
    EASTERN,
    format_gtfs_time,
    mark_departed,
    minutes_of,
    parse_feed,
    services_on,
    trains_for,
)


def _zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


FEED_FILES = {
    "stops.txt": (
        "stop_id,stop_name\n"
        "27,CHATHAM\n"
        "105,NEW YORK PENN STATION\n"
        "63,HOBOKEN\n"
    ),
    "trips.txt": (
        "route_id,service_id,trip_id,trip_headsign,block_id\n"
        "7,1,9,NEW YORK,1000\n"
        "7,1,10,NEW YORK,1001\n"
        "7,1,11,NEW YORK,1002\n"
        "7,1,12,DOVER,2001\n"
        "7,1,13,HOBOKEN,3001\n"
        "7,1,16,CHATHAM,4001\n"
        "7,2,14,NEW YORK,1003\n"
        "7,1,15,NEW YORK,1009\n"
    ),
    "stop_times.txt": (
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
        "9,06:40:00,05:50:00,27,1\n"
        "9,06:40:00,06:40:00,105,2\n"
        "15,06:50:00,06:05:00,27,1\n"
        "15,06:50:00,06:50:00,105,2\n"
        "10,08:03:00,07:17:00,27,1\n"
        "10,08:03:00,08:03:00,105,2\n"
        "11,10:25:00,10:00:00,27,1\n"
        "11,10:25:00,10:25:00,105,2\n"
        "12,16:08:00,15:26:00,105,1\n"
        "12,16:08:00,16:08:00,27,2\n"
        "13,07:40:00,07:00:00,27,1\n"
        "13,08:10:00,08:10:00,63,2\n"
        "16,17:10:00,16:00:00,63,1\n"
        "16,17:10:00,17:10:00,27,2\n"
        "14,08:20:00,07:30:00,27,1\n"
        "14,09:10:00,09:10:00,105,2\n"
    ),
    "calendar_dates.txt": (
        "service_id,date,exception_type\n"
        "1,20261207,1\n"
        "2,20261208,1\n"
    ),
}


class ScheduleTest(unittest.TestCase):
    def test_clock_format_and_inclusive_minutes(self):
        self.assertEqual(minutes_of("07:17:00"), 7 * 60 + 17)
        self.assertEqual(format_gtfs_time("07:17:00"), "7:17 AM")
        self.assertEqual(format_gtfs_time("15:26:00"), "3:26 PM")
        self.assertEqual(format_gtfs_time("00:05:00"), "12:05 AM")

    def test_exception_dates_and_removed_service(self):
        on = date(2026, 12, 7)
        running = services_on(
            [
                {
                    "service_id": "week",
                    "monday": "1",
                    "tuesday": "0",
                    "wednesday": "0",
                    "thursday": "0",
                    "friday": "0",
                    "saturday": "0",
                    "sunday": "0",
                    "start_date": "20261201",
                    "end_date": "20261231",
                }
            ],
            [
                {"service_id": "extra", "date": "20261207", "exception_type": "1"},
                {"service_id": "week", "date": "20261207", "exception_type": "2"},
            ],
            on,
        )
        self.assertEqual(running, {"extra"})

    def test_windows_keep_one_seat_rides_only(self):
        feed = parse_feed(_zip(FEED_FILES))
        monday = trains_for(feed, date(2026, 12, 7), "nyp")
        self.assertEqual(
            [(row["train"], row["depart"], row["arrive"], row["minutes"]) for row in monday["morning"]],
            [
                ("1009", "6:05 AM", "6:50 AM", 45),
                ("1001", "7:17 AM", "8:03 AM", 46),
                ("1002", "10:00 AM", "10:25 AM", 25),
            ],
        )
        self.assertEqual(
            [(row["train"], row["depart"], row["minutes"]) for row in monday["evening"]],
            [("2001", "3:26 PM", 42)],
        )
        hoboken = trains_for(feed, date(2026, 12, 7), "hoboken")
        self.assertEqual(
            [(row["train"], row["depart"], row["minutes"]) for row in hoboken["morning"]],
            [("3001", "7:00 AM", 70)],
        )
        self.assertEqual(
            [(row["train"], row["depart"], row["minutes"]) for row in hoboken["evening"]],
            [("4001", "4:00 PM", 70)],
        )
        tuesday = trains_for(feed, date(2026, 12, 8), "nyp")
        self.assertEqual([row["train"] for row in tuesday["morning"]], ["1003"])
        self.assertEqual(tuesday["evening"], [])

    def test_departed_is_earlier_than_now(self):
        now = datetime(2026, 12, 7, 8, 0, tzinfo=EASTERN)
        rows = mark_departed(
            [
                {"train": "1", "depart_minutes": 7 * 60 + 17},
                {"train": "2", "depart_minutes": 8 * 60},
            ],
            now,
        )
        self.assertTrue(rows[0]["departed"])
        self.assertFalse(rows[1]["departed"])
        self.assertEqual(now.tzinfo, ZoneInfo("America/New_York"))
