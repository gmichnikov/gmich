import json
import unittest
from pathlib import Path

from app.projects.been.mapdata import build_map_payload
from app.projects.been.regions import region_code

GEO = Path(__file__).resolve().parents[2] / "app" / "projects" / "been" / "static" / "geo"


class RegionCodeTests(unittest.TestCase):
    def test_states_provinces_and_unshaded_names(self):
        self.assertEqual(region_code("US", "New Jersey"), "US-NJ")
        self.assertEqual(region_code("us", "Texas"), "US-TX")
        self.assertEqual(region_code("US", "Washington, D.C."), "US-DC")
        self.assertEqual(region_code("CA", "Québec"), "CA-QC")
        self.assertIsNone(region_code("IT", "Marche"))
        self.assertIsNone(region_code("US", ""))


class MapPayloadTests(unittest.TestCase):
    def test_shades_countries_and_states_and_marks_water_pins(self):
        chatham = _place(1, "Chatham", "US", "New Jersey", "spot", 40.74, -74.38, "New Jersey, United States")
        gilberto = _place(2, "Bagni Gilberto", "IT", "Marche", "spot", 43.91, 12.91, "Pesaro, Marche, Italy")
        texas = _place(3, "Texas", "US", None, "region", 31.0, -99.0, "United States")
        payload = build_map_payload(
            [
                (chatham, [_visit(None)]),
                (gilberto, [_visit("swam")]),
                (texas, [_visit(None)]),
            ]
        )
        self.assertEqual(payload["countries"], ["IT", "US"])
        self.assertEqual(payload["regions"], ["US-NJ", "US-TX"])
        self.assertEqual([pin["name"] for pin in payload["pins"]], ["Bagni Gilberto", "Chatham"])
        water = next(pin for pin in payload["pins"] if pin["name"] == "Bagni Gilberto")
        self.assertTrue(water["water"])
        self.assertIn("Swam", water["label"])
        self.assertNotIn("Texas", [pin["name"] for pin in payload["pins"]])


class GeoFileTests(unittest.TestCase):
    def test_shipped_polygons_include_the_places_we_shade(self):
        countries = json.loads((GEO / "countries.geojson").read_text())
        regions = json.loads((GEO / "regions.geojson").read_text())
        isos = {feature["properties"]["iso"] for feature in countries["features"]}
        codes = {feature["properties"]["code"] for feature in regions["features"]}
        self.assertIn("FR", isos)
        self.assertIn("NO", isos)
        self.assertIn("US-TX", codes)
        self.assertIn("US-NJ", codes)
        self.assertIn("CA-QC", codes)
        self.assertTrue(all(feature["properties"]["iso"] in {"US", "CA"} for feature in regions["features"]))


def _place(place_id, name, country, region_name, kind, lat, lng, location):
    place = type("Place", (), {})()
    place.id = place_id
    place.name = name
    place.country_code = country
    place.region_name = region_name
    place.kind = kind
    place.lat = lat
    place.lng = lng
    place.location_label = lambda: location
    return place


def _visit(activity):
    visit = type("Visit", (), {})()
    visit.activity = activity
    return visit
