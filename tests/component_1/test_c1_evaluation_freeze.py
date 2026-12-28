"""evaluation_freeze.py (the holdout export) with a fake database connection and a temporary results folder.

TEST DATA (synthetic): invented channels and videos. connect is always injected and the environment is
passed explicitly, so no test opens a real connection or reads a real URL. The holdout organization id is
taken from the module, never written here.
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

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c1_evaluation_freeze", ROOT / "research/component_1/preprocessing/evaluation_freeze.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)
freeze = ev.freeze

UTC = timezone.utc
SECRET = "SECRETPW0123"
URL = f"postgresql://c1_model_reader.abcdefghijklmnopqrst:{SECRET}@pooler.example.invalid:5432/postgres?sslmode=require"
ENV = {ev.ENV_VAR: URL}
AFTER = ev.CUTOFF + timedelta(days=1)
HOLDOUT = next(iter(ev.ORGANIZATIONS))


def row(video, channel, observed, views, org=HOLDOUT):
    published = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
    run = uuid.uuid5(uuid.NAMESPACE_URL, observed.astimezone(UTC).isoformat())
    return (video, channel, org, observed, run, views, views // 10, None, published, 45, "24", observed,
            120_000, 9_000_000, 800)


def sample_rows(org=HOLDOUT):
    base = datetime(2026, 12, 10, 20, 31, tzinfo=UTC)  # 02:01 Asia/Colombo
    rows = []
    for day in range(6):  # nights 11..16 Dec Colombo: 14, 15 and 16 Dec fall after the cutoff
        observed = base + timedelta(days=day)
        rows += [row("vidH1", "UCholdA", observed, 100 + day, org), row("vidH2", "UCholdA", observed, 50 + day, org),
                 row("vidH3", "UCholdB", observed, 7 + day, org)]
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
        elif sql in (ev.COUNTS_SQL, freeze.COUNTS_SQL):
            self.result = [(len(before) + self.conn.count_offset,)]
        elif sql in (ev.EXPORT_SQL, freeze.EXPORT_SQL):
            self.result = list(before)
        elif sql == ev.CHECK_SQL:
            orgs = sorted({r[2] for r in before})
            self.result = [(o, len({r[1] for r in before if r[2] == o}), sum(r[2] == o for r in before)) for o in orgs]
        else:
            self.result = []

    def fetchone(self):
        return self.result.pop(0)

    def fetchall(self):
        out, self.result = self.result, []
        return out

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


class ExportTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.results = Path(tmp.name) / "results"
        self.results.mkdir()
        for target, value in (("RESULTS", self.results), ("git_commit", lambda: "test-commit")):
            patcher = patch.object(freeze, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, argv=(), conn=None, now=AFTER, environ=ENV, main=None):
        conn = conn or FakeConn()
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = (main or ev.main)(list(argv), now=now, connect=lambda *a, **k: conn, environ=environ)
        return code, stdout.getvalue(), stderr.getvalue(), conn

    @property
    def folder(self):
        return self.results / ev.EXPORT_NAME


class SqlTests(unittest.TestCase):
    def test_sql_reads_the_holdout_view_only_with_the_training_freeze_columns(self):
        for sql in (ev.EXPORT_SQL, ev.COUNTS_SQL, ev.CHECK_SQL):
            self.assertIn("FROM c1.evaluation_observations WHERE observed_at < %(cutoff)s", sql)
            self.assertNotIn("training_observations", sql)
            for word in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "GRANT", "CREATE", "ALTER", "DROP"):
                self.assertNotIn(word, sql.upper())
        self.assertEqual(ev.EXPORT_SQL.replace("evaluation_observations", "training_observations"), freeze.EXPORT_SQL)
        self.assertIn('ORDER BY video_id COLLATE "C", observed_at', ev.EXPORT_SQL)
        self.assertEqual((ev.CUTOFF, ev.ROLE, ev.ENV_VAR), (freeze.CUTOFF, freeze.ROLE, freeze.ENV_VAR))
        self.assertEqual(ev.CUTOFF.astimezone(UTC), datetime(2026, 12, 13, 18, 30, tzinfo=UTC))
        self.assertNotIn(HOLDOUT, freeze.ORGANIZATIONS)

    def test_freeze_py_is_unchanged_by_the_holdout_export(self):
        source = (ROOT / "research/component_1/preprocessing/freeze.py").read_text(encoding="utf-8")
        self.assertNotIn("evaluation_observations", source)
        self.assertEqual(freeze.ORGANIZATIONS, {"derana"})
        self.assertEqual(freeze.VIEW, "c1.training_observations")


class ExportTests(ExportTestCase):
    def test_exports_once_with_a_holdout_manifest_in_one_read_only_snapshot(self):
        code, out, err, conn = self.run_main()
        self.assertEqual(code, 0, err)
        manifest = json.loads((self.folder / ev.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual((manifest["holdout"], manifest["practice"], manifest["note"]), (True, False, ev.NOTE))
        self.assertEqual(manifest["source"], {"view": "c1.evaluation_observations", "role": "c1_model_reader"})
        self.assertEqual(manifest["organizations"], [HOLDOUT])
        self.assertEqual(manifest["cutoff"]["exclusive_utc"], "2026-12-13T18:30:00+00:00")
        self.assertEqual((manifest["rows"], manifest["channels"], manifest["videos"]), (9, 2, 3))
        self.assertEqual(manifest["files"]["parquet"], ev.PARQUET_NAME)
        self.assertEqual(manifest["files"]["parquet_sha256"], freeze.file_sha256(self.folder / ev.PARQUET_NAME))
        self.assertIn("content sha256", out)
        sqls = [sql for _, sql, _ in conn.calls]
        self.assertEqual(sqls[0], "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        self.assertLess(sqls.index("SELECT current_user"), sqls.index(ev.EXPORT_SQL))
        self.assertNotIn(freeze.EXPORT_SQL, sqls)
        self.assertTrue(conn.rolled_back and conn.closed)
        manifest_again, table = ev.verify_export(self.folder)
        self.assertEqual(manifest_again["content_sha256"], freeze.content_sha256(table))
        frame, _ = ev.load_evaluation()  # the default folder
        self.assertEqual(len(frame), 9)
        self.assertEqual(set(frame["organization_id"]), {HOLDOUT})

    def test_failed_checks_and_the_wrong_role_write_nothing(self):
        rows = sample_rows()
        cases = {
            "effective role": FakeConn(role="c1_dashboard_reader"),
            "view counted": FakeConn(count_offset=1),
            "unexpected organizations": FakeConn(rows=sample_rows(org="derana")),
            "unexpected organizations ": FakeConn(rows=rows + [row("vidT", "UCtrain", rows[0][3], 5, org="derana")]),
            "duplicate": FakeConn(rows=rows + [rows[0]]),
            "not before the cutoff": FakeConn(ignore_cutoff=True),
            "no observations": FakeConn(rows=[]),
        }
        for message, conn in cases.items():
            code, _, err, _ = self.run_main(conn=conn)
            self.assertEqual(code, 2, message)
            self.assertIn(message.strip(), err)
            self.assertEqual(list(self.results.iterdir()), [], message)
            self.assertTrue(conn.rolled_back)

    def test_never_overwritten_and_refused_before_the_cutoff_without_connecting(self):
        self.assertEqual(self.run_main()[0], 0)
        code, _, err, conn = self.run_main()
        self.assertEqual((code, conn.calls), (2, []))
        self.assertIn("never overwritten", err)
        conn = FakeConn()
        code, _, _, _ = self.run_main(conn=conn, now=ev.CUTOFF - timedelta(seconds=1))
        self.assertEqual((code, conn.calls), (2, []))

    def test_the_training_freeze_folder_cannot_be_used(self):
        with self.assertRaises(ev.FreezeError):
            ev.check_out_dir(self.results / freeze.FREEZE_NAME)
        with self.assertRaises(ev.FreezeError):
            ev.check_out_dir(self.results / "practice")

    def test_missing_url_and_secrets_are_never_printed(self):
        code, _, err, conn = self.run_main(environ={})
        self.assertEqual((code, conn.calls), (2, []))
        self.assertIn(ev.ENV_VAR, err)
        bad = {ev.ENV_VAR: URL.replace("c1_model_reader", "postgres")}
        code, out, err, conn = self.run_main(environ=bad)
        self.assertEqual((code, conn.calls), (2, []))
        self.assertNotIn(SECRET, out + err)

        def failing_connect(url, **kwargs):
            raise RuntimeError(f"could not connect to {url}")
        for argv in ([], ["--check"]):
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = ev.main(argv, now=AFTER, connect=failing_connect, environ=ENV)
            self.assertEqual(code, 2)
            self.assertIn("database read failed (RuntimeError)", stderr.getvalue())
            self.assertNotIn(SECRET, stdout.getvalue() + stderr.getvalue())


class CheckTests(ExportTestCase):
    def test_check_prints_counts_only_and_exports_nothing(self):
        code, out, err, conn = self.run_main(["--check"])
        self.assertEqual(code, 0, err)
        self.assertIn(f"organization {HOLDOUT}: 2 channels, 9 rows before the cutoff", out)
        self.assertIn("nothing exported", out)
        self.assertNotIn("vidH", out)  # no observation, video or channel id
        self.assertNotIn("UChold", out)
        sqls = [sql for _, sql, _ in conn.calls]
        self.assertEqual(sqls[0], "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        self.assertIn(ev.CHECK_SQL, sqls)
        self.assertNotIn(ev.EXPORT_SQL, sqls)
        self.assertTrue(conn.rolled_back and conn.closed)
        self.assertEqual(list(self.results.iterdir()), [])

    def test_check_refuses_the_wrong_role_or_organization(self):
        for conn, message in ((FakeConn(role="postgres"), "effective role"),
                              (FakeConn(rows=sample_rows(org="derana")), "unexpected organizations")):
            code, _, err, _ = self.run_main(["--check"], conn=conn)
            self.assertEqual(code, 2)
            self.assertIn(message, err)
        self.assertEqual(list(self.results.iterdir()), [])


class VerifyTests(ExportTestCase):
    def test_verify_reads_no_database_and_detects_tampering(self):
        self.run_main()
        conn = FakeConn()
        code, out, _, _ = self.run_main(["--verify", str(self.folder)], conn=conn)
        self.assertEqual((code, conn.calls), (0, []))
        self.assertIn("OK evaluation_2026-12-13: 9 rows, 2 channels", out)
        table = pq.read_table(self.folder / ev.PARQUET_NAME)
        pq.write_table(table.slice(1), self.folder / ev.PARQUET_NAME)
        code, _, err, _ = self.run_main(["--verify", str(self.folder)])
        self.assertEqual(code, 2)
        self.assertIn("hash does not match", err)

    def test_a_training_freeze_or_an_edited_manifest_is_not_a_holdout_export(self):
        code, _, err, _ = self.run_main(conn=FakeConn(rows=sample_rows(org="derana")), main=freeze.main)
        self.assertEqual(code, 0, err)
        with self.assertRaisesRegex(ev.FreezeError, "not a holdout export"):
            ev.verify_export(self.results / freeze.FREEZE_NAME)
        self.run_main()
        path = self.folder / ev.MANIFEST_NAME
        manifest = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**manifest, "organizations": ["derana"]}), encoding="utf-8")
        with self.assertRaisesRegex(ev.FreezeError, "unexpected organizations"):
            ev.load_evaluation(self.folder)


if __name__ == "__main__":
    unittest.main()
