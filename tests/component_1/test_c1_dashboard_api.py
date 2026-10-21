"""Component 1 dashboard API with a fake database connection.

TEST DATA (synthetic): two invented owned channels. psycopg.connect is replaced so
no test can open a real connection; the service receives a fake connection or an
explicit "not configured" value and never reads the URL from the environment.
"""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services.component_1 import service as svc_mod
from backend.services.component_1.service import Component1Service, next_planned_run

API = "/api/v1/component-1"
URL = "postgresql://c1_dashboard_reader.abcdefghijklmnopqrst:synthetic-pw@pooler.invalid:5432/postgres?sslmode=require"
SECRET = "synthetic-pw"
T1 = datetime(2026, 10, 21, 20, 40, tzinfo=timezone.utc)
T0 = T1 - timedelta(days=1)

LATEST = [
    ("UC_synthetic_owned_A", "Owned Channel A", T1, 1000, 50000, 120, Decimal("50.00"), T0, 10, 700, 4),
    ("UC_synthetic_owned_B", "Owned Channel B", None, None, None, None, None, None, None, None, 0),
]
DAILY = [
    ("UC_synthetic_owned_A", date(2026, 10, 21), 990, 49300),
    ("UC_synthetic_owned_A", date(2026, 10, 22), 1000, 50000),
]
RUNS = [
    (date(2026, 10, 22), T1 - timedelta(minutes=10), T1 - timedelta(minutes=9), T1, "complete", 2, 9),
    (date(2026, 10, 21), T0 - timedelta(minutes=10), T0 - timedelta(minutes=9), T0, "partial", 1, 4),
]
ROWS = {svc_mod.LATEST_SQL: LATEST, svc_mod.DAILY_SQL: DAILY, svc_mod.RUNS_SQL: RUNS}
FORBIDDEN_KEYS = {"organization", "organization_id", "role", "is_holdout", "cohort_id", "version",
                  "summary", "failure_code", "run_id", "holdout"}


class FakeCursor:
    def __init__(self, conn):
        self.conn, self.last = conn, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        assert self.conn.read_only is True, "read-only must be set before the first statement"
        self.conn.statements.append(sql)
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise psycopg.OperationalError(f"connection to pooler.invalid failed for password {SECRET}")
        self.last = sql

    def fetchone(self):
        assert self.last == "SELECT current_user"
        return (self.conn.user,)

    def fetchall(self):
        return ROWS[self.last]


class FakeConnection:
    def __init__(self, user="c1_dashboard_reader", fail_on=None):
        self.user, self.fail_on = user, fail_on
        self.read_only, self.statements = None, []
        self.rolled_back = self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class Connector:
    def __init__(self, **conn_kwargs):
        self.calls, self.conns, self.conn_kwargs = [], [], conn_kwargs

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        conn = FakeConnection(**self.conn_kwargs)
        self.conns.append(conn)
        return conn


@pytest.fixture(autouse=True)
def no_real_connections(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a test tried to open a real database connection")
    monkeypatch.setattr(psycopg, "connect", refuse)


def client_for(service):
    app = create_app()
    app.state.component1 = service
    return TestClient(app)


def keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from keys(v)


def test_not_configured_answers_politely_without_connecting():
    connector = Connector()
    client = client_for(Component1Service(db_url=None, connect=connector))
    for path in ("/collection", "/channels"):
        res = client.get(API + path)
        assert res.status_code == 200
        body = res.json()
        assert body["configured"] is False and body["as_of"] is None
        assert "not configured" in body["message"]
    assert client.get(API + "/collection").json()["schedule"]["label"] == "02:00 Asia/Colombo (planned)"
    assert connector.calls == []


def test_missing_environment_variable_means_not_configured(monkeypatch):
    monkeypatch.delenv(svc_mod.ENV_VAR, raising=False)
    connector = Connector()
    res = client_for(Component1Service(connect=connector)).get(API + "/channels")
    assert res.json()["configured"] is False
    assert connector.calls == []


def test_channels_payload_from_dashboard_views_only():
    connector = Connector()
    body = client_for(Component1Service(db_url=URL, connect=connector)).get(API + "/channels").json()
    assert body["configured"] is True and body["message"] is None
    assert body["source"] == "YouTube Data API v3 · collected nightly"
    assert body["as_of"].startswith("2026-10-21T20:40")
    a, b = body["channels"]
    assert (a["subscribers"], a["total_views"], a["views_per_subscriber"]) == (1000, 50000, 50.0)
    assert (a["subscribers_change"], a["views_change"], a["videos_tracked"]) == (10, 700, 4)
    assert [p["views"] for p in a["trend"]] == [49300, 50000]
    assert b["observed_at"] is None and b["trend"] == [] and b["views_change"] is None
    conn = connector.conns[0]
    assert conn.read_only is True and conn.rolled_back and conn.closed
    assert conn.statements[:2] == ["SET LOCAL statement_timeout = '5s'", "SELECT current_user"]
    for sql in conn.statements[2:]:
        assert sql.startswith("SELECT ") and " FROM c1.dashboard_" in sql
    assert connector.calls[0][1] == {"connect_timeout": 5, "application_name": "c1-dashboard",
                                     "prepare_threshold": None}


def test_collection_payload_last_run_totals_and_days():
    body = client_for(Component1Service(db_url=URL, connect=Connector())).get(API + "/collection").json()
    assert body["last_run"]["status"] == "complete"
    assert body["last_run"]["collection_date"] == "2026-10-22"
    assert body["totals"] == {"owned_channels": 2, "owned_videos_tracked": 4}
    assert [(d["collection_date"], d["channel_snapshots"], d["video_snapshots"]) for d in body["days"]] == [
        ("2026-10-22", 2, 9), ("2026-10-21", 1, 4)]
    assert body["schedule"]["basis"] == "planned" and body["schedule"]["timezone"] == "Asia/Colombo"


def test_responses_have_no_organization_role_or_holdout_fields():
    client = client_for(Component1Service(db_url=URL, connect=Connector()))
    for path in ("/collection", "/channels"):
        assert FORBIDDEN_KEYS.isdisjoint(set(keys(client.get(API + path).json())))


def test_wrong_effective_role_is_refused():
    connector = Connector(user="postgres")
    res = client_for(Component1Service(db_url=URL, connect=connector)).get(API + "/channels")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "storage_unavailable"
    assert connector.conns[0].statements == ["SET LOCAL statement_timeout = '5s'", "SELECT current_user"]
    assert connector.conns[0].closed


def test_driver_error_text_never_reaches_response_or_log(caplog):
    connector = Connector(fail_on="dashboard_channel_latest")
    with caplog.at_level(logging.WARNING):
        res = client_for(Component1Service(db_url=URL, connect=connector)).get(API + "/channels")
    assert res.status_code == 503
    assert SECRET not in res.text and "pooler.invalid" not in res.text
    assert SECRET not in caplog.text and "pooler.invalid" not in caplog.text
    assert "OperationalError" in caplog.text
    assert connector.conns[0].closed


@pytest.mark.parametrize("url", [
    "postgresql://postgres.abcdefghijklmnopqrst:x@pooler.invalid:5432/postgres?sslmode=require",
    "postgresql://c1_collector:x@pooler.invalid:5432/postgres?sslmode=require",
    "postgresql://c1_dashboard_reader:x@pooler.invalid:5432/postgres",
    "postgresql://c1_dashboard_reader:x@pooler.invalid:5432/postgres?sslmode=disable",
    "postgresql://c1_dashboard_reader:x@pooler.invalid:5432/postgres?sslmode=require&options=-c%20role%3Dpostgres",
    "mysql://c1_dashboard_reader:x@pooler.invalid:5432/postgres?sslmode=require",
])
def test_unsafe_urls_are_rejected_before_connecting(url):
    connector = Connector()
    res = client_for(Component1Service(db_url=url, connect=connector)).get(API + "/collection")
    assert res.status_code == 503
    assert connector.calls == []


def test_plain_role_name_and_verify_full_are_accepted():
    url = "postgresql://c1_dashboard_reader:x@db.invalid:5432/postgres?sslmode=verify-full"
    assert client_for(Component1Service(db_url=url, connect=Connector())).get(API + "/channels").status_code == 200


def test_results_are_cached_for_five_minutes():
    now = [1000.0]
    connector = Connector()
    svc = Component1Service(db_url=URL, connect=connector, clock=lambda: now[0])
    svc.channels()
    svc.channels()
    assert len(connector.calls) == 1
    now[0] += 301
    svc.channels()
    assert len(connector.calls) == 2


def test_old_mock_endpoints_are_gone():
    client = client_for(Component1Service(db_url=None))
    for path in ("/growth-matrix", "/benchmarks", "/niche-clusters", "/shap-attribution", "/similarity-matrix"):
        assert client.get(API + path).status_code == 404


def test_next_planned_run_is_0200_colombo():
    assert next_planned_run(datetime(2026, 10, 21, 19, 0, tzinfo=timezone.utc)) == \
        datetime(2026, 10, 21, 20, 30, tzinfo=timezone.utc)
    assert next_planned_run(datetime(2026, 10, 21, 20, 30, tzinfo=timezone.utc)) == \
        datetime(2026, 10, 22, 20, 30, tzinfo=timezone.utc)
