"""Public DigitalSports URLs and the default varsity team seed."""

BASE_URL = "https://chathamathletics.digitalsports.com"
PRINTVIEW_PATH = "/pages/schedule/printviewnew.php"
SOURCE_SCHEDULE_URL = f"{BASE_URL}/pages/calendar/schedule.php"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT_SECONDS = 20

SKIP_EVENT_TYPES = {"scrimmage", "practice"}

# Seed rows for the first working slice. Later sports can be added as more rows.
DEFAULT_TEAMS = (
    {
        "source_team_id": 1296961,
        "name": "Boys Varsity Basketball",
        "sport": "Basketball",
        "gender": "Boys",
        "level": "Varsity",
        "activity_prefix": "Basketball: Boys Varsity",
        "season_start_month": 12,
        "season_start_day": 1,
        "season_end_month": 3,
        "season_end_day": 15,
        "enabled": True,
    },
    {
        "source_team_id": 1296964,
        "name": "Girls Varsity Basketball",
        "sport": "Basketball",
        "gender": "Girls",
        "level": "Varsity",
        "activity_prefix": "Basketball: Girls Varsity",
        "season_start_month": 12,
        "season_start_day": 1,
        "season_end_month": 3,
        "season_end_day": 15,
        "enabled": True,
    },
)

DEFAULT_TEAM_IDS = tuple(team["source_team_id"] for team in DEFAULT_TEAMS)

TEAMS = {
    team["source_team_id"]: {
        "name": team["name"],
        "activity_prefix": team["activity_prefix"],
    }
    for team in DEFAULT_TEAMS
}
