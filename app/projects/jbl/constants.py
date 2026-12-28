"""Season bounds, league list, and fetch pacing for JBL."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")

BASE_URL = "https://www.jbl-hoops.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Full-season schedule window from the extraction guide. end_date is exclusive.
SEASON_START = date(2026, 8, 1)
SEASON_END_EXCLUSIVE = date(2027, 5, 1)

# Nightly fetches run through March 31, 2027 Eastern, then stop.
FETCH_LAST_DAY = date(2027, 3, 31)

DEFAULT_REQUEST_DELAY_SECONDS = 75
MIN_RERUN_HOURS = 6
MAX_RESULTS_ATTEMPTS = 2
MAX_PAGE_ATTEMPTS = 2
STALE_RUNNING_HOURS = 2
LEAGUE_TRIGGER = "league"
RECENT_GAMES_LIMIT = 40

# Dropdown values and the division codes that appear on results/schedule rows.
LEAGUES = [
    {"name": "B3", "divisions": ["B3"]},
    {"name": "B4 - Gold", "divisions": ["B4-Gold"]},
    {"name": "B4 - Bronze", "divisions": ["B4B-E", "B4B-W"]},
    {"name": "B4 - Silver", "divisions": ["B4S-E", "B4S-W"]},
    {"name": "B5 - Gold", "divisions": ["B5-Gold"]},
    {"name": "B5 - Bronze", "divisions": ["B5B-E", "B5B-W"]},
    {"name": "B5 - Silver", "divisions": ["B5S-E", "B5S-W"]},
    {"name": "B6 - Gold", "divisions": ["B6-Gold"]},
    {"name": "B6 - Bronze", "divisions": ["B6B-E", "B6B-W"]},
    {"name": "B6 - Silver", "divisions": ["B6S-E", "B6S-W"]},
    {"name": "B7 - Gold", "divisions": ["B7-Gold"]},
    {"name": "B7 - Bronze", "divisions": ["B7B-E", "B7B-W"]},
    {"name": "B7 - Silver", "divisions": ["B7S-E", "B7S-W"]},
    {"name": "B8 - Gold", "divisions": ["B8-Gold"]},
    {"name": "B8 - Bronze", "divisions": ["B8B-E", "B8B-W"]},
    {"name": "B8 - Silver", "divisions": ["B8S-E", "B8S-W"]},
    {"name": "G3", "divisions": ["G3"]},
    {"name": "G4 - Gold", "divisions": ["G4-Gold"]},
    {"name": "G4 - Silver", "divisions": ["G4S-E", "G4S-W"]},
    {"name": "G5 - Gold", "divisions": ["G5-Gold"]},
    {"name": "G5 - Silver", "divisions": ["G5S-E", "G5S-W"]},
    {"name": "G6 - Gold", "divisions": ["G6-Gold"]},
    {"name": "G6 - Silver", "divisions": ["G6S-E", "G6S-W"]},
    {"name": "G7 - Gold", "divisions": ["G7-Gold"]},
    {"name": "G7 - Silver", "divisions": ["G7S-E", "G7S-W"]},
    {"name": "G8 - Gold", "divisions": ["G8-Gold"]},
    {"name": "G8 - Silver", "divisions": ["G8S-E", "G8S-W"]},
]

LEAGUE_NAMES = [league["name"] for league in LEAGUES]
DIVISION_TO_LEAGUE = {
    division: league["name"]
    for league in LEAGUES
    for division in league["divisions"]
}


def eastern_now(now=None):
    current = now or datetime.now(EASTERN)
    if current.tzinfo is None:
        current = current.replace(tzinfo=EASTERN)
    return current.astimezone(EASTERN)


def eastern_now_naive(now=None):
    """JBL tip times are stored as naive Eastern wall-clock values."""
    return eastern_now(now).replace(tzinfo=None)


def eastern_today(now=None):
    return eastern_now(now).date()


def fetch_season_open(today=None):
    """True through March 31, 2027 Eastern. April 1 and later are closed."""
    day = today or eastern_today()
    return day <= FETCH_LAST_DAY
