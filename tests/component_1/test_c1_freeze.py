"""freeze.py with a fake database connection and a temporary results folder.

TEST DATA (synthetic): two invented Derana channels and three invented videos.
connect is always injected, so no test can open a real connection, and the
environment is passed explicitly, so no test reads a real URL.
"""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c1_freeze", ROOT / "research/component_1/preprocessing/freeze.py")
freeze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze)

UTC = timezone.utc
COLOMBO = timezone(timedelta(hours=5, minutes=30))
SECRET = "SECRETPW0123"
URL = f"postgresql://c1_model_reader.abcdefghijklmnopqrst:{SECRET}@pooler.example.invalid:5432/postgres?sslmode=require"
ENV = {freeze.ENV_VAR: URL}
AFTER = freeze.CUTOFF + timedelta(days=1)


def row(video, channel, observed, views, org="derana", run=None):
    published = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
    run = run or uuid.uuid5(uuid.NAMESPACE_URL, observed.astimezone(UTC).isoformat())  # one run per night
    return (video, channel, org, observed, run,
            views, views // 10, None, published, 45, "24", observed, 120_000, 9_000_000, 800)


def sample_rows():
    base = datetime(2026, 12, 10, 20, 31, tzinfo=UTC)  # 02:01 Asia/Colombo
    rows = []
    for day in range(6):  # nights 11..16 Dec Colombo: 14, 15 and 16 Dec fall after the cutoff
        observed = base + timedelta(days=day)
        rows += [row("vidA", "UCchanA", observed, 100 + day), row("vidB", "UCchanA", observed, 50 + day),
                 row("vidC", "UCchanB", observed.astimezone(COLOMBO), 7 + day)]
    return rows


class FakeCursor:
    def __init__(self, conn, name):
        self.conn, self.name, self.result = conn, name, []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.calls.append((self.name, sql, params))
        cutoff = (params or {}).get("cutoff")
        before = [r for r in self.conn.rows if self.conn.ignore_cutoff or r[3] < cutoff] if cutoff else []
        if sql == "SELECT current_user":
            self.result = [(self.conn.role,)]
        elif sql == freeze.COUNTS_SQL:
            self.result = [(len(before) + self.conn.count_offset,)]
        elif sql == freeze.EXPORT_SQL:
            self.result = list(before)
        else:
            self.result = []

    def fetchone(self):
        return self.result.pop(0)

    def fetchmany(self, n):
        batch, self.result = self.result[:n], self.result[n:]
        return batch


class FakeConn:
    def __init__(self, rows=None, role="c1_model_reader", count_offset=0, ignore_cutoff=False):
        self.rows = sample_rows() if rows is None else rows
        self.role, self.count_offset, self.ignore_cutoff = role, count_offset, ignore_cutoff
        self.calls, self.rolled_back, self.closed = [], False, False

    def cursor(self, name=None):
        return FakeCursor(self, name)

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class FreezeTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.results = Path(tmp.name) / "results"
        self.results.mkdir()
        for target, value in (("RESULTS", self.results), ("git_commit", lambda: "test-commit")):
            patcher = patch.object(freeze, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, argv=(), conn=None, now=AFTER, environ=ENV):
        conn = conn or FakeConn()
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = freeze.main(list(argv), now=now, connect=lambda *a, **k: conn, environ=environ)
        return code, stdout.getvalue(), stderr.getvalue(), conn


class UrlAndCutoffTests(unittest.TestCase):
    def test_url_accepts_only_model_reader_with_tls(self):
        freeze.check_url(URL)
        freeze.check_url("postgresql://c1_model_reader:pw@localhost:5432/db?sslmode=verify-full")
        for bad in ("postgresql://c1_dashboard_reader:pw@h/db?sslmode=require",
                    "postgresql://postgres:pw@h/db?sslmode=require",
                    "postgresql://c1_model_reader:pw@h/db",
                    "postgresql://c1_model_reader:pw@h/db?sslmode=disable",
                    "postgresql://c1_model_reader:pw@h/db?sslmode=require&options=-c",
                    "mysql://c1_model_reader:pw@h/db?sslmode=require"):
            with self.assertRaises(freeze.FreezeError, msg=bad) as ctx:
                freeze.check_url(bad)
            self.assertNotIn("pw", str(ctx.exception))

    def test_cutoff_is_midnight_colombo_exclusive(self):
        self.assertEqual(freeze.CUTOFF.astimezone(UTC), datetime(2026, 12, 13, 18, 30, tzinfo=UTC))
        with self.assertRaises(freeze.FreezeError):
            freeze.check_cutoff_passed(freeze.CUTOFF - timedelta(seconds=1))
        freeze.check_cutoff_passed(freeze.CUTOFF)

    def test_sql_reads_training_view_only(self):
        self.assertIn("FROM c1.training_observations WHERE observed_at < %(cutoff)s", freeze.EXPORT_SQL)
        self.assertIn('ORDER BY video_id COLLATE "C", observed_at', freeze.EXPORT_SQL)
        self.assertIn("FROM c1.training_observations WHERE observed_at < %(cutoff)s", freeze.COUNTS_SQL)
        source = (ROOT / "research/component_1/preprocessing/freeze.py").read_text(encoding="utf-8")
        self.assertNotIn("evaluation_observations", source)
        self.assertNotIn("SUPABASE_DB_URL =", source)
        self.assertEqual(len(freeze.COLUMNS), 15)


class RealFreezeTests(FreezeTestCase):
    def test_writes_parquet_and_manifest_before_cutoff_only(self):
        code, out, err, conn = self.run_main()
        self.assertEqual(code, 0, err)
        folder = self.results / freeze.FREEZE_NAME
        manifest = json.loads((folder / freeze.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertFalse(manifest["practice"])
        self.assertEqual(manifest["cutoff"]["exclusive_utc"], "2026-12-13T18:30:00+00:00")
        self.assertEqual(manifest["rows"], 9)  # nights 11, 12, 13 Dec Colombo; 14 Dec 02:01 is excluded
        self.assertEqual((manifest["channels"], manifest["videos"], manifest["runs"]), (2, 3, 3))
        self.assertEqual(manifest["organizations"], ["derana"])
        self.assertEqual(manifest["per_channel"]["UCchanB"]["rows"], 3)
        self.assertLess(manifest["last_observed_at"], "2026-12-13T18:30:00+00:00")
        self.assertEqual(manifest["files"]["parquet_sha256"], freeze.file_sha256(folder / freeze.PARQUET_NAME))
        self.assertEqual(manifest["git_commit"], "test-commit")
        self.assertIn("content sha256", out)
        # One read-only snapshot, the role checked first, always rolled back.
        sqls = [sql for _, sql, _ in conn.calls]
        self.assertEqual(sqls[0], "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        self.assertLess(sqls.index("SELECT current_user"), sqls.index(freeze.EXPORT_SQL))
        self.assertEqual([name for name, sql, _ in conn.calls if sql == freeze.EXPORT_SQL], ["c1_freeze"])
        self.assertTrue(conn.rolled_back and conn.closed)

    def test_rows_are_sorted_and_timestamps_utc(self):
        self.run_main()
        _, table = freeze.verify_freeze(self.results / freeze.FREEZE_NAME)
        rows = table.select(["video_id", "observed_at"]).to_pylist()
        self.assertEqual(rows, sorted(rows, key=lambda r: (r["video_id"], r["observed_at"])))
        # vidC was given in Asia/Colombo time; it is stored as the same instant in UTC.
        first_c = next(r for r in rows if r["video_id"] == "vidC")["observed_at"]
        self.assertEqual(first_c, datetime(2026, 12, 10, 20, 31, tzinfo=UTC))
        self.assertEqual(table.schema, freeze.SCHEMA)

    def test_refused_before_cutoff_without_connecting(self):
        conn = FakeConn()
        code, _, err, _ = self.run_main(conn=conn, now=freeze.CUTOFF - timedelta(seconds=1))
        self.assertEqual(code, 2)
        self.assertIn("--practice", err)
        self.assertEqual(conn.calls, [])

    def test_existing_freeze_is_never_overwritten(self):
        self.assertEqual(self.run_main()[0], 0)
        code, _, err, conn = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("never overwritten", err)
        self.assertEqual(conn.calls, [])

    def test_output_must_be_under_results_and_not_practice(self):
        for out in (self.results.parent / "elsewhere", self.results, self.results / "practice",
                    self.results / "practice" / "x"):
            code, _, err, conn = self.run_main(["--out", str(out)])
            self.assertEqual(code, 2, out)
            self.assertEqual(conn.calls, [])
        self.assertEqual(self.run_main(["--out", str(self.results / "freeze_custom")])[0], 0)

    def test_wrong_role_and_failed_checks_write_nothing(self):
        bad_rows = sample_rows()
        cases = {
            "effective role": FakeConn(role="c1_dashboard_reader"),
            "view counted": FakeConn(count_offset=1),
            "unexpected organizations": FakeConn(rows=bad_rows + [row("vidZ", "UCcm", bad_rows[0][3], 5, org="capital_maharaja")]),
            "duplicate": FakeConn(rows=bad_rows + [bad_rows[0]]),
            "not before the cutoff": FakeConn(ignore_cutoff=True),
            "no observations": FakeConn(rows=[]),
        }
        for message, conn in cases.items():
            code, _, err, _ = self.run_main(conn=conn)
            self.assertEqual(code, 2, message)
            self.assertIn(message, err)
            self.assertEqual(list(self.results.iterdir()), [], message)
            self.assertTrue(conn.rolled_back)

    def test_missing_url_and_secrets_never_printed(self):
        code, _, err, conn = self.run_main(environ={})
        self.assertEqual((code, conn.calls), (2, []))
        self.assertIn(freeze.ENV_VAR, err)

        def failing_connect(url, **kwargs):
            raise RuntimeError(f"could not connect to {url}")
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = freeze.main([], now=AFTER, connect=failing_connect, environ=ENV)
        self.assertEqual(code, 2)
        self.assertIn("database read failed (RuntimeError)", stderr.getvalue())
        self.assertNotIn(SECRET, stdout.getvalue() + stderr.getvalue())

    def test_content_hash_is_stable_and_tampering_is_detected(self):
        self.run_main()
        self.run_main(["--out", str(self.results / "freeze_again")])
        first = freeze.read_manifest(self.results / freeze.FREEZE_NAME)
        again = freeze.read_manifest(self.results / "freeze_again")
        self.assertEqual(first["content_sha256"], again["content_sha256"])
        self.assertEqual(self.run_main(["--verify", str(self.results / freeze.FREEZE_NAME)])[0], 0)

        parquet = self.results / "freeze_again" / freeze.PARQUET_NAME
        table = pq.read_table(parquet)
        views = table.column("view_count").to_pylist()
        views[0] += 1
        tampered = table.set_column(table.schema.get_field_index("view_count"), "view_count",
                                    pa.array(views, type=pa.int64()))
        pq.write_table(tampered, parquet)
        with self.assertRaisesRegex(freeze.FreezeError, "hash does not match"):
            freeze.verify_freeze(self.results / "freeze_again")
        manifest_path = self.results / "freeze_again" / freeze.MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"]["parquet_sha256"] = freeze.file_sha256(parquet)  # a hand-edited manifest
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(freeze.FreezeError, "content does not match"):
            freeze.verify_freeze(self.results / "freeze_again")


class PracticeTests(FreezeTestCase):
    NOW = datetime(2026, 12, 11, 9, 15, 42, 123456, tzinfo=UTC)

    def test_practice_uses_now_and_is_marked_not_for_reporting(self):
        code, out, err, conn = self.run_main(["--practice"], now=self.NOW)
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("PRACTICE"))
        manifest = freeze.read_manifest(self.results / "practice")
        self.assertIs(manifest["practice"], True)
        self.assertIn("not for reporting", manifest["note"])
        self.assertEqual(manifest["cutoff"]["exclusive_utc"], "2026-12-11T09:15:42+00:00")
        self.assertEqual(manifest["rows"], 3)  # only the first night is before 11 Dec 09:15 UTC
        export = next(params for _, sql, params in conn.calls if sql == freeze.EXPORT_SQL)
        self.assertEqual(export["cutoff"], self.NOW.replace(microsecond=0))

    def test_practice_is_overwritten_and_never_written_elsewhere(self):
        self.assertEqual(self.run_main(["--practice"], now=self.NOW)[0], 0)
        self.assertEqual(self.run_main(["--practice"], now=self.NOW + timedelta(days=1))[0], 0)
        self.assertEqual(freeze.read_manifest(self.results / "practice")["rows"], 6)
        self.assertEqual(sorted(p.name for p in self.results.iterdir()), ["practice"])
        code, _, err, _ = self.run_main(["--practice", "--out", str(self.results / "x")], now=self.NOW)
        self.assertEqual(code, 2)
        with self.assertRaises(freeze.FreezeError):
            freeze.check_out_dir(self.results / "elsewhere", practice=True)

    def test_load_frozen_refuses_practice_unless_allowed(self):
        self.run_main(["--practice"], now=self.NOW)
        with self.assertRaisesRegex(freeze.FreezeError, "not for reporting"):
            freeze.load_frozen(self.results / "practice")
        df, manifest = freeze.load_frozen(self.results / "practice", allow_practice=True)
        self.assertEqual(len(df), 3)
        self.assertEqual(freeze.manifest_cutoff(manifest), self.NOW.replace(microsecond=0))

    def test_load_frozen_reads_real_freeze_by_default(self):
        self.run_main()
        df, manifest = freeze.load_frozen()
        self.assertEqual(len(df), manifest["rows"])
        self.assertEqual(str(df["observed_at"].dtype), "datetime64[us, UTC]")
        self.assertEqual(freeze.manifest_cutoff(manifest), freeze.CUTOFF)


if __name__ == "__main__":
    unittest.main()
