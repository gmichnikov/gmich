"""Flask CLI for Madison YMCA schedule fetches, digests, and reminders.

Heroku Scheduler should run `flask madison_ymca pull` once a day.
Heroku Scheduler should also run `flask madison_ymca send-digest` once a day.
The digest command sends only on Wednesday Eastern, and only once that day.
Heroku Scheduler should run `flask madison_ymca send-reminders` every 10 minutes.
"""

import click
from flask.cli import with_appcontext

from app.projects.madison_ymca.digest import send_weekly_digests
from app.projects.madison_ymca.ingest import latest_run, run_pull, stored_sessions
from app.projects.madison_ymca.reminders import send_registration_reminders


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


@madison_ymca_cli.command("send-digest")
@click.option(
    "--force",
    is_flag=True,
    help="Send even when today is not Wednesday Eastern.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print the emails without sending or recording them.",
)
@with_appcontext
def send_digest_command(force, dry_run):
    """Email allowlisted users their upcoming favorite classes."""
    result = send_weekly_digests(force=force, dry_run=dry_run)
    for message in result["messages"]:
        click.echo(message)
    click.echo(
        "Digest "
        f"{result['digest_date'].isoformat()}: "
        f"sent={result['sent']} skipped={result['skipped']} failed={result['failed']}"
        + (" dry-run" if dry_run else "")
    )
    if result["failed"]:
        raise click.exceptions.Exit(1)


@madison_ymca_cli.command("send-reminders")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print the emails without sending or recording them.",
)
@with_appcontext
def send_reminders_command(dry_run):
    """Email allowlisted users when watched favorite registrations open."""
    result = send_registration_reminders(dry_run=dry_run)
    for message in result["messages"]:
        click.echo(message)
    click.echo(
        "Reminders: "
        f"sent={result['sent']} skipped={result['skipped']} failed={result['failed']}"
        + (" dry-run" if dry_run else "")
    )
    if result["failed"]:
        raise click.exceptions.Exit(1)
