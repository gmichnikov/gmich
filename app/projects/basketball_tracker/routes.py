"""
Basketball Tracker Routes
"""
from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, jsonify, flash
from flask_login import login_required, current_user
from app import db
from app.projects.basketball_tracker.models import BasketballTeam, BasketballGame, BasketballEvent
from app.projects.basketball_tracker.stats import (
    is_live_event,
    summarize_team,
    summary_has_events,
)
from app.utils.logging import log_project_visit

basketball_tracker = Blueprint('basketball_tracker', __name__,
                               template_folder='templates',
                               static_folder='static',
                               static_url_path='/static')


def _find_team_by_name(user_id, name):
    return BasketballTeam.query.filter(
        BasketballTeam.user_id == user_id,
        db.func.lower(BasketballTeam.name) == name.lower(),
    ).first()


def _game_label(game):
    month = game.game_date.strftime("%b")
    label = f"{month} {game.game_date.day}"
    if game.game_date.year != date.today().year:
        label = f"{label}, {game.game_date.year}"
    return f"{label} · {game.team2.name}"


@basketball_tracker.route('/')
@login_required
def index():
    """Home page showing games list and teams navigation"""
    log_project_visit('basketball_tracker', 'Basketball Tracker')
    user_teams = BasketballTeam.query.filter_by(user_id=current_user.id).order_by(BasketballTeam.name).all()
    user_games = BasketballGame.query.filter_by(user_id=current_user.id).order_by(BasketballGame.game_date.desc(), BasketballGame.created_at.desc()).all()
    default_team_id = user_games[0].team1_id if user_games else None
    return render_template('basketball_tracker/index.html',
                           teams=user_teams,
                           games=user_games,
                           today_date=date.today().isoformat(),
                           today_year=date.today().year,
                           default_team_id=default_team_id)


@basketball_tracker.route('/games/create', methods=['POST'])
@login_required
def create_game():
    """Start a game for your team against a named opponent."""
    team1_id = request.form.get('team1_id', type=int)
    your_team_name = request.form.get('your_team_name', '').strip()
    opponent_name = request.form.get('opponent_name', '').strip()
    game_date_str = request.form.get('game_date')

    if not opponent_name or not game_date_str:
        flash('Opponent and date are required', 'error')
        return redirect(url_for('basketball_tracker.index'))

    if len(opponent_name) > 100 or len(your_team_name) > 100:
        flash('Names have to be 100 characters or fewer', 'error')
        return redirect(url_for('basketball_tracker.index'))

    try:
        game_date = datetime.strptime(game_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format', 'error')
        return redirect(url_for('basketball_tracker.index'))

    team1 = None
    if team1_id:
        team1 = db.session.get(BasketballTeam, team1_id)
        if not team1 or team1.user_id != current_user.id:
            flash('Pick your team', 'error')
            return redirect(url_for('basketball_tracker.index'))
    elif your_team_name:
        if your_team_name.lower() == opponent_name.lower():
            flash('Opponent has to be a different name than your team', 'error')
            return redirect(url_for('basketball_tracker.index'))
        team1 = _find_team_by_name(current_user.id, your_team_name)
        if not team1:
            team1 = BasketballTeam(user_id=current_user.id, name=your_team_name)
            db.session.add(team1)
    else:
        user_teams = BasketballTeam.query.filter_by(user_id=current_user.id).all()
        if len(user_teams) == 1:
            team1 = user_teams[0]
        else:
            flash('Pick your team', 'error')
            return redirect(url_for('basketball_tracker.index'))

    if team1.name.lower() == opponent_name.lower():
        db.session.rollback()
        flash('Opponent has to be a different name than your team', 'error')
        return redirect(url_for('basketball_tracker.index'))

    team2 = _find_team_by_name(current_user.id, opponent_name)
    if team2 and team1.id is not None and team2.id == team1.id:
        db.session.rollback()
        flash('Opponent has to be a different name than your team', 'error')
        return redirect(url_for('basketball_tracker.index'))
    if not team2:
        team2 = BasketballTeam(user_id=current_user.id, name=opponent_name)
        db.session.add(team2)

    db.session.flush()
    new_game = BasketballGame(
        user_id=current_user.id,
        team1_id=team1.id,
        team2_id=team2.id,
        game_date=game_date,
        current_period=1
    )
    db.session.add(new_game)
    db.session.commit()

    return redirect(url_for('basketball_tracker.game', game_id=new_game.id))


@basketball_tracker.route('/teams')
@login_required
def teams():
    """Teams management page"""
    user_teams = BasketballTeam.query.filter_by(user_id=current_user.id).order_by(BasketballTeam.name).all()
    return render_template('basketball_tracker/teams.html', teams=user_teams)


@basketball_tracker.route('/teams/create', methods=['POST'])
@login_required
def create_team():
    """Create a new team"""
    team_name = request.form.get('team_name', '').strip()
    
    if not team_name:
        flash('Team name is required', 'error')
        return redirect(url_for('basketball_tracker.teams'))
    
    team = BasketballTeam(
        user_id=current_user.id,
        name=team_name
    )
    db.session.add(team)
    db.session.commit()
    
    flash(f'Team "{team_name}" created successfully', 'success')
    return redirect(url_for('basketball_tracker.teams'))


@basketball_tracker.route('/teams/<int:team_id>/delete', methods=['POST'])
@login_required
def delete_team(team_id):
    """Delete a team"""
    team = BasketballTeam.query.get_or_404(team_id)
    
    # Verify team belongs to current user
    if team.user_id != current_user.id:
        flash('You do not have permission to delete this team', 'error')
        return redirect(url_for('basketball_tracker.teams'))
    
    # Check if team is used in any games
    games_with_team = BasketballGame.query.filter(
        (BasketballGame.team1_id == team_id) | (BasketballGame.team2_id == team_id)
    ).first()
    
    if games_with_team:
        flash(f'Cannot delete "{team.name}" - it is used in existing games', 'error')
        return redirect(url_for('basketball_tracker.teams'))
    
    # Safe to delete
    team_name = team.name
    db.session.delete(team)
    db.session.commit()
    
    flash(f'Team "{team_name}" deleted successfully', 'success')
    return redirect(url_for('basketball_tracker.teams'))


@basketball_tracker.route('/game/<int:game_id>')
@login_required
def game(game_id):
    """Game tracking/viewing page"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    
    if game_obj.user_id != current_user.id:
        flash('You do not have permission to view this game', 'error')
        return redirect(url_for('basketball_tracker.index'))
    
    initial_events = BasketballEvent.query.filter_by(game_id=game_id).order_by(BasketballEvent.created_at.desc()).all()
    events_payload = [
        {
            'id': event.id,
            'category': event.event_category,
            'subcategory': event.event_subcategory,
        }
        for event in initial_events
    ]

    return render_template(
        'basketball_tracker/game.html',
        game=game_obj,
        events_payload=events_payload,
        game_label=_game_label(game_obj),
    )


@basketball_tracker.route('/game/<int:game_id>/event', methods=['POST'])
@login_required
def add_event(game_id):
    """Add a new game event via AJAX"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    if game_obj.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    category = data.get('event_category')
    subcategory = data.get('event_subcategory')

    if not is_live_event(category, subcategory):
        return jsonify({'error': 'Unknown event'}), 400

    new_event = BasketballEvent(
        game_id=game_id,
        team_id=game_obj.team1_id,
        period=1,
        event_category=category,
        event_subcategory=subcategory
    )
    db.session.add(new_event)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'event': {
            'id': new_event.id,
            'team_id': new_event.team_id,
            'team_name': new_event.team.name,
            'period': new_event.period,
            'category': new_event.event_category,
            'subcategory': new_event.event_subcategory,
            'created_at': new_event.created_at.isoformat()
        }
    })


@basketball_tracker.route('/game/<int:game_id>/event/undo', methods=['DELETE'])
@login_required
def undo_event(game_id):
    """Undo the most recent event for a game"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    if game_obj.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    last_event = BasketballEvent.query.filter_by(game_id=game_id).order_by(BasketballEvent.created_at.desc()).first()
    
    if not last_event:
        return jsonify({'error': 'No events to undo'}), 400
    
    deleted_id = last_event.id
    db.session.delete(last_event)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'deleted_event_id': deleted_id
    })


@basketball_tracker.route('/game/<int:game_id>/events', methods=['GET'])
@login_required
def get_events(game_id):
    """Fetch all events for a game"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    if game_obj.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    events = BasketballEvent.query.filter_by(game_id=game_id).order_by(BasketballEvent.created_at.desc()).all()
    
    return jsonify({
        'events': [{
            'id': e.id,
            'team_id': e.team_id,
            'team_name': e.team.name,
            'period': e.period,
            'category': e.event_category,
            'subcategory': e.event_subcategory,
            'created_at': e.created_at.isoformat()
        } for e in events]
    })


def game_stats_payload(game):
    """Stats for the tracking screen. Opponent block is omitted when they have no events."""
    events = BasketballEvent.query.filter_by(game_id=game.id).all()
    yours = summarize_team(events, game.team1_id)
    opponent = summarize_team(events, game.team2_id)
    payload = {
        'game_label': _game_label(game),
        'your_name': game.team1.name,
        'your_team': yours,
        'opponent_name': game.team2.name,
        'opponent': opponent if summary_has_events(opponent) else None,
    }
    return payload


@basketball_tracker.route('/game/<int:game_id>/stats')
@login_required
def get_game_stats(game_id):
    """API endpoint for game statistics"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    if game_obj.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403

    return jsonify(game_stats_payload(game_obj))


@basketball_tracker.route('/game/<int:game_id>/delete', methods=['DELETE'])
@login_required
def delete_game(game_id):
    """Delete a game and all its events"""
    game_obj = BasketballGame.query.get_or_404(game_id)
    if game_obj.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    db.session.delete(game_obj)
    db.session.commit()
    
    return jsonify({'success': True})

