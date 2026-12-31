"""peer_snapshot.py with mocked HTTP only: no key file, no network, no database. Synthetic channels and videos."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("c1_peer_snapshot", ROOT / "research/component_1/preprocessing/peer_snapshot.py")
peers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(peers)

KEY = "AIzaSynthetic_key_for_tests_0123456789"
A, B = "UC" + "a" * 22, "UC" + "b" * 22
TITLE, DESCRIPTION, TAG = "Invented video title", "Invented description line", "invented-tag"


def vid(n):
    return f"vid{n:08d}"


# Channel A: 3 playlist pages, newest first. Page 3 is all before the window, so page 4 is never asked for.
PLAYLIST = {
    "UUa": [
        [(vid(1), "2026-12-24T18:30:00Z"),   # 25 Dec in Colombo: after the window
         (vid(2), "2026-12-24T18:29:59Z"),   # 24 Dec 23:59:59 in Colombo: kept
         (vid(3), "2026-11-15T10:00:00Z")],
        [(vid(4), "2026-09-30T18:30:00Z"),   # 1 Oct 00:00 in Colombo: kept
         (vid(5), "2026-09-30T18:29:59Z"),   # 30 Sep in Colombo: before the window
         (vid(6), "2026-10-10T00:00:00Z")],  # private: not returned by videos.list
        [(vid(7), "2026-09-01T00:00:00Z")],
        [(vid(8), "2026-08-01T00:00:00Z")],
    ],
    "UUb": [[(vid(9), "2026-12-01T00:00:00Z")]],
}
VIDEOS = {
    vid(2): ("2026-12-24T18:29:59Z", "PT22M30S", {"viewCount": "1000", "likeCount": "50", "commentCount": "5"}),
    vid(3): ("2026-11-15T10:00:00Z", "PT1H2M3S", {"viewCount": "20"}),  # likes and comments hidden
    vid(4): ("2026-09-30T18:30:00Z", "P0D", {"viewCount": "7", "likeCount": "1", "commentCount": "0"}),
    vid(9): ("2026-12-01T00:00:00Z", "PT45S", {"viewCount": "3", "likeCount": "0", "commentCount": "0"}),
}
CHANNELS = {A: ("Peer Channel A", "UUa", {"subscriberCount": "12345"}),
            B: ("Peer Channel B", "UUb", {"hiddenSubscriberCount": True})}


class FakeYouTube:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers)))
        if self.fail:
            return self.fail
        parsed = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        method = parsed.path.rsplit("/", 1)[-1]
        if method == "channels":
            title, uploads, stats = CHANNELS[q["id"]]
            body = {"items": [{"id": q["id"], "snippet": {"title": title},
                               "contentDetails": {"relatedPlaylists": {"uploads": uploads}}, "statistics": stats}]}
        elif method == "playlistItems":
            pages = PLAYLIST[q["playlistId"]]
            page = int(q.get("pageToken", "0"))
            body = {"items": [{"contentDetails": {"videoId": v, "videoPublishedAt": t}} for v, t in pages[page]]}
            if page + 1 < len(pages):
                body["nextPageToken"] = str(page + 1)
        elif method == "videos":
            body = {"items": [{"id": v, "snippet": {"title": TITLE, "description": DESCRIPTION, "tags": [TAG],
                                                    "publishedAt": VIDEOS[v][0], "categoryId": "25"},
                               "contentDetails": {"duration": VIDEOS[v][1]}, "statistics": VIDEOS[v][2]}
                              for v in q["id"].split(",") if v in VIDEOS]}
        else:
            raise AssertionError(method)
        return 200, {}, json.dumps(body).encode()


class PeerSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "peers.json"
        self.config.write_text(json.dumps({"channel_ids": [A, B]}), encoding="utf-8")
        self.key = self.dir / "key.txt"
        self.key.write_text(KEY, encoding="utf-8")
        self.out = self.dir / "out"

    def run_main(self, *argv, send=None, key_path=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = peers.main(list(argv), config_path=self.config, out_dir=self.out, key_path=key_path or self.key,
                              send=send, sleep=lambda s: None, clock=lambda: datetime(2026, 12, 31, tzinfo=timezone.utc))
        return code, out.getvalue(), err.getvalue()

    def test_the_committed_config_lists_the_fifteen_peers(self):
        self.assertEqual(peers.load_peers(), [
            "UCOtYyt7W5PmPnwQjWWF_Z-Q", "UCaIc6SgS90ud_RgMSC6hW_w", "UCQTcNhAZidy1i9wwmdgf2Lw", "UCn0XmAUFv6d2tofMFEesSNw",
            "UCckltLEhFLv8Xz_lQhYfwmg", "UCgnFSj7jQffD5V5m05j4dPw", "UCGB1U55Jf7bp7knbUhCCTMA", "UCV66ictLH2DZehG1tH0G5KA",
            "UCJpM66ypgqDMT-buL1ALuLA", "UCjm7vbOwssao7Bhm9wX3-bw", "UCpp3TTx7OU3SmCECA1-6r3w", "UCHhk9EHspPZejY9PnR1PLVg",
            "UC2sO_F_Ky4LIAUtSJYXqBDA", "UCAH7R88V7gz7RqJv78nNOzg", "UCYAQZcyFBNCV29y-7jgoYfQ"])
        self.assertEqual(peers.OUT_DIR, ROOT / "research/component_1/results/peer_snapshot")
        self.assertIn("results/peer_snapshot/", (ROOT / "research/component_1/.gitignore").read_text(encoding="utf-8"))

    def test_dry_run_sends_nothing_reads_no_key_and_writes_nothing(self):
        fake = FakeYouTube()
        code, out, _ = self.run_main("--dry-run", send=fake, key_path=self.dir / "no_such_key.txt")
        self.assertEqual(code, 0)
        self.assertEqual(fake.calls, [])
        self.assertIn("peer channels: 2", out)
        self.assertIn("nothing sent", out)
        self.assertFalse(self.out.exists())

    def test_snapshot_keeps_the_colombo_window_and_writes_once(self):
        fake = FakeYouTube()
        code, out, err = self.run_main(send=fake)
        self.assertEqual((code, err), (0, ""))
        table = pq.read_table(self.out / peers.OUT_NAME).to_pandas()
        self.assertEqual(list(table["video_id"]), [vid(2), vid(3), vid(4), vid(9)])
        row = table.set_index("video_id").loc[vid(2)]
        self.assertEqual((row["channel_id"], row["channel_title"], row["subscriber_count"]), (A, "Peer Channel A", 12345))
        self.assertEqual((row["title"], row["description"], list(row["tags"]), row["category_id"]), (TITLE, DESCRIPTION, [TAG], "25"))
        self.assertEqual((row["duration_seconds"], row["view_count"], row["like_count"], row["comment_count"]), (1350, 1000, 50, 5))
        three = table.set_index("video_id").loc[vid(3)]
        self.assertEqual(three["duration_seconds"], 3723)
        self.assertTrue(three[["like_count", "comment_count"]].isna().all())
        self.assertTrue(table.set_index("video_id").loc[vid(9), ["subscriber_count"]].isna().all())  # hidden
        # Calls: A = 1 channel + 3 pages (page 4 never asked for) + 1 videos; B = 1 + 1 + 1.
        methods = [urlparse(u).path.rsplit("/", 1)[-1] for u, _ in fake.calls]
        self.assertEqual(methods, ["channels", "playlistItems", "playlistItems", "playlistItems", "videos",
                                   "channels", "playlistItems", "videos"])
        asked = parse_qs(urlparse(fake.calls[4][0]).query)["id"][0].split(",")
        self.assertEqual(asked, [vid(2), vid(3), vid(4), vid(6)])  # vid 1, 5, 7 left out by playlist time
        for u, headers in fake.calls:  # the key travels in the header only
            self.assertNotIn(KEY, u)
            self.assertEqual(headers["X-Goog-Api-Key"], KEY)
        manifest = json.loads((self.out / peers.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual((manifest["videos"], manifest["quota_units"], manifest["requests"]), (4, 8, 8))
        self.assertEqual([(c["videos_kept"], c["missing"], c["quota_units"]) for c in manifest["channels"]], [(3, 1, 5), (1, 0, 3)])
        for text in (TITLE, DESCRIPTION, TAG, KEY):
            self.assertNotIn(text, json.dumps(manifest))
            self.assertNotIn(text, out)
        self.assertIn("Peer Channel A: subscribers 12,345, videos kept 3, quota 5 units", out)
        self.assertIn("Peer Channel B: subscribers hidden, videos kept 1, quota 3 units", out)
        again = FakeYouTube()
        code, _, err = self.run_main(send=again)  # never overwritten, nothing sent
        self.assertEqual(code, 2)
        self.assertIn("never overwritten", err)
        self.assertEqual(again.calls, [])

    def test_quota_stop_writes_nothing(self):
        body = json.dumps({"error": {"errors": [{"reason": "quotaExceeded"}]}}).encode()
        fake = FakeYouTube(fail=(403, {}, body))
        code, out, err = self.run_main(send=fake)
        self.assertEqual(code, 3)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("quota used: 1 units", err)
        self.assertNotIn(KEY, out + err)
        self.assertFalse(self.out.exists())

    def test_retries_then_gives_up_without_writing(self):
        fake = FakeYouTube(fail=(503, {}, b""))
        code, _, err = self.run_main(send=fake)
        self.assertEqual(code, 2)
        self.assertEqual(len(fake.calls), 6)
        self.assertIn("gave up after 6 attempts", err)
        self.assertFalse(self.out.exists())

    def test_a_bad_config_or_missing_key_is_refused_before_any_call(self):
        fake = FakeYouTube()
        code, _, err = self.run_main(send=fake, key_path=self.dir / "no_such_key.txt")
        self.assertEqual((code, fake.calls), (2, []))
        self.assertIn("no key file", err)
        for ids in ([], ["not-a-channel"], [A, A]):
            self.config.write_text(json.dumps({"channel_ids": ids}), encoding="utf-8")
            code, _, err = self.run_main(send=fake)
            self.assertEqual((code, fake.calls), (2, []))
            self.assertIn("unique channel ids", err)

    def test_durations(self):
        self.assertEqual([peers.duration_seconds(v) for v in ("PT45S", "PT1H", "P1DT2M", "P0D", "PT", "bad", None)],
                         [45, 3600, 86520, 0, None, None, None])


if __name__ == "__main__":
    unittest.main()
