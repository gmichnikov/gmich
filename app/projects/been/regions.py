"""US state and Canadian province names that the map can shade."""

import unicodedata

# Natural Earth iso_3166_2 codes. Names are matched loosely (case, accents, punctuation).
_US = {
    "Alabama": "US-AL",
    "Alaska": "US-AK",
    "Arizona": "US-AZ",
    "Arkansas": "US-AR",
    "California": "US-CA",
    "Colorado": "US-CO",
    "Connecticut": "US-CT",
    "Delaware": "US-DE",
    "District of Columbia": "US-DC",
    "Florida": "US-FL",
    "Georgia": "US-GA",
    "Hawaii": "US-HI",
    "Idaho": "US-ID",
    "Illinois": "US-IL",
    "Indiana": "US-IN",
    "Iowa": "US-IA",
    "Kansas": "US-KS",
    "Kentucky": "US-KY",
    "Louisiana": "US-LA",
    "Maine": "US-ME",
    "Maryland": "US-MD",
    "Massachusetts": "US-MA",
    "Michigan": "US-MI",
    "Minnesota": "US-MN",
    "Mississippi": "US-MS",
    "Missouri": "US-MO",
    "Montana": "US-MT",
    "Nebraska": "US-NE",
    "Nevada": "US-NV",
    "New Hampshire": "US-NH",
    "New Jersey": "US-NJ",
    "New Mexico": "US-NM",
    "New York": "US-NY",
    "North Carolina": "US-NC",
    "North Dakota": "US-ND",
    "Ohio": "US-OH",
    "Oklahoma": "US-OK",
    "Oregon": "US-OR",
    "Pennsylvania": "US-PA",
    "Rhode Island": "US-RI",
    "South Carolina": "US-SC",
    "South Dakota": "US-SD",
    "Tennessee": "US-TN",
    "Texas": "US-TX",
    "Utah": "US-UT",
    "Vermont": "US-VT",
    "Virginia": "US-VA",
    "Washington": "US-WA",
    "West Virginia": "US-WV",
    "Wisconsin": "US-WI",
    "Wyoming": "US-WY",
}

_CA = {
    "Alberta": "CA-AB",
    "British Columbia": "CA-BC",
    "Manitoba": "CA-MB",
    "New Brunswick": "CA-NB",
    "Newfoundland and Labrador": "CA-NL",
    "Northwest Territories": "CA-NT",
    "Nova Scotia": "CA-NS",
    "Nunavut": "CA-NU",
    "Ontario": "CA-ON",
    "Prince Edward Island": "CA-PE",
    "Quebec": "CA-QC",
    "Saskatchewan": "CA-SK",
    "Yukon": "CA-YT",
}

_ALIASES = {
    "washington dc": "US-DC",
    "washington d c": "US-DC",
    "quebec": "CA-QC",
}


def fold_name(value):
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    letters = []
    for ch in text.casefold():
        letters.append(ch if ch.isalnum() else " ")
    return " ".join("".join(letters).split())


def _lookup(table):
    return {fold_name(name): code for name, code in table.items()}


_US_LOOKUP = _lookup(_US)
_CA_LOOKUP = _lookup(_CA)
_ALIAS_LOOKUP = {fold_name(name): code for name, code in _ALIASES.items()}


def region_code(country_code, name):
    """Return an ISO 3166-2 code the map knows how to shade, or None."""
    key = fold_name(name)
    if not key or not country_code:
        return None
    country_code = country_code.upper()
    if country_code == "US":
        return _US_LOOKUP.get(key) or _ALIAS_LOOKUP.get(key)
    if country_code == "CA":
        return _CA_LOOKUP.get(key) or _ALIAS_LOOKUP.get(key)
    return None
