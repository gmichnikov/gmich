"""Season-window helpers for Chatham HS teams."""

from datetime import date


def in_season(team, today=None):
    """Return True when today falls in the team's season window.

    Windows may wrap the calendar year, such as December 1 through March 15.
    """
    today = today or date.today()
    start = (team.season_start_month, team.season_start_day)
    end = (team.season_end_month, team.season_end_day)
    current = (today.month, today.day)
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def season_label(team):
    return (
        f"{team.season_start_month:02d}-{team.season_start_day:02d}"
        f" to {team.season_end_month:02d}-{team.season_end_day:02d}"
    )
