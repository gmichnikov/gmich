"""Stat summaries for a tracked game.

New games log layups, paint, mid-range, threes, free throws, and four
turnover types. Older games may still have Close 2, Far 2, Traveling,
Steal, and offensive rebounds. Those stay visible when a game has them.
"""

SHOT_ROWS = (
    ("Layup", ("Layup",)),
    ("Paint", ("Paint",)),
    ("Mid-range", ("Mid-range",)),
    ("Three", ("3", "3-Pointer")),
    ("Free throw", ("Free Throw",)),
)

LEGACY_SHOT_ROWS = (
    ("Close 2", ("Close 2",)),
    ("Far 2", ("Far 2",)),
)

TURNOVER_ROWS = (
    ("Bad pass", ("Bad pass",)),
    ("Travel", ("Travel", "Traveling")),
    ("Stolen", ("Stolen", "Steal")),
)

LIVE_EVENTS = {
    "make": {"Layup", "Paint", "Mid-range", "3", "Free Throw"},
    "miss": {"Layup", "Paint", "Mid-range", "3", "Free Throw"},
    "turnover": {"Bad pass", "Travel", "Stolen", "Other"},
}


def is_live_event(category, subcategory):
    return subcategory in LIVE_EVENTS.get(category, ())


def _shot_counts(events, keys):
    makes = sum(
        1
        for event in events
        if event.event_category == "make" and event.event_subcategory in keys
    )
    misses = sum(
        1
        for event in events
        if event.event_category == "miss" and event.event_subcategory in keys
    )
    return {"makes": makes, "attempts": makes + misses}


def summarize_team(events, team_id):
    """Makes, attempts, and turnovers for one team."""
    mine = [event for event in events if event.team_id == team_id]
    known_shots = {key for _, keys in SHOT_ROWS + LEGACY_SHOT_ROWS for key in keys}

    shots = []
    for label, keys in SHOT_ROWS:
        row = _shot_counts(mine, keys)
        row["label"] = label
        shots.append(row)

    legacy_shots = []
    for label, keys in LEGACY_SHOT_ROWS:
        row = _shot_counts(mine, keys)
        if row["attempts"]:
            row["label"] = label
            legacy_shots.append(row)

    unknown = sorted(
        {
            event.event_subcategory
            for event in mine
            if event.event_category in ("make", "miss")
            and event.event_subcategory not in known_shots
        }
    )
    for subcategory in unknown:
        row = _shot_counts(mine, (subcategory,))
        if row["attempts"]:
            row["label"] = subcategory
            legacy_shots.append(row)

    known_turnovers = {key for _, keys in TURNOVER_ROWS for key in keys}
    turnovers = []
    for label, keys in TURNOVER_ROWS:
        count = sum(
            1
            for event in mine
            if event.event_category == "turnover" and event.event_subcategory in keys
        )
        turnovers.append({"label": label, "count": count})
    other = sum(
        1
        for event in mine
        if event.event_category == "turnover"
        and event.event_subcategory not in known_turnovers
    )
    turnovers.append({"label": "Other", "count": other})

    rebounds = sum(1 for event in mine if event.event_category == "rebound")
    return {
        "shots": shots,
        "legacy_shots": legacy_shots,
        "turnovers": turnovers,
        "rebounds": rebounds,
    }


def summary_has_events(summary):
    if summary["rebounds"]:
        return True
    if any(row["attempts"] for row in summary["shots"]):
        return True
    if summary["legacy_shots"]:
        return True
    if any(row["count"] for row in summary["turnovers"]):
        return True
    return False
