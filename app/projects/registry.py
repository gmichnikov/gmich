"""
Project Registry - Centralized configuration for all projects in the hub.

To add a new project:
1. Create the project directory and files
2. Register the blueprint in app/__init__.py
3. Add an entry to PROJECTS list below

Project Types:
- 'project': Standalone project that appears on homepage
- 'category': Group of projects that links to a listing page
- 'external': External link that opens in new tab

For projects that belong to a category, add 'parent' field with category ID.

Feature Flags:
Projects can be hidden from the homepage using environment variables.
Format: HIDE_<PROJECT_ID> (e.g., HIDE_BETTER_SIGNUPS=TRUE)
Projects are shown by default. Only "TRUE" (case-insensitive) hides the feature.
"""

import os

PROJECTS = [
    {
        "id": "simple_games",
        "name": "Simple Games",
        "description": "Basic versions of some classic games",
        "url": "/games",
        "auth_required": False,
        "status": "active",
        "type": "category",
        "icon": "🎮",
        "order": 4,
    },
    {
        "id": "mastermind",
        "name": "Mastermind",
        "description": "Crack the 4-color code in 10 guesses",
        "url": "/mastermind",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 301,  # Sub-order within parent
    },
    {
        "id": "simon_says",
        "name": "Simon Says",
        "description": "Color sequence memory game",
        "url": "/simon-says",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 302,
    },
    {
        "id": "tic_tac_toe",
        "name": "Tic-Tac-Toe",
        "description": "In addition to X/O, includes different emoji options",
        "url": "/tic-tac-toe",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 303,
    },
    {
        "id": "connect4",
        "name": "Connect 4",
        "description": "Three in a row? Go for one more. Go for it...",
        "url": "/connect4",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 304,
    },
    {
        "id": "tic_tac_toe_online",
        "name": "Tic-Tac-Toe Online",
        "description": "Play tic-tac-toe with a friend anywhere via a shareable link",
        "url": "/tic-tac-toe-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 501,
    },
    {
        "id": "battleship_online",
        "name": "Battleship Online",
        "description": "Sink your opponent's fleet in a shareable head-to-head room",
        "url": "/battleship-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 502,
    },
    {
        "id": "connect4_online",
        "name": "Connect 4 Online",
        "description": "Play a friend with a link, or play the computer",
        "url": "/connect4-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 503,
    },
    {
        "id": "friend_wordle",
        "name": "Friend Wordle",
        "description": "Pick a secret word for a friend to guess in a shareable room",
        "url": "/friend-wordle-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 504,
    },
    {
        "id": "codenames_online",
        "name": "Codenames",
        "description": "Two phones, four players — in-person Codenames with shareable rooms",
        "url": "/codenames-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 505,
    },
    {
        "id": "mancala_online",
        "name": "Mancala Online",
        "description": "Sow seeds, take extra turns, and outscore your opponent via a shareable link",
        "url": "/mancala-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 506,
    },
    {
        "id": "checkers_online",
        "name": "Checkers",
        "description": "Play a friend with a link, or play the computer",
        "url": "/checkers-online",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "live_multiplayer_games",
        "order": 507,
    },
    {
        "id": "algebra_snake",
        "name": "Algebra Snake",
        "description": "Eat the correct answers",
        "url": "/algebra-snake",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 305,
    },
    {
        "id": "ivy_burrito_feed",
        "name": "Ivy Burrito Feed",
        "description": "Help Ivy eat as many burritos as possible!",
        "url": "/ivy-burrito-feed",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 307,
    },
    {
        "id": "spanish_vocab_invaders",
        "name": "Spanish Vocab Invaders",
        "description": "Shoot the correct translations",
        "url": "/spanish-vocab-invaders",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "simple_games",
        "order": 306,
    },
    {
        "id": "live_multiplayer_games",
        "name": "Live Multiplayer Games",
        "description": "Play classic games with a friend anywhere via a shareable link",
        "url": "/live-multiplayer-games",
        "auth_required": False,
        "status": "active",
        "type": "category",
        "icon": "🌐",
        "order": 5,
    },
    {
        "id": "game_night_tools",
        "name": "Game Night Helpers",
        "description": "Tools for playing board games and card games",
        "url": "/game-night-tools",
        "auth_required": False,
        "status": "active",
        "type": "category",
        "icon": "🎲",
        "order": 6,
    },
    {
        "id": "sorry_cards",
        "name": "Sorry! Cards",
        "description": "Card deck simulator for the Sorry! board game",
        "url": "/sorry-cards",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 601,
    },
    {
        "id": "sushi_go",
        "name": "Sushi Go Scorer",
        "description": "Score tracker for Sushi Go card game",
        "url": "/sushi-go",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 602,
    },
    {
        "id": "yahtzee_scorer",
        "name": "Yahtzee Scorer",
        "description": "Simple scorer for Yahtzee with auto-calculation",
        "url": "/yahtzee",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 603,
    },
    {
        "id": "hourglass_timer",
        "name": "Hourglass Timer",
        "description": "Visual hourglass timer with pause/resume and optional beep",
        "url": "/hourglass-timer",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 604,
    },
    {
        "id": "go_long",
        "name": "Go Long! Scorer",
        "description": "Score and drive tracker for the football dice game",
        "url": "/go-long",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 605,
    },
    {
        "id": "dice_roll",
        "name": "Dice Roll",
        "description": "Roll dice for tabletop and party games",
        "url": "/dice-roll",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 606,
    },
    {
        "id": "mini_golf",
        "name": "Mini Golf Scorer",
        "description": "Simple scorecard for 6 players, 18 holes",
        "url": "/mini-golf",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "parent": "game_night_tools",
        "order": 607,
    },
    {
        "id": "coding_bootcamp",
        "name": "Coding Bootcamp",
        "description": "Things I made while I was at App Academy in 2016",
        "url": "/coding-bootcamp",
        "auth_required": False,
        "status": "active",
        "type": "category",
        "icon": "🎓",
        "order": 7,
    },
    {
        "id": "gm_84_plus",
        "name": "GM-84 Plus",
        "description": "Javascript implementation of a TI-83 Plus - plot equations, zoom, animate, and more",
        "url": "https://gmichnikov.github.io/gm-84-plus/",
        "auth_required": False,
        "status": "active",
        "type": "external",
        "parent": "coding_bootcamp",
        "order": 401,
    },
    {
        "id": "estimate_pi",
        "name": "Estimate Pi",
        "description": "Throw virtual darts at a dartboard to estimate π using Monte Carlo simulation",
        "url": "https://gmichnikov.github.io/estimate-pi/",
        "auth_required": False,
        "status": "active",
        "type": "external",
        "parent": "coding_bootcamp",
        "order": 402,
    },
    {
        "id": "nfl_survivor",
        "name": "NFL Survivor",
        "description": "Annual NFL survivor pool — pick a team each week, don't pick them twice",
        "url": "/nfl-survivor",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 0,
    },
    {
        "id": "nfl_survivor_setup",
        "name": "NFL Survivor Setup and Rules",
        "description": "How to join the pool and how the rules work",
        "url": "/nfl-survivor-setup",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🏈",
        "order": 1,
    },
    {
        "id": "ask_many_llms",
        "name": "Ask Many LLMs",
        "description": "Compare responses from multiple AI models (OpenAI, Anthropic, Google) side-by-side",
        "url": "/ask-many-llms/ask",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 2,
    },
    {
        "id": "chatbot",
        "name": "Greg-Bot",
        "description": "AI-powered chatbot that can answer questions about Greg",
        "url": "/chatbot",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 2,
    },
    {
        "id": "basketball_tracker",
        "name": "Basketball Tracker",
        "description": "Track youth basketball game statistics and events",
        "url": "/basketball-tracker",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 3,
    },
    {
        "id": "baseball_lineup",
        "name": "Baseball Lineup",
        "description": "Youth baseball roster, attendance, and inning-by-inning lineup manager",
        "url": "/baseball-lineup",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "⚾",
        "order": 32,
    },
    {
        "id": "soccer_minutes",
        "name": "Soccer Minutes",
        "description": "Youth soccer roster, formation, substitutions, and minutes by position",
        "url": "/soccer-minutes",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "⚽",
        "order": 33,
    },
    {
        "id": "basketball_minutes",
        "name": "Basketball Minutes",
        "description": "Youth basketball 5x5 playing time, substitutions, and team scoring tracker",
        "url": "/basketball-minutes",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "🏀",
        "order": 34,
    },
    {
        "id": "better_signups",
        "name": "Better Signups",
        "description": "Create and manage signup lists for events and items",
        "url": "/better-signups",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 4,
    },
    {
        "id": "notes",
        "name": "Notes",
        "description": "Take and organize notes",
        "url": "/notes",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 7,
    },
    {
        "id": "adk_agent_demo",
        "name": "ADK Agent Demo",
        "description": "Multi-agent orchestration demo using Google ADK",
        "url": "/adk-agent-demo",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 8,
    },
    {
        "id": "betfake",
        "name": "BetFake",
        "description": "Sports betting with entirely fake money",
        "url": "/betfake",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "order": 9,
    },
    {
        "id": "meals",
        "name": "Meals",
        "description": "Track what everyone in your family eats each day",
        "url": "/meals",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "🍽️",
        "order": 10,
    },
    {
        "id": "football_squares",
        "name": "Football Squares",
        "description": "Grid game based on final score digits for each quarter",
        "url": "/football-squares",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "🏈",
        "order": 11,
    },
    {
        "id": "passport_photo",
        "name": "Passport Photo",
        "description": "Generate and format passport-sized photos",
        "url": "/passport-photo",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "📷",
        "order": 12,
    },
    {
        "id": "sports_schedule_admin",
        "name": "Sports Schedule Admin",
        "description": "Manage and update sports schedules (Admin only)",
        "url": "/sports-schedule-admin",
        "auth_required": True,
        "admin_only": True,
        "status": "active",
        "type": "project",
        "icon": "📅",
        "order": 13,
    },
    {
        "id": "sports_schedules",
        "name": "Sports Schedules",
        "description": "View sports schedules by league, date, and team",
        "url": "/sports-schedules",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🏟️",
        "order": 14,
    },
    {
        "id": "kids_words",
        "name": "Kids Words",
        "description": "Like Wordle, but with word lists for younger kids",
        "url": "/kids-words",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "order": 15,
    },
    {
        "id": "randomizer",
        "name": "Randomizer",
        "description": "Randomly distribute a list of items into groups",
        "url": "/randomizer",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "order": 16,
    },
    {
        "id": "reminders",
        "name": "Reminders",
        "description": "Create and manage reminders",
        "url": "/reminders",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "⏰",
        "order": 17,
    },
    {
        "id": "travel_log",
        "name": "Travel Log",
        "description": "Log your travels",
        "url": "/travel-log",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "✈️",
        "order": 18,
    },
    {
        "id": "been",
        "name": "Where I've Been",
        "description": "A private list of places, including swims and crossings",
        "url": "/been",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "🗺️",
        "order": 36,
    },
    {
        "id": "docs_demo",
        "name": "Docs Demo",
        "description": "A simple demo project — no login, no database",
        "url": "/docs-demo",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "📄",
        "order": 19,
    },
    {
        "id": "mcp",
        "name": "Personal MCP Server",
        "description": "Two AI connectors: a personal bio, and sports schedule search.",
        "url": "/mcp",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🤖",
        "order": 20,
    },
    {
        "id": "watch_now",
        "name": "Watch Now",
        "description": "Live games ranked by how close and how late they are",
        "url": "/watch-now",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "📺",
        "order": 21,
    },
    {
        "id": "sports_scores",
        "name": "Sports Scores",
        "description": "View and track sports scores",
        "url": "/sports-scores",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "⚽",
        "order": 21,
    },
    {
        "id": "helper",
        "name": "Helper",
        "description": "Starter helper project with login and database-backed items",
        "url": "/helper",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "🧰",
        "order": 22,
    },
    {
        "id": "daily_email",
        "name": "Daily Email",
        "description": "Daily digest email — project shell (model TBD)",
        "url": "/daily-email",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "📬",
        "order": 23,
    },
    {
        "id": "kids_ai",
        "name": "Kids AI",
        "description": "A supervised chatbot for kids. Kids sign in here; parents use the dashboard after an admin enables it.",
        "url": "/kids-ai",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🧒",
        "order": 24,
    },
    {
        "id": "camps",
        "name": "Camps",
        "description": "Camp-related tools and listings — public, no login",
        "url": "/camps",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "⛺",
        "order": 25,
    },
    {
        "id": "bowling",
        "name": "Bowling",
        "description": "Bowling score tracker — public, database-backed (schema TBD)",
        "url": "/bowling",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🎳",
        "order": 26,
    },
    {
        "id": "ss_to_cal",
        "name": "SS to Cal",
        "description": "Screenshot to Google Calendar — Android PWA",
        "url": "/ss-to-cal",
        "auth_required": True,
        "status": "active",
        "type": "project",
        "icon": "📆",
        "order": 27,
    },
    {
        "id": "speaker",
        "name": "Speaker",
        "description": "AAC word board — tap words and phrases to speak aloud",
        "url": "/speaker",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🔊",
        "order": 28,
    },
    {
        "id": "japan_recs",
        "name": "Japan Recs",
        "description": "Recommendations for a trip to Japan — public, no login",
        "url": "/japan-recs",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🇯🇵",
        "order": 29,
    },
    {
        "id": "election2026",
        "name": "Election 2026",
        "description": "Senate and governor prices from Kalshi, saved over time",
        "url": "/election-2026",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🗳️",
        "order": 35,
    },
    {
        "id": "njt",
        "name": "NJT",
        "description": "Trains to New York Penn Station or Hoboken",
        "url": "/njt",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🚆",
        "order": 37,
    },
    {
        "id": "jbl",
        "name": "JBL",
        "description": "Youth basketball scores, schedules, and standings",
        "url": "/jbl",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🏀",
        "order": 38,
    },
    {
        "id": "chatham_hs",
        "name": "Chatham HS",
        "description": "Chatham High School varsity schedules",
        "url": "/chatham-hs",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🏫",
        "order": 39,
    },
    {
        "id": "madison_ymca",
        "name": "Madison YMCA",
        "description": "Madison Area YMCA class schedule for the next 14 days",
        "url": "/madison-ymca",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🏊",
        "order": 40,
    },
    {
        "id": "year_2027",
        "name": "2027",
        "description": "How much of 2027 has gone by, hour by hour",
        "url": "/2027",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "📅",
        "order": 41,
    },
    {
        "id": "recipes",
        "name": "Recipes",
        "description": "Kitchen ingredient sheets — public, no login",
        "url": "/recipes",
        "auth_required": False,
        "status": "active",
        "type": "project",
        "icon": "🧁",
        "order": 30,
    },
]


def get_all_projects():
    """
    Get all projects from the registry.

    Returns:
        list: List of all projects sorted by order
    """
    return sorted(PROJECTS, key=lambda x: x["order"])


def get_active_projects():
    """
    Get only active (available) projects.

    Returns:
        list: List of active projects
    """
    return [p for p in get_all_projects() if p["status"] == "active"]


def get_project_by_id(project_id):
    """
    Get a specific project by its ID.

    Args:
        project_id (str): The project ID to look up

    Returns:
        dict: Project data or None if not found
    """
    return next((p for p in PROJECTS if p["id"] == project_id), None)


def is_project_hidden(project_id):
    """
    Check if a project should be hidden via environment variable.

    Feature flag format: HIDE_<PROJECT_ID> (e.g., HIDE_BETTER_SIGNUPS)
    - Projects are shown by default
    - Returns True (hidden) only if env var is set to "TRUE" (case-insensitive)
    - Returns False (shown) if env var is not set or set to any other value

    Args:
        project_id (str): The project ID to check

    Returns:
        bool: True if project should be hidden, False if it should be shown
    """
    env_var_name = f"HIDE_{project_id.upper()}"
    env_value = os.getenv(env_var_name, "").strip().upper()
    return env_value == "TRUE"


def get_projects_by_auth(auth_required=None):
    """
    Get projects filtered by authentication requirement.

    Args:
        auth_required (bool): True for auth-required projects, False for public, None for all

    Returns:
        list: Filtered list of projects
    """
    if auth_required is None:
        return get_all_projects()
    return [p for p in get_all_projects() if p["auth_required"] == auth_required]


def get_homepage_items(is_authenticated, is_admin=False):
    """
    Get items to display on the homepage (projects and categories, but not child projects).
    For use in templates to show what a user can access.

    Args:
        is_authenticated (bool): Whether the user is logged in
        is_admin (bool): Whether the user is an admin

    Returns:
        list: Items with 'available' flag set based on auth status and feature flags
    """
    items = []
    for project in get_all_projects():
        # Skip projects that have a parent (they're shown in category pages)
        if project.get("parent"):
            continue

        # Check feature flag - if hidden, skip this project entirely
        if is_project_hidden(project["id"]):
            continue

        # Skip admin-only projects for non-admins
        if project.get("admin_only") and not is_admin:
            continue

        project_copy = project.copy()
        # Mark as available if active AND (no auth required OR user is authenticated)
        project_copy["available"] = project["status"] == "active" and (
            not project["auth_required"] or is_authenticated
        )
        items.append(project_copy)

    return items


def get_projects_for_user(is_authenticated, is_admin=False):
    """
    Get projects appropriate for a user's authentication status.
    For use in templates to show what projects a user can access.

    Args:
        is_authenticated (bool): Whether the user is logged in
        is_admin (bool): Whether the user is an admin

    Returns:
        list: Projects with 'available' flag set based on auth status
    """
    projects = []
    for project in get_all_projects():
        # Check feature flag - if hidden, skip this project entirely
        if is_project_hidden(project["id"]):
            continue

        # Skip admin-only projects for non-admins
        if project.get("admin_only") and not is_admin:
            continue

        project_copy = project.copy()
        # Mark as available if active AND (no auth required OR user is authenticated)
        project_copy["available"] = project["status"] == "active" and (
            not project["auth_required"] or is_authenticated
        )
        projects.append(project_copy)

    return projects


def get_children_of_category(category_id, is_authenticated=False, is_admin=False):
    """
    Get all child projects belonging to a specific category.

    Args:
        category_id (str): The category ID
        is_authenticated (bool): Whether the user is logged in
        is_admin (bool): Whether the user is an admin

    Returns:
        list: Child projects with 'available' flag set
    """
    children = []
    for project in get_all_projects():
        if project.get("parent") == category_id:
            # Check feature flag - if hidden, skip this project entirely
            if is_project_hidden(project["id"]):
                continue

            # Skip admin-only projects for non-admins
            if project.get("admin_only") and not is_admin:
                continue

            project_copy = project.copy()
            project_copy["available"] = project["status"] == "active" and (
                not project["auth_required"] or is_authenticated
            )
            children.append(project_copy)

    return sorted(children, key=lambda x: x["order"])
