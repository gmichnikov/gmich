"""Excitement score from margin, period, and clock. 0–100, no league weights."""

from app.projects.watch_now.core.leagues import LEAGUES


def _ordinal(n):
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def format_clock(seconds):
    total = int(round(float(seconds)))
    if total < 0:
        total = 0
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


def _margin_phrase(margin, unit):
    if margin <= 0:
        return "Tied"
    return f"{margin}-{unit} game"


def _period_phrase(league, period):
    label = _ordinal(period)
    if league["period_style"] == "half":
        return f"the {label} half"
    return f"the {label}"


def _reason(league, margin, period, clock_seconds, halftime, overtime, shootout):
    lead = _margin_phrase(margin, league["unit"])
    if halftime:
        return f"{lead} at halftime"
    if shootout:
        return f"{lead}, shootout"
    if overtime:
        if league.get("clock_up"):
            return f"{lead}, extra time"
        extra = period - league["periods"]
        if extra <= 1:
            return f"{lead}, overtime"
        return f"{lead}, {extra}OT"
    if league.get("clock_up"):
        if clock_seconds is None:
            return lead
        minute = int(round(float(clock_seconds) / 60))
        if minute < 0:
            minute = 0
        return f"{lead}, {minute}'"
    where = _period_phrase(league, period if period else 1)
    if clock_seconds is None:
        return f"{lead}, in {where}"
    return f"{lead}, {format_clock(clock_seconds)} left in {where}"


def score_parts(league_key, margin, period, clock_seconds, status_name):
    """
    Return the score and the pieces that produced it.

    excitement = round(100 * closeness * urgency), clamped to 0–100.
    Urgency is the fraction of regulation completed, squared. Overtime is 1.
    Halftime caps urgency at 0.35. Closeness falls from 1 at a tie to 0 at the
    blowout line, which shrinks from early_blowout to late_blowout.
    """
    league = LEAGUES[league_key]
    status_name = status_name or ""
    margin = abs(int(margin))
    period = int(period or 1)
    halftime = "HALFTIME" in status_name
    shootout = "SHOOTOUT" in status_name or (
        league.get("clock_up") and "PENALTY" in status_name
    )
    overtime = shootout or period > league["periods"] or "OVERTIME" in status_name

    if halftime:
        progress = 0.5
        urgency = min(progress ** 2, 0.35)
    elif overtime:
        progress = 1.0
        urgency = 1.0
    elif league.get("clock_up"):
        total = league["periods"] * league["period_seconds"]
        elapsed = 0.0 if clock_seconds is None else max(0.0, float(clock_seconds))
        progress = max(0.0, min(1.0, elapsed / total))
        urgency = progress ** 2
    else:
        period_seconds = league["period_seconds"]
        total = league["periods"] * period_seconds
        if clock_seconds is None:
            clock = 0.0
        else:
            clock = max(0.0, min(float(period_seconds), float(clock_seconds)))
        bounded_period = min(max(period, 1), league["periods"])
        elapsed = (bounded_period - 1) * period_seconds + (period_seconds - clock)
        progress = max(0.0, min(1.0, elapsed / total))
        urgency = progress ** 2

    blowout = league["early_blowout"] + (league["late_blowout"] - league["early_blowout"]) * progress
    if margin <= 0:
        closeness = 1.0
    elif blowout <= 0:
        closeness = 0.0
    else:
        closeness = max(0.0, 1.0 - (margin / blowout))

    excitement = int(round(100 * closeness * urgency))
    excitement = max(0, min(100, excitement))
    reason = _reason(league, margin, period, clock_seconds, halftime, overtime, shootout)
    return {
        "excitement": excitement,
        "reason": reason,
        "closeness": closeness,
        "urgency": urgency,
        "progress": progress,
    }


def score_game(league_key, margin, period, clock_seconds, status_name):
    """Return (excitement, reason). See score_parts for the pieces."""
    parts = score_parts(league_key, margin, period, clock_seconds, status_name)
    return parts["excitement"], parts["reason"]
