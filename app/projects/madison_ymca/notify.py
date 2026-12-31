"""Email the admin when a Madison YMCA fetch fails."""

import logging
import os

from app.utils.email_service import send_email

logger = logging.getLogger(__name__)


def notify_admin_failure(run):
    admin_email = (os.getenv("ADMIN_EMAIL") or "").strip()
    if not admin_email:
        logger.warning("Madison YMCA fetch failed, but ADMIN_EMAIL is not set")
        return False

    body = (
        f"The Madison YMCA fetch finished with status {run.status}.\n\n"
        f"{run.message or 'No extra details.'}\n\n"
        "The site is still showing the last good schedule."
    )
    try:
        send_email(admin_email, "Madison YMCA fetch needs attention", body)
        return True
    except Exception:
        logger.exception("Could not send the Madison YMCA failure email")
        return False
