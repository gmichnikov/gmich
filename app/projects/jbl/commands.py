"""Flask CLI for JBL.

Heroku Scheduler should run `flask jbl pull` once a night, around 2:15am Eastern.
Fetches stop after March 31, 2027.
"""

import click
from flask.cli import with_appcontext

from app.projects.jbl.constants import fetch_season_open
from app.projects.jbl.ingest import run_pull


def init_app(app):
    app.cli.add_command(jbl_cli)


@click.group(name="jbl")
def jbl_cli():
    """JBL commands."""


@jbl_cli.command("pull")
@click.option("--force", is_flag=True, help="Bypass the 6-hour rerun wait.")
@with_appcontext
def pull_command(force):
    """Fetch standings, schedule, and results, then save verified leagues."""
    if not fetch_season_open():
        click.echo("JBL fetches stopped after March 31, 2027.")
        return

    run = run_pull(trigger="cli", force=force)
    click.echo(run.message or run.status)
    if run.status in {"failed", "partial"}:
        raise click.exceptions.Exit(1)
