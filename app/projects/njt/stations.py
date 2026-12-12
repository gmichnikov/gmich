"""Home station: Chatham unless the request names another stop."""

import re

DEFAULT_STATION = "CHATHAM"

# NJ Transit RailData appendix: station name to the two-letter live code.
_OFFICIAL = {
    "Aberdeen-Matawan": "AM",
    "Absecon": "AB",
    "Allendale": "AZ",
    "Allenhurst": "AH",
    "Anderson Street": "AS",
    "Annandale": "AN",
    "Asbury Park": "AP",
    "Atco": "AO",
    "Atlantic City Rail Terminal": "AC",
    "Avenel": "AV",
    "BWI Thurgood Marshall Airport": "BA",
    "Baltimore Station": "BL",
    "Basking Ridge": "BI",
    "Bay Head": "BH",
    "Bay Street": "MC",
    "Belmar": "BS",
    "Berkeley Heights": "BY",
    "Bernardsville": "BV",
    "Bloomfield": "BM",
    "Boonton": "BN",
    "Bound Brook": "BK",
    "Bradley Beach": "BB",
    "Brick Church": "BU",
    "Bridgewater": "BW",
    "Broadway Fair Lawn": "BF",
    "Campbell Hall": "CB",
    "Chatham": "CM",
    "Cherry Hill": "CY",
    "Clifton": "IF",
    "Convent Station": "CN",
    "Cranford": "XC",
    "Delawanna": "DL",
    "Denville": "DV",
    "Dover": "DO",
    "Dunellen": "DN",
    "East Orange": "EO",
    "Edison": "ED",
    "Egg Harbor City": "EH",
    "Elberon": "EL",
    "Elizabeth": "EZ",
    "Emerson": "EN",
    "Essex Street": "EX",
    "Fanwood": "FW",
    "Far Hills": "FH",
    "Finderne": "FE",
    "Garfield": "GD",
    "Garwood": "GW",
    "Gillette": "GI",
    "Gladstone": "GL",
    "Glen Ridge": "GG",
    "Glen Rock Boro Hall": "GK",
    "Glen Rock Main Line": "RS",
    "Great Notch": "GA",
    "Hackettstown": "HQ",
    "Hamilton": "HL",
    "Hammonton": "HN",
    "Harriman": "RM",
    "Hawthorne": "HW",
    "Hazlet": "HZ",
    "High Bridge": "HG",
    "Highland Avenue": "HI",
    "Hillsdale": "HD",
    "Hoboken": "HB",
    "Hohokus": "UF",
    "Jersey Avenue": "JA",
    "Kingsland": "KG",
    "Lake Hopatcong": "HP",
    "Lebanon": "ON",
    "Lincoln Park": "LP",
    "Linden": "LI",
    "Lindenwold": "LW",
    "Little Falls": "FA",
    "Little Silver": "LS",
    "Long Branch": "LB",
    "Lyndhurst": "LN",
    "Lyons": "LY",
    "Madison": "MA",
    "Mahwah": "MZ",
    "Manasquan": "SQ",
    "Maplewood": "MW",
    "Meadowlands": "XU",
    "Metropark": "MP",
    "Metuchen": "MU",
    "Middletown NJ": "MI",
    "Middletown NY": "MD",
    "Millburn": "MB",
    "Millington": "GO",
    "Monmouth Park": "MK",
    "Montclair Heights": "HS",
    "Montclair State U": "UV",
    "Montvale": "ZM",
    "Morris Plains": "MX",
    "Morristown": "MR",
    "Mount Arlington": "HV",
    "Mount Olive": "OL",
    "Mount Tabor": "TB",
    "Mountain Avenue": "MS",
    "Mountain Lakes": "ML",
    "Mountain Station": "MT",
    "Mountain View": "MV",
    "Murray Hill": "MH",
    "Nanuet": "NN",
    "Netcong": "NT",
    "Netherwood": "NE",
    "New Bridge Landing": "NH",
    "New Brunswick": "NB",
    "New Carrollton Station": "NC",
    "New Providence": "NV",
    "New York Penn Station": "NY",
    "Newark Airport": "NA",
    "Newark Broad Street": "ND",
    "Newark Penn Station": "NP",
    "North Branch": "OR",
    "North Elizabeth": "NZ",
    "North Philadelphia": "NF",
    "Oradell": "OD",
    "Orange": "OG",
    "Otisville": "OS",
    "Park Ridge": "PV",
    "Passaic": "PS",
    "Paterson": "RN",
    "Peapack": "PC",
    "Pearl River": "PQ",
    "Pennsauken": "PN",
    "Perth Amboy": "PE",
    "Philadelphia": "PH",
    "Plainfield": "PF",
    "Plauderville": "PL",
    "Point Pleasant Beach": "PP",
    "Port Jervis": "PO",
    "Princeton": "PR",
    "Princeton Junction": "PJ",
    "Radburn Fair Lawn": "FZ",
    "Rahway": "RH",
    "Ramsey Main St": "RY",
    "Ramsey Route 17": "17",
    "Raritan": "RA",
    "Red Bank": "RB",
    "Ridgewood": "RW",
    "River Edge": "RG",
    "Roselle Park": "RL",
    "Rutherford": "RF",
    "Salisbury Mills-Cornwall": "CW",
    "Secaucus Concourse": "SC",
    "Secaucus Lower Lvl": "TS",
    "Secaucus Upper Lvl": "SE",
    "Short Hills": "RT",
    "Sloatsburg": "XG",
    "Somerville": "SM",
    "South Amboy": "CH",
    "South Orange": "SO",
    "Spring Lake": "LA",
    "Spring Valley": "SV",
    "Stirling": "SG",
    "Suffern": "SF",
    "Summit": "ST",
    "Teterboro": "TE",
    "Towaco": "TO",
    "Trenton": "TR",
    "Tuxedo": "TC",
    "Union": "US",
    "Upper Montclair": "UM",
    "Waldwick": "WK",
    "Walnut Street": "WA",
    "Washington Station": "WS",
    "Watchung Avenue": "WG",
    "Watsessing Avenue": "WT",
    "Wayne-Route 23": "23",
    "Wesmont": "WM",
    "Westfield": "WF",
    "Westwood": "WW",
    "White House": "WH",
    "Wilmington Station": "WI",
    "Wood Ridge": "WR",
    "Woodbridge": "WB",
    "Woodcliff Lake": "WL",
}

# Timetable names that do not normalize onto the appendix name.
_ALIASES = {
    "ATLANTIC CITY": "AC",
    "BROADWAY": "BF",
    "JERSEY AVE.": "JA",
    "MSU": "UV",
    "NEWARK BROAD ST": "ND",
    "POINT PLEASANT": "PP",
    "PRINCETON JCT.": "PJ",
    "RADBURN": "FZ",
    "RAMSEY": "RY",
}

_KEEP_UPPER = {"NJ", "NY", "MSU"}


def _norm(name):
    text = (name or "").upper().replace("&", " AND ")
    for char in "-/.,[]()":
        text = text.replace(char, " ")
    text = re.sub(r"[^A-Z0-9 ]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    suffixes = (
        " LIGHT RAIL STATION",
        " LIGHT RAIL STA",
        " RAILROAD STATION",
        " RAIL STATION",
        " TRANSIT CENTER",
        " STATION",
        " RR",
    )
    changed = True
    while changed:
        changed = False
        for suffix in suffixes:
            if text.endswith(suffix):
                text = text[: -len(suffix)].strip()
                changed = True
                break
    return text.replace(" LVL", " LEVEL")


_BY_NORM = {_norm(name): code for name, code in _OFFICIAL.items()}


def station_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def _cap_piece(piece):
    if piece in "-/":
        return piece
    if piece.startswith("[") and piece.endswith("]") and piece[1:-1].isalpha():
        return "[" + piece[1:-1].upper() + "]"
    bare = piece.strip(".")
    if bare in _KEEP_UPPER:
        return piece
    if not piece:
        return piece
    return piece[0].upper() + piece[1:].lower()


def station_label(name):
    words = []
    for word in (name or "").split():
        parts = re.split(r"([-/])", word)
        words.append("".join(_cap_piece(part) for part in parts))
    return " ".join(words)


def code_for(gtfs_name):
    """Two-letter live code for a timetable stop, or empty when NJ Transit has none."""
    name = (gtfs_name or "").strip()
    if name in _ALIASES:
        return _ALIASES[name]
    return _BY_NORM.get(_norm(name), "")


def describe(name):
    return {
        "name": name,
        "slug": station_slug(name),
        "label": station_label(name),
        "code": code_for(name),
        "is_default": name == DEFAULT_STATION,
    }


def station_for(raw, feed):
    """Chatham, unless raw is the slug of a stop that reaches New York or Hoboken."""
    key = (raw or "").strip().lower()
    if not key or key == station_slug(DEFAULT_STATION):
        return describe(DEFAULT_STATION)
    by_slug = {}
    if feed:
        for names in (feed.get("homes") or {}).values():
            for name in names:
                by_slug.setdefault(station_slug(name), name)
    return describe(by_slug.get(key, DEFAULT_STATION))
