"""fresh_week_freeze.py (the fresh-week export) with a fake database connection and a temporary results folder.

TEST DATA (synthetic): invented channels and videos observed nightly at 02:01 Asia/Colombo from 13 to 29 Dec
2026, with no night on 25 Dec. connect is always injected and the environment is passed explicitly, so no
test opens a real connection or reads a real URL; nothing is written under research/component_1/results/.
"""
import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c1_fresh_week_freeze", ROOT / "research/component_1/preprocessing/fresh_week_freeze.py")
fw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fw)
freeze = fw.freeze

UTC = timezone.utc
SECRET = "SECRETPW0123"
URL = f"postgresql://c1_model_reader.abcdefghijklmnopqrst:{SECRET}@pooler.example.invalid:5432/postgres?sslmode=require"
ENV = {fw.ENV_VAR: URL}
AFTER = fw.CUTOFF + timedelta(days=1)
NIGHTS = [date(2026, 12, 13) + timedelta(days=i) for i in range(17)]  # 13..29 Dec Colombo; 29 Dec is after the cutoff


def observed_on(night):
    """02:01 Asia/Colombo on that date, i.e. 20:31 UTC the day before."""
    return datetime(night.year, night.month, night.day, 2, 1, tzinfo=fw.COLOMBO).astimezone(UTC)


def row(video, channel, observed, views, org="derana"):
    published = datetime(2026, 12, 12, 6, 0, tzinfo=UTC)
    run = uuid.uuid5(uuid.NAMESPACE_URL, observed.astimezone(UTC).isoformat())
    return (video, channel, org, observed, run, views, views // 10, None, published, 45, "24", observed,
            120_000, 9_000_000, 800)


def sample_rows(org="derana", skip=(date(2026, 12, 25),)):
    rows = []
    for i, night in enumerate(NIGHTS):
        if night in skip:
            continue
        observed = observed_on(night)
        rows += [row("vidF1", "UCfreshA", observed, 100 + i, org), row("vidF2", "UCfreshA", observed, 50 + i, org),
                 row("vidF3", "UCfreshB", observed, 7 + i, org)]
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
        elif sql == fw.COUNTS_SQL:
            self.result = [(len(before) + self.conn.count_offset,)]
        elif sql == fw.EXPORT_SQL:
            self.result = list(before)
        elif sql == fw.CHECK_SQL:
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
            code = (main or fw.main)(list(argv), now=now, connect=lambda *a, **k: conn, environ=environ)
        return code, stdout.getvalue(), stderr.getvalue(), conn

    @property
    def folder(self):
        return self.results / fw.EXPORT_NAME


class ConstantTests(unittest.TestCase):
    def test_sql_reads_the_training_view_with_freeze_py_statements(self):
        self.assertEqual((fw.EXPORT_SQL, fw.COUNTS_SQL), (freeze.EXPORT_SQL, freeze.COUNTS_SQL))
        self.assertIn("FROM c1.training_observations WHERE observed_at < %(cutoff)s", fw.CHECK_SQL)
        for sql in (fw.EXPORT_SQL, fw.COUNTS_SQL, fw.CHECK_SQL):
            self.assertNotIn("evaluation_observations", sql)
            for word in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "GRANT", "CREATE", "ALTER", "DROP"):
                self.assertNotIn(word, sql.upper())

    def test_fixed_cutoff_folder_and_organization(self):
        self.assertEqual(fw.CUTOFF.astimezone(UTC), datetime(2026, 12, 28, 18, 30, tzinfo=UTC))
        self.assertEqual(fw.EXPORT_NAME, "fresh_week_2026-12-28")
        self.assertEqual(fw.ORGANIZATIONS, {"derana"})
        self.assertEqual((fw.ROLE, fw.ENV_VAR, fw.VIEW), ("c1_model_reader", "C1_MODEL_DB_URL", "c1.training_observations"))
        self.assertEqual((fw.NIGHTS[0], fw.NIGHTS[-1], len(fw.NIGHTS)), (date(2026, 12, 14), date(2026, 12, 28), 15))
        self.assertEqual(fw.MISSED_NIGHT, date(2026, 12, 25))

    def test_freeze_py_is_unchanged_by_the_fresh_week_export(self):
        source = (ROOT / "research/component_1/preprocessing/freeze.py").read_text(encoding="utf-8")
        self.assertNotIn("fresh_week", source)
        self.assertEqual(freeze.CUTOFF.astimezone(UTC), datetime(2026, 12, 13, 18, 30, tzinfo=UTC))
        self.assertEqual((freeze.FREEZE_NAME, freeze.ORGANIZATIONS), ("freeze_2026-12-13", {"derana"}))

    def test_the_export_folder_is_git_ignored(self):
        try:
            result = subprocess.run(
                ["git", "check-ignore", "-q", f"research/component_1/results/{fw.EXPORT_NAME}/{fw.PARQUET_NAME}"],
                cwd=ROOT, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            self.skipTest("git is not available")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_script_never_edits_a_doc(self):
        source = (ROOT / "research/component_1/preprocessing/fresh_week_freeze.py").read_text(encoding="utf-8")
        self.assertNotIn("component_1_model_data.md\").write", source)
        self.assertNotIn("MODEL_DOC", source)
        self.assertEqual(source.count("write_text("), 1)  # the manifest only


class ExportTests(ExportTestCase):
    def test_exports_once_with_a_fresh_week_manifest_in_one_read_only_snapshot(self):
        code, out, err, conn = self.run_main()
        self.assertEqual(code, 0, err)
        manifest = json.loads((self.folder / fw.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual((manifest["fresh_week"], manifest["holdout"], manifest["practice"], manifest["note"]),
                         (True, False, False, fw.NOTE))
        self.assertEqual(manifest["source"], {"view": "c1.training_observations", "role": "c1_model_reader"})
        self.assertEqual(manifest["organizations"], ["derana"])
        self.assertEqual(manifest["cutoff"]["exclusive_utc"], "2026-12-28T18:30:00+00:00")
        self.assertEqual((manifest["rows"], manifest["channels"], manifest["videos"]), (45, 2, 3))  # 15 nights x 3
        self.assertEqual(manifest["files"]["parquet"], fw.PARQUET_NAME)
        self.assertEqual(manifest["files"]["parquet_sha256"], freeze.file_sha256(self.folder / fw.PARQUET_NAME))
        self.assertEqual(manifest["missed_night"]["confirmed"], True)
        self.assertEqual(len(manifest["observations_per_night"]), 15)
        sqls = [sql for _, sql, _ in conn.calls]
        self.assertEqual(sqls[0], "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        self.assertLess(sqls.index("SELECT current_user"), sqls.index(fw.EXPORT_SQL))
        self.assertEqual([p["cutoff"] for _, sql, p in conn.calls if sql == fw.EXPORT_SQL], [fw.CUTOFF])
        self.assertTrue(conn.rolled_back and conn.closed)
        manifest_again, table = fw.verify_export(self.folder)
        self.assertEqual(manifest_again["content_sha256"], freeze.content_sha256(table))
        frame, _ = fw.load_fresh_week()  # the default folder
        self.assertEqual((len(frame), set(frame["organization_id"])), (45, {"derana"}))
        self.assertLess(frame["observed_at"].max(), fw.CUTOFF)

    def test_prints_totals_hashes_and_nights_for_the_model_data_doc_without_ids(self):
        code, out, err, _ = self.run_main()
        self.assertEqual(code, 0, err)
        manifest = json.loads((self.folder / fw.MANIFEST_NAME).read_text(encoding="utf-8"))
        parquet, content = manifest["files"]["parquet_sha256"], manifest["content_sha256"]
        self.assertIn(f"parquet sha256 {parquet}", out)
        self.assertIn(f"content sha256 {content}", out)
        self.assertIn(f"| fresh_week_2026-12-28 | 45 | 2 | 3 | 15 | `{parquet}` | `{content}` |", out)
        self.assertIn("| Date | Rows | Runs | Videos |", out)
        self.assertIn("| 2026-12-14 | 3 | 1 | 3 |", out)
        self.assertIn("| 2026-12-25 | 0 | 0 | 0 |", out)
        self.assertIn("| 2026-12-28 | 3 | 1 | 3 |", out)
        self.assertNotIn("2026-12-13 |", out)  # outside the 14..28 Dec table
        self.assertIn("Missed night 2026-12-25: confirmed (0 rows, 0 runs;", out)
        for token in ("vidF", "UCfresh", SECRET):
            self.assertNotIn(token, out + err)

    def test_failed_checks_and_the_wrong_role_write_nothing(self):
        rows = sample_rows()
        cases = {
            "effective role": FakeConn(role="c1_dashboard_reader"),
            "view counted": FakeConn(count_offset=1),
            "unexpected organizations": FakeConn(rows=sample_rows(org="other_org")),
            "unexpected organizations ": FakeConn(rows=rows + [row("vidT", "UCother", rows[0][3], 5, org="other_org")]),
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
        before = (self.folder / fw.PARQUET_NAME).read_bytes()
        code, _, err, conn = self.run_main()
        self.assertEqual((code, conn.calls), (2, []))
        self.assertIn("never overwritten", err)
        self.assertEqual((self.folder / fw.PARQUET_NAME).read_bytes(), before)
        for now in (fw.CUTOFF - timedelta(seconds=1), freeze.CUTOFF + timedelta(days=1)):
            with tempfile.TemporaryDirectory() as other, patch.object(freeze, "RESULTS", Path(other)):
                conn = FakeConn()
                code, _, err, _ = self.run_main(conn=conn, now=now)
                self.assertEqual((code, conn.calls), (2, []))
                self.assertIn("has not passed", err)
                self.assertEqual(list(Path(other).iterdir()), [])

    def test_the_training_freeze_is_never_touched(self):
        training = self.results / freeze.FREEZE_NAME
        training.mkdir()
        (training / freeze.MANIFEST_NAME).write_text("SYNTHETIC training manifest", encoding="utf-8")
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual((training / freeze.MANIFEST_NAME).read_text(encoding="utf-8"), "SYNTHETIC training manifest")
        self.assertEqual(sorted(p.name for p in self.results.iterdir()), sorted([freeze.FREEZE_NAME, fw.EXPORT_NAME]))

    def test_reserved_folders_cannot_be_used(self):
        for name in (freeze.FREEZE_NAME, "evaluation_2026-12-13", "practice"):
            with self.subTest(name), self.assertRaises(fw.FreezeError):
                fw.check_out_dir(self.results / name)
        with self.assertRaises(fw.FreezeError):
            fw.check_out_dir(self.results.parent / fw.EXPORT_NAME)  # outside results/

    def test_missing_url_and_secrets_are_never_printed(self):
        code, _, err, conn = self.run_main(environ={})
        self.assertEqual((code, conn.calls), (2, []))
        self.assertIn(fw.ENV_VAR, err)
        bad = {fw.ENV_VAR: URL.replace("c1_model_reader", "postgres")}
        code, out, err, conn = self.run_main(environ=bad)
        self.assertEqual((code, conn.calls), (2, []))
        self.assertNotIn(SECRET, out + err)

        def failing_connect(url, **kwargs):
            raise RuntimeError(f"could not connect to {url}")
        for argv in ([], ["--check"]):
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = fw.main(argv, now=AFTER, connect=failing_connect, environ=ENV)
            self.assertEqual(code, 2)
            self.assertIn("database read failed (RuntimeError)", stderr.getvalue())
            self.assertNotIn(SECRET, stdout.getvalue() + stderr.getvalue())
        self.assertEqual(list(self.results.iterdir()), [])


class CheckTests(ExportTestCase):
    def test_check_prints_counts_only_and_exports_nothing(self):
        code, out, err, conn = self.run_main(["--check"])
        self.assertEqual(code, 0, err)
        self.assertIn("organization derana: 2 channels, 45 rows before the cutoff", out)
        self.assertIn("nothing exported", out)
        self.assertNotIn("vidF", out)
        self.assertNotIn("UCfresh", out)
        sqls = [sql for _, sql, _ in conn.calls]
        self.assertEqual(sqls[0], "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        self.assertIn(fw.CHECK_SQL, sqls)
        self.assertNotIn(fw.EXPORT_SQL, sqls)
        self.assertTrue(conn.rolled_back and conn.closed)
        self.assertEqual(list(self.results.iterdir()), [])

    def test_check_refuses_the_wrong_role_or_organization(self):
        for conn, message in ((FakeConn(role="postgres"), "effective role"),
                              (FakeConn(rows=sample_rows() + sample_rows(org="other_org")), "unexpected organizations")):
            code, _, err, _ = self.run_main(["--check"], conn=conn)
            self.assertEqual(code, 2)
            self.assertIn(message, err)
        self.assertEqual(list(self.results.iterdir()), [])


class VerifyTests(ExportTestCase):
    def test_verify_reads_no_database_prints_the_report_and_detects_tampering(self):
        self.run_main()
        conn = FakeConn()
        code, out, _, _ = self.run_main(["--verify", str(self.folder)], conn=conn)
        self.assertEqual((code, conn.calls), (0, []))
        self.assertIn("OK fresh_week_2026-12-28: 45 rows, 2 channels", out)
        self.assertIn("| 2026-12-25 | 0 | 0 | 0 |", out)
        self.assertIn("Missed night 2026-12-25: confirmed", out)
        table = pq.read_table(self.folder / fw.PARQUET_NAME)
        pq.write_table(table.slice(1), self.folder / fw.PARQUET_NAME)
        code, _, err, _ = self.run_main(["--verify", str(self.folder)])
        self.assertEqual(code, 2)
        self.assertIn("hash does not match", err)

    def test_a_training_freeze_is_not_a_fresh_week_export(self):
        code, _, err, _ = self.run_main(conn=FakeConn(), main=freeze.main)  # a training freeze of the same rows
        self.assertEqual(code, 0, err)
        with self.assertRaisesRegex(fw.FreezeError, "not a fresh-week export"):
            fw.verify_export(self.results / freeze.FREEZE_NAME)

    def test_edited_manifests_are_refused(self):
        self.run_main()
        path = self.folder / fw.MANIFEST_NAME
        original = json.loads(path.read_text(encoding="utf-8"))
        cases = {
            "not a fresh-week export": {"fresh_week": False},
            "holdout or practice": {"holdout": True},
            "holdout or practice ": {"practice": True},
            "unexpected organizations": {"organizations": ["other_org"]},
            "pre-registered cutoff": {"cutoff": {**original["cutoff"], "exclusive_utc": "2026-12-13T18:30:00+00:00"}},
            "not a fresh-week export ": {"source": {"view": "c1.evaluation_observations", "role": fw.ROLE}},
        }
        for message, change in cases.items():
            with self.subTest(message):
                path.write_text(json.dumps({**original, **change}), encoding="utf-8")
                with self.assertRaisesRegex(fw.FreezeError, message.strip()):
                    fw.load_fresh_week(self.folder)
        path.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(len(fw.load_fresh_week(self.folder)[0]), 45)


class NightTests(unittest.TestCase):
    def table(self, rows):
        return freeze.to_table([freeze.to_batch(rows)])

    def test_nights_count_rows_runs_and_videos_per_colombo_date(self):
        nights = {n["date"]: n for n in fw.observations_per_night(self.table(sample_rows()))}
        self.assertEqual(list(nights), [d.isoformat() for d in fw.NIGHTS])
        self.assertEqual(nights["2026-12-14"], {"date": "2026-12-14", "rows": 3, "runs": 1, "videos": 3})
        self.assertEqual(nights["2026-12-25"]["rows"], 0)

    def test_colombo_date_not_utc_date(self):
        late = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)  # 21 Dec 00:30 Colombo
        nights = {n["date"]: n["rows"] for n in fw.observations_per_night(self.table([row("vidF1", "UCfreshA", late, 1)]))}
        self.assertEqual((nights["2026-12-20"], nights["2026-12-21"]), (0, 1))

    def test_not_confirmed_when_25_dec_has_a_run_or_another_night_is_missing(self):
        with_25 = fw.missed_night(fw.observations_per_night(self.table(sample_rows(skip=()))))
        self.assertEqual((with_25["confirmed"], with_25["rows"], with_25["runs"]), (False, 3, 1))
        other = fw.missed_night(fw.observations_per_night(self.table(
            sample_rows(skip=(date(2026, 12, 25), date(2026, 12, 19))))))
        self.assertEqual((other["confirmed"], other["other_dates_without_observations"]), (False, ["2026-12-19"]))

    def test_report_says_not_confirmed_and_points_to_amendments(self):
        table = self.table([r for r in sample_rows(skip=()) if r[3] < fw.CUTOFF])
        manifest = {"freeze_id": fw.EXPORT_NAME, "first_observed_at": "a", "last_observed_at": "b",
                    "exported_at_utc": "c", "git_commit": "d", "cutoff": {"exclusive_asia_colombo": "e"},
                    "files": {"parquet_sha256": "f" * 64}, "content_sha256": "0" * 64, "rows": 48, "channels": 2,
                    "videos": 3, "runs": 16}
        text = fw.report(manifest, table)
        self.assertIn("Missed night 2026-12-25: NOT confirmed (3 rows, 1 runs on 2026-12-25;", text)
        self.assertIn("Amendments", text)


if __name__ == "__main__":
    unittest.main()
