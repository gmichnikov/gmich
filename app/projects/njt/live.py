"""Live departure board. One shared token, reused until it stops working."""

import fcntl
import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

import requests
from flask import current_app

from app.projects.njt.schedule import EASTERN, TERMINALS

TOKEN_URL = "https://raildata.njtransit.com/api/TrainData/getToken"
SCHEDULE_URL = "https://raildata.njtransit.com/api/TrainData/getTrainSchedule"
VEHICLE_URL = "https://raildata.njtransit.com/api/TrainData/getVehicleData"
STOPS_URL = "https://raildata.njtransit.com/api/TrainData/getTrainStopList"
TOKEN_LIFE = timedelta(hours=12)
VEHICLE_CACHE = timedelta(seconds=30)
TRAIN_ID = re.compile(r"^[A-Z0-9]{1,8}$")

_vehicle_lock = threading.Lock()
_vehicles = {"fetched": None, "by_id": None}

CHATHAM_CODE = "CM"
CHATHAM_NAME = "Chatham"

# 10:00 inclusive through 9:59 PM: homeward. Otherwise toward New York.
LIVE_TO_CHATHAM_START = 10 * 60
LIVE_TO_CHATHAM_END = 22 * 60


class LiveError(Exception):
    """The departure board could not be read."""


def live_direction(now):
    """'to_chatham' from 10:00 AM until 10:00 PM Eastern. Otherwise toward the terminal.

    'to_chatham' means toward the chosen home station. That station defaults to Chatham.
    """
    minutes = now.hour * 60 + now.minute
    if LIVE_TO_CHATHAM_START <= minutes < LIVE_TO_CHATHAM_END:
        return "to_chatham"
    return "to_terminal"


def direction_stations(direction, terminal="nyp", home=None):
    far = TERMINALS[terminal]
    if home:
        home_code = home.get("code") or ""
        home_name = home.get("label") or CHATHAM_NAME
    else:
        home_code = CHATHAM_CODE
        home_name = CHATHAM_NAME
    if direction == "to_chatham":
        return far["live_code"], home_code, far["live_name"], home_name
    return home_code, far["live_code"], home_name, far["live_name"]


def clock_from_api(value):
    if not value:
        return ""
    for fmt in ("%d-%b-%Y %I:%M:%S %p", "%m/%d/%Y %I:%M:%S %p"):
        try:
            parsed = datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
        return parsed.strftime("%-I:%M %p")
    return value.strip()


def late_label(sec_late):
    try:
        seconds = int(str(sec_late).strip())
    except (TypeError, ValueError):
        return ""
    if seconds < 60:
        return ""
    minutes = round(seconds / 60)
    if minutes == 1:
        return "1 min late"
    return f"{minutes} min late"


def _items(payload):
    if isinstance(payload, list):
        items = []
        for entry in payload:
            if isinstance(entry, dict) and "ITEMS" in entry:
                items.extend(entry.get("ITEMS") or [])
            elif isinstance(entry, dict) and entry.get("TRAIN_ID"):
                items.append(entry)
        return items
    if isinstance(payload, dict):
        if payload.get("errorMessage"):
            raise LiveError(str(payload["errorMessage"]))
        return list(payload.get("ITEMS") or [])
    raise LiveError("The departure board returned an unexpected response.")


def _messages(payload):
    blocks = []
    if isinstance(payload, dict):
        blocks.append(payload)
    elif isinstance(payload, list):
        blocks.extend(entry for entry in payload if isinstance(entry, dict))
    texts = []
    for block in blocks:
        for message in block.get("STATIONMSGS") or []:
            text = (message.get("MSG_TEXT") or "").strip()
            if text and text not in texts:
                texts.append(text)
    return texts


def _reaches(item, origin_code, dest_code):
    stops = item.get("STOPS") or []
    codes = [(stop.get("STATION_2CHAR") or "").upper() for stop in stops]
    if dest_code not in codes:
        return False
    if origin_code not in codes:
        return True
    return codes.index(origin_code) < codes.index(dest_code)


def _stop_clock(item, dest_code):
    for stop in item.get("STOPS") or []:
        if (stop.get("STATION_2CHAR") or "").upper() == dest_code:
            return (stop.get("TIME") or stop.get("DEP_TIME") or "").strip()
    return ""


def _api_minutes(value):
    for fmt in ("%d-%b-%Y %I:%M:%S %p", "%m/%d/%Y %I:%M:%S %p"):
        try:
            parsed = datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
        return parsed.hour * 60 + parsed.minute
    raise ValueError(value)


def _ride_minutes(depart_raw, arrive_raw):
    try:
        span = _api_minutes(arrive_raw) - _api_minutes(depart_raw)
    except ValueError:
        return None
    if span < 0:
        span += 24 * 60
    return span


def _row(item, dest_code=None):
    arrive_raw = _stop_clock(item, dest_code) if dest_code else ""
    depart_raw = item.get("SCHED_DEP_DATE") or ""
    minutes = _ride_minutes(depart_raw, arrive_raw) if arrive_raw else None
    return {
        "depart": clock_from_api(depart_raw),
        "arrive": clock_from_api(arrive_raw) if arrive_raw else "",
        "minutes": minutes,
        "train": (item.get("TRAIN_ID") or "").strip(),
        "destination": (item.get("DESTINATION") or "").strip(),
        "track": (item.get("TRACK") or "").strip(),
        "line": (item.get("LINE") or "").strip(),
        "status": (item.get("STATUS") or "").strip(),
        "late": late_label(item.get("SEC_LATE")),
        "note": (item.get("INLINEMSG") or "").strip(),
    }


def board_from_payload(payload, direction, terminal="nyp", home=None):
    origin_code, dest_code, origin_name, dest_name = direction_stations(direction, terminal, home)
    matching = []
    others = []
    for item in _items(payload):
        if _reaches(item, origin_code, dest_code):
            matching.append(_row(item, dest_code))
        else:
            others.append(_row(item))
    return {
        "direction": direction,
        "origin_name": origin_name,
        "dest_name": dest_name,
        "trains": matching,
        "others": others,
        "messages": _messages(payload),
    }


def _post(url, fields):
    try:
        response = requests.post(url, data=fields, timeout=20)
    except requests.RequestException as exc:
        raise LiveError("NJ Transit could not be reached.") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise LiveError("NJ Transit returned an unreadable response.") from exc
    if isinstance(payload, dict) and payload.get("errorMessage") and response.status_code >= 400:
        raise LiveError(str(payload["errorMessage"]))
    return payload


def _token_file():
    try:
        root = Path(current_app.instance_path)
    except RuntimeError:
        root = Path("instance")
    root.mkdir(parents=True, exist_ok=True)
    return root / "njt_token.json"


def _authenticated(payload):
    flag = payload.get("Authenticated")
    return flag is True or str(flag).lower() == "true"


def _read_token(path, now):
    try:
        saved = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    token = (saved.get("token") or "").strip()
    minted = saved.get("minted")
    if not token or not minted:
        return None
    try:
        issued = datetime.fromisoformat(minted)
    except ValueError:
        return None
    if issued.tzinfo is None:
        issued = issued.replace(tzinfo=EASTERN)
    if now - issued >= TOKEN_LIFE:
        return None
    return token


def _write_token(path, token, now):
    path.write_text(json.dumps({"token": token, "minted": now.isoformat()}))
    path.chmod(0o600)


def get_token(now, username, password, path):
    """Reuse a saved token. Mint one only when the file is missing or old."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(".lock")
    with open(lock_path, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        saved = _read_token(path, now)
        if saved:
            return saved
        payload = _post(TOKEN_URL, {"username": username, "password": password})
        if not isinstance(payload, dict) or not _authenticated(payload):
            message = ""
            if isinstance(payload, dict):
                message = payload.get("errorMessage") or ""
            raise LiveError(message or "NJ Transit did not accept the login.")
        token = (payload.get("UserToken") or "").strip()
        if not token:
            raise LiveError("NJ Transit did not return a token.")
        _write_token(path, token, now)
        return token


def train_key(value):
    """Same train even when the timetable pads 626 as 0626. Letter prefixes stay."""
    text = (value or "").strip().upper()
    if text.isdigit():
        text = text.lstrip("0") or "0"
    return text


def mark_moving(trains, moving_ids):
    """Flag rows whose train number is in the live position feed."""
    for train in trains or []:
        train["live"] = train_key(train.get("train")) in moving_ids


def _coord(value):
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if number == 0:
        return None
    return number


def vehicles_from_payload(payload):
    """Map train ID to the latest position. Trains here moved in the last five minutes."""
    if isinstance(payload, dict) and payload.get("errorMessage"):
        raise LiveError(str(payload["errorMessage"]))
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = payload.get("TRAINS") or payload.get("ITEMS") or []
    else:
        rows = []
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = train_key(row.get("ID") or row.get("TRAIN_ID"))
        if not key:
            continue
        by_id[key] = {
            "train": key,
            "line": (row.get("TRAIN_LINE") or row.get("LINE") or "").strip(),
            "direction": (row.get("DIRECTION") or "").strip(),
            "next_stop": (row.get("NEXT_STOP") or "").strip(),
            "late": late_label(row.get("SEC_LATE")),
            "updated": clock_from_api(row.get("LAST_MODIFIED")),
            "lat": _coord(row.get("LATITUDE") or row.get("GPSLATITUDE")),
            "lon": _coord(row.get("LONGITUDE") or row.get("GPSLONGITUDE")),
        }
    return by_id


def stops_from_payload(payload):
    """One train's stops, in order, with which ones it has already left."""
    if not isinstance(payload, dict):
        raise LiveError("That train is not in the live schedule.")
    if payload.get("errorMessage"):
        raise LiveError(str(payload["errorMessage"]))
    stops = []
    marked_next = False
    for stop in payload.get("STOPS") or []:
        if not isinstance(stop, dict):
            continue
        departed = (stop.get("DEPARTED") or "").strip().upper() == "YES"
        upcoming = not departed and not marked_next
        if upcoming:
            marked_next = True
        stops.append(
            {
                "name": (stop.get("STATIONNAME") or "").strip(),
                "scheduled": clock_from_api(stop.get("DEP_TIME")),
                "estimated": clock_from_api(stop.get("TIME")),
                "departed": departed,
                "upcoming": upcoming,
                "status": (stop.get("STOP_STATUS") or "").strip(),
            }
        )
    return {
        "train": train_key(payload.get("TRAIN_ID")),
        "destination": (payload.get("DESTINATION") or "").strip(),
        "stops": stops,
    }


def drop_token(path):
    try:
        path.unlink()
    except OSError:
        pass


def _credentials(username, password):
    user = username if username is not None else _setting("NJT_USERNAME")
    secret = password if password is not None else _setting("NJT_PASSWORD")
    if not user or not secret:
        raise LiveError("NJ Transit login is not configured.")
    return user, secret


def _authorized_post(url, fields, now, username=None, password=None):
    """POST with the shared token. Mint a new one once if this token is rejected."""
    user, secret = _credentials(username, password)
    path = _token_file()
    token = get_token(now, user, secret, path)

    def once(current):
        posted = dict(fields)
        posted["token"] = current
        return _post(url, posted)

    try:
        payload = once(token)
    except LiveError as exc:
        if "token" not in str(exc).lower():
            raise
        drop_token(path)
        payload = once(get_token(now, user, secret, path))
    if isinstance(payload, dict) and "invalid token" in str(payload.get("errorMessage", "")).lower():
        drop_token(path)
        payload = once(get_token(now, user, secret, path))
    return payload


def vehicle_positions(now=None, username=None, password=None):
    """Trains that have moved in the last five minutes, reused for 30 seconds."""
    when = now or datetime.now(EASTERN)
    if when.tzinfo is None:
        when = when.replace(tzinfo=EASTERN)
    with _vehicle_lock:
        fetched = _vehicles["fetched"]
        cached = _vehicles["by_id"]
        if fetched is not None and cached is not None and when - fetched < VEHICLE_CACHE:
            return cached
    payload = _authorized_post(VEHICLE_URL, {}, when, username, password)
    by_id = vehicles_from_payload(payload)
    with _vehicle_lock:
        _vehicles["fetched"] = when
        _vehicles["by_id"] = by_id
    return by_id


def clear_vehicle_cache():
    with _vehicle_lock:
        _vehicles["fetched"] = None
        _vehicles["by_id"] = None


def train_detail(train_id, now=None, username=None, password=None):
    """Position, if the train is moving, and its live stop list."""
    key = train_key(train_id)
    if not TRAIN_ID.match(key):
        raise LiveError("That train number is not valid.")
    when = now or datetime.now(EASTERN)
    if when.tzinfo is None:
        when = when.replace(tzinfo=EASTERN)
    position = vehicle_positions(when, username, password).get(key)
    schedule = stops_from_payload(
        _authorized_post(STOPS_URL, {"train": key}, when, username, password)
    )
    return {"train": key, "position": position, "schedule": schedule}


def live_board(now=None, username=None, password=None, terminal="nyp", home=None):
    when = now or datetime.now(EASTERN)
    if when.tzinfo is None:
        when = when.replace(tzinfo=EASTERN)
    direction = live_direction(when)
    if terminal not in TERMINALS:
        terminal = "nyp"
    origin_code, dest_code, origin_name, dest_name = direction_stations(direction, terminal, home)
    if not origin_code or not dest_code:
        who = dest_name if not dest_code else origin_name
        raise LiveError(f"Live departures are not available for {who}.")
    payload = _authorized_post(
        SCHEDULE_URL, {"station": origin_code}, when, username, password
    )
    return board_from_payload(payload, direction, terminal, home)


def _setting(name):
    import os

    try:
        value = current_app.config.get(name)
    except RuntimeError:
        value = None
    return (value or os.environ.get(name) or "").strip()
