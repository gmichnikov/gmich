"""Queries for JBL league, team, and town pages."""

from datetime import timedelta

from app.projects.jbl.constants import DIVISION_TO_LEAGUE, LEAGUES, eastern_now_naive
from app.projects.jbl.home import group_games_by_time, gym_label
from app.projects.jbl.models import JblGame, JblStanding
from app.projects.jbl.places import (
    division_slug,
    division_sort_key,
    gym_slug,
    strip_division,
    team_slug,
    town_for_team,
    town_slug,
)
from app.projects.jbl.ratings import ELO_START, division_ratings


def _real_games():
    return JblGame.query.filter_by(is_placeholder=False)


def standings_for_league(league):
    rows = JblStanding.query.filter_by(league=league).all()
    return sorted(rows, key=lambda row: (-row.points, -row.wins, row.team))


def standings_for_division(division):
    league = DIVISION_TO_LEAGUE.get(division)
    if league is None:
        return []
    rows = [
        row
        for row in standings_for_league(league)
        if row.team.endswith(f" {division}")
    ]
    return attach_division_ratings(rows, games_for_division(division))


def attach_division_ratings(rows, games):
    ratings = division_ratings(games)
    for row in rows:
        rating = ratings.get(row.team, {})
        row.srs = rating.get("srs")
        row.elo = rating.get("elo", ELO_START)
    return rows


def standing_for_team(team):
    return JblStanding.query.filter_by(team=team).first()


def format_record(wins, losses, ties=0):
    if ties:
        return f"{wins}-{losses}-{ties}"
    return f"{wins}-{losses}"


def current_record_map():
    return {
        row.team: format_record(row.wins, row.losses, row.ties)
        for row in JblStanding.query.all()
    }


def attach_current_records(games, records=None):
    records = current_record_map() if records is None else records
    for game in games:
        game.away_record = records.get(game.away_team)
        game.home_record = records.get(game.home_team)
    return games


def records_after_played_games(games):
    tallies = {}
    snapshots = {}
    played = [game for game in games if game.is_played]
    played.sort(key=lambda game: (game.starts_at, game.id or 0))
    for game in played:
        for team in (game.home_team, game.away_team):
            tallies.setdefault(team, [0, 0, 0])
        if game.home_score > game.away_score:
            tallies[game.home_team][0] += 1
            tallies[game.away_team][1] += 1
        elif game.away_score > game.home_score:
            tallies[game.away_team][0] += 1
            tallies[game.home_team][1] += 1
        else:
            tallies[game.home_team][2] += 1
            tallies[game.away_team][2] += 1
        snapshots[game.id] = {
            game.away_team: format_record(*tallies[game.away_team]),
            game.home_team: format_record(*tallies[game.home_team]),
        }
    return snapshots


def attach_records_after_games(result_games, history_games):
    snapshots = records_after_played_games(history_games)
    for game in result_games:
        snapshot = snapshots.get(game.id, {})
        game.away_record = snapshot.get(game.away_team)
        game.home_record = snapshot.get(game.home_team)
    return result_games


def attach_split_records(split, history_games):
    records = current_record_map()
    attach_current_records(split["upcoming"], records)
    attach_current_records(split["unscored"], records)
    attach_records_after_games(split["results"], history_games)
    return split


def games_for_league(league):
    return (
        _real_games()
        .filter_by(league=league)
        .order_by(JblGame.starts_at.asc(), JblGame.division.asc(), JblGame.home_team.asc())
        .all()
    )


def games_for_division(division):
    return (
        _real_games()
        .filter_by(division=division)
        .order_by(JblGame.starts_at.asc(), JblGame.home_team.asc())
        .all()
    )


def games_for_team(team):
    return (
        _real_games()
        .filter((JblGame.home_team == team) | (JblGame.away_team == team))
        .order_by(JblGame.starts_at.asc())
        .all()
    )


def games_for_gym(location):
    return (
        _real_games()
        .filter_by(location=location)
        .order_by(JblGame.starts_at.asc(), JblGame.division.asc(), JblGame.home_team.asc())
        .all()
    )


def gym_slug_map():
    locations = {
        row[0]
        for row in _real_games().with_entities(JblGame.location).distinct()
        if row[0]
    }
    return {gym_slug(location): location for location in locations}


def group_games_by_day(games, newest_first=False):
    days = []
    by_day = {}
    ordered = sorted(games, key=lambda game: game.starts_at, reverse=newest_first)
    for game in ordered:
        day = game.starts_at.date()
        if day not in by_day:
            days.append(day)
            by_day[day] = []
        by_day[day].append(game)
    sections = []
    for day in days:
        day_games = sorted(
            by_day[day],
            key=lambda game: (game.starts_at, game.division, game.home_team),
            reverse=newest_first,
        )
        sections.append({"day": day, "slots": group_games_by_time(day_games)})
    return sections


def split_games(games, now=None):
    current = eastern_now_naive(now)
    upcoming = [game for game in games if game.starts_at >= current]
    results = [game for game in games if game.is_played]
    unscored = [
        game
        for game in games
        if game.starts_at < current and not game.is_played
    ]
    unscored.sort(key=lambda game: game.starts_at, reverse=True)
    return {
        "upcoming": upcoming,
        "upcoming_days": group_games_by_day(upcoming),
        "results": results,
        "result_days": group_games_by_day(results, newest_first=True),
        "unscored": unscored,
    }


def league_divisions(league):
    for item in LEAGUES:
        if item["name"] == league:
            return item["divisions"]
    return []


def division_standings(league):
    divisions = league_divisions(league)
    if len(divisions) < 2:
        return []
    rows = standings_for_league(league)
    grouped = []
    for division in divisions:
        grouped.append(
            {
                "division": division,
                "rows": [row for row in rows if row.team.endswith(f" {division}")],
            }
        )
    return grouped


def all_towns():
    towns = {town_for_team(row.team) for row in JblStanding.query.all()}
    return sorted(towns)


def teams_for_town(town):
    rows = [
        row
        for row in JblStanding.query.all()
        if town_for_team(row.team) == town
    ]
    return sorted(
        rows,
        key=lambda row: (division_sort_key(strip_division(row.team)[1]), row.team),
    )


def next_game_for_team(team, now=None):
    current = eastern_now_naive(now)
    return (
        _real_games()
        .filter(
            ((JblGame.home_team == team) | (JblGame.away_team == team)),
            JblGame.starts_at >= current,
        )
        .order_by(JblGame.starts_at.asc())
        .first()
    )


def last_game_for_team(team):
    return (
        _real_games()
        .filter(
            ((JblGame.home_team == team) | (JblGame.away_team == team)),
            JblGame.is_played.is_(True),
        )
        .order_by(JblGame.starts_at.desc())
        .first()
    )


def ordinal(place):
    if place is None:
        return None
    if 10 <= place % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(place % 10, "th")
    return f"{place}{suffix}"


def division_place(team, division):
    rows = standings_for_division(division) if division else []
    for index, row in enumerate(rows, start=1):
        if row.team == team:
            return index, len(rows)
    return None, len(rows)


def town_cards(town, now=None):
    cards = []
    for row in teams_for_town(town):
        _base, division = strip_division(row.team)
        place, field_size = division_place(row.team, division)
        cards.append(
            {
                "standing": row,
                "division": division,
                "place": place,
                "place_label": ordinal(place),
                "field_size": field_size,
                "next_game": next_game_for_team(row.team, now=now),
                "last_game": last_game_for_team(row.team),
            }
        )
    return cards


def town_slug_map():
    return {town_slug(town): town for town in all_towns()}


def gyms_for_town(town):
    teams = {row.team for row in teams_for_town(town)}
    if not teams:
        return []
    locations = {
        game.location
        for game in _real_games().filter(JblGame.home_team.in_(teams))
        if game.location
    }
    return sorted(locations)


def towns_for_gym(location):
    known = set(all_towns())
    towns = {
        town_for_team(game.home_team)
        for game in games_for_gym(location)
        if town_for_team(game.home_team) in known
    }
    return sorted(towns)


def upcoming_games_for_town(town, now=None, days=14):
    current = eastern_now_naive(now)
    teams = {row.team for row in teams_for_town(town)}
    if not teams:
        return []
    games = (
        _real_games()
        .filter(JblGame.starts_at >= current)
        .order_by(JblGame.starts_at.asc(), JblGame.division.asc(), JblGame.home_team.asc())
        .all()
    )
    town_games = [
        game
        for game in games
        if game.home_team in teams or game.away_team in teams
    ]
    if not town_games:
        return []
    window_end = current + timedelta(days=days)
    upcoming = [game for game in town_games if game.starts_at < window_end]
    if not upcoming:
        first_day = town_games[0].starts_at.date()
        upcoming = [game for game in town_games if game.starts_at.date() == first_day]
    return [
        {
            "game": game,
            "home_in_town": town_for_team(game.home_team) == town,
        }
        for game in upcoming
    ]


def favorite_game_index(now=None):
    current = eastern_now_naive(now)
    last_by_team = {}
    next_by_team = {}
    games = _real_games().order_by(JblGame.starts_at.asc()).all()
    records = current_record_map()
    snapshots = records_after_played_games(games)
    for game in games:
        for team in (game.home_team, game.away_team):
            if game.is_played:
                last_by_team[team] = game
            if game.starts_at >= current and team not in next_by_team:
                next_by_team[team] = game
    index = {}
    for row in JblStanding.query.all():
        last_game = last_by_team.get(row.team)
        next_game = next_by_team.get(row.team)
        if last_game:
            snapshot = snapshots.get(last_game.id, {})
            last_game.away_record = snapshot.get(last_game.away_team)
            last_game.home_record = snapshot.get(last_game.home_team)
        if next_game:
            next_game.away_record = records.get(next_game.away_team)
            next_game.home_record = records.get(next_game.home_team)
        index[team_slug(row.team)] = {
            "name": row.team,
            "last": _game_payload(last_game) if last_game else None,
            "next": _game_payload(next_game) if next_game else None,
        }
    return index


def _game_payload(game):
    return {
        "id": game.id,
        "division": game.division,
        "division_slug": division_slug(game.division),
        "when": game.starts_at.strftime("%a %b %-d · %-I:%M %p"),
        "home_team": game.home_team,
        "away_team": game.away_team,
        "home_slug": team_slug(game.home_team),
        "away_slug": team_slug(game.away_team),
        "home_score": game.home_score,
        "away_score": game.away_score,
        "home_record": getattr(game, "home_record", None),
        "away_record": getattr(game, "away_record", None),
        "played": bool(game.is_played),
        "gym": gym_label(game),
        "location": game.location,
        "sub_site": game.sub_site,
        "gym_slug": gym_slug(game.location) if game.location else None,
        "starts_at": game.starts_at.isoformat(),
    }
