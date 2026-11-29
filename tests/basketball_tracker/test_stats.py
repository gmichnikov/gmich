import unittest
from types import SimpleNamespace

from app.projects.basketball_tracker.stats import (
    is_live_event,
    summarize_team,
    summary_has_events,
)


def _event(team_id, category, subcategory):
    return SimpleNamespace(
        team_id=team_id,
        event_category=category,
        event_subcategory=subcategory,
    )


class TestLiveEvents(unittest.TestCase):
    def test_accepts_the_sideline_set(self):
        self.assertTrue(is_live_event("make", "Mid-range"))
        self.assertTrue(is_live_event("miss", "Free Throw"))
        self.assertTrue(is_live_event("turnover", "Bad pass"))

    def test_rejects_removed_actions(self):
        self.assertFalse(is_live_event("rebound", "Offensive"))
        self.assertFalse(is_live_event("turnover", "Double dribble"))
        self.assertFalse(is_live_event("make", "Close 2"))
        self.assertFalse(is_live_event("turnover", "Traveling"))


class TestSummarizeTeam(unittest.TestCase):
    def test_groups_makes_misses_and_turnovers(self):
        events = [
            _event(1, "make", "Layup"),
            _event(1, "miss", "Layup"),
            _event(1, "make", "3"),
            _event(1, "miss", "Free Throw"),
            _event(1, "turnover", "Bad pass"),
            _event(1, "turnover", "Travel"),
            _event(2, "make", "Paint"),
        ]
        summary = summarize_team(events, 1)
        by_label = {row["label"]: row for row in summary["shots"]}
        self.assertEqual(by_label["Layup"], {"label": "Layup", "makes": 1, "attempts": 2})
        self.assertEqual(by_label["Three"], {"label": "Three", "makes": 1, "attempts": 1})
        self.assertEqual(by_label["Free throw"]["attempts"], 1)
        self.assertEqual(by_label["Free throw"]["makes"], 0)
        self.assertEqual(by_label["Paint"]["attempts"], 0)
        turns = {row["label"]: row["count"] for row in summary["turnovers"]}
        self.assertEqual(turns["Bad pass"], 1)
        self.assertEqual(turns["Travel"], 1)
        self.assertEqual(turns["Stolen"], 0)
        self.assertEqual(turns["Other"], 0)
        self.assertFalse(summary["legacy_shots"])
        self.assertTrue(summary_has_events(summary))

    def test_old_labels_still_count(self):
        events = [
            _event(1, "make", "3-Pointer"),
            _event(1, "make", "Close 2"),
            _event(1, "miss", "Far 2"),
            _event(1, "turnover", "Traveling"),
            _event(1, "turnover", "Steal"),
            _event(1, "rebound", "Offensive"),
        ]
        summary = summarize_team(events, 1)
        three = next(row for row in summary["shots"] if row["label"] == "Three")
        self.assertEqual(three["makes"], 1)
        legacy = {row["label"]: row for row in summary["legacy_shots"]}
        self.assertEqual(legacy["Close 2"]["makes"], 1)
        self.assertEqual(legacy["Far 2"]["attempts"], 1)
        turns = {row["label"]: row["count"] for row in summary["turnovers"]}
        self.assertEqual(turns["Travel"], 1)
        self.assertEqual(turns["Stolen"], 1)
        self.assertEqual(summary["rebounds"], 1)

    def test_empty_opponent_is_empty(self):
        summary = summarize_team([], 2)
        self.assertFalse(summary_has_events(summary))
