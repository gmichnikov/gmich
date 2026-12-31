"""Fetch the public GroupEx Pro JSON schedule for Madison Area YMCA."""

from datetime import datetime, timedelta
from urllib.parse import urlencode

import requests

from app.projects.madison_ymca.constants import (
    ACCOUNT_ID,
    BASE_URL,
    EASTERN,
    REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
    WINDOW_DAYS,
)
from app.projects.madison_ymca.parse import ScheduleFetchError


class MadisonYmcaClient:
    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.request_count = 0

    def fetch_schedule(self, start_date, days=WINDOW_DAYS):
        start = datetime(
            start_date.year, start_date.month, start_date.day, tzinfo=EASTERN
        )
        end = start + timedelta(days=days)
        params = urlencode(
            {
                "format": "json",
                "a": ACCOUNT_ID,
                "start": int(start.timestamp()),
                "end": int(end.timestamp()),
                "instructor_id": "true",
            }
        )
        url = f"{BASE_URL}?schedule&{params}"
        try:
            response = self.session.get(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise ScheduleFetchError(f"Schedule fetch failed: {exc}") from exc

        self.request_count += 1
        if response.status_code >= 400:
            raise ScheduleFetchError(
                f"Schedule fetch failed with HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise ScheduleFetchError("Schedule response was not JSON.") from exc
        return payload
