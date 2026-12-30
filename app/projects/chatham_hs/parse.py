"""Parse DigitalSports print-view HTML into schedule events."""

import html
import re
from datetime import datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from app.projects.chatham_hs.constants import TEAMS

EASTERN = ZoneInfo("America/New_York")
EVENT_ID_RE = re.compile(r"showEventDetails\((\d+)\)")
DATE_RE = re.compile(
    r"^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY),\s+"
    r"([A-Z]{3})\s+(\d{1,2}),\s+(\d{4})$"
)
MONTHS = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*([AP]M)$", re.IGNORECASE)


class ScheduleFetchError(RuntimeError):
    """The print-view response was blocked or unusable."""


class _PrintViewParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_table = False
        self.table_depth = 0
        self.as_of = None
        self.rows = []
        self._in_asof = False
        self._asof_parts = []
        self._row = None
        self._cell = None
        self._capture_title = False
        self._title_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()

        if tag == "p" and "ds-print-asof" in classes:
            self._in_asof = True
            self._asof_parts = []
            return

        if tag == "table" and attrs.get("id") == "resultsTable":
            self.in_table = True
            self.table_depth = 1
            return

        if not self.in_table:
            return

        if tag == "table":
            self.table_depth += 1
            return
        if self.table_depth != 1:
            return

        if tag == "tr":
            self._row = {
                "classes": classes,
                "cells": [],
            }
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {
                "text_parts": [],
                "title_parts": [],
                "href": None,
            }
        elif tag == "a" and self._cell is not None and attrs.get("href"):
            self._cell["href"] = attrs.get("href")
        elif tag == "span" and self._cell is not None and "ds-print-event-title" in classes:
            self._capture_title = True
            self._title_parts = []
        elif tag == "br" and self._cell is not None:
            self._cell["text_parts"].append(" ")

    def handle_endtag(self, tag):
        if tag == "p" and self._in_asof:
            self.as_of = _clean("".join(self._asof_parts))
            self._in_asof = False
            return

        if tag == "span" and self._capture_title and self._cell is not None:
            title = _clean("".join(self._title_parts))
            if title:
                self._cell["title_parts"].append(title)
            self._capture_title = False
            self._title_parts = []
            return

        if not self.in_table:
            return

        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = _clean("".join(self._cell["text_parts"]))
            title = _clean(" ".join(self._cell["title_parts"])) or None
            self._row["cells"].append(
                {
                    "text": text,
                    "event_title": title,
                    "href": self._cell["href"],
                }
            )
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row["cells"]:
                self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self.table_depth -= 1
            if self.table_depth <= 0:
                self.in_table = False
                self.table_depth = 0

    def handle_data(self, data):
        if self._in_asof:
            self._asof_parts.append(data)
        if self._capture_title:
            self._title_parts.append(data)
        if self._cell is not None:
            self._cell["text_parts"].append(data)


def _clean(value):
    return html.unescape(re.sub(r"\s+", " ", value or "")).strip()


def page_looks_blocked(page_html):
    text = page_html or ""
    # Successful print-view pages still include Cloudflare's jsd script under
    # /cdn-cgi/challenge-platform/. Treat the response as blocked only when the
    # schedule table is missing.
    if "resultsTable" in text:
        return False
    lowered = text.lower()
    if "just a moment" in lowered:
        return True
    if "challenge-platform" in lowered or "cf-mitigated" in lowered:
        return True
    return False


def parse_printview(page_html, team_ids=None, teams=None):
    """Return parsed events. Raises ScheduleFetchError if the page is unusable."""
    if page_looks_blocked(page_html):
        raise ScheduleFetchError("Cloudflare challenge page returned instead of a schedule.")

    parser = _PrintViewParser()
    parser.feed(page_html or "")
    parser.close()
    if not parser.rows:
        raise ScheduleFetchError("Missing table#resultsTable in the schedule response.")

    requested = [int(team_id) for team_id in (team_ids or [])]
    team_lookup = teams or TEAMS
    events = []
    current_date = None

    for row in parser.rows:
        classes = row["classes"]
        cells = row["cells"]
        if "ds-print-daterow" in classes:
            current_date = _parse_date(cells[0]["text"] if cells else "")
            continue
        if "evenrow" not in classes and "oddrow" not in classes:
            continue
        if current_date is None or len(cells) < 5:
            continue

        activity = cells[0]["text"]
        time_raw = cells[1]["text"]
        opponent_cell = cells[2]
        location = cells[3]["text"]
        bus_depart = cells[4]["text"] or None
        event_id = _event_id(cells[3].get("href"))
        event_title = opponent_cell.get("event_title")
        opponent_text = opponent_cell["text"]
        if event_title and opponent_text.endswith(event_title):
            opponent_text = opponent_text[: -len(event_title)].strip()

        is_tournament = "tournamentrow" in classes
        if is_tournament and not event_title:
            event_title = opponent_text or None
            opponent_text = "TBA"

        is_away = "awayrow" in classes or opponent_text.startswith("@")
        opponent = opponent_text.lstrip("@").strip() or None
        home_away = "away" if is_away else "home"
        team_id, team_name = _match_team(activity, requested, team_lookup)

        events.append(
            {
                "source_event_id": event_id,
                "team_id": team_id,
                "team_name": team_name,
                "activity": activity,
                "event_type": _event_type(activity),
                "date": current_date.isoformat(),
                "time_raw": time_raw,
                "starts_at": _starts_at(current_date, time_raw),
                "opponent": opponent,
                "event_title": event_title,
                "home_away": home_away,
                "location": location or None,
                "bus_depart": bus_depart,
            }
        )

    if not events:
        raise ScheduleFetchError("Schedule table had no event rows.")
    return {
        "as_of": parser.as_of,
        "event_count": len(events),
        "events": events,
    }


def _parse_date(value):
    match = DATE_RE.match((value or "").upper())
    if not match or match.group(2) not in MONTHS:
        raise ScheduleFetchError(f"Unrecognized schedule date row: {value!r}")
    return datetime(
        int(match.group(4)), MONTHS[match.group(2)], int(match.group(3))
    ).date()


def _event_id(href):
    match = EVENT_ID_RE.search(href or "")
    return match.group(1) if match else None


def _event_type(activity):
    lowered = (activity or "").lower()
    for label in ("scrimmage", "tournament", "game", "match", "meet"):
        if lowered.endswith(label):
            return label
    return "event"


def _starts_at(event_date, time_raw):
    match = TIME_RE.match((time_raw or "").replace(" ", ""))
    if not match:
        compact = (time_raw or "").replace(" ", "")
        match = TIME_RE.match(compact)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    ampm = match.group(3).upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    if ampm == "AM" and hour == 12:
        hour = 0
    stamp = datetime(
        event_date.year, event_date.month, event_date.day, hour, minute, tzinfo=EASTERN
    )
    return stamp.isoformat()


def _match_team(activity, requested_ids, teams):
    candidates = requested_ids or list(teams)
    for team_id in candidates:
        team = teams.get(team_id) or teams.get(int(team_id))
        if team and (activity or "").startswith(team["activity_prefix"]):
            return int(team_id), team["name"]
    return None, None
