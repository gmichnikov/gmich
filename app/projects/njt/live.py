"""Live departure board. One shared token, reused until it stops working."""

import fcntl
import json
from datetime import datetime, timedelta
from pathlib import Path

import requests
from flask import current_app

from app.projects.njt.schedule import EASTERN, TERMINALS

TOKEN_URL = "https://raildata.njtransit.com/api/TrainData/getToken"
SCHEDULE_URL = "https://raildata.njtransit.com/api/TrainData/getTrainSchedule"
TOKEN_LIFE = timedelta(hours=12)

CHATHAM_CODE = "CM"
CHATHAM_NAME = "Chatham"

# 10:00 inclusive through 9:59 PM: homeward. Otherwise toward New York.
LIVE_TO_CHATHAM_START = 10 * 60
LIVE_TO_CHATHAM_END = 22 * 60


class LiveError(Exception):
    """The departure board could not be read."""


def live_direction(now):
    """'to_chatham' from 10:00 AM until 10:00 PM Eastern. Otherwise toward the terminal."""
    minutes = now.hour * 60 + now.minute
    if LIVE_TO_CHATHAM_START <= minutes < LIVE_TO_CHATHAM_END:
        return "to_chatham"
    return "to_terminal"


def direction_stations(direction, terminal="nyp"):
    far = TERMINALS[terminal]
    if direction == "to_chatham":
        return far["live_code"], CHATHAM_CODE, far["live_name"], CHATHAM_NAME
    return CHATHAM_CODE, far["live_code"], CHATHAM_NAME, far["live_name"]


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


def board_from_payload(payload, direction, terminal="nyp"):
    origin_code, dest_code, origin_name, dest_name = direction_stations(direction, terminal)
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


def drop_token(path):
    try:
        path.unlink()
    except OSError:
        pass


def live_board(now=None, username=None, password=None, terminal="nyp"):
    when = now or datetime.now(EASTERN)
    if when.tzinfo is None:
        when = when.replace(tzinfo=EASTERN)
    user = username if username is not None else _setting("NJT_USERNAME")
    password = password if password is not None else _setting("NJT_PASSWORD")
    if not user or not password:
        raise LiveError("NJ Transit login is not configured.")

    direction = live_direction(when)
    if terminal not in TERMINALS:
        terminal = "nyp"
    origin_code, _dest_code, _origin_name, _dest_name = direction_stations(direction, terminal)
    path = _token_file()
    token = get_token(when, user, password, path)
    try:
        payload = _post(SCHEDULE_URL, {"token": token, "station": origin_code})
    except LiveError as exc:
        if "token" not in str(exc).lower():
            raise
        drop_token(path)
        token = get_token(when, user, password, path)
        payload = _post(SCHEDULE_URL, {"token": token, "station": origin_code})
    if isinstance(payload, dict) and "invalid token" in str(payload.get("errorMessage", "")).lower():
        drop_token(path)
        token = get_token(when, user, password, path)
        payload = _post(SCHEDULE_URL, {"token": token, "station": origin_code})
    return board_from_payload(payload, direction, terminal)


def _setting(name):
    import os

    try:
        value = current_app.config.get(name)
    except RuntimeError:
        value = None
    return (value or os.environ.get(name) or "").strip()
