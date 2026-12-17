import unittest

from app.projects.watch_now.core.leagues import LEAGUES, scoreboard_url
from app.projects.watch_now.core.parse import parse_scoreboard


def _event(state="in", score="98", rank=99, situation=None):
    return {
        "id": "401",
        "links": [
            {
                "rel": ["summary", "desktop"],
                "href": "https://www.espn.com/nba/game/_/gameId/401",
            }
        ],
        "status": {
            "clock": 100.0,
            "displayClock": "1:40",
            "period": 4,
            "type": {"name": "STATUS_IN_PROGRESS", "state": state},
        },
        "competitions": [
            {
                "competitors": [
                    {
                        "homeAway": "home",
                        "score": "101",
                        "curatedRank": {"current": rank},
                        "team": {"displayName": "Boston Celtics"},
                    },
                    {
                        "homeAway": "away",
                        "score": score,
                        "team": {"displayName": "Washington Wizards"},
                    },
                ],
                "situation": situation or {},
            }
        ],
    }


class ParseScoreboardTest(unittest.TestCase):
    def test_live_game_fields(self):
        games = parse_scoreboard(
            "nba",
            {"events": [_event(situation={"down": 4, "distance": 2, "isRedZone": True})]},
        )
        self.assertEqual(len(games), 1)
        game = games[0]
        self.assertEqual(game["awayTeam"], "Washington Wizards")
        self.assertEqual(game["homeTeam"], "Boston Celtics")
        self.assertEqual(game["awayScore"], 98)
        self.assertEqual(game["homeScore"], 101)
        self.assertEqual(game["period"], 4)
        self.assertEqual(game["clockSeconds"], 100.0)
        self.assertEqual(game["down"], 4)
        self.assertEqual(game["distance"], 2)
        self.assertTrue(game["isRedZone"])
        self.assertEqual(game["espnUrl"], "https://www.espn.com/nba/game/_/gameId/401")
        self.assertIsNone(game["homeRank"])

    def test_ranked_team(self):
        games = parse_scoreboard("ncaam", {"events": [_event(rank=5)]})
        self.assertEqual(games[0]["homeRank"], 5)

    def test_final_games_are_dropped(self):
        games = parse_scoreboard("nba", {"events": [_event(state="post")]})
        self.assertEqual(games, [])

    def test_missing_score_is_skipped(self):
        games = parse_scoreboard("nhl", {"events": [_event(score=None)]})
        self.assertEqual(games, [])

    def test_college_basketball_asks_for_all_division_one(self):
        self.assertEqual(LEAGUES["ncaam"]["params"], {"groups": 50, "limit": 400})
        self.assertIn("mens-college-basketball", scoreboard_url("ncaam"))

    def test_college_football_requests_a_full_slate(self):
        self.assertEqual(LEAGUES["cfb"]["params"]["limit"], 400)
        self.assertNotIn("groups", LEAGUES["cfb"]["params"])
