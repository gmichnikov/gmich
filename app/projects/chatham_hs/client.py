"""Fetch the public DigitalSports print-view schedule."""

import requests

from app.projects.chatham_hs.constants import (
    BASE_URL,
    PRINTVIEW_PATH,
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
)
from app.projects.chatham_hs.parse import ScheduleFetchError, page_looks_blocked


class ChathamHsClient:
    def __init__(self, session=None):
        self.session = session or requests.Session()

    def fetch_printview(self, team_ids):
        ids = [int(team_id) for team_id in team_ids]
        if not ids:
            raise ScheduleFetchError("At least one team ID is required.")

        response = self.session.get(
            f"{BASE_URL}{PRINTVIEW_PATH}",
            params={"selIds": ",".join(str(team_id) for team_id in ids)},
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if response.status_code == 403 or response.headers.get("cf-mitigated") == "challenge":
            raise ScheduleFetchError(
                f"Cloudflare blocked the schedule fetch (HTTP {response.status_code})."
            )
        response.raise_for_status()
        html = response.text
        if page_looks_blocked(html):
            raise ScheduleFetchError("Cloudflare challenge page returned instead of a schedule.")
        return html
