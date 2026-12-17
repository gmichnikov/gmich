"""League clock rules and ESPN scoreboard paths for Watch Now."""

LEAGUE_ORDER = ["nba", "ncaam", "nfl", "cfb", "nhl"]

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
}

QUIET_BELOW = 20
THROTTLE_SECONDS = 90
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports"


def league_list():
    """Ordered {key, label} dicts for the weight controls."""
    return [{"key": key, "label": LEAGUES[key]["label"]} for key in LEAGUE_ORDER]


def scoreboard_url(league_key):
    league = LEAGUES[league_key]
    return f"{ESPN_SCOREBOARD}/{league['sport']}/{league['slug']}/scoreboard"
