"""League, team, and town names, slugs, and lookups for JBL pages."""

import re

from app.projects.jbl.constants import DIVISION_TO_LEAGUE, LEAGUE_NAMES, LEAGUES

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

DIVISION_NAMES = [division for league in LEAGUES for division in league["divisions"]]
LEAGUE_BY_SLUG = {}
SLUG_BY_LEAGUE = {}
DIVISION_BY_SLUG = {}
SLUG_BY_DIVISION = {}


def slugify(value):
    text = (value or "").lower().replace("/", "-")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


for _league_name in LEAGUE_NAMES:
    _slug = slugify(_league_name)
    LEAGUE_BY_SLUG[_slug] = _league_name
    SLUG_BY_LEAGUE[_league_name] = _slug

for _division_name in DIVISION_NAMES:
    _slug = slugify(_division_name)
    DIVISION_BY_SLUG[_slug] = _division_name
    SLUG_BY_DIVISION[_division_name] = _slug


def league_from_slug(slug):
    return LEAGUE_BY_SLUG.get(slug)


def league_slug(name):
    return SLUG_BY_LEAGUE.get(name) or slugify(name)


def division_from_slug(slug):
    return DIVISION_BY_SLUG.get(slug)


def division_slug(name):
    return SLUG_BY_DIVISION.get(name) or slugify(name)


def league_for_division(division):
    return DIVISION_TO_LEAGUE.get(division)


def divisions_for_league(league):
    for item in LEAGUES:
        if item["name"] == league:
            return list(item["divisions"])
    return []


def division_group_label(league_name):
    gender = "Boys" if (league_name or "").startswith("B") else "Girls"
    grade = (league_name or " ")[1]
    return f"{gender} {grade}"


def division_sort_key(division):
    name = division or ""
    grade = int(name[1]) if len(name) > 1 and name[1].isdigit() else 9
    gender = 0 if name.startswith("B") else 1
    if name.endswith("Gold") or name in ("B3", "G3"):
        level = 0
    elif "S-" in name:
        level = 1
    elif "B-" in name:
        level = 2
    else:
        level = 3
    side = 0 if name.endswith("-E") else 1 if name.endswith("-W") else 0
    return (grade, gender, level, side, name)


def grouped_divisions():
    groups = []
    by_label = {}
    for league in LEAGUES:
        label = division_group_label(league["name"])
        if label not in by_label:
            by_label[label] = []
            groups.append({"label": label, "divisions": by_label[label]})
        by_label[label].extend(league["divisions"])
    for group in groups:
        group["divisions"].sort(key=division_sort_key)
    return groups


def team_slug(team):
    return slugify(team)


def town_slug(town):
    return slugify(town)


def gym_slug(location):
    return slugify(location)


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
