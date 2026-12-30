"""Flask CLI for Chatham HS schedule fetches."""

import json

import click
from flask.cli import with_appcontext

from app.projects.chatham_hs.client import ChathamHsClient
from app.projects.chatham_hs.constants import DEFAULT_TEAM_IDS
from app.projects.chatham_hs.ingest import (
    enabled_teams,
    latest_run,
    run_pull,
    stored_events,
    write_schedule_file,
)
from app.projects.chatham_hs.parse import ScheduleFetchError, parse_printview
from app.projects.chatham_hs.season import in_season, season_label


def init_app(app):
    app.cli.add_command(chatham_hs_cli)


@click.group(name="chatham_hs")
def chatham_hs_cli():
    """Chatham HS athletics schedule commands."""


@chatham_hs_cli.command("fetch")
@click.option(
    "--team",
    "team_ids",
    multiple=True,
    type=int,
    help="DigitalSports team ID. Repeat for more than one team.",
)
@with_appcontext
def fetch_command(team_ids):
    """Fetch and print the current print-view schedule as JSON."""
    ids = list(team_ids) or list(DEFAULT_TEAM_IDS)
    try:
        html = ChathamHsClient().fetch_printview(ids)
        payload = parse_printview(html, team_ids=ids)
    except ScheduleFetchError as exc:
        raise click.ClickException(str(exc)) from exc
    except Exception as exc:
        raise click.ClickException(f"Schedule fetch failed: {exc}") from exc

    payload["team_ids"] = ids
    click.echo(json.dumps(payload, indent=2))


@chatham_hs_cli.command("pull")
@with_appcontext
def pull_command():
    """Fetch enabled teams, save the last good schedule, and write the upload file."""
    run = run_pull(trigger="cli")
    click.echo(run.message or run.status)
    if run.status != "ok":
        raise click.exceptions.Exit(1)
    path = write_schedule_file()
    click.echo(f"Wrote {path}")


@chatham_hs_cli.command("show")
@with_appcontext
def show_command():
    """Print stored pull status and saved games, soonest first."""
    teams = enabled_teams()
    run = latest_run()
    events = stored_events()

    if run is None:
        click.echo("Last pull: never")
    else:
        finished = run.finished_at.isoformat() if run.finished_at else "running"
        click.echo(f"Last pull: {run.status} at {finished}")
        if run.message:
            click.echo(run.message)

    click.echo(f"Saved events: {len(events)}")
    for team in teams:
        season_state = "in season" if in_season(team) else "offseason"
        click.echo(
            f"{team.name}: {team.event_count} events, {season_state}, "
            f"season {season_label(team)}, last status {team.last_status}"
        )
        if team.last_error:
            click.echo(f"  last error: {team.last_error}")

    if not events:
        click.echo("No saved games.")
        return

    click.echo("")
    for event in events:
        title = f" ({event.event_title})" if event.event_title else ""
        opponent = event.opponent or "TBA"
        location = event.location or ""
        click.echo(
            f"{event.event_date.isoformat()} {event.time_raw or ''}  "
            f"{event.team.name}  {event.home_away}  {opponent}{title}  {location}".rstrip()
        )
