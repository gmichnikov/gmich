"""Today's home station ↔ New York Penn or Hoboken timetable from the public rail GTFS zip."""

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
HOBOKEN = "HOBOKEN"

TERMINALS = {
    "nyp": {
        "id": "nyp",
        "stop_name": NY_PENN,
        "heading": "New York",
        "leave_from": "New York",
        "live_code": "NY",
        "live_name": "New York Penn Station",
        "toggle": "NYP",
    },
    "hoboken": {
        "id": "hoboken",
        "stop_name": HOBOKEN,
        "heading": "Hoboken",
        "leave_from": "Hoboken",
        "live_code": "HB",
        "live_name": "Hoboken",
        "toggle": "Hoboken",
    },
}

MORNING_START = 6 * 60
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


def terminal_for(raw):
    """NYP unless the request explicitly asks for Hoboken."""
    key = (raw or "").strip().lower()
    if key not in TERMINALS:
        key = "nyp"
    return TERMINALS[key]


def ride_minutes(depart, arrive):
    """Minutes from departure to arrival. A smaller arrival clock is the next day."""
    span = minutes_of(arrive) - minutes_of(depart)
    if span < 0:
        span += 24 * 60
    return span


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


def _stop_fields(row):
    return {
        "seq": int(row["stop_sequence"]),
        "dep": row["departure_time"],
        "arr": row["arrival_time"],
    }


def parse_feed(zip_bytes):
    """Index trips that reach New York Penn or Hoboken, with every stop on those trips."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        stops = _rows(archive, "stops.txt")
        stop_times = _rows(archive, "stop_times.txt")
        trips = _rows(archive, "trips.txt")
        calendar = _rows(archive, "calendar.txt")
        exceptions = _rows(archive, "calendar_dates.txt")

    name_for_id = {}
    for stop in stops:
        name = (stop.get("stop_name") or "").strip()
        if name:
            name_for_id[stop["stop_id"]] = name
    missing = [name for name in (CHATHAM, NY_PENN, HOBOKEN) if name not in name_for_id.values()]
    if missing:
        raise ScheduleError("The timetable is missing " + ", ".join(missing) + ".")

    by_trip = {}
    for row in stop_times:
        name = name_for_id.get(row["stop_id"])
        if not name:
            continue
        by_trip.setdefault(row["trip_id"], []).append((name, _stop_fields(row)))

    indexed = []
    homes = {"nyp": set(), "hoboken": set()}
    for trip in trips:
        rows = by_trip.get(trip["trip_id"])
        if not rows:
            continue
        found = {}
        for name, fields in rows:
            previous = found.get(name)
            if previous is None or fields["seq"] < previous["seq"]:
                found[name] = fields
        ends = {}
        if NY_PENN in found:
            ends["nyp"] = found[NY_PENN]
        if HOBOKEN in found:
            ends["hoboken"] = found[HOBOKEN]
        if not ends:
            continue
        for key, end in ends.items():
            for name in found:
                if name != TERMINALS[key]["stop_name"]:
                    homes[key].add(name)
        indexed.append(
            {
                "service_id": trip["service_id"],
                "train": (trip.get("block_id") or "").strip(),
                "stops": found,
                "ends": ends,
            }
        )

    return {
        "calendar": calendar,
        "exceptions": exceptions,
        "trips": indexed,
        "homes": {key: sorted(names) for key, names in homes.items()},
    }


def _window_row(train, depart, arrive):
    return {
        "train": train,
        "depart": format_gtfs_time(depart),
        "arrive": format_gtfs_time(arrive),
        "depart_minutes": minutes_of(depart),
        "minutes": ride_minutes(depart, arrive),
    }


def trains_for(feed, on_date, terminal="nyp", home=CHATHAM):
    """Morning home → terminal, and evening terminal → home, inclusive."""
    running = services_on(feed["calendar"], feed["exceptions"], on_date)
    morning = []
    evening = []
    for trip in feed["trips"]:
        if trip["service_id"] not in running:
            continue
        end = trip["ends"].get(terminal)
        origin = trip["stops"].get(home)
        if not end or not origin or origin["seq"] == end["seq"]:
            continue
        if origin["seq"] < end["seq"]:
            depart_at = minutes_of(origin["dep"])
            if MORNING_START <= depart_at <= MORNING_END:
                morning.append(_window_row(trip["train"], origin["dep"], end["arr"]))
        else:
            depart_at = minutes_of(end["dep"])
            if EVENING_START <= depart_at <= EVENING_END:
                evening.append(_window_row(trip["train"], end["dep"], origin["arr"]))
    morning.sort(key=lambda row: (row["depart_minutes"], row["train"]))
    evening.sort(key=lambda row: (row["depart_minutes"], row["train"]))
    return {"morning": morning, "evening": evening}


def station_choices(feed, terminal, current_name=None):
    """Stops that share a train with this terminal. Chatham is always listed."""
    from app.projects.njt.stations import describe

    names = set((feed.get("homes") or {}).get(terminal) or [])
    names.add(CHATHAM)
    if current_name:
        names.add(current_name)
    names.discard(TERMINALS[terminal]["stop_name"])
    return sorted((describe(name) for name in names), key=lambda row: row["label"].lower())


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


def commute_day(on_date=None, now=None, terminal="nyp", home=CHATHAM, feed=None):
    when = now or datetime.now(EASTERN)
    if on_date is None:
        on_date = when.date() if isinstance(when, datetime) else when
    if not isinstance(on_date, date):
        on_date = when.date()
    day = trains_for(feed if feed is not None else get_feed(), on_date, terminal, home)
    day["morning"] = mark_departed(day["morning"], when)
    day["evening"] = mark_departed(day["evening"], when)
    return day
