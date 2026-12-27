import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.projects.nfl_survivor.utils import (
    PICK_SLOT_1,
    PICK_SLOT_2,
    build_week_pick_cell,
    pick_slot_value,
    picks_by_slot,
    used_team_ids_for_slot,
    week_picks_complete,
)


def _pick(week, team, slot=1, is_correct=None):
    return SimpleNamespace(
        week=week, team=team, slot=slot, is_correct=is_correct
    )


class TestPickSlots(unittest.TestCase):
    def test_missing_slot_defaults_to_pick_1(self):
        self.assertEqual(pick_slot_value(SimpleNamespace()), PICK_SLOT_1)

    def test_picks_by_slot_keeps_both_teams(self):
        picks = [_pick(17, "KC", 1), _pick(17, "BUF", 2)]
        by_slot = picks_by_slot(picks)
        self.assertEqual(by_slot[PICK_SLOT_1].team, "KC")
        self.assertEqual(by_slot[PICK_SLOT_2].team, "BUF")

    def test_used_teams_exclude_other_slot_and_other_weeks(self):
        picks = [
            _pick(16, "DAL", 1),
            _pick(17, "KC", 1),
            _pick(17, "BUF", 2),
        ]
        self.assertEqual(
            set(used_team_ids_for_slot(picks, 17, PICK_SLOT_1)),
            {"DAL", "BUF"},
        )
        self.assertEqual(
            set(used_team_ids_for_slot(picks, 17, PICK_SLOT_2)),
            {"DAL", "KC"},
        )


class TestWeekComplete(unittest.TestCase):
    def test_one_pick_week_needs_slot_1(self):
        season = SimpleNamespace(id=None)
        self.assertFalse(week_picks_complete([], season, 3))
        self.assertTrue(week_picks_complete([_pick(3, "KC")], season, 3))

    @patch("app.projects.nfl_survivor.utils.is_two_pick_week", return_value=True)
    def test_two_pick_week_needs_both_slots(self, _mock_two_pick):
        season = SimpleNamespace(id=1)
        self.assertFalse(
            week_picks_complete([_pick(17, "KC", 1)], season, 17)
        )
        self.assertTrue(
            week_picks_complete(
                [_pick(17, "KC", 1), _pick(17, "BUF", 2)], season, 17
            )
        )


class TestWeekPickCell(unittest.TestCase):
    def test_two_pick_cell_lists_both_teams(self):
        cell = build_week_pick_cell(
            [_pick(17, "KC", 1, True), _pick(17, "BUF", 2, False)],
            {"KC": "Chiefs", "BUF": "Bills"},
            two_pick=True,
        )
        self.assertEqual(cell["team"], "Chiefs / Bills")
        self.assertFalse(cell["is_correct"])
        self.assertTrue(cell["complete"])
        self.assertEqual(cell["teams"][1]["team"], "Bills")
