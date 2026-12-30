"""Record web memory, recent request paths, and uncaught errors."""

import json
import logging
import os
import threading
import time
import traceback
from collections import deque
from datetime import datetime, timedelta, timezone

from flask import g, got_request_exception, request
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.core.ops_models import OpsError, OpsMemorySample

logger = logging.getLogger(__name__)

SAMPLE_INTERVAL_SECONDS = 120
RECENT_REQUEST_LIMIT = 12
RETENTION_DAYS = 14
TRACEBACK_LIMIT = 4000
_SKIP_PREFIXES = ("/static/",)
_recent_requests = deque(maxlen=RECENT_REQUEST_LIMIT)
_recent_lock = threading.Lock()
_sampler_started = False
_sampler_lock = threading.Lock()


def _utcnow():
    return datetime.now(timezone.utc)


def dyno_name():
    return os.environ.get("DYNO") or "local"


def current_rss_mb():
    """Return current resident memory in MB, or None if it cannot be read."""
    try:
        with open("/proc/self/status", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass

    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes; Linux reports kilobytes.
        if rss > 10_000_000:
            return round(rss / (1024 * 1024), 1)
        return round(rss / 1024, 1)
    except Exception:
        return None


def recent_requests():
    with _recent_lock:
        return list(_recent_requests)


def clear_recent_requests():
    with _recent_lock:
        _recent_requests.clear()


def remember_request(method, path, status, duration_ms):
    if not path or path.startswith(_SKIP_PREFIXES) or path == "/favicon.ico":
        return
    entry = {
        "at": _utcnow().strftime("%H:%M:%S"),
        "method": method,
        "path": path[:300],
        "status": status,
        "ms": duration_ms,
    }
    with _recent_lock:
        _recent_requests.append(entry)


def _recent_requests_json():
    return json.dumps(recent_requests())


def prune_old_rows(now=None):
    cutoff = (now or _utcnow()) - timedelta(days=RETENTION_DAYS)
    OpsMemorySample.query.filter(OpsMemorySample.sampled_at < cutoff).delete(
        synchronize_session=False
    )
    OpsError.query.filter(OpsError.occurred_at < cutoff).delete(synchronize_session=False)


def record_memory_sample(rss_mb=None):
    rss_mb = current_rss_mb() if rss_mb is None else rss_mb
    if rss_mb is None:
        return None
    sample = OpsMemorySample(
        sampled_at=_utcnow(),
        dyno=dyno_name(),
        rss_mb=rss_mb,
        recent_requests=_recent_requests_json(),
    )
    db.session.add(sample)
    prune_old_rows(sample.sampled_at)
    db.session.commit()
    return sample


def record_error(exception, method=None, path=None, status=500):
    error = OpsError(
        occurred_at=_utcnow(),
        dyno=dyno_name(),
        method=method,
        path=(path or "")[:300] or None,
        status=status,
        error_type=exception.__class__.__name__,
        message=str(exception)[:1000],
        traceback="".join(
            traceback.format_exception(type(exception), exception, exception.__traceback__)
        )[-TRACEBACK_LIMIT:],
        recent_requests=_recent_requests_json(),
    )
    db.session.add(error)
    prune_old_rows(error.occurred_at)
    db.session.commit()
    return error


def parse_recent_requests(raw):
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _sample_loop(app):
    while True:
        try:
            with app.app_context():
                record_memory_sample()
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Ops memory sample could not be saved.")
        except Exception:
            logger.exception("Ops memory sample failed.")
        time.sleep(SAMPLE_INTERVAL_SECONDS)


def start_sampler(app):
    global _sampler_started
    with _sampler_lock:
        if _sampler_started:
            return
        thread = threading.Thread(
            target=_sample_loop,
            args=(app,),
            name="ops-memory-sampler",
            daemon=True,
        )
        thread.start()
        _sampler_started = True


def init_app(app):
    @app.before_request
    def _ops_request_started():
        g.ops_request_started = time.perf_counter()

    @app.after_request
    def _ops_request_finished(response):
        started = getattr(g, "ops_request_started", None)
        duration_ms = None
        if started is not None:
            duration_ms = int((time.perf_counter() - started) * 1000)
        remember_request(request.method, request.path, response.status_code, duration_ms)
        return response

    def _ops_exception(sender, exception, **_extra):
        try:
            db.session.rollback()
            record_error(
                exception,
                method=getattr(request, "method", None),
                path=getattr(request, "path", None),
            )
        except Exception:
            db.session.rollback()
            logger.exception("Ops error could not be saved.")

    got_request_exception.connect(_ops_exception, app, weak=False)

    if not app.config.get("TESTING") and not os.environ.get("OPS_LOG_DISABLED"):
        start_sampler(app)
