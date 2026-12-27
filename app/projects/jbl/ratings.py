"""Division SRS and Elo ratings from stored JBL games."""

from collections import defaultdict

ELO_START = 1500
ELO_K = 32
SRS_ITERATIONS = 25


def _played_games(games):
    return [game for game in games if game.is_played]


def elo_ratings(games):
    ratings = {}
    played = sorted(_played_games(games), key=lambda game: (game.starts_at, game.id or 0))
    for game in played:
        ratings.setdefault(game.home_team, float(ELO_START))
        ratings.setdefault(game.away_team, float(ELO_START))
        home = ratings[game.home_team]
        away = ratings[game.away_team]
        expected_home = 1 / (1 + 10 ** ((away - home) / 400))
        expected_away = 1 - expected_home
        if game.home_score > game.away_score:
            score_home, score_away = 1.0, 0.0
        elif game.away_score > game.home_score:
            score_home, score_away = 0.0, 1.0
        else:
            score_home, score_away = 0.5, 0.5
        ratings[game.home_team] = home + ELO_K * (score_home - expected_home)
        ratings[game.away_team] = away + ELO_K * (score_away - expected_away)
    return {team: int(round(rating)) for team, rating in ratings.items()}


def srs_ratings(games):
    margins = defaultdict(list)
    opponents = defaultdict(list)
    for game in _played_games(games):
        margins[game.home_team].append(game.home_score - game.away_score)
        margins[game.away_team].append(game.away_score - game.home_score)
        opponents[game.home_team].append(game.away_team)
        opponents[game.away_team].append(game.home_team)
    teams = list(margins)
    if not teams:
        return {}
    mov = {team: sum(margins[team]) / len(margins[team]) for team in teams}
    srs = dict(mov)
    for _ in range(SRS_ITERATIONS):
        nxt = {}
        for team in teams:
            sos = sum(srs[opponent] for opponent in opponents[team]) / len(opponents[team])
            nxt[team] = mov[team] + sos
        mean = sum(nxt.values()) / len(nxt)
        srs = {team: nxt[team] - mean for team in teams}
    return srs


def division_ratings(games):
    elo = elo_ratings(games)
    srs = srs_ratings(games)
    teams = set(elo) | set(srs)
    return {
        team: {
            "elo": elo.get(team, ELO_START),
            "srs": srs.get(team),
        }
        for team in teams
    }
