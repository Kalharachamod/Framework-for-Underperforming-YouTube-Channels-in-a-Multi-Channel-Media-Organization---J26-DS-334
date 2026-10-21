"""Component 1 dashboard service: collection status and owned-channel portfolio.

Reads only the three c1.dashboard_* views created by
research/component_1/sql/006_dashboard_reader.sql, logged in as
c1_dashboard_reader through C1_DASHBOARD_DB_URL (never SUPABASE_DB_URL). The
views already restrict rows to owned, non-holdout channels; this service adds
no data of its own except the planned schedule, which is labelled as planned.

Every request uses one read-only transaction with a short statement timeout,
checks that the effective role is c1_dashboard_reader, and always rolls back.
Without the variable the service answers "not configured" and never connects.
Database errors are logged by type only, so no URL or credential is printed.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable
from urllib.parse import parse_qsl, unquote, urlsplit

import psycopg

logger = logging.getLogger(__name__)

ENV_VAR = "C1_DASHBOARD_DB_URL"
ROLE = "c1_dashboard_reader"
SOURCE = "YouTube Data API v3 · collected nightly"
NOT_CONFIGURED = "Component 1 dashboard data access is not configured on this server."
# Asia/Colombo has no daylight saving time; a fixed offset avoids a tzdata dependency on Windows.
COLOMBO = timezone(timedelta(hours=5, minutes=30))
PLANNED_HOUR, PLANNED_MINUTE = 2, 0
CACHE_SECONDS = 300

_USER = re.compile(rf"^{ROLE}(\.[a-z0-9]{{20}})?$")  # plain, or the Supabase pooler form user.<project-ref>
_SSLMODES = {"require", "verify-full"}

LATEST_SQL = (
    "SELECT channel_id, channel_name, observed_at, subscriber_count, view_count, video_count, "
    "views_per_subscriber, previous_observed_at, subscribers_change, views_change, videos_tracked "
    "FROM c1.dashboard_channel_latest ORDER BY subscriber_count DESC NULLS LAST, channel_name, channel_id"
)
DAILY_SQL = (
    "SELECT channel_id, collection_day, subscriber_count, view_count "
    "FROM c1.dashboard_channel_daily ORDER BY channel_id, collection_day"
)
RUNS_SQL = (
    "SELECT collection_date, scheduled_for, started_at, ended_at, status, "
    "owned_channel_snapshots, owned_video_snapshots "
    "FROM c1.dashboard_collection_runs ORDER BY scheduled_for DESC"
)

_FROM_ENV = object()


class DashboardUnavailable(Exception):
    """The dashboard data could not be read. The message is safe to log; it holds no values."""


def check_url(url: str) -> None:
    """Accept only a c1_dashboard_reader PostgreSQL URL with sslmode require or verify-full."""
    parts = urlsplit(url)
    if parts.scheme not in ("postgresql", "postgres"):
        raise DashboardUnavailable("URL scheme must be postgresql")
    if not _USER.match(unquote(parts.username or "")):
        raise DashboardUnavailable(f"URL user must be {ROLE}")
    options = dict(parse_qsl(parts.query))
    if set(options) != {"sslmode"} or options["sslmode"] not in _SSLMODES:
        raise DashboardUnavailable("URL must set only sslmode=require or sslmode=verify-full")


def next_planned_run(now: datetime) -> datetime:
    """Next 02:00 Asia/Colombo after `now`, in UTC."""
    local = now.astimezone(COLOMBO)
    run = local.replace(hour=PLANNED_HOUR, minute=PLANNED_MINUTE, second=0, microsecond=0)
    if run <= local:
        run += timedelta(days=1)
    return run.astimezone(timezone.utc)


def schedule(now: datetime | None = None) -> dict[str, Any]:
    return {
        "local_time": f"{PLANNED_HOUR:02d}:{PLANNED_MINUTE:02d}",
        "timezone": "Asia/Colombo",
        "label": f"{PLANNED_HOUR:02d}:{PLANNED_MINUTE:02d} Asia/Colombo (planned)",
        "next_run_at": next_planned_run(now or datetime.now(timezone.utc)),
        "basis": "planned",
    }


def _number(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else value


class Component1Service:
    """Read-only access to the Component 1 dashboard views."""

    def __init__(self, db_url: Any = _FROM_ENV, connect: Callable[..., Any] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._db_url = db_url
        self._connect = connect or psycopg.connect
        self._clock = clock
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    @property
    def db_url(self) -> str | None:
        url = os.getenv(ENV_VAR) if self._db_url is _FROM_ENV else self._db_url
        return url or None

    # Public payloads --------------------------------------------------------------------------

    def collection(self) -> dict[str, Any]:
        if not self.db_url:
            return {"configured": False, "message": NOT_CONFIGURED, "as_of": None, "source": SOURCE,
                    "schedule": schedule(), "last_run": None, "totals": None, "days": []}
        data = self._read("collection", (RUNS_SQL, LATEST_SQL))
        runs, latest = data[RUNS_SQL], data[LATEST_SQL]
        days = [{"collection_date": r[0], "status": r[4], "channel_snapshots": r[5], "video_snapshots": r[6]}
                for r in runs]
        last = runs[0] if runs else None
        return {
            "configured": True, "message": None, "as_of": self._as_of(latest), "source": SOURCE,
            "schedule": schedule(),
            "last_run": None if last is None else {"collection_date": last[0], "scheduled_for": last[1],
                                                   "started_at": last[2], "ended_at": last[3], "status": last[4]},
            "totals": {"owned_channels": len(latest), "owned_videos_tracked": sum(r[10] or 0 for r in latest)},
            "days": days,
        }

    def channels(self) -> dict[str, Any]:
        if not self.db_url:
            return {"configured": False, "message": NOT_CONFIGURED, "as_of": None, "source": SOURCE, "channels": []}
        data = self._read("channels", (LATEST_SQL, DAILY_SQL))
        trends: dict[str, list[dict[str, Any]]] = {}
        for channel_id, day, subscribers, views in data[DAILY_SQL]:
            trends.setdefault(channel_id, []).append({"day": day, "subscribers": subscribers, "views": views})
        rows = [{
            "channel_id": r[0], "channel_name": r[1], "observed_at": r[2], "subscribers": r[3],
            "total_views": r[4], "video_count": r[5], "views_per_subscriber": _number(r[6]),
            "previous_observed_at": r[7], "subscribers_change": r[8], "views_change": r[9],
            "videos_tracked": r[10] or 0, "trend": trends.get(r[0], []),
        } for r in data[LATEST_SQL]]
        return {"configured": True, "message": None, "as_of": self._as_of(data[LATEST_SQL]), "source": SOURCE,
                "channels": rows}

    # Database access ----------------------------------------------------------------------------

    @staticmethod
    def _as_of(latest: list[tuple]) -> datetime | None:
        observed = [r[2] for r in latest if r[2] is not None]
        return max(observed) if observed else None

    def _read(self, key: str, queries: tuple[str, ...]) -> dict[str, list[tuple]]:
        now = self._clock()
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] > now:
                return hit[1]
        data = self._query(queries)
        with self._lock:
            self._cache[key] = (now + CACHE_SECONDS, data)
        return data

    def _query(self, queries: tuple[str, ...]) -> dict[str, list[tuple]]:
        url = self.db_url
        try:
            check_url(url)
        except DashboardUnavailable as exc:
            logger.warning("%s rejected: %s", ENV_VAR, exc)
            raise
        conn = None
        try:
            conn = self._connect(url, connect_timeout=5, application_name="c1-dashboard", prepare_threshold=None)
            conn.read_only = True  # the first statement opens BEGIN READ ONLY
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '5s'")
                cur.execute("SELECT current_user")
                if cur.fetchone()[0] != ROLE:
                    raise DashboardUnavailable(f"effective role is not {ROLE}")
                results = {}
                for sql in queries:
                    cur.execute(sql)
                    results[sql] = list(cur.fetchall())
            return results
        except DashboardUnavailable as exc:
            logger.warning("Component 1 dashboard refused: %s", exc)
            raise
        except Exception as exc:  # driver errors can quote connection details; log the type only
            logger.warning("Component 1 dashboard read failed: %s", type(exc).__name__)
            raise DashboardUnavailable("database read failed") from None
        finally:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:  # a broken connection cannot roll back; closing is enough
                    pass
                finally:
                    conn.close()
