import unittest

from app.projects.jbl.places import league_from_slug, league_slug, team_slug, town_for_team, town_slug


class PlacesTest(unittest.TestCase):
    def test_league_slugs(self):
        self.assertEqual(league_slug("B6 - Silver"), "b6-silver")
        self.assertEqual(league_from_slug("b6-silver"), "B6 - Silver")
        self.assertIsNone(league_from_slug("nope"))

    def test_team_and_town_mapping(self):
        self.assertEqual(team_slug("Denville B6S-W"), "denville-b6s-w")
        self.assertEqual(town_for_team("West Orange B4S-E"), "West Orange")
        self.assertEqual(town_for_team("Chester/Mendham Blue G4-Gold"), "Chester/Mendham")
        self.assertEqual(town_for_team("Chester B6S-W"), "Chester")
        self.assertEqual(town_for_team("Map-SO B3"), "Map-SO")
        self.assertEqual(town_for_team("Newark - N Star Academy B4-Gold"), "Newark")
        self.assertEqual(town_slug("West Orange"), "west-orange")
        self.assertEqual(town_slug("Chester/Mendham"), "chester-mendham")
