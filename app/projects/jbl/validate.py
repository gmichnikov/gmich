"""Check parsed JBL results against official standings."""

from collections import defaultdict


def compute_records(games):
    records = defaultdict(lambda: [0, 0, 0, 0, 0])
    for game in games:
        if not game.get("is_played"):
            continue
        home = game["home_team"]
        away = game["away_team"]
        home_score = game["home_score"]
        away_score = game["away_score"]
        records[home][3] += home_score
        records[home][4] += away_score
        records[away][3] += away_score
        records[away][4] += home_score
        if home_score > away_score:
            records[home][0] += 1
            records[away][1] += 1
        elif away_score > home_score:
            records[away][0] += 1
            records[home][1] += 1
        else:
            records[home][2] += 1
            records[away][2] += 1
    return {team: tuple(values) for team, values in records.items()}


def standings_mismatches(games, standings_rows):
    official = {
        row["team"]: (
            row["wins"],
            row["losses"],
            row["ties"],
            row["points_for"],
            row["points_against"],
        )
        for row in standings_rows
    }
    computed = compute_records(games)
    mismatches = []
    for team in sorted(set(official) | set(computed)):
        if official.get(team) != computed.get(team, (0, 0, 0, 0, 0)):
            mismatches.append(team)
    return mismatches
