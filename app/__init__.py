from flask import Flask, render_template
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv
import os
import markdown
import logging

load_dotenv()

db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app():
    # Validate required environment variables
    required_vars = ["DATABASE_URL", "SECRET_KEY", "ADMIN_EMAIL"]
    for var in required_vars:
        if not os.getenv(var):
            raise ValueError(f"Required environment variable {var} is not set")

    app = Flask(__name__)
    app.config.from_object("config")

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    # Watch for credit balances hitting zero, from any project or CLI command
    from app.utils.credit_alerts import init_credit_alerts

    init_credit_alerts(db)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    @login_manager.unauthorized_handler
    def _unauthorized_sports_schedule_api():
        """Return JSON for schedule admin API calls instead of HTML login redirect."""
        from flask import request, jsonify, redirect, url_for

        if request.path.startswith("/sports-schedule-admin/api"):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Sign in required.",
                    }
                ),
                401,
            )
        return redirect(url_for(login_manager.login_view, next=request.url))

    # Configure Google OAuth
    from app.core.auth import oauth

    oauth.init_app(app)

    # Register Google OAuth client
    google_client_id = app.config.get("GOOGLE_CLIENT_ID")
    google_client_secret = app.config.get("GOOGLE_CLIENT_SECRET")

    if google_client_id and google_client_secret:
        oauth.register(
            name="google",
            client_id=google_client_id,
            client_secret=google_client_secret,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )

    # Register blueprints
    from app.routes.main import main_bp
    from app.routes.agent_api import agent_api_bp
    from app.core.auth import auth_bp
    from app.core.admin import admin_bp
    from app.projects.mastermind.routes import mastermind_bp
    from app.projects.simon_says.routes import simon_says_bp
    from app.projects.tic_tac_toe.routes import tic_tac_toe_bp
    from app.projects.connect4.routes import connect4_bp
    from app.projects.algebra_snake.routes import algebra_snake_bp
    from app.projects.ivy_burrito_feed.routes import ivy_burrito_feed_bp
    from app.projects.spanish_vocab_invaders.routes import spanish_vocab_invaders_bp
    from app.projects.sorry_cards.routes import sorry_cards_bp
    from app.projects.sushi_go.routes import sushi_go_bp
    from app.projects.yahtzee_scorer.routes import yahtzee_scorer_bp
    from app.projects.hourglass_timer.routes import hourglass_timer_bp
    from app.projects.go_long.routes import go_long_bp
    from app.projects.dice_roll.routes import dice_roll_bp
    from app.projects.chatbot.routes import chatbot_bp
    from app.projects.ask_many_llms.routes import bp as ask_many_llms_bp
    from app.projects.better_signups.routes import bp as better_signups_bp
    from app.projects.basketball_tracker.routes import basketball_tracker
    from app.projects.notes.routes import notes_bp
    from app.projects.adk_agent_demo.routes import adk_agent_demo_bp
    from app.projects.betfake.routes import betfake_bp
    from app.projects.meals.routes import meals_bp
    from app.projects.football_squares import football_squares_bp
    from app.projects.passport_photo.routes import passport_photo_bp
    from app.projects.sports_schedule_admin.routes import sports_schedule_admin_bp
    from app.projects.sports_schedules.routes import sports_schedules_bp
    from app.projects.kids_words.routes import kids_words_bp
    from app.projects.randomizer.routes import randomizer_bp
    from app.projects.reminders.routes import reminders_bp
    from app.projects.helper.routes import helper_bp
    from app.projects.helper.webhook import helper_webhook_bp
    from app.projects.kids_ai.routes import kids_ai_bp
    from app.projects.daily_email.routes import daily_email_bp
    from app.projects.travel_log.routes import travel_log_bp
    from app.projects.been.routes import been_bp
    from app.projects.docs_demo.routes import docs_demo_bp
    from app.projects.mcp.routes import mcp_bp
    from app.projects.sports_scores.routes import sports_scores_bp
    from app.projects.watch_now.routes import watch_now_bp
    from app.projects.camps.routes import camps_bp
    from app.projects.bowling.routes import bowling_bp
    from app.projects.ss_to_cal.routes import ss_to_cal_bp
    from app.projects.mini_golf.routes import mini_golf_bp
    from app.projects.speaker.routes import speaker_bp
    from app.projects.tic_tac_toe_online.routes import tic_tac_toe_online_bp
    from app.projects.battleship_online.routes import battleship_online_bp
    from app.projects.codenames_online.routes import codenames_online_bp
    from app.projects.connect4_online.routes import connect4_online_bp
    from app.projects.friend_wordle.routes import friend_wordle_bp
    from app.projects.mancala_online.routes import mancala_online_bp
    from app.projects.checkers_online.routes import checkers_online_bp
    from app.projects.japan_recs.routes import japan_recs_bp
    from app.projects.recipes.routes import recipes_bp
    from app.projects.nfl_survivor import nfl_survivor_bp
    from app.projects.nfl_survivor_setup.routes import nfl_survivor_setup_bp
    from app.projects.baseball_lineup.routes import baseball_lineup_bp
    from app.projects.soccer_minutes.routes import soccer_minutes_bp
    from app.projects.basketball_minutes.routes import basketball_minutes_bp
    from app.projects.election2026.routes import election2026_bp
    from app.projects.njt.routes import njt_bp
    from app.projects.jbl.routes import jbl_bp
    from app.projects.chatham_hs.routes import chatham_hs_bp
    from app.projects.madison_ymca.routes import madison_ymca_bp
    from app.projects.year_2027.routes import year_2027_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(agent_api_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(mastermind_bp, url_prefix="/mastermind")
    app.register_blueprint(simon_says_bp, url_prefix="/simon-says")
    app.register_blueprint(tic_tac_toe_bp, url_prefix="/tic-tac-toe")
    app.register_blueprint(connect4_bp, url_prefix="/connect4")
    app.register_blueprint(algebra_snake_bp, url_prefix="/algebra-snake")
    app.register_blueprint(ivy_burrito_feed_bp, url_prefix="/ivy-burrito-feed")
    app.register_blueprint(
        spanish_vocab_invaders_bp, url_prefix="/spanish-vocab-invaders"
    )
    app.register_blueprint(sorry_cards_bp, url_prefix="/sorry-cards")
    app.register_blueprint(sushi_go_bp, url_prefix="/sushi-go")
    app.register_blueprint(yahtzee_scorer_bp, url_prefix="/yahtzee")
    app.register_blueprint(hourglass_timer_bp, url_prefix="/hourglass-timer")
    app.register_blueprint(go_long_bp, url_prefix="/go-long")
    app.register_blueprint(dice_roll_bp, url_prefix="/dice-roll")
    app.register_blueprint(chatbot_bp, url_prefix="/chatbot")
    app.register_blueprint(ask_many_llms_bp)  # Has its own url_prefix defined
    app.register_blueprint(better_signups_bp)  # Has its own url_prefix defined
    app.register_blueprint(basketball_tracker, url_prefix="/basketball-tracker")
    app.register_blueprint(notes_bp)  # Has its own url_prefix defined
    app.register_blueprint(adk_agent_demo_bp)  # Has its own url_prefix defined
    app.register_blueprint(betfake_bp, url_prefix="/betfake")
    app.register_blueprint(meals_bp)  # url_prefix is defined in the blueprint
    app.register_blueprint(football_squares_bp, url_prefix="/football-squares")
    app.register_blueprint(passport_photo_bp, url_prefix="/passport-photo")
    app.register_blueprint(sports_schedule_admin_bp)
    app.register_blueprint(sports_schedules_bp)
    app.register_blueprint(kids_words_bp, url_prefix="/kids-words")
    app.register_blueprint(randomizer_bp, url_prefix="/randomizer")
    app.register_blueprint(reminders_bp)
    app.register_blueprint(helper_bp)
    app.register_blueprint(helper_webhook_bp)
    app.register_blueprint(kids_ai_bp)
    app.register_blueprint(daily_email_bp)
    app.register_blueprint(travel_log_bp)
    app.register_blueprint(been_bp)
    app.register_blueprint(docs_demo_bp, url_prefix="/docs-demo")
    app.register_blueprint(mcp_bp, url_prefix="/mcp")
    app.register_blueprint(sports_scores_bp)
    app.register_blueprint(watch_now_bp)
    app.register_blueprint(camps_bp)
    app.register_blueprint(bowling_bp)
    app.register_blueprint(ss_to_cal_bp)
    app.register_blueprint(mini_golf_bp, url_prefix="/mini-golf")
    app.register_blueprint(speaker_bp, url_prefix="/speaker")
    app.register_blueprint(
        tic_tac_toe_online_bp, url_prefix="/tic-tac-toe-online"
    )
    app.register_blueprint(
        battleship_online_bp, url_prefix="/battleship-online"
    )
    app.register_blueprint(
        codenames_online_bp, url_prefix="/codenames-online"
    )
    app.register_blueprint(
        connect4_online_bp, url_prefix="/connect4-online"
    )
    app.register_blueprint(
        friend_wordle_bp, url_prefix="/friend-wordle-online"
    )
    app.register_blueprint(
        mancala_online_bp, url_prefix="/mancala-online"
    )
    app.register_blueprint(
        checkers_online_bp, url_prefix="/checkers-online"
    )
    app.register_blueprint(japan_recs_bp)
    app.register_blueprint(recipes_bp)
    app.register_blueprint(nfl_survivor_bp, url_prefix="/nfl-survivor")
    app.register_blueprint(nfl_survivor_setup_bp, url_prefix="/nfl-survivor-setup")
    app.register_blueprint(baseball_lineup_bp)
    app.register_blueprint(soccer_minutes_bp)
    app.register_blueprint(basketball_minutes_bp)
    app.register_blueprint(election2026_bp)
    app.register_blueprint(njt_bp)
    app.register_blueprint(jbl_bp)
    app.register_blueprint(chatham_hs_bp)
    app.register_blueprint(madison_ymca_bp)
    app.register_blueprint(year_2027_bp)

    # Import models to ensure they're known to Flask-SQLAlchemy
    from app.models import User, LogEntry
    from app.core.ops_models import OpsError, OpsMemorySample
    from app.projects.chatbot.models import ChatMessage
    from app.projects.ask_many_llms.models import LLMQuestion, LLMResponse
    from app.projects.better_signups.models import (
        SignupList,
        ListEditor,
        FamilyMember,
        Event,
        Item,
        Signup,
        SwapRequest,
        SwapRequestTarget,
        SwapToken,
    )
    from app.projects.basketball_tracker.models import (
        BasketballTeam,
        BasketballGame,
        BasketballEvent,
    )
    from app.projects.notes.models import Note
    from app.projects.betfake.models import (
        BetfakeAccount,
        BetfakeGame,
        BetfakeMarket,
        BetfakeBet,
        BetfakeTransaction,
    )
    from app.projects.football_squares.models import (
        FootballSquaresGrid,
        FootballSquaresParticipant,
        FootballSquaresSquare,
        FootballSquaresQuarter,
    )
    from app.projects.meals.models import (
        MealsFamilyGroup,
        MealsFamilyMember,
        MealsEntry,
    )
    from app.projects.sports_schedules.models import (
        SportsScheduleSavedQuery,
        SportsScheduleScheduledDigest,
        SportsScheduleScheduledDigestQuery,
    )
    from app.projects.reminders.models import Reminder
    from app.projects.helper.models import (
        HelperGroup,
        HelperGroupMember,
        HelperInboundEmail,
        HelperActionLog,
        HelperTask,
    )
    from app.projects.travel_log.models import (
        TlogCollection,
        TlogCollectionMember,
        TlogEntry,
        TlogEntryPhoto,
    )
    from app.projects.been.models import BeenPlace, BeenVisit
    from app.projects.sports_scores.models import ScoresFetchLog, ScoresGame
    from app.projects.watch_now.models import (
        WatchNowFetchLog,
        WatchNowGame,
        WatchNowSnapshot,
        WatchNowSnapshotGame,
    )
    from app.projects.daily_email.models import (
        DailyEmailProfile,
        DailyEmailWeatherLocation,
        DailyEmailStockTicker,
        DailyEmailSportsWatch,
        DailyEmailJobWatch,
        DailyEmailSendLog,
    )
    from app.projects.camps.models import (
        Camp,
        CampSession,
        CampTagCategory,
        CampTag,
    )
    from app.projects.bowling.models import (
        BowlingGame,
        BowlingPlayer,
        BowlingRoll,
    )
    from app.projects.tic_tac_toe_online.models import TicTacToeOnlineRoom
    from app.projects.battleship_online.models import BattleshipOnlineRoom
    from app.projects.codenames_online.models import (
        CodenamesConfusingWord,
        CodenamesOnlineRoom,
    )
    from app.projects.connect4_online.models import Connect4OnlineRoom
    from app.projects.friend_wordle.models import FriendWordleRoom
    from app.projects.mancala_online.models import MancalaOnlineRoom
    from app.projects.checkers_online.models import CheckersOnlineRoom
    from app.projects.nfl_survivor.models import (
        NflSurvivorSeason,
        NflSurvivorParticipant,
        NflSurvivorPick,
        NflSurvivorWeeklyResult,
        NflSurvivorSpread,
        NflSurvivorGame,
        NflSurvivorEmailPref,
        NflSurvivorWeekSetting,
    )
    from app.projects.baseball_lineup.models import (
        BluTeam,
        BluPlayer,
        BluGame,
        BluGameRosterEntry,
        BluLineupCell,
    )
    from app.projects.soccer_minutes.models import (
        ScmTeam,
        ScmPlayer,
        ScmGame,
        ScmGameRosterEntry,
        ScmEvent,
        ScmGoal,
    )
    from app.projects.basketball_minutes.models import (
        BkmTeam,
        BkmPlayer,
        BkmGame,
        BkmGameRosterEntry,
        BkmEvent,
    )
    from app.projects.election2026.models import (
        Election2026Race,
        Election2026Market,
        Election2026Price,
    )
    from app.projects.jbl.models import (
        JblFetchRun,
        JblGame,
        JblLeagueState,
        JblStanding,
    )
    from app.projects.chatham_hs.models import (
        ChathamHsEvent,
        ChathamHsFetchRun,
        ChathamHsTeam,
    )
    from app.projects.madison_ymca.models import (
        MadisonYmcaAllowlist,
        MadisonYmcaDigestSend,
        MadisonYmcaFavorite,
        MadisonYmcaFetchRun,
        MadisonYmcaReminderSend,
        MadisonYmcaSession,
    )
    from app.projects.kids_ai.models import (
        KidsAiParent,
        KidsAiChild,
        KidsAiConsentEvent,
        KidsAiConversation,
        KidsAiMessage,
        KidsAiModerationResult,
        KidsAiLlmCall,
    )
    # Inject PostHog API key into all templates
    @app.context_processor
    def inject_posthog():
        return dict(posthog_api_key=os.environ.get("POSTHOG_API_KEY", ""))

    # Register markdown filter for Ask Many LLMs templates
    @app.template_filter("markdown")
    def markdown_filter(text):
        return markdown.markdown(text, extensions=["fenced_code", "tables"])

    from app.utils.user_time import format_user_local_datetime, format_user_local_date

    @app.template_filter("user_local_datetime")
    def user_local_datetime_filter(dt, fmt=None):
        """Format a UTC naive datetime in the logged-in user's profile timezone."""
        from flask_login import current_user

        user = current_user if getattr(current_user, "is_authenticated", False) else None
        if dt is None:
            return ""
        if fmt is None:
            fmt = "%b %-d, %Y %-I:%M %p %Z"
        return format_user_local_datetime(dt, user, fmt)

    @app.template_filter("user_local_date")
    def user_local_date_filter(value, fmt=None):
        """
        Calendar date: format as-is. Datetime: convert to user's zone, then format date part.
        """
        from flask_login import current_user

        user = current_user if getattr(current_user, "is_authenticated", False) else None
        if fmt is None:
            fmt = "%b %-d, %Y"
        return format_user_local_date(value, user, fmt)

    # User loader for Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # Register CLI commands
    from app.projects.better_signups.commands import (
        init_app as init_better_signups_commands,
    )
    from app.projects.betfake.commands import (
        init_app as init_betfake_commands,
    )
    from app.projects.sports_schedule_admin.commands import (
        init_app as init_sports_admin_commands,
    )
    from app.projects.reminders.commands import (
        init_app as init_reminders_commands,
    )
    from app.projects.sports_schedules.commands import (
        init_app as init_sports_schedules_commands,
    )
    from app.projects.helper.commands import init_app as init_helper_commands
    from app.projects.daily_email.commands import init_app as init_daily_email_commands
    from app.projects.nfl_survivor.commands import init_app as init_nfl_survivor_commands
    from app.projects.kids_ai.commands import init_app as init_kids_ai_commands
    from app.projects.election2026.commands import init_app as init_election2026_commands
    from app.projects.jbl.commands import init_app as init_jbl_commands
    from app.projects.chatham_hs.commands import init_app as init_chatham_hs_commands
    from app.projects.madison_ymca.commands import init_app as init_madison_ymca_commands
    from app.core.commands import init_app as init_credit_commands

    init_credit_commands(app)
    init_better_signups_commands(app)
    init_betfake_commands(app)
    init_sports_admin_commands(app)
    init_reminders_commands(app)
    init_sports_schedules_commands(app)
    init_helper_commands(app)
    init_daily_email_commands(app)
    init_nfl_survivor_commands(app)
    init_kids_ai_commands(app)
    init_election2026_commands(app)
    init_jbl_commands(app)
    init_chatham_hs_commands(app)
    init_madison_ymca_commands(app)

    from app.core.ops_log import init_app as init_ops_log

    init_ops_log(app)

    # App-level 404 handler — catches 404s from any blueprint (travel_log, notes, etc.)
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template("404.html"), 404

    return app
