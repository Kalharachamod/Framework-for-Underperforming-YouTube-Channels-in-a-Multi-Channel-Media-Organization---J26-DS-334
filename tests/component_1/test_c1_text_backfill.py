"""text_backfill.py with a fake HTTP transport, a synthetic freeze and a temporary output folder.

TEST DATA (synthetic): invented 11-character video ids, titles, descriptions and tags.
send, sleep, clock, the key file, the freeze folder and the output folder are always injected,
and socket connections are blocked, so no test can reach the network, read the real key file,
read the real freeze or the holdout export, or write under research/component_1/results/.
"""
import contextlib
import importlib.util
import io
import json
import socket
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "c1_text_backfill", ROOT / "research/component_1/preprocessing/text_backfill.py")
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)
freeze = tb.freeze

UTC = timezone.utc
KEY = "AIzaSyTESTKEY0123456789abcdefghijklmnop"
PUBLISHED = datetime(2026, 11, 1, 6, 0, tzinfo=UTC)
NOW = datetime(2026, 12, 29, 4, 0, tzinfo=UTC)


def vid(n):
    return f"vid{n:08d}"  # 11 characters, like a YouTube id


def title(v):
    return f"SYNTHETIC-TITLE-{v}"


def description(v):
    return f"SYNTHETIC-DESCRIPTION-{v}"


def tag(v):
    return f"SYNTHETIC-TAG-{v}"


def write_freeze(folder, n_videos=120, *, org="derana", freeze_id=None, **manifest_extra):
    """A small freeze with freeze.py's schema and a matching manifest; org may be a tuple, cycled over videos."""
    orgs = org if isinstance(org, tuple) else (org,)
    rows = []
    for night in range(2):
        observed = datetime(2026, 12, 10 + night, 20, 31, tzinfo=UTC)
        run = str(uuid.uuid5(uuid.NAMESPACE_URL, observed.isoformat()))
        for n in range(n_videos):
            rows.append((vid(n), "UCchanA" if n % 2 else "UCchanB", orgs[n % len(orgs)], observed, run,
                         100 + n, 10, 1, PUBLISHED, 45, "24", observed, 120_000, 9_000_000, 800))
    table = freeze.to_table([freeze.to_batch(rows)])
    folder.mkdir(parents=True)
    pq.write_table(table, folder / freeze.PARQUET_NAME)
    manifest = {
        "freeze_id": freeze_id or folder.name, "practice": False, "note": "training data freeze",
        "source": {"view": freeze.VIEW, "role": freeze.ROLE},
        "cutoff": {"exclusive_utc": freeze.CUTOFF.astimezone(UTC).isoformat()},
        **freeze.summarize(table),
        "files": {"parquet": freeze.PARQUET_NAME, "parquet_sha256": freeze.file_sha256(folder / freeze.PARQUET_NAME)},
        "content_sha256": freeze.content_sha256(table),
    }
    manifest.update(manifest_extra)
    (folder / freeze.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def write_holdout(folder, n_videos=120, *, org="capital_maharaja", **manifest_extra):
    """A small holdout export, marked as evaluation_freeze.py marks it."""
    extra = {"holdout": True, "source": {"view": "c1.evaluation_observations", "role": freeze.ROLE}}
    extra.update(manifest_extra)
    return write_freeze(folder, n_videos, org=org, **extra)


class FakeYouTube:
    """Answers videos.list from the requested ids; `script` holds responses to send first."""

    def __init__(self, missing=(), empty_description=(), no_tags=(), other_published=(), script=()):
        self.missing, self.empty_description = set(missing), set(empty_description)
        self.no_tags, self.other_published = set(no_tags), set(other_published)
        self.script, self.calls = list(script), []

    def ids(self, url):
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        return query["id"].split(",")

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers), timeout))
        if self.script:
            step = self.script.pop(0)
            if isinstance(step, Exception):
                raise step
            return step
        items = []
        for v in self.ids(url):
            if v in self.missing:
                continue
            snippet = {"title": title(v), "publishedAt": "2026-11-01T06:00:00Z"}
            if v not in self.empty_description:
                snippet["description"] = description(v)
            else:
                snippet["description"] = ""
            if v not in self.no_tags:
                snippet["tags"] = [tag(v), "SYNTHETIC-TAG-shared"]
            if v in self.other_published:
                snippet["publishedAt"] = "2026-11-02T06:00:00Z"
            items.append({"id": v, "snippet": snippet})
        return 200, {"content-type": "application/json"}, json.dumps({"items": items}).encode()


def error(status, reason=None, headers=None):
    body = {"error": {"code": status, "message": "SYNTHETIC-ERROR-MESSAGE",
                      "errors": [{"reason": reason, "message": "SYNTHETIC-ERROR-MESSAGE"}] if reason else []}}
    return status, headers or {}, json.dumps(body).encode()


class BackfillTestCase(unittest.TestCase):
    def setUp(self):
        blocked = OSError("tests must not open network connections")
        for target in ("socket.socket.connect", "socket.create_connection"):
            guard = patch(target, side_effect=blocked)
            guard.start()
            self.addCleanup(guard.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.freeze_dir = write_freeze(self.tmp / freeze.FREEZE_NAME)
        self.out_dir = self.tmp / "text_backfill"
        self.key_path = self.tmp / "key.txt"
        self.key_path.write_text(KEY + "\n", encoding="utf-8")
        self.sleeps = []

    def run_main(self, send, *argv, key_path=None, freeze_dir=None, holdout_dir=None):
        out, err = io.StringIO(), io.StringIO()
        ticks = iter(NOW + timedelta(seconds=s) for s in range(10_000))
        holdout_dir = holdout_dir or getattr(self, "holdout_dir", self.tmp / "no-holdout-export")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tb.main(list(argv), freeze_dir=freeze_dir or self.freeze_dir, holdout_dir=holdout_dir,
                           out_dir=self.out_dir,
                           key_path=key_path or self.key_path, send=send, sleep=self.sleeps.append,
                           clock=lambda: next(ticks))
        return code, out.getvalue(), err.getvalue()

    def assert_no_secret_or_text(self, *texts):
        for text in texts:
            self.assertNotIn(KEY, text)
            self.assertNotIn("SYNTHETIC", text)

    def assert_nothing_written(self):
        self.assertFalse(self.out_dir.exists() and any(self.out_dir.iterdir()))


class InputTests(BackfillTestCase):
    def test_loads_sorted_unique_videos_from_the_training_freeze(self):
        videos, manifest = tb.load_videos(self.freeze_dir)
        self.assertEqual([v.video_id for v in videos], sorted(vid(n) for n in range(120)))
        self.assertEqual(manifest["videos"], 120)
        self.assertTrue(all(v.published_at == PUBLISHED for v in videos))

    def test_refuses_the_holdout_export_and_other_organizations(self):
        cases = {
            "holdout flag": write_freeze(self.tmp / "a" / freeze.FREEZE_NAME, 3, holdout=True),
            "evaluation id": write_freeze(self.tmp / "evaluation_2026-12-13", 3),
            "other organization": write_freeze(self.tmp / "b" / freeze.FREEZE_NAME, 3, org="capital_maharaja"),
            "practice": write_freeze(self.tmp / "c" / freeze.FREEZE_NAME, 3, practice=True),
            "other view": write_freeze(self.tmp / "d" / freeze.FREEZE_NAME, 3,
                                       source={"view": "c1.evaluation_observations", "role": freeze.ROLE}),
        }
        for name, folder in cases.items():
            with self.subTest(name), self.assertRaises(tb.BackfillError):
                tb.load_videos(folder)

    def test_refuses_a_freeze_whose_hash_does_not_match(self):
        manifest = json.loads((self.freeze_dir / freeze.MANIFEST_NAME).read_text(encoding="utf-8"))
        manifest["content_sha256"] = "0" * 64
        (self.freeze_dir / freeze.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(tb.BackfillError, "content does not match"):
            tb.load_videos(self.freeze_dir)

    def test_read_key_strips_and_never_quotes_the_file(self):
        self.key_path.write_text("\ufeff  " + KEY + "  \n", encoding="utf-8")
        self.assertEqual(tb.read_key(self.key_path), KEY)
        bad = "not a key: has spaces SYNTHETIC"
        self.key_path.write_text(bad, encoding="utf-8")
        with self.assertRaises(tb.BackfillError) as caught:
            tb.read_key(self.key_path)
        self.assertNotIn("SYNTHETIC", str(caught.exception))
        with self.assertRaisesRegex(tb.BackfillError, "no key file"):
            tb.read_key(self.tmp / "absent.txt")

    def test_defaults_are_the_requested_paths(self):
        self.assertEqual(tb.KEY_PATH, Path(r"C:\Users\acer\c1_youtube_key.txt"))
        self.assertEqual(tb.FREEZE_DIR, freeze.RESULTS / "freeze_2026-12-13")
        self.assertEqual(tb.OUT_DIR / tb.OUT_NAME,
                         ROOT / "research/component_1/results/text_backfill/derana_text_2026-12-29.parquet")
        self.assertEqual(tb.FIELDS, "items(id,snippet(title,description,tags,publishedAt))")
        self.assertEqual((tb.PART, tb.BATCH_SIZE), ("snippet", 50))

    def test_output_folder_is_git_ignored(self):
        self.assertIn("results/text_backfill/",
                      (ROOT / "research/component_1/.gitignore").read_text(encoding="utf-8").splitlines())
        for name in (tb.OUT_NAME, tb.MANIFEST_NAME, tb.HOLDOUT_OUT_NAME, tb.HOLDOUT_MANIFEST_NAME):
            try:
                result = subprocess.run(
                    ["git", "check-ignore", "-q", f"research/component_1/results/text_backfill/{name}"],
                    cwd=ROOT, capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                self.skipTest("git is not available")
            self.assertEqual(result.returncode, 0, f"{name} is not git-ignored {result.stderr}")


class DryRunTests(BackfillTestCase):
    def test_dry_run_counts_calls_and_quota_without_key_or_network(self):
        send = FakeYouTube()
        code, out, err = self.run_main(send, "--dry-run", key_path=self.tmp / "absent.txt")
        self.assertEqual(code, 0, err)
        self.assertIn("videos in freeze_2026-12-13 (derana): 120", out)
        self.assertIn("dry run: 3 calls of up to 50 ids, 3 quota units", out)
        self.assertEqual(send.calls, [])
        self.assert_nothing_written()

    def test_plan_for_the_real_freeze_size(self):
        self.assertEqual(tb.plan(7220), (145, 145))
        self.assertEqual(tb.plan(50), (1, 1))
        self.assertEqual(tb.plan(51), (2, 2))


class RunTests(BackfillTestCase):
    def test_fetches_in_batches_and_saves_one_row_per_video(self):
        send = FakeYouTube(missing={vid(3), vid(77)}, empty_description={vid(5)}, no_tags={vid(6), vid(7)},
                           other_published={vid(8)})
        code, out, err = self.run_main(send)
        self.assertEqual(code, 0, err)
        self.assertEqual([len(send.ids(url)) for url, _, _ in send.calls], [50, 50, 20])
        self.assertEqual(self.sleeps, [tb.PAUSE_SECONDS, tb.PAUSE_SECONDS])

        table = pq.read_table(self.out_dir / tb.OUT_NAME)
        self.assertEqual(table.schema, tb.OUT_SCHEMA)
        self.assertEqual(table.column_names, ["video_id", "title", "description", "tags", "fetched_at"])
        rows = {r["video_id"]: r for r in table.to_pylist()}
        self.assertEqual(len(rows), 120)
        self.assertEqual(rows[vid(0)]["title"], title(vid(0)))
        self.assertEqual(rows[vid(0)]["description"], description(vid(0)))
        self.assertEqual(rows[vid(0)]["tags"], [tag(vid(0)), "SYNTHETIC-TAG-shared"])
        self.assertEqual(rows[vid(5)]["description"], "")
        self.assertEqual(rows[vid(6)]["tags"], [])
        for missing in (vid(3), vid(77)):
            self.assertEqual((rows[missing]["title"], rows[missing]["description"], rows[missing]["tags"]),
                             (None, None, None))
        self.assertTrue(all(r["fetched_at"].tzinfo is not None for r in rows.values()))

        self.assertIn("videos fetched: 118", out)
        self.assertIn("missing (deleted or private): 2", out)
        self.assertIn("empty descriptions: 1", out)
        self.assertIn("without tags: 2", out)
        self.assertIn("publish time differs from the freeze: 1", out)
        self.assertIn("quota used: 3 units (3 requests, 3 planned)", out)
        self.assert_no_secret_or_text(out, err)

        manifest_text = (self.out_dir / tb.MANIFEST_NAME).read_text(encoding="utf-8")
        self.assert_no_secret_or_text(manifest_text)
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest["counts"]["missing"], 2)
        self.assertEqual(manifest["quota_units"], 3)
        self.assertEqual(manifest["files"]["parquet_sha256"], freeze.file_sha256(self.out_dir / tb.OUT_NAME))
        self.assertEqual([p.name for p in self.out_dir.iterdir()].count(tb.OUT_NAME), 1)
        self.assertFalse(list(self.out_dir.glob(".*partial")))

    def test_key_goes_in_the_header_never_in_the_url(self):
        send = FakeYouTube()
        self.run_main(send)
        for url, headers, timeout in send.calls:
            self.assertNotIn(KEY, url)
            self.assertNotIn("key=", url)
            self.assertEqual(headers["X-Goog-Api-Key"], KEY)
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            self.assertEqual(set(query), {"part", "id", "fields"})
            self.assertEqual((query["part"], query["fields"]), (tb.PART, tb.FIELDS))
            self.assertTrue(url.startswith("https://www.googleapis.com/youtube/v3/videos?"))
            self.assertEqual(timeout, tb.TIMEOUT_SECONDS)

    def test_never_overwrites_and_refuses_before_reading_the_key(self):
        self.out_dir.mkdir()
        (self.out_dir / tb.OUT_NAME).write_bytes(b"existing")
        send = FakeYouTube()
        code, out, err = self.run_main(send, key_path=self.tmp / "absent.txt")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(send.calls, [])
        self.assertEqual((self.out_dir / tb.OUT_NAME).read_bytes(), b"existing")

    def test_refuses_a_holdout_folder_before_any_call(self):
        holdout = write_freeze(self.tmp / "h" / freeze.FREEZE_NAME, 3, org="capital_maharaja")
        send = FakeYouTube()
        code, _, err = self.run_main(send, freeze_dir=holdout)
        self.assertEqual(code, 2)
        self.assertIn("organization other than derana", err)
        self.assertEqual(send.calls, [])


class RetryTests(BackfillTestCase):
    def test_transient_errors_are_retried_with_growing_pauses(self):
        send = FakeYouTube(script=[error(500), error(503), urllib.error.URLError("SYNTHETIC-NETWORK"),
                                   error(403, "rateLimitExceeded")])
        code, out, err = self.run_main(send)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sleeps[:4], [2, 4, 8, 16])
        self.assertIn("quota used: 7 units (7 requests, 3 planned)", out)
        self.assert_no_secret_or_text(out, err)

    def test_retry_after_is_honoured_up_to_a_limit(self):
        send = FakeYouTube(script=[error(429, headers={"Retry-After": "7"}),
                                   error(429, headers={"retry-after": "600"})])
        code, _, err = self.run_main(send)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sleeps[:2], [7, tb.MAX_RETRY_AFTER])

    def test_gives_up_after_six_attempts_and_writes_nothing(self):
        send = FakeYouTube(script=[error(500)] * 6)
        code, out, err = self.run_main(send)
        self.assertEqual(code, 2)
        self.assertIn("gave up after 6 attempts: HTTP 500", err)
        self.assertIn("quota used: 6 units (6 requests)", err)
        self.assertEqual(len(send.calls), 6)
        self.assert_no_secret_or_text(out, err)
        self.assert_nothing_written()

    def test_quota_error_stops_at_once(self):
        ok = FakeYouTube()
        first = ok(f"{tb.API_URL}?id={','.join(vid(n) for n in range(50))}", {}, 1)
        send = FakeYouTube(script=[first, error(403, "quotaExceeded")])
        code, out, err = self.run_main(send)
        self.assertEqual(code, 3)
        self.assertIn("YouTube quota exceeded: HTTP 403 (quotaExceeded)", err)
        self.assertIn("quota used: 2 units (2 requests)", err)
        self.assertEqual(len(send.calls), 2)
        self.assertEqual(self.sleeps, [tb.PAUSE_SECONDS])
        self.assert_no_secret_or_text(out, err)
        self.assert_nothing_written()

    def test_other_client_errors_are_not_retried(self):
        for status, reason in ((400, "keyInvalid"), (403, "forbidden"), (404, None), (302, None)):
            with self.subTest(status=status):
                self.sleeps.clear()
                send = FakeYouTube(script=[error(status, reason)])
                code, out, err = self.run_main(send)
                self.assertEqual(code, 2)
                self.assertIn(f"request rejected: HTTP {status}", err)
                self.assertEqual(len(send.calls), 1)
                self.assertEqual(self.sleeps, [])
                self.assert_no_secret_or_text(out, err)
                self.assert_nothing_written()

    def test_unexpected_responses_are_refused_without_quoting_them(self):
        bad = [
            (200, {}, b"SYNTHETIC not json"),
            (200, {}, json.dumps({"items": [{"id": "vidUNASKED1", "snippet": {"title": "SYNTHETIC"}}]}).encode()),
            (200, {}, json.dumps({"items": [{"id": vid(0), "snippet": {"title": ["SYNTHETIC"]}}]}).encode()),
            (200, {}, json.dumps({"items": [{"id": vid(0), "snippet": {}}, {"id": vid(0), "snippet": {}}]}).encode()),
        ]
        for response in bad:
            with self.subTest(body=response[2][:20]):
                code, out, err = self.run_main(FakeYouTube(script=[response]))
                self.assertEqual(code, 2)
                self.assert_no_secret_or_text(out, err)
                self.assert_nothing_written()

    def test_a_response_without_items_means_all_missing(self):
        send = FakeYouTube(script=[(200, {}, b"{}")])
        code, out, err = self.run_main(send)
        self.assertEqual(code, 0, err)
        self.assertIn("missing (deleted or private): 50", out)


class HoldoutTests(BackfillTestCase):
    """--holdout: the Capital Maharaja videos of a synthetic holdout export, never mixed with Derana."""

    def setUp(self):
        super().setUp()
        self.holdout_dir = write_holdout(self.tmp / "evaluation_2026-12-13", 70)

    def test_defaults_are_the_requested_paths(self):
        self.assertEqual(tb.HOLDOUT_DIR, freeze.RESULTS / "evaluation_2026-12-13")
        self.assertEqual(tb.OUT_DIR / tb.HOLDOUT_OUT_NAME,
                         ROOT / "research/component_1/results/text_backfill/capital_maharaja_text_2026-12-29.parquet")
        self.assertEqual(tb.HOLDOUT_ORGANIZATIONS, {"capital_maharaja"})
        self.assertEqual(tb.evaluation_freeze.ORGANIZATIONS, {"capital_maharaja"})

    def test_loads_sorted_videos_through_the_export_checks(self):
        with patch.object(tb.evaluation_freeze, "verify_export", wraps=tb.evaluation_freeze.verify_export) as verify:
            videos, manifest = tb.load_holdout_videos(self.holdout_dir)
        verify.assert_called_once_with(self.holdout_dir)
        self.assertEqual([v.video_id for v in videos], sorted(vid(n) for n in range(70)))
        self.assertEqual((manifest["freeze_id"], manifest["videos"]), ("evaluation_2026-12-13", 70))

    def test_refuses_anything_but_the_capital_maharaja_holdout_export(self):
        manifest_hash = write_holdout(self.tmp / "h1" / "evaluation_2026-12-13", 3)
        doc = json.loads((manifest_hash / freeze.MANIFEST_NAME).read_text(encoding="utf-8"))
        doc["content_sha256"] = "0" * 64
        (manifest_hash / freeze.MANIFEST_NAME).write_text(json.dumps(doc), encoding="utf-8")
        cases = {
            "training freeze": self.freeze_dir,
            "derana export": write_holdout(self.tmp / "h2" / "evaluation_2026-12-13", 3, org="derana"),
            "mixed organizations": write_holdout(self.tmp / "h3" / "evaluation_2026-12-13", 4,
                                                 org=("capital_maharaja", "derana")),
            "other folder name": write_holdout(self.tmp / "evaluation_2026-12-20", 3),
            "not marked holdout": write_holdout(self.tmp / "h4" / "evaluation_2026-12-13", 3, holdout=False),
            "practice": write_holdout(self.tmp / "h5" / "evaluation_2026-12-13", 3, practice=True),
            "other cutoff": write_holdout(self.tmp / "h6" / "evaluation_2026-12-13", 3,
                                          cutoff={"exclusive_utc": "2026-12-20T18:30:00+00:00"}),
            "hash mismatch": manifest_hash,
        }
        for name, folder in cases.items():
            with self.subTest(name), self.assertRaises(tb.BackfillError):
                tb.load_holdout_videos(folder)

    def test_holdout_dry_run_counts_calls_and_quota_without_key_or_network(self):
        send = FakeYouTube()
        code, out, err = self.run_main(send, "--holdout", "--dry-run", key_path=self.tmp / "absent.txt")
        self.assertEqual(code, 0, err)
        self.assertIn("videos in evaluation_2026-12-13 (capital_maharaja): 70", out)
        self.assertIn("dry run: 2 calls of up to 50 ids, 2 quota units", out)
        self.assertEqual(send.calls, [])
        self.assert_nothing_written()

    def test_holdout_run_writes_only_the_capital_maharaja_file(self):
        send = FakeYouTube(missing={vid(1)}, empty_description={vid(2), vid(3)}, other_published={vid(4)})
        with patch.object(tb, "load_videos", side_effect=AssertionError("the training freeze must not be read")):
            code, out, err = self.run_main(send, "--holdout")
        self.assertEqual(code, 0, err)
        self.assertEqual([len(send.ids(url)) for url, _, _ in send.calls], [50, 20])
        for url, headers, _ in send.calls:
            self.assertNotIn(KEY, url)
            self.assertEqual(headers["X-Goog-Api-Key"], KEY)
        self.assertEqual(sorted(p.name for p in self.out_dir.iterdir()),
                         sorted([tb.HOLDOUT_OUT_NAME, tb.HOLDOUT_MANIFEST_NAME]))

        table = pq.read_table(self.out_dir / tb.HOLDOUT_OUT_NAME)
        self.assertEqual(table.schema, tb.OUT_SCHEMA)
        self.assertEqual(table.column("video_id").to_pylist(), sorted(vid(n) for n in range(70)))
        self.assertEqual(table.column("title").null_count, 1)

        self.assertIn("videos fetched: 69", out)
        self.assertIn("missing (deleted or private): 1", out)
        self.assertIn("empty descriptions: 2", out)
        self.assertIn("publish time differs from the export: 1", out)
        self.assertIn("quota used: 2 units (2 requests, 2 planned)", out)
        self.assertIn(f"written: text_backfill/{tb.HOLDOUT_OUT_NAME}", out)
        self.assert_no_secret_or_text(out, err)

        manifest_text = (self.out_dir / tb.HOLDOUT_MANIFEST_NAME).read_text(encoding="utf-8")
        self.assert_no_secret_or_text(manifest_text)
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest["source"]["freeze_id"], "evaluation_2026-12-13")
        self.assertEqual(manifest["source"]["organizations"], ["capital_maharaja"])
        self.assertIn("never for training or tuning", manifest["note"])

    def test_default_mode_never_reads_the_holdout_export(self):
        with patch.object(tb, "load_holdout_videos", side_effect=AssertionError("holdout must not be read")), \
                patch.object(tb.evaluation_freeze, "verify_export", side_effect=AssertionError("holdout must not be read")):
            code, out, err = self.run_main(FakeYouTube())
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in self.out_dir.iterdir()), sorted([tb.OUT_NAME, tb.MANIFEST_NAME]))
        self.assertIn("videos in freeze_2026-12-13 (derana): 120", out)
        self.assertIn("publish time differs from the freeze: 0", out)

    def test_holdout_never_overwrites_and_refuses_before_any_call(self):
        self.out_dir.mkdir()
        (self.out_dir / tb.HOLDOUT_MANIFEST_NAME).write_text("existing", encoding="utf-8")
        send = FakeYouTube()
        code, _, err = self.run_main(send, "--holdout", key_path=self.tmp / "absent.txt")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(send.calls, [])
        self.assertEqual((self.out_dir / tb.HOLDOUT_MANIFEST_NAME).read_text(encoding="utf-8"), "existing")

    def test_derana_output_does_not_block_the_holdout_run(self):
        self.out_dir.mkdir()
        (self.out_dir / tb.OUT_NAME).write_bytes(b"existing derana file")
        code, _, err = self.run_main(FakeYouTube(), "--holdout")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.out_dir / tb.OUT_NAME).read_bytes(), b"existing derana file")

    def test_holdout_quota_error_stops_at_once_and_writes_nothing(self):
        send = FakeYouTube(script=[error(403, "dailyLimitExceeded")])
        code, out, err = self.run_main(send, "--holdout")
        self.assertEqual(code, 3)
        self.assertIn("quota used: 1 units (1 requests)", err)
        self.assertEqual(len(send.calls), 1)
        self.assert_no_secret_or_text(out, err)
        self.assert_nothing_written()

    def test_holdout_retries_like_the_derana_mode(self):
        send = FakeYouTube(script=[error(500), urllib.error.URLError("SYNTHETIC-NETWORK")])
        code, out, err = self.run_main(send, "--holdout")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.sleeps, [2, 4, tb.PAUSE_SECONDS])
        self.assert_no_secret_or_text(out, err)

    def test_script_never_names_the_holdout_predictions(self):
        source = (ROOT / "research/component_1/preprocessing/text_backfill.py").read_text(encoding="utf-8")
        for name in ("predictions.csv", "run4_final", "holdout.py"):
            self.assertNotIn(name, source)


class TransportTests(unittest.TestCase):
    """urllib_send with build_opener replaced: no socket is opened."""

    class FakeResponse(io.BytesIO):
        status = 200
        headers = {"Content-Type": "application/json"}

    def test_sends_the_key_as_a_header_and_reads_the_body(self):
        seen = {}

        class Opener:
            def open(self, request, timeout):
                seen.update(url=request.full_url, headers=dict(request.header_items()), timeout=timeout,
                            method=request.get_method())
                return TransportTests.FakeResponse(b'{"items": []}')

        with patch.object(tb.urllib.request, "build_opener", return_value=Opener()) as build:
            status, headers, body = tb.urllib_send(tb.request_url([vid(1)]), {"X-Goog-Api-Key": KEY}, 5)
        self.assertIs(build.call_args.args[0], tb._NoRedirect)
        self.assertEqual((status, body, headers["content-type"]), (200, b'{"items": []}', "application/json"))
        self.assertNotIn(KEY, seen["url"])
        self.assertEqual(seen["headers"]["X-goog-api-key"], KEY)
        self.assertEqual((seen["timeout"], seen["method"]), (5, "GET"))

    def test_http_errors_come_back_as_status_and_body(self):
        class Opener:
            def open(self, request, timeout):
                raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {"Retry-After": "3"},
                                             io.BytesIO(b'{"error": {"errors": [{"reason": "quotaExceeded"}]}}'))

        with patch.object(tb.urllib.request, "build_opener", return_value=Opener()):
            status, headers, body = tb.urllib_send(tb.request_url([vid(1)]), {}, 5)
        self.assertEqual((status, headers["retry-after"]), (403, "3"))
        self.assertEqual(tb._reasons(body), {"quotaExceeded"})

    def test_redirects_are_not_followed(self):
        self.assertIsNone(tb._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://example.invalid/"))

    def test_oversized_responses_are_refused(self):
        with patch.object(tb, "MAX_RESPONSE_BYTES", 4), self.assertRaisesRegex(tb.BackfillError, "larger"):
            tb._read_bounded(io.BytesIO(b"12345"))


if __name__ == "__main__":
    unittest.main()
