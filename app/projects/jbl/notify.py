"""Email the admin when a JBL fetch fails or a league stays stale."""

import logging
import os

from app.utils.email_service import send_email

logger = logging.getLogger(__name__)


def notify_admin_failure(run, failed_leagues, updated_any_league=True):
    admin_email = (os.getenv("ADMIN_EMAIL") or "").strip()
    if not admin_email:
        logger.warning("JBL fetch failed, but ADMIN_EMAIL is not set")
        return False

    subject = "JBL fetch needs attention"
    if updated_any_league:
        league_lines = "\n".join(f"- {item}" for item in failed_leagues) or "- none listed"
        detail = (
            f"Leagues that stayed stale:\n{league_lines}\n\n"
            "The site is still showing the last good data for those leagues."
        )
    else:
        detail = (
            "The fetch stopped before any league was updated.\n"
            "The site is still showing the last good data."
        )
    body = (
        f"The JBL fetch finished with status {run.status}.\n\n"
        f"{run.message or 'No extra details.'}\n\n"
        f"{detail}"
    )
    try:
        send_email(admin_email, subject, body)
        return True
    except Exception:
        logger.exception("Could not send the JBL failure email")
        return False
