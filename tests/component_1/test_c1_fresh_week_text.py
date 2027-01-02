"""text_backfill.py --fresh-week and text_features.load_fresh_week_text on a synthetic fresh-week export.

TEST DATA (synthetic): invented 11-character video ids, titles, descriptions and tags; two of the model
channels' ids (public YouTube channel ids, taken from the module) and one invented channel. send, sleep,
clock, the key file, the export folder and the output folder are always injected, and socket connections are
blocked, so no test can reach the network, read the real key file or any real export, or write under
research/component_1/results/.
"""
import contextlib
import importlib.util
import io
import json
import re
import socket
import subprocess
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "c1_text_features_for_fresh_week", ROOT / "research/component_1/preprocessing/text_features.py")
tf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tf)
tb = tf.text_backfill
fwf = tb.fresh_week_freeze
freeze = tb.freeze

_helpers = importlib.util.spec_from_file_location(
    "c1_text_backfill_helpers_for_fresh_week", ROOT / "tests/component_1/test_c1_text_backfill.py")
helpers = importlib.util.module_from_spec(_helpers)
_helpers.loader.exec_module(helpers)
FakeYouTube, KEY, write_freeze = helpers.FakeYouTube, helpers.KEY, helpers.write_freeze

UTC = timezone.utc
COLOMBO = freeze.COLOMBO
MODEL_A, MODEL_B = tb.FRESH_WEEK_CHANNELS[0], tb.FRESH_WEEK_CHANNELS[1]
OTHER = "UCnotAmodelChannel000000"
FETCH_DAY = datetime.fromisoformat(tb.FRESH_WEEK_FETCH_DATE).replace(hour=10, tzinfo=COLOMBO)


def colombo(day, hour=0, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=COLOMBO)


# (video id, channel, publish time): which are in the fresh week on a model channel is fixed here.
VIDEOS = [
    ("vidIN000001", MODEL_A, colombo(14)),  # first instant of the week: in
    ("vidIN000002", MODEL_A, colombo(17, 9)),  # in
    ("vidIN000003", MODEL_B, colombo(20, 23, 59)),  # last minute of the week: in
    ("vidIN000004", MODEL_B, colombo(19, 2)),  # in
    ("vidOUTearly", MODEL_A, colombo(13, 23, 59)),  # a minute before the week: out
    ("vidOUTlate1", MODEL_B, colombo(21)),  # first instant after the week: out
    ("vidOUTother", OTHER, colombo(16, 12)),  # in the week on a channel without a model: out
    ("vidOUTold01", MODEL_A, colombo(1, 12)),  # long before: out
]
SELECTED = sorted(v for v, c, p in VIDEOS if v.startswith("vidIN"))


def export_rows(views=lambda video, night: 100 + night, nights=range(12, 29), org="derana"):
    rows = []
    for night in nights:
        observed = colombo(night, 2, 1).astimezone(UTC)
        run = str(uuid.uuid5(uuid.NAMESPACE_URL, observed.isoformat()))
        for video, channel, published in VIDEOS:
            if observed < published.astimezone(UTC):
                continue  # a video is observed only after it is published
            rows.append((video, channel, org, observed, run, views(video, night), 10, 1, published.astimezone(UTC),
                         45, "24", observed, 120_000, 9_000_000, 800))
    return rows


def write_fresh(results, rows=None, **manifest_extra):
    """A synthetic fresh-week export written by fresh_week_freeze.write_export itself."""
    results.mkdir(parents=True, exist_ok=True)
    table = freeze.to_table([freeze.to_batch(export_rows() if rows is None else rows)])
    with patch.object(fwf.freeze, "RESULTS", results), patch.object(fwf.freeze, "git_commit", lambda: "test"):
        fwf.write_export(table, results / fwf.EXPORT_NAME, cutoff=fwf.CUTOFF,
                         exported_at=datetime(2026, 12, 29, 4, 0, tzinfo=UTC))
    folder = results / fwf.EXPORT_NAME
    if manifest_extra:
        path = folder / fwf.MANIFEST_NAME
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **manifest_extra}), encoding="utf-8")
    return folder


class FreshTestCase(unittest.TestCase):
    def setUp(self):
        blocked = OSError("tests must not open network connections")
        for target in ("socket.socket.connect", "socket.create_connection"):
            guard = patch(target, side_effect=blocked)
            guard.start()
            self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.fresh_dir = write_fresh(self.tmp / "results")
        self.out_dir = self.tmp / "text_backfill"
        self.key_path = self.tmp / "key.txt"
        self.key_path.write_text(KEY + "\n", encoding="utf-8")
        self.sleeps = []

    def run_main(self, send, *argv, now=FETCH_DAY, key_path=None, fresh_dir=None):
        out, err = io.StringIO(), io.StringIO()
        ticks = iter(now + timedelta(seconds=s) for s in range(10_000))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tb.main(list(argv), freeze_dir=self.tmp / "no-freeze", holdout_dir=self.tmp / "no-holdout",
                           fresh_dir=fresh_dir or self.fresh_dir, out_dir=self.out_dir,
                           key_path=key_path or self.key_path, send=send, sleep=self.sleeps.append,
                           clock=lambda: next(ticks))
        return code, out.getvalue(), err.getvalue()

    def assert_no_secret_or_text(self, *texts):
        for text in texts:
            self.assertNotIn(KEY, text)
            self.assertNotIn("SYNTHETIC", text)

    def assert_nothing_written(self):
        self.assertFalse(self.out_dir.exists() and any(self.out_dir.iterdir()))


class ConstantTests(unittest.TestCase):
    def test_the_week_and_the_ten_channels_are_the_plans(self):
        self.assertEqual(tb.FRESH_WEEK_START.astimezone(UTC), datetime(2026, 12, 13, 18, 30, tzinfo=UTC))
        self.assertEqual(tb.FRESH_WEEK_END.astimezone(UTC), datetime(2026, 12, 20, 18, 30, tzinfo=UTC))
        plan = (ROOT / "docs/component_1_fresh_week_plan.md").read_text(encoding="utf-8")
        run4 = plan.split("**run4_final**")[1].split("**run5_text**")[0]
        listed = re.findall(r"`models/similarity_weighted__(UC[\w-]{22})\.json`", run4)
        self.assertEqual(len(listed), 10)
        self.assertEqual(sorted(tb.FRESH_WEEK_CHANNELS), sorted(listed))
        self.assertEqual(len(set(tb.FRESH_WEEK_CHANNELS)), 10)

    def test_output_names_and_default_paths(self):
        self.assertRegex(tb.FRESH_WEEK_FETCH_DATE, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(tb.FRESH_OUT_NAME, f"derana_fresh_week_text_{tb.FRESH_WEEK_FETCH_DATE}.parquet")
        self.assertEqual(tb.FRESH_MANIFEST_NAME, f"derana_fresh_week_text_{tb.FRESH_WEEK_FETCH_DATE}.manifest.json")
        self.assertEqual(tb.FRESH_DIR, ROOT / "research/component_1/results/fresh_week_2026-12-28")
        self.assertEqual(tb.FRESH_ORGANIZATIONS, {"derana"})
        self.assertEqual(tf.load_fresh_week_text.__defaults__, (tf.TEXT_DIR, tb.FRESH_DIR))
        self.assertNotIn(tb.FRESH_OUT_NAME, (tb.OUT_NAME, tb.HOLDOUT_OUT_NAME))
        for name in (tb.FRESH_OUT_NAME, tb.FRESH_MANIFEST_NAME):
            try:
                result = subprocess.run(
                    ["git", "check-ignore", "-q", f"research/component_1/results/text_backfill/{name}"],
                    cwd=ROOT, capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                self.skipTest("git is not available")
            self.assertEqual(result.returncode, 0, f"{name} is not git-ignored")

    def test_the_key_file_is_the_same_as_the_other_modes(self):
        self.assertEqual(tb.KEY_PATH, Path(r"C:\Users\acer\c1_youtube_key.txt"))
        source = (ROOT / "research/component_1/preprocessing/text_backfill.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("c1_youtube_key.txt"), 1)


class SelectionTests(FreshTestCase):
    def test_selects_the_week_on_the_model_channels_in_id_order(self):
        videos, manifest = tb.load_fresh_week_videos(self.fresh_dir)
        self.assertEqual([v.video_id for v in videos], SELECTED)
        self.assertEqual(manifest["freeze_id"], "fresh_week_2026-12-28")
        self.assertEqual({v.video_id: v.published_at for v in videos},
                         {v: p.astimezone(UTC) for v, c, p in VIDEOS if v in SELECTED})

    def test_the_selection_reads_only_ids_channels_and_times(self):
        _, table = fwf.verify_export(self.fresh_dir)
        only = table.select(["video_id", "channel_id", "observed_at", "published_at"])
        self.assertEqual([v.video_id for v in tb.fresh_week_videos(only)], SELECTED)

    def test_views_and_later_nights_which_decide_labels_do_not_change_the_selection(self):
        for name, rows in {
            "other views": export_rows(views=lambda video, night: 10 ** 6 - night * 7 if "IN" in video else 3),
            "no snapshot after 21 Dec (no 7-day label)": export_rows(nights=range(12, 22)),
            "only two nights": export_rows(nights=(20, 21)),
        }.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                folder = write_fresh(Path(tmp) / "results", rows)
                videos, _ = tb.load_fresh_week_videos(folder)
                self.assertEqual([v.video_id for v in videos], SELECTED)

    def test_the_first_observation_decides_publish_time_and_channel(self):
        rows = export_rows()
        first = min(r[3] for r in rows if r[0] == "vidIN000002")
        moved = [r[:8] + (colombo(25).astimezone(UTC),) + r[9:] if r[0] == "vidIN000002" and r[3] > first else r
                 for r in rows]  # a later observation says another publish time: the first one counts
        videos = tb.fresh_week_videos(freeze.to_table([freeze.to_batch(moved)]))
        self.assertEqual([v.video_id for v in videos], SELECTED)

    def test_refuses_anything_but_the_verified_fresh_week_export(self):
        tampered = write_fresh(self.tmp / "t" / "results")
        doc = json.loads((tampered / fwf.MANIFEST_NAME).read_text(encoding="utf-8"))
        doc["content_sha256"] = "0" * 64
        (tampered / fwf.MANIFEST_NAME).write_text(json.dumps(doc), encoding="utf-8")
        cases = {
            "training freeze": write_freeze(self.tmp / "f" / freeze.FREEZE_NAME, 3),
            "other folder name": self.copy_as(self.fresh_dir, self.tmp / "o" / "fresh_week_2026-12-30"),
            "not marked fresh week": write_fresh(self.tmp / "a" / "results", fresh_week=False),
            "marked holdout": write_fresh(self.tmp / "b" / "results", holdout=True),
            "other cutoff": write_fresh(self.tmp / "c" / "results",
                                        cutoff={"exclusive_utc": "2026-12-13T18:30:00+00:00"}),
            "hash mismatch": tampered,
            "no video in the week": write_fresh(self.tmp / "d" / "results",
                                                [r for r in export_rows() if not r[0].startswith("vidIN")]),
        }
        for name, folder in cases.items():
            with self.subTest(name), self.assertRaises(tb.BackfillError):
                tb.load_fresh_week_videos(folder)

    def test_another_organization_is_refused_by_the_export_check(self):
        rows = export_rows(org="other_org")
        table = freeze.to_table([freeze.to_batch(rows)])
        with self.assertRaises(fwf.FreezeError):
            fwf.validate(table, len(rows), fwf.CUTOFF)

    @staticmethod
    def copy_as(source, target):
        target.mkdir(parents=True)
        for f in source.iterdir():
            (target / f.name).write_bytes(f.read_bytes())
        return target


class FetchTests(FreshTestCase):
    def test_dry_run_counts_the_selection_without_key_or_network(self):
        send = FakeYouTube()
        code, out, err = self.run_main(send, "--fresh-week", "--dry-run", key_path=self.tmp / "absent.txt",
                                       now=datetime(2026, 12, 30, tzinfo=UTC))  # any day: nothing is fetched
        self.assertEqual(code, 0, err)
        self.assertIn("videos in fresh_week_2026-12-28 (derana): 4", out)
        self.assertIn("of 8 videos in the export; no label used", out)
        self.assertIn(f"output: {tb.FRESH_OUT_NAME}", out)
        self.assertIn("dry run: 1 calls of up to 50 ids, 1 quota units", out)
        self.assertEqual(send.calls, [])
        self.assert_nothing_written()

    def test_fetch_writes_the_selected_videos_once_with_the_selection_in_the_manifest(self):
        send = FakeYouTube(missing={"vidIN000003"})
        with patch.object(tb, "load_videos", side_effect=AssertionError("the training freeze must not be read")), \
                patch.object(tb, "load_holdout_videos", side_effect=AssertionError("the holdout must not be read")):
            code, out, err = self.run_main(send, "--fresh-week")
        self.assertEqual(code, 0, err)
        self.assertEqual([send.ids(url) for url, _, _ in send.calls], [SELECTED])
        for url, headers, _ in send.calls:
            self.assertNotIn(KEY, url)
            self.assertEqual(headers["X-Goog-Api-Key"], KEY)
        self.assertEqual(sorted(p.name for p in self.out_dir.iterdir()), sorted([tb.FRESH_OUT_NAME, tb.FRESH_MANIFEST_NAME]))
        table = pq.read_table(self.out_dir / tb.FRESH_OUT_NAME)
        self.assertEqual(table.schema, tb.OUT_SCHEMA)
        self.assertEqual(table.column("video_id").to_pylist(), SELECTED)
        self.assertEqual(table.column("title").null_count, 1)
        self.assertIn("videos fetched: 3", out)
        self.assertIn("missing (deleted or private): 1", out)
        self.assert_no_secret_or_text(out, err)

        manifest_text = (self.out_dir / tb.FRESH_MANIFEST_NAME).read_text(encoding="utf-8")
        self.assert_no_secret_or_text(manifest_text)
        manifest = json.loads(manifest_text)
        export = freeze.read_manifest(self.fresh_dir)
        self.assertEqual(manifest["source"], {"freeze_id": "fresh_week_2026-12-28",
                                              "content_sha256": export["content_sha256"],
                                              "organizations": ["derana"], "videos": 8})
        self.assertEqual(manifest["selection"], {**tb.fresh_week_selection(), "videos": 4})
        self.assertIn("no label", manifest["selection"]["rule"])
        self.assertEqual(manifest["selection"]["channels"], sorted(tb.FRESH_WEEK_CHANNELS))
        self.assertIn("never for training or tuning", manifest["note"])

        send_again = FakeYouTube()
        code, _, err = self.run_main(send_again, "--fresh-week")
        self.assertEqual((code, send_again.calls), (2, []))
        self.assertIn("already exists", err)

    def test_a_fetch_on_another_day_is_refused_before_the_key_is_read(self):
        send = FakeYouTube()
        code, out, err = self.run_main(send, "--fresh-week", key_path=self.tmp / "absent.txt",
                                       now=FETCH_DAY + timedelta(days=1))
        self.assertEqual(code, 2)
        self.assertIn(f"named for a fetch on {tb.FRESH_WEEK_FETCH_DATE}", err)
        self.assertNotIn("no key file", err)
        self.assertEqual(send.calls, [])
        self.assert_nothing_written()
        late = datetime.fromisoformat(tb.FRESH_WEEK_FETCH_DATE).replace(hour=23, minute=59, tzinfo=COLOMBO)
        self.assertIsNone(tb.check_fetch_date(late.astimezone(UTC)))  # Colombo date, not UTC date

    def test_never_overwrites_and_refuses_before_any_call(self):
        self.out_dir.mkdir()
        (self.out_dir / tb.FRESH_MANIFEST_NAME).write_text("existing", encoding="utf-8")
        send = FakeYouTube()
        code, _, err = self.run_main(send, "--fresh-week", key_path=self.tmp / "absent.txt")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(send.calls, [])
        self.assertEqual((self.out_dir / tb.FRESH_MANIFEST_NAME).read_text(encoding="utf-8"), "existing")

    def test_quota_error_writes_nothing(self):
        send = FakeYouTube(script=[helpers.error(403, "quotaExceeded")])
        code, out, err = self.run_main(send, "--fresh-week")
        self.assertEqual(code, 3)
        self.assert_no_secret_or_text(out, err)
        self.assert_nothing_written()

    def test_holdout_and_fresh_week_cannot_be_combined(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_main(FakeYouTube(), "--holdout", "--fresh-week")

    def test_the_default_mode_never_reads_the_fresh_week_export(self):
        freeze_dir = write_freeze(self.tmp / "tf" / freeze.FREEZE_NAME, 60)
        out, err = io.StringIO(), io.StringIO()
        ticks = iter(FETCH_DAY + timedelta(seconds=s) for s in range(10_000))
        with patch.object(tb, "load_fresh_week_videos", side_effect=AssertionError("fresh week must not be read")), \
                patch.object(fwf, "verify_export", side_effect=AssertionError("fresh week must not be read")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tb.main([], freeze_dir=freeze_dir, fresh_dir=self.fresh_dir, out_dir=self.out_dir,
                           key_path=self.key_path, send=FakeYouTube(), sleep=self.sleeps.append, clock=lambda: next(ticks))
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(sorted(p.name for p in self.out_dir.iterdir()), sorted([tb.OUT_NAME, tb.MANIFEST_NAME]))
        self.assertNotIn("selection", json.loads((self.out_dir / tb.MANIFEST_NAME).read_text(encoding="utf-8")))


def write_fresh_text(out_dir, fresh_dir, ids=None, *, selection="default", missing=()):
    """A text file written by text_backfill.write_output in --fresh-week mode for the export in fresh_dir."""
    source = freeze.read_manifest(fresh_dir)
    ids = list(SELECTED if ids is None else ids)
    rows = {"video_id": ids, "title": [], "description": [], "tags": [], "fetched_at": []}
    for v in ids:
        gone = v in set(missing)
        rows["title"].append(None if gone else f"SYNTHETIC-TITLE-{v}")
        rows["description"].append(None if gone else f"SYNTHETIC-DESCRIPTION-{v}")
        rows["tags"].append(None if gone else ["SYNTHETIC-TAG"])
        rows["fetched_at"].append(FETCH_DAY.astimezone(UTC))
    table = pa.table({name: pa.array(rows[name], type=tb.OUT_SCHEMA.field(name).type) for name in tb.OUT_SCHEMA.names},
                     schema=tb.OUT_SCHEMA)
    gone = len(set(missing) & set(ids))
    counts = {"requested": len(ids), "fetched": len(ids) - gone, "missing": gone, "empty_title": 0,
              "empty_description": 0, "no_tags": 0, "published_differs": 0}
    usage = tb.Usage()
    usage.requests = 1
    if selection == "default":
        selection = {**tb.fresh_week_selection(), "videos": len(ids)}
    out_dir.mkdir(parents=True, exist_ok=True)
    tb.write_output(table, counts, usage, source, out_dir / tb.FRESH_OUT_NAME, out_dir / tb.FRESH_MANIFEST_NAME,
                    started=FETCH_DAY, finished=FETCH_DAY + timedelta(minutes=1), mode=tb.FRESH_WEEK,
                    selection=selection)
    return out_dir / tb.FRESH_OUT_NAME, out_dir / tb.FRESH_MANIFEST_NAME


class LoaderTests(FreshTestCase):
    def test_a_matching_file_loads(self):
        write_fresh_text(self.out_dir, self.fresh_dir, missing={"vidIN000004"})
        table, manifest, source = tf.load_fresh_week_text(self.out_dir, self.fresh_dir)
        self.assertEqual(table.column("video_id").to_pylist(), SELECTED)
        self.assertEqual(source["freeze_id"], "fresh_week_2026-12-28")
        self.assertEqual(tf.text_features(table)["text_missing"].sum(), 1)

    def test_ids_must_equal_the_selection_in_id_order(self):
        all_ids = sorted({v for v, _, _ in VIDEOS})
        cases = {
            "every export video": all_ids,
            "one selected video dropped": SELECTED[1:],
            "an extra video": sorted(SELECTED + ["vidOUTother"]),
            "not in id order": list(reversed(SELECTED)),
        }
        for name, ids in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                write_fresh_text(Path(tmp), self.fresh_dir, ids)
                with self.assertRaisesRegex(tf.TextError, "video ids|selection"):
                    tf.load_fresh_week_text(Path(tmp), self.fresh_dir)

    def test_the_selection_rule_must_be_recorded(self):
        cases = {
            "no selection": None,
            "other channels": {**tb.fresh_week_selection(), "channels": [MODEL_A], "videos": 4},
            "other week": {**tb.fresh_week_selection(), "published_before_utc": "2026-12-27T18:30:00+00:00",
                           "videos": 4},
            "other count": {**tb.fresh_week_selection(), "videos": 5},
        }
        for name, selection in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                write_fresh_text(Path(tmp), self.fresh_dir, selection=selection)
                with self.assertRaisesRegex(tf.TextError, "selection"):
                    tf.load_fresh_week_text(Path(tmp), self.fresh_dir)

    def test_hashes_and_source_are_checked(self):
        cases = {
            "content hash": lambda d: d.update(content_sha256="0" * 64),
            "source export": lambda d: d["source"].update(freeze_id="freeze_2026-12-13"),
            "source content": lambda d: d["source"].update(content_sha256="0" * 64),
            "organizations": lambda d: d["source"].update(organizations=["other_org"]),
        }
        for name, change in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                _, manifest_path = write_fresh_text(Path(tmp), self.fresh_dir)
                doc = json.loads(manifest_path.read_text(encoding="utf-8"))
                change(doc)
                manifest_path.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaises(tf.TextError) as caught:
                    tf.load_fresh_week_text(Path(tmp), self.fresh_dir)
                self.assertNotIn("SYNTHETIC", str(caught.exception))

    def test_the_export_itself_is_verified_and_the_training_freeze_is_refused(self):
        write_fresh_text(self.out_dir, self.fresh_dir)
        with self.assertRaises(tf.TextError):
            tf.load_fresh_week_text(self.out_dir, write_freeze(self.tmp / "f" / freeze.FREEZE_NAME, 3))
        (self.fresh_dir / fwf.PARQUET_NAME).write_bytes(b"not the export")
        with self.assertRaises(tf.TextError):
            tf.load_fresh_week_text(self.out_dir, self.fresh_dir)

    def test_the_loader_opens_only_the_fresh_week_file(self):
        write_fresh_text(self.out_dir, self.fresh_dir)
        opened = []
        real = tf.verify_text
        with patch.object(tf, "verify_text", side_effect=lambda p, m: opened.append((p.name, m.name)) or real(p, m)):
            tf.load_fresh_week_text(self.out_dir, self.fresh_dir)
        self.assertEqual(opened, [(tb.FRESH_OUT_NAME, tb.FRESH_MANIFEST_NAME)])

    def test_check_command_prints_counts_and_hashes_only(self):
        _, manifest_path = write_fresh_text(self.out_dir, self.fresh_dir, missing={"vidIN000001"})
        out, err = io.StringIO(), io.StringIO()
        with patch.object(tf, "text_features", side_effect=AssertionError("no feature is computed")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tf.main(["--check", "--fresh-week"], text_dir=self.out_dir, fresh_dir=self.fresh_dir,
                           freeze_dir=self.tmp / "absent", holdout_dir=self.tmp / "absent")
        self.assertEqual(code, 0, err.getvalue())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertIn(f"parquet sha256 {manifest['files']['parquet_sha256']}: matches the manifest", out.getvalue())
        self.assertIn("video ids equal the fresh-week selection of fresh_week_2026-12-28 exactly (4 of 8 videos)",
                      out.getvalue())
        self.assertIn("returned by the API 3, not returned 1", out.getvalue())
        self.assertNotIn("SYNTHETIC", out.getvalue() + err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            tf.main(["--check", "--holdout", "--fresh-week"])


if __name__ == "__main__":
    unittest.main()
