"""League, team, and town names, slugs, and lookups for JBL pages."""

import re

from app.projects.jbl.constants import DIVISION_TO_LEAGUE, LEAGUE_NAMES

DIVISIONS_BY_LENGTH = sorted(DIVISION_TO_LEAGUE, key=len, reverse=True)

# Longest names first so Chester/Mendham wins over Chester.
TOWNS = sorted(
    [
        "Basking Ridge",
        "Berkeley Heights",
        "Bound Brook",
        "Branchburg",
        "Bridgewater",
        "Chatham",
        "Chester",
        "Chester/Mendham",
        "Clark",
        "Colonia",
        "Cranford",
        "Denville",
        "Edison",
        "Fanwood-SP",
        "Flemington",
        "Hackettstown",
        "Hillsborough",
        "Hopatcong",
        "Kenilworth",
        "Kittatinny",
        "Long Hill",
        "Long Valley",
        "Madison",
        "Map-SO",
        "Mendham",
        "Metuchen",
        "Middlesex",
        "Monroe",
        "Montgomery",
        "Morristown",
        "Mountain Lakes",
        "Mountainside",
        "Mt Olive",
        "New Providence",
        "Newark",
        "North Hunterdon",
        "Randolph",
        "Readington",
        "Rockaway",
        "Roxbury",
        "SPF-PAL",
        "Somerset Hills",
        "South Plainfield",
        "Sparta",
        "Springfield",
        "Summit",
        "Tewksbury",
        "Union",
        "Vernon",
        "Wallkill Valley",
        "Warren",
        "Wayne PAL",
        "West Orange",
        "Westfield",
    ],
    key=len,
    reverse=True,
)

LEAGUE_BY_SLUG = {}
SLUG_BY_LEAGUE = {}


def slugify(value):
    text = (value or "").lower().replace("/", "-")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


for _league_name in LEAGUE_NAMES:
    _slug = slugify(_league_name)
    LEAGUE_BY_SLUG[_slug] = _league_name
    SLUG_BY_LEAGUE[_league_name] = _slug


def league_from_slug(slug):
    return LEAGUE_BY_SLUG.get(slug)


def league_slug(name):
    return SLUG_BY_LEAGUE.get(name) or slugify(name)


def team_slug(team):
    return slugify(team)


def town_slug(town):
    return slugify(town)


def strip_division(team):
    for division in DIVISIONS_BY_LENGTH:
        suffix = f" {division}"
        if (team or "").endswith(suffix):
            return team[: -len(suffix)], division
    return team or "", None


def town_for_team(team):
    base, _division = strip_division(team)
    for town in TOWNS:
        if base == town or base.startswith(f"{town} ") or base.startswith(f"{town}-"):
            return town
    return base


def town_from_slug(slug, towns):
    for town in towns:
        if town_slug(town) == slug:
            return town
    return None
