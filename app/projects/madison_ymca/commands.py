"""Flask CLI for Madison YMCA schedule fetches.

Heroku Scheduler should run `flask madison_ymca pull` once a day.
"""

import click
from flask.cli import with_appcontext

from app.projects.madison_ymca.ingest import latest_run, run_pull, stored_sessions


def init_app(app):
    app.cli.add_command(madison_ymca_cli)


@click.group(name="madison_ymca")
def madison_ymca_cli():
    """Madison YMCA schedule commands."""


@madison_ymca_cli.command("pull")
@with_appcontext
def pull_command():
    """Fetch the next 14 days of classes and save the last good copy."""
    run = run_pull(trigger="cli")
    click.echo(run.message or run.status)
    if run.status != "ok":
        raise click.exceptions.Exit(1)


@madison_ymca_cli.command("show")
@with_appcontext
def show_command():
    """Print stored pull status and saved classes, soonest first."""
    run = latest_run()
    sessions = stored_sessions()
    if run is None:
        click.echo("Last pull: never")
    else:
        finished = run.finished_at.isoformat() if run.finished_at else "running"
        click.echo(f"Last pull: {run.status} at {finished}")
        if run.message:
            click.echo(run.message)

    click.echo(f"Saved classes: {len(sessions)}")
    for session in sessions:
        flag = " CANCELED" if session.canceled else ""
        click.echo(
            f"{session.session_date.isoformat()} {session.time_raw}  "
            f"{session.name}{flag}  {session.studio or ''}".rstrip()
        )
