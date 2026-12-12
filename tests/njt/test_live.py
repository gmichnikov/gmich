import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from app.projects.njt.live import (
    board_from_payload,
    get_token,
    late_label,
    live_direction,
    mark_moving,
    stops_from_payload,
    train_key,
    vehicles_from_payload,
)
from app.projects.njt.schedule import EASTERN


def item(train, destination, stops, status="in 4 Min", late="0"):
    return {
        "SCHED_DEP_DATE": "07-Dec-2026 11:11:30 PM",
        "DESTINATION": destination,
        "TRACK": "2",
        "LINE": "Morristown Line",
        "TRAIN_ID": train,
        "STATUS": status,
        "SEC_LATE": late,
        "INLINEMSG": "",
        "STOPS": stops,
    }


def stop(code, name, when):
    return {"STATION_2CHAR": code, "STATIONNAME": name, "TIME": when}


class LiveDirectionTest(unittest.TestCase):
    def test_homeward_from_10am_until_10pm(self):
        self.assertEqual(live_direction(datetime(2026, 12, 7, 10, 0)), "to_chatham")
        self.assertEqual(live_direction(datetime(2026, 12, 7, 21, 59)), "to_chatham")
        self.assertEqual(live_direction(datetime(2026, 12, 7, 9, 59)), "to_terminal")
        self.assertEqual(live_direction(datetime(2026, 12, 7, 22, 0)), "to_terminal")

    def test_keeps_trains_that_stop_at_the_other_end(self):
        payload = {
            "STATIONMSGS": [{"MSG_TEXT": "Portal Bridge delays."}],
            "ITEMS": [
                item(
                    "6677",
                    "Dover",
                    [
                        stop("CM", "Chatham", "07-Dec-2026 11:11:30 PM"),
                        stop("DO", "Dover", "07-Dec-2026 11:40:00 PM"),
                    ],
                ),
                item(
                    "6680",
                    "New York",
                    [
                        stop("CM", "Chatham", "07-Dec-2026 11:20:00 PM"),
                        stop("NY", "New York Penn Station", "08-Dec-2026 12:15:00 AM"),
                    ],
                    late="120",
                ),
            ],
        }
        board = board_from_payload(payload, "to_terminal", "nyp")
        self.assertEqual(board["origin_name"], "Chatham")
        self.assertEqual(board["dest_name"], "New York Penn Station")
        self.assertEqual([row["train"] for row in board["trains"]], ["6680"])
        self.assertEqual(board["trains"][0]["arrive"], "12:15 AM")
        self.assertEqual(board["trains"][0]["minutes"], 64)
        self.assertEqual(board["trains"][0]["late"], "2 min late")
        self.assertEqual([row["train"] for row in board["others"]], ["6677"])
        self.assertEqual(board["messages"], ["Portal Bridge delays."])
        summit = board_from_payload(
            {
                "ITEMS": [
                    item(
                        "1",
                        "New York",
                        [
                            stop("ST", "Summit", "07-Dec-2026 11:20:00 PM"),
                            stop("NY", "New York Penn Station", "08-Dec-2026 12:15:00 AM"),
                        ],
                    ),
                    item(
                        "2",
                        "Dover",
                        [
                            stop("CM", "Chatham", "07-Dec-2026 11:11:30 PM"),
                            stop("DO", "Dover", "07-Dec-2026 11:40:00 PM"),
                        ],
                    ),
                ]
            },
            "to_terminal",
            "nyp",
            home={"label": "Summit", "code": "ST"},
        )
        self.assertEqual(summit["origin_name"], "Summit")
        self.assertEqual(summit["dest_name"], "New York Penn Station")
        self.assertEqual([row["train"] for row in summit["trains"]], ["1"])
        self.assertEqual([row["train"] for row in summit["others"]], ["2"])
        self.assertEqual(late_label("0"), "")
        self.assertEqual(late_label("60"), "1 min late")

    def test_token_is_reused(self):
        now = datetime(2026, 12, 7, 23, 0, tzinfo=EASTERN)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "njt_token.json"
            with patch("app.projects.njt.live._post", return_value={"Authenticated": True, "UserToken": "abc"}) as post:
                first = get_token(now, "user", "secret", path)
                second = get_token(now, "user", "secret", path)
            self.assertEqual(first, "abc")
            self.assertEqual(second, "abc")
            self.assertEqual(post.call_count, 1)
            saved = json.loads(path.read_text())
        self.assertEqual(saved["token"], "abc")
        self.assertEqual(now.tzinfo, ZoneInfo("America/New_York"))

    def test_vehicle_ids_and_stop_progress(self):
        positions = vehicles_from_payload(
            [
                {
                    "ID": "6679",
                    "TRAIN_LINE": "Morristown Line",
                    "DIRECTION": "Westbound",
                    "NEXT_STOP": "Madison",
                    "SEC_LATE": "120",
                    "LATITUDE": "40.74",
                    "LONGITUDE": "-74.38",
                },
                {"ID": "", "LATITUDE": "0", "LONGITUDE": "0"},
            ]
        )
        self.assertEqual(set(positions), {"6679"})
        self.assertEqual(train_key("0626"), train_key("626"))
        self.assertEqual(train_key("a126"), "A126")
        rows = [{"train": "0626"}, {"train": "0608"}]
        mark_moving(rows, {"626"})
        self.assertTrue(rows[0]["live"])
        self.assertFalse(rows[1]["live"])
        self.assertEqual(positions["6679"]["next_stop"], "Madison")
        self.assertEqual(positions["6679"]["late"], "2 min late")
        self.assertEqual(positions["6679"]["lat"], 40.74)

        schedule = stops_from_payload(
            {
                "TRAIN_ID": "6679",
                "DESTINATION": "Dover",
                "STOPS": [
                    {
                        "STATIONNAME": "New York Penn Station",
                        "DEP_TIME": "07-Dec-2026 11:00:00 PM",
                        "TIME": "07-Dec-2026 11:05:00 PM",
                        "DEPARTED": "YES",
                        "STOP_STATUS": "Delayed",
                    },
                    {
                        "STATIONNAME": "Chatham",
                        "DEP_TIME": "07-Dec-2026 11:40:00 PM",
                        "TIME": "07-Dec-2026 11:40:00 PM",
                        "DEPARTED": "NO",
                        "STOP_STATUS": "OnTime",
                    },
                ],
            }
        )
        self.assertEqual(schedule["destination"], "Dover")
        self.assertTrue(schedule["stops"][0]["departed"])
        self.assertTrue(schedule["stops"][1]["upcoming"])
        self.assertFalse(schedule["stops"][1]["departed"])
