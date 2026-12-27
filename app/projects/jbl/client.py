"""Gentle HTTP client for the public JBL form posts."""

import os
import time

import requests

from app.projects.jbl.constants import (
    BASE_URL,
    DEFAULT_REQUEST_DELAY_SECONDS,
    SEASON_END_EXCLUSIVE,
    SEASON_START,
    USER_AGENT,
)


class JblClient:
    def __init__(self, delay_seconds=None, session=None, sleeper=None):
        if delay_seconds is None:
            delay_seconds = os.getenv(
                "JBL_REQUEST_DELAY_SECONDS", str(DEFAULT_REQUEST_DELAY_SECONDS)
            )
        self.delay_seconds = float(delay_seconds)
        self.session = session or requests.Session()
        self.sleeper = sleeper or time.sleep
        self.request_count = 0
        self._made_request = False

    def _headers(self, path):
        return {
            "User-Agent": USER_AGENT,
            "Referer": f"{BASE_URL}{path}",
        }

    def _multipart(self, fields):
        return [(key, (None, value)) for key, value in fields]

    def _pause(self):
        if self._made_request and self.delay_seconds > 0:
            self.sleeper(self.delay_seconds)

    def post(self, path, fields):
        self._pause()
        response = self.session.post(
            f"{BASE_URL}{path}",
            headers=self._headers(path),
            files=self._multipart(fields),
            timeout=60,
        )
        self._made_request = True
        self.request_count += 1
        response.raise_for_status()
        return response.text

    def fetch_standings(self, leagues):
        fields = [("divId[]", league) for league in leagues] + [("btnSearch", "a")]
        return self.post("/standings", fields)

    def fetch_schedule(self):
        fields = [
            ("start_date", SEASON_START.isoformat()),
            ("end_date", SEASON_END_EXCLUSIVE.isoformat()),
            ("btnSearch", "a"),
        ]
        return self.post("/schedule", fields)

    def fetch_results(self, league):
        fields = [
            ("start_date", ""),
            ("end_date", ""),
            ("teamId", ""),
            ("divId", league),
            ("btnSearch", "a"),
        ]
        return self.post("/resultssearch", fields)
