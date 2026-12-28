"""Parse JBL HTML tables into games and standings."""

import html
import re
from datetime import datetime
from html.parser import HTMLParser

from app.projects.jbl.constants import DIVISION_TO_LEAGUE

TEAM_SCORE_RE = re.compile(r"^(.*?)\s*\((\d+)\)\s*$")
PLACEHOLDER_TEAMS = {"", "tba"}
STANDINGS_HEADER = ["Team", "Wins", "Loss", "Tie", "Points", "PF", "PA"]
PAGE_SNIPPET_LIMIT = 240


class _TableCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self._table = None
        self._row = None
        self._cell = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self._table is None:
                self._table = {"attrs": dict(attrs), "rows": []}
                self._depth = 1
            else:
                self._depth += 1
            return
        if self._table is None or self._depth != 1:
            return
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = html.unescape(re.sub(r"\s+", " ", "".join(self._cell))).strip()
            self._row.append(text)
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            if self._row:
                self._table["rows"].append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self._depth -= 1
            if self._depth == 0:
                self.tables.append(self._table)
                self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_tables(page_html):
    parser = _TableCollector()
    parser.feed(page_html or "")
    parser.close()
    return parser.tables


def page_looks_blocked(page_html):
    text = page_html or ""
    if "window.location.href" in text and "jbl-hoops.com" in text and "<table" not in text.lower():
        return True
    return False


def split_team_score(cell):
    match = TEAM_SCORE_RE.match(cell or "")
    if not match:
        raise ValueError(f"Unexpected team/score cell: {cell!r}")
    return match.group(1).strip(), int(match.group(2))


def _find_table(page_html, header):
    for table in parse_tables(page_html):
        for row in table["rows"]:
            if row[: len(header)] == header:
                return table
    return None


def _export_tables(page_html):
    return [
        table
        for table in parse_tables(page_html)
        if "exportTable" in (table["attrs"].get("class") or "")
    ]


def page_failure_clues(page_html):
    """Short diagnostics for an unusable JBL response."""
    text = page_html or ""
    tables = parse_tables(text)
    export_tables = _export_tables(text)
    clues = [f"page length {len(text)}"]
    if export_tables:
        clues.append(f"export table rows {len(export_tables[0]['rows'])}")
    elif tables:
        clues.append(f"{len(tables)} tables, none with the expected header")
    else:
        clues.append("no tables")
    snippet = re.sub(r"\s+", " ", text).strip()[:PAGE_SNIPPET_LIMIT]
    if snippet:
        clues.append(f"snippet: {snippet}")
    return "; ".join(clues)


def parse_results(page_html):
    """Return result rows. Raises ValueError if the page is unusable."""
    if page_looks_blocked(page_html):
        raise ValueError("JBL blocked the results request")
    table = _find_table(page_html, ["League", "Home Team", "Visiting Team", "Date & Time"])
    if table is None:
        raise ValueError("Results table was missing")

    rows = []
    for cells in table["rows"]:
        if cells[:4] == ["League", "Home Team", "Visiting Team", "Date & Time"]:
            continue
        if len(cells) != 4:
            continue
        home, home_score = split_team_score(cells[1])
        away, away_score = split_team_score(cells[2])
        if not home or not away:
            raise ValueError("Results response had a blank team name")
        starts_at = datetime.strptime(cells[3], "%m-%d-%Y %I:%M %p")
        rows.append(
            {
                "division": cells[0],
                "league": DIVISION_TO_LEAGUE.get(cells[0]),
                "home_team": home,
                "away_team": away,
                "home_score": home_score,
                "away_score": away_score,
                "starts_at": starts_at,
                "is_played": not (home_score == 0 and away_score == 0),
            }
        )
    if not rows:
        raise ValueError("Results table had no games")
    return rows


def parse_schedule(page_html):
    if page_looks_blocked(page_html):
        raise ValueError("JBL blocked the schedule request")
    if "No record Found" in (page_html or ""):
        raise ValueError("Schedule request returned no records")
    table = _find_table(
        page_html,
        [
            "Game Number",
            "Date",
            "Time",
            "League",
            "Home Team",
            "Visiting Team",
            "Location",
            "Sub Site",
        ],
    )
    if table is None:
        raise ValueError("Schedule table was missing")

    rows = []
    for cells in table["rows"]:
        if cells and cells[0] == "Game Number":
            continue
        if len(cells) != 8:
            continue
        try:
            game_number = int(cells[0])
        except ValueError:
            continue
        starts_at = datetime.strptime(f"{cells[1]} {cells[2]}", "%m-%d-%Y %I:%M %p")
        home = cells[4].strip()
        away = cells[5].strip()
        placeholder = (
            game_number < 0
            or home.lower() in PLACEHOLDER_TEAMS
            or away.lower() in PLACEHOLDER_TEAMS
        )
        rows.append(
            {
                "game_number": game_number,
                "starts_at": starts_at,
                "division": cells[3],
                "league": DIVISION_TO_LEAGUE.get(cells[3]),
                "home_team": home,
                "away_team": away,
                "location": cells[6],
                "sub_site": cells[7],
                "is_placeholder": placeholder,
            }
        )
    if not rows:
        raise ValueError("Schedule table had no games")
    return rows


def parse_standings(page_html):
    if page_looks_blocked(page_html):
        raise ValueError("JBL blocked the standings request")
    table = _find_table(page_html, STANDINGS_HEADER)
    if table is None:
        if _export_tables(page_html):
            raise ValueError("Standings table had no teams")
        raise ValueError("Standings table was missing")

    current_league = None
    rows = []
    for cells in table["rows"]:
        if cells == STANDINGS_HEADER:
            continue
        if len(cells) == 1:
            current_league = cells[0]
            continue
        if len(cells) != 7 or not cells[1].isdigit():
            continue
        rows.append(
            {
                "league": current_league,
                "team": cells[0],
                "wins": int(cells[1]),
                "losses": int(cells[2]),
                "ties": int(cells[3]),
                "points": int(cells[4]),
                "points_for": int(cells[5]),
                "points_against": int(cells[6]),
            }
        )
    if not rows:
        raise ValueError("Standings table had no teams")
    return rows


def game_key(starts_at, home_team, away_team):
    return (starts_at, home_team, away_team)
