"""Map payload: which countries and states to shade, and which pins to draw."""

from app.projects.been.activities import activity_label
from app.projects.been.regions import region_code


def _codes_for_place(place):
    codes = []
    from_region = region_code(place.country_code, place.region_name)
    if from_region:
        codes.append(from_region)
    if place.kind == "region":
        from_name = region_code(place.country_code, place.name)
        if from_name and from_name not in codes:
            codes.append(from_name)
    return codes


def _pin_label(place, visits):
    parts = []
    location = place.location_label()
    if location:
        parts.append(location)
    activities = []
    for visit in visits:
        label = activity_label(visit.activity)
        if label and label not in activities:
            activities.append(label)
    if activities:
        parts.append(", ".join(activities))
    return " · ".join(parts)


def build_map_payload(places_with_visits):
    """places_with_visits is an iterable of (place, visits)."""
    countries = set()
    regions = set()
    pins = []
    for place, visits in places_with_visits:
        if place.country_code:
            countries.add(place.country_code.upper())
        shaded = _codes_for_place(place)
        regions.update(shaded)
        # A shaded state or province is the shape. Other places get a dot.
        if place.kind == "region" and shaded:
            continue
        if place.lat is None or place.lng is None:
            continue
        water = any(visit.activity for visit in visits)
        pins.append(
            {
                "name": place.name,
                "lat": place.lat,
                "lng": place.lng,
                "water": water,
                "label": _pin_label(place, visits),
            }
        )
    pins.sort(key=lambda pin: pin["name"].casefold())
    return {
        "countries": sorted(countries),
        "regions": sorted(regions),
        "pins": pins,
    }
