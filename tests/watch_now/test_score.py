import unittest

from app.projects.watch_now.core.leagues import conference_factor
from app.projects.watch_now.core.score import score_game


class ScoreGameTest(unittest.TestCase):
    def test_tied_at_the_opening_tip_is_zero(self):
        score, reason = score_game("nba", 0, 1, 12 * 60, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 0)
        self.assertEqual(reason, "Tied, 12:00 left in the 1st")

    def test_tied_at_the_buzzer_is_100(self):
        score, reason = score_game("nba", 0, 4, 0, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 100)
        self.assertEqual(reason, "Tied, 0:00 left in the 4th")

    def test_late_three_point_nba_game(self):
        score, reason = score_game("nba", 3, 4, 100, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 61)
        self.assertEqual(reason, "3-point game, 1:40 left in the 4th")

    def test_halftime_tie_stays_quiet(self):
        score, reason = score_game("nba", 0, 2, 0, "STATUS_HALFTIME")
        self.assertEqual(score, 25)
        self.assertEqual(reason, "Tied at halftime")

    def test_overtime_tie(self):
        score, reason = score_game("nba", 0, 5, 180, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 100)
        self.assertEqual(reason, "Tied, overtime")

    def test_second_overtime_one_point_game(self):
        score, reason = score_game("nba", 1, 6, 60, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 88)
        self.assertEqual(reason, "1-point game, 2OT")

    def test_nhl_one_goal_mid_third(self):
        score, reason = score_game("nhl", 1, 3, 622, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 37)
        self.assertEqual(reason, "1-goal game, 10:22 left in the 3rd")

    def test_college_basketball_uses_halves(self):
        score, reason = score_game("ncaam", 0, 2, 60, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 95)
        self.assertEqual(reason, "Tied, 1:00 left in the 2nd half")

    def test_early_football_blowout_is_zero(self):
        score, reason = score_game("nfl", 20, 1, 600, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 0)
        self.assertEqual(reason, "20-point game, 10:00 left in the 1st")

    def test_shootout(self):
        score, reason = score_game("nhl", 0, 4, 0, "STATUS_SHOOTOUT")
        self.assertEqual(score, 100)
        self.assertEqual(reason, "Tied, shootout")

    def test_soccer_clock_counts_up(self):
        opening, opening_reason = score_game("epl", 0, 1, 0, "STATUS_IN_PROGRESS")
        self.assertEqual(opening, 0)
        self.assertEqual(opening_reason, "Tied, 0'")

        late, late_reason = score_game("ucl", 1, 2, 80 * 60, "STATUS_IN_PROGRESS")
        self.assertEqual(late, 42)
        self.assertEqual(late_reason, "1-goal game, 80'")

        full_time, full_time_reason = score_game("epl", 0, 2, 90 * 60, "STATUS_IN_PROGRESS")
        self.assertEqual(full_time, 100)
        self.assertEqual(full_time_reason, "Tied, 90'")

    def test_soccer_extra_time(self):
        score, reason = score_game("ucl", 0, 3, 5 * 60, "STATUS_IN_PROGRESS")
        self.assertEqual(score, 100)
        self.assertEqual(reason, "Tied, extra time")

    def test_margin_sign_does_not_matter(self):
        left, _ = score_game("cfb", -3, 4, 120, "STATUS_IN_PROGRESS")
        right, _ = score_game("cfb", 3, 4, 120, "STATUS_IN_PROGRESS")
        self.assertEqual(left, right)


class ConferenceFactorTest(unittest.TestCase):
    def test_power_conference_matches_pro(self):
        self.assertEqual(conference_factor("ncaam", 7, 14), 1.0)
        self.assertEqual(conference_factor("cfb", 8, 8), 1.0)
        self.assertEqual(conference_factor("nba", 7, 14), 1.0)

    def test_other_college_conferences_are_halved(self):
        self.assertEqual(conference_factor("ncaam", 14, 12), 0.5)
        self.assertEqual(conference_factor("cfb", 12, 15), 0.5)

    def test_unknown_conference_is_not_penalized(self):
        self.assertEqual(conference_factor("ncaam", None, 14), 1.0)

    def test_notre_dame_is_full_weight(self):
        self.assertEqual(conference_factor("cfb", 18, 12, home_team_id=87), 1.0)
        self.assertEqual(conference_factor("cfb", 18, 12, away_team_id=87), 1.0)

    def test_other_independents_stay_halved(self):
        self.assertEqual(conference_factor("cfb", 18, 12, home_team_id=41), 0.5)
