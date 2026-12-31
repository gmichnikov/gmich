"""GroupEx Pro feed settings for the Madison Area YMCA schedule."""

from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")

BASE_URL = "https://groupexpro.com/schedule/embed/json_schedule.php"
ACCOUNT_ID = "916"
SOURCE_SCHEDULE_URL = "https://www.madisonareaymca.org/schedules"
USER_AGENT = "YMCA-Schedule-Client/1.0"
REQUEST_TIMEOUT_SECONDS = 30
WINDOW_DAYS = 14
REGISTRATION_FALLBACK_HOURS = 48
CALENDAR_EVENT_MINUTES = 15
