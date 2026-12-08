"""Today's Chatham ↔ New York Penn timetable from the public rail GTFS zip."""

import csv
import io
import threading
import zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

FEED_URL = "https://www.njtransit.com/rail_data.zip"
EASTERN = ZoneInfo("America/New_York")

CHATHAM = "CHATHAM"
NY_PENN = "NEW YORK PENN STATION"

MORNING_START = 7 * 60
MORNING_END = 10 * 60
EVENING_START = 15 * 60
EVENING_END = 21 * 60

_WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

_lock = threading.Lock()
_feed = None


class ScheduleError(Exception):
    """The timetable could not be loaded or did not contain the two stations."""


def minutes_of(gtfs_time):
    """Minutes from midnight. GTFS hours may be 24 or more."""
    hours, mins, _seconds = gtfs_time.split(":")
    return int(hours) * 60 + int(mins)


def format_gtfs_time(gtfs_time):
    total = minutes_of(gtfs_time)
    hour24 = (total // 60) % 24
    minute = total % 60
    suffix = "AM" if hour24 < 12 else "PM"
    hour12 = hour24 % 12 or 12
    return f"{hour12}:{minute:02d} {suffix}"


def services_on(calendar_rows, exception_rows, on_date):
    """Service ids that run on on_date. calendar_dates exceptions win."""
    ymd = on_date.strftime("%Y%m%d")
    weekday = _WEEKDAYS[on_date.weekday()]
    running = set()
    for row in calendar_rows:
        if row["start_date"] <= ymd <= row["end_date"] and row.get(weekday) == "1":
            running.add(row["service_id"])
    for row in exception_rows:
        if row["date"] != ymd:
            continue
        if row["exception_type"] == "1":
            running.add(row["service_id"])
        elif row["exception_type"] == "2":
            running.discard(row["service_id"])
    return running


def _rows(archive, name):
    try:
        raw = archive.read(name)
    except KeyError:
        return []
    text = raw.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def parse_feed(zip_bytes):
    """Index trips that stop at both Chatham and New York Penn Station."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        stops = _rows(archive, "stops.txt")
        stop_times = _rows(archive, "stop_times.txt")
        trips = _rows(archive, "trips.txt")
        calendar = _rows(archive, "calendar.txt")
        exceptions = _rows(archive, "calendar_dates.txt")

    ids_for = {CHATHAM: set(), NY_PENN: set()}
    for stop in stops:
        name = (stop.get("stop_name") or "").strip()
        if name in ids_for:
            ids_for[name].add(stop["stop_id"])
    if not ids_for[CHATHAM] or not ids_for[NY_PENN]:
        raise ScheduleError("The timetable has no Chatham or New York Penn Station stop.")

    wanted = ids_for[CHATHAM] | ids_for[NY_PENN]
    by_trip = {}
    for row in stop_times:
        if row["stop_id"] not in wanted:
            continue
        by_trip.setdefault(row["trip_id"], []).append(row)

    indexed = []
    for trip in trips:
        stops_here = by_trip.get(trip["trip_id"])
        if not stops_here:
            continue
        chatham = next((row for row in stops_here if row["stop_id"] in ids_for[CHATHAM]), None)
        ny = next((row for row in stops_here if row["stop_id"] in ids_for[NY_PENN]), None)
        if chatham is None or ny is None:
            continue
        indexed.append(
            {
                "service_id": trip["service_id"],
                "train": (trip.get("block_id") or "").strip(),
                "chatham_seq": int(chatham["stop_sequence"]),
                "chatham_dep": chatham["departure_time"],
                "chatham_arr": chatham["arrival_time"],
                "ny_seq": int(ny["stop_sequence"]),
                "ny_dep": ny["departure_time"],
                "ny_arr": ny["arrival_time"],
            }
        )

    return {"calendar": calendar, "exceptions": exceptions, "trips": indexed}


def _window_row(train, depart, arrive):
    return {
        "train": train,
        "depart": format_gtfs_time(depart),
        "arrive": format_gtfs_time(arrive),
        "depart_minutes": minutes_of(depart),
    }


def trains_for(feed, on_date):
    """Morning Chatham → New York, and evening New York → Chatham, inclusive."""
    running = services_on(feed["calendar"], feed["exceptions"], on_date)
    morning = []
    evening = []
    for trip in feed["trips"]:
        if trip["service_id"] not in running:
            continue
        if trip["chatham_seq"] < trip["ny_seq"]:
            depart_at = minutes_of(trip["chatham_dep"])
            if MORNING_START <= depart_at <= MORNING_END:
                morning.append(_window_row(trip["train"], trip["chatham_dep"], trip["ny_arr"]))
        elif trip["ny_seq"] < trip["chatham_seq"]:
            depart_at = minutes_of(trip["ny_dep"])
            if EVENING_START <= depart_at <= EVENING_END:
                evening.append(_window_row(trip["train"], trip["ny_dep"], trip["chatham_arr"]))
    morning.sort(key=lambda row: (row["depart_minutes"], row["train"]))
    evening.sort(key=lambda row: (row["depart_minutes"], row["train"]))
    return {"morning": morning, "evening": evening}


def mark_departed(trains, now):
    """Copy rows and flag any departure earlier than now. now is Eastern."""
    current = now.hour * 60 + now.minute
    marked = []
    for train in trains:
        row = dict(train)
        row["departed"] = train["depart_minutes"] < current
        marked.append(row)
    return marked


def download_feed():
    try:
        response = requests.get(
            FEED_URL,
            headers={"User-Agent": "Mozilla/5.0 (compatible; gmich-njt/1.0)"},
            timeout=30,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ScheduleError("The NJ Transit timetable could not be downloaded.") from exc
    if not response.content:
        raise ScheduleError("The NJ Transit timetable download was empty.")
    return response.content


def get_feed():
    """One parsed timetable per process. Later requests reuse it."""
    global _feed
    with _lock:
        if _feed is None:
            _feed = parse_feed(download_feed())
        return _feed


def clear_feed():
    global _feed
    with _lock:
        _feed = None


def commute_day(on_date=None, now=None):
    when = now or datetime.now(EASTERN)
    if on_date is None:
        on_date = when.date() if isinstance(when, datetime) else when
    if not isinstance(on_date, date):
        on_date = when.date()
    day = trains_for(get_feed(), on_date)
    day["morning"] = mark_departed(day["morning"], when)
    day["evening"] = mark_departed(day["evening"], when)
    return day
