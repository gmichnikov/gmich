"""League clock rules and ESPN scoreboard paths for Watch Now."""

LEAGUE_ORDER = ["nba", "ncaam", "nfl", "cfb", "nhl", "epl", "ucl"]

# ESPN conference ids differ by sport. A game counts as major when either
# team is in one of these. Everyone else in that college league is halved.
# Basketball: ACC, Big East, Big Ten, Big 12, SEC.
# Football: ACC, Big 12, Big Ten, SEC.
MAJOR_CONFERENCE_IDS = {
    "ncaam": {2, 4, 7, 8, 23},
    "cfb": {1, 4, 5, 8},
}
# Notre Dame is independent in football. Count the program at full weight
# without treating every independent, such as UConn, the same way.
FULL_WEIGHT_TEAM_IDS = {
    "ncaam": {87},
    "cfb": {87},
}
OTHER_CONFERENCE_WEIGHT = 0.5

SPORTS = [
    {"key": "basketball", "label": "Basketball", "leagues": ["nba", "ncaam"]},
    {"key": "football", "label": "Football", "leagues": ["nfl", "cfb"]},
    {"key": "hockey", "label": "Hockey", "leagues": ["nhl"]},
    {"key": "soccer", "label": "Soccer", "leagues": ["epl", "ucl"]},
]

# early_blowout / late_blowout: margin at which closeness hits 0.
# The line shrinks from early to late as regulation elapses.
LEAGUES = {
    "nba": {
        "label": "NBA",
        "sport": "basketball",
        "slug": "nba",
        "espn_slug": "nba",
        "params": {"limit": 100},
        "periods": 4,
        "period_seconds": 12 * 60,
        "period_style": "quarter",
        "unit": "point",
        "early_blowout": 25,
        "late_blowout": 8,
    },
    "ncaam": {
        "label": "College basketball",
        "sport": "basketball",
        "slug": "mens-college-basketball",
        "espn_slug": "mens-college-basketball",
        "params": {"groups": 50, "limit": 400},
        "periods": 2,
        "period_seconds": 20 * 60,
        "period_style": "half",
        "unit": "point",
        "early_blowout": 25,
        "late_blowout": 8,
    },
    "nfl": {
        "label": "NFL",
        "sport": "football",
        "slug": "nfl",
        "espn_slug": "nfl",
        "params": {"limit": 100},
        "periods": 4,
        "period_seconds": 15 * 60,
        "period_style": "quarter",
        "unit": "point",
        "early_blowout": 17,
        "late_blowout": 9,
    },
    "cfb": {
        "label": "College football",
        "sport": "football",
        "slug": "college-football",
        "espn_slug": "college-football",
        "params": {"limit": 400},
        "periods": 4,
        "period_seconds": 15 * 60,
        "period_style": "quarter",
        "unit": "point",
        "early_blowout": 17,
        "late_blowout": 9,
    },
    "nhl": {
        "label": "NHL",
        "sport": "hockey",
        "slug": "nhl",
        "espn_slug": "nhl",
        "params": {"limit": 100},
        "periods": 3,
        "period_seconds": 20 * 60,
        "period_style": "period",
        "unit": "goal",
        "early_blowout": 3,
        "late_blowout": 2,
    },
    "epl": {
        "label": "Premier League",
        "sport": "soccer",
        "slug": "eng.1",
        "espn_slug": "soccer",
        "params": {"limit": 50},
        "periods": 2,
        "period_seconds": 45 * 60,
        "period_style": "half",
        "unit": "goal",
        "early_blowout": 3,
        "late_blowout": 2,
        "clock_up": True,
    },
    "ucl": {
        "label": "Champions League",
        "sport": "soccer",
        "slug": "uefa.champions",
        "espn_slug": "soccer",
        "params": {"limit": 50},
        "periods": 2,
        "period_seconds": 45 * 60,
        "period_style": "half",
        "unit": "goal",
        "early_blowout": 3,
        "late_blowout": 2,
        "clock_up": True,
    },
}

QUIET_BELOW = 20
THROTTLE_SECONDS = 90
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports"


def league_list():
    """Ordered {key, label} dicts for the weight controls."""
    return [{"key": key, "label": LEAGUES[key]["label"]} for key in LEAGUE_ORDER]


def sport_groups():
    """Weight controls grouped under a sport label. Only leagues have weights."""
    return [
        {
            "key": sport["key"],
            "label": sport["label"],
            "leagues": [{"key": key, "label": LEAGUES[key]["label"]} for key in sport["leagues"]],
        }
        for sport in SPORTS
    ]


def conference_factor(
    league_key,
    home_conference_id,
    away_conference_id,
    home_team_id=None,
    away_team_id=None,
):
    """
    Major-conference college games stay at 1, same as pro.
    Notre Dame stays at 1 even as a football independent.
    Other college games are OTHER_CONFERENCE_WEIGHT.
    Unknown conferences stay at 1 so a missing id does not bury a game.
    """
    majors = MAJOR_CONFERENCE_IDS.get(league_key)
    if not majors:
        return 1.0
    full_weight_teams = FULL_WEIGHT_TEAM_IDS.get(league_key, set())
    if home_team_id in full_weight_teams or away_team_id in full_weight_teams:
        return 1.0
    if home_conference_id is None or away_conference_id is None:
        return 1.0
    if home_conference_id in majors or away_conference_id in majors:
        return 1.0
    return OTHER_CONFERENCE_WEIGHT


def scoreboard_url(league_key):
    league = LEAGUES[league_key]
    return f"{ESPN_SCOREBOARD}/{league['sport']}/{league['slug']}/scoreboard"
