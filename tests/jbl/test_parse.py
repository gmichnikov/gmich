import unittest
from datetime import date
from pathlib import Path

from app.projects.jbl.constants import fetch_season_open
from app.projects.jbl.parse import (
    page_failure_clues,
    parse_results,
    parse_schedule,
    parse_standings,
)
from app.projects.jbl.validate import standings_mismatches

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name):
    return (FIXTURES / name).read_text()


class ParseTest(unittest.TestCase):
    def test_results_fixture_has_full_b6_silver_slate(self):
        rows = parse_results(_read("results_b6_silver.html"))
        self.assertEqual(len(rows), 196)
        self.assertEqual(sum(1 for row in rows if row["is_played"]), 63)
        self.assertEqual(rows[0]["home_team"], "Mendham B6S-W")
        self.assertEqual(rows[0]["home_score"], 62)

    def test_blank_team_name_is_rejected(self):
        html = """
        <table>
          <tr><th>League</th><th>Home Team</th><th>Visiting Team</th><th>Date & Time</th></tr>
          <tr><td>B6S-W</td><td>(27)</td><td>Mendham B6S-W (20)</td><td>12-03-2026 06:15 PM</td></tr>
        </table>
        """
        with self.assertRaises(ValueError):
            parse_results(html)

    def test_standings_fixture_matches_results(self):
        results = parse_results(_read("results_b6_silver.html"))
        standings = parse_standings(_read("standings_b6_silver.html"))
        self.assertEqual(len(standings), 28)
        self.assertEqual(standings[0]["league"], "B6 - Silver")
        self.assertEqual(standings_mismatches(results, standings), [])

    def test_schedule_fixture_reads_gym_fields(self):
        rows = parse_schedule(_read("schedule_slice.html"))
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0]["game_number"], 1008)
        self.assertEqual(rows[0]["location"], "Basking Ridge - Cedar Hill Elementary School")
        self.assertFalse(rows[0]["is_placeholder"])

    def test_empty_standings_export_table_is_reported_as_no_teams(self):
        html = """
        <table class="table table-bordered table-striped mbl_responsive exportTable">
            <!-- <thead>
                <tr>
                    <th>Team</th><th>Wins</th><th>Loss</th><th>Tie</th>
                    <th>Points</th><th>PF</th><th>PA</th>
                </tr>
            </thead> -->
        </table>
        """
        with self.assertRaises(ValueError) as raised:
            parse_standings(html)
        self.assertEqual(str(raised.exception), "Standings table had no teams")

    def test_missing_standings_table_stays_missing(self):
        with self.assertRaises(ValueError) as raised:
            parse_standings("<html><body><p>Standings</p></body></html>")
        self.assertEqual(str(raised.exception), "Standings table was missing")

    def test_page_failure_clues_include_length_and_snippet(self):
        html = "<html><body>Please try again later</body></html>"
        clues = page_failure_clues(html)
        self.assertIn(f"page length {len(html)}", clues)
        self.assertIn("no tables", clues)
        self.assertIn("Please try again later", clues)

    def test_placeholder_schedule_row_is_flagged(self):
        html = """
        <table>
          <tr>
            <th>Game Number</th><th>Date</th><th>Time</th><th>League</th>
            <th>Home Team</th><th>Visiting Team</th><th>Location</th><th>Sub Site</th>
          </tr>
          <tr>
            <td>-9934</td><td>11-21-2026</td><td>01:45 PM</td><td>B6-Gold</td>
            <td></td><td>TBA</td><td>Denville - Valleyview MS</td><td>Gym</td>
          </tr>
        </table>
        """
        rows = parse_schedule(html)
        self.assertTrue(rows[0]["is_placeholder"])


class SeasonCutoffTest(unittest.TestCase):
    def test_fetches_run_through_march_31_2027(self):
        self.assertTrue(fetch_season_open(date(2027, 3, 31)))

    def test_fetches_stop_on_april_1_2027(self):
        self.assertFalse(fetch_season_open(date(2027, 4, 1)))
