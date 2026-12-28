import unittest

from app.projects.jbl.places import (
    division_from_slug,
    division_slug,
    division_sort_key,
    grouped_divisions,
    league_from_slug,
    league_slug,
    gym_slug,
    team_slug,
    town_for_team,
    town_slug,
)


class PlacesTest(unittest.TestCase):
    def test_league_slugs(self):
        self.assertEqual(league_slug("B6 - Silver"), "b6-silver")
        self.assertEqual(league_from_slug("b6-silver"), "B6 - Silver")
        self.assertIsNone(league_from_slug("nope"))

    def test_division_slugs_and_groups(self):
        self.assertEqual(division_slug("B6S-E"), "b6s-e")
        self.assertEqual(division_from_slug("b6s-w"), "B6S-W")
        self.assertEqual(division_from_slug("b6-gold"), "B6-Gold")
        self.assertIsNone(division_from_slug("b6-silver"))
        groups = {group["label"]: group["divisions"] for group in grouped_divisions()}
        self.assertEqual(groups["Boys 6"], ["B6-Gold", "B6S-E", "B6S-W", "B6B-E", "B6B-W"])
        self.assertEqual(groups["Girls 6"], ["G6-Gold", "G6S-E", "G6S-W"])
        ordered = sorted(
            ["B6B-W", "B8-Gold", "B6S-W", "B5S-W", "G6S-W"],
            key=division_sort_key,
        )
        self.assertEqual(ordered, ["B5S-W", "B6S-W", "B6B-W", "G6S-W", "B8-Gold"])
        self.assertEqual(sum(len(group["divisions"]) for group in grouped_divisions()), 42)

    def test_team_and_town_mapping(self):
        self.assertEqual(team_slug("Denville B6S-W"), "denville-b6s-w")
        self.assertEqual(town_for_team("West Orange B4S-E"), "West Orange")
        self.assertEqual(town_for_team("Chester/Mendham Blue G4-Gold"), "Chester/Mendham")
        self.assertEqual(town_for_team("Chester B6S-W"), "Chester")
        self.assertEqual(town_for_team("Map-SO B3"), "Map-SO")
        self.assertEqual(town_for_team("Newark - N Star Academy B4-Gold"), "Newark")
        self.assertEqual(town_slug("West Orange"), "west-orange")
        self.assertEqual(town_slug("Chester/Mendham"), "chester-mendham")
        self.assertEqual(
            gym_slug("Bridgewater-Raritan High School"),
            "bridgewater-raritan-high-school",
        )
        self.assertEqual(
            gym_slug("Berkeley Heights - Columbia MS / Blue Gym"),
            "berkeley-heights-columbia-ms-blue-gym",
        )
