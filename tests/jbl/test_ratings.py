import unittest
from datetime import datetime
from types import SimpleNamespace

from app.projects.jbl.ratings import elo_ratings, srs_ratings


def _game(home, away, home_score, away_score, starts_at, game_id):
    return SimpleNamespace(
        home_team=home,
        away_team=away,
        home_score=home_score,
        away_score=away_score,
        starts_at=starts_at,
        id=game_id,
        is_played=True,
    )


class JblRatingsTest(unittest.TestCase):
    def test_elo_moves_winner_up_and_loser_down(self):
        games = [
            _game("Denville", "Chester", 41, 38, datetime(2026, 12, 22, 19, 45), 1),
        ]
        ratings = elo_ratings(games)
        self.assertEqual(ratings["Denville"], 1516)
        self.assertEqual(ratings["Chester"], 1484)

    def test_srs_rewards_margin_and_schedule(self):
        games = [
            _game("A", "B", 50, 40, datetime(2026, 12, 20, 10, 0), 1),
            _game("B", "C", 45, 30, datetime(2026, 12, 21, 10, 0), 2),
            _game("A", "C", 42, 40, datetime(2026, 12, 22, 10, 0), 3),
        ]
        ratings = srs_ratings(games)
        self.assertGreater(ratings["A"], ratings["B"])
        self.assertGreater(ratings["B"], ratings["C"])
        self.assertAlmostEqual(sum(ratings.values()), 0.0, places=6)
