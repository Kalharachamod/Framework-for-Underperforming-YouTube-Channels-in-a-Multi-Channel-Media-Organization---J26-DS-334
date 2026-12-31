"""peer_comparison.py on synthetic data only: invented channels, videos and titles; no freeze, snapshot or run 5 files,
no database, no network."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("c1_peer_comparison", ROOT / "research/component_1/modeling/peer_comparison.py")
pc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pc)
snap = pc.snapshot

T1, T2 = "UC" + "t" * 21 + "1", "UC" + "t" * 21 + "2"
PEERS = ["UC" + c * 22 for c in "abcd"]
MARK = "Invented"  # every synthetic title and description starts with it; it must never be printed or written
FETCHED = pd.Timestamp("2026-12-31T06:00:00Z")
CUTOFF = "2026-12-13T18:30:00+00:00"
SECRET_ID = "vidsecret01"
TEXT = list(pc.TEXT)
DERANA_COLUMNS = ["duration_seconds", "duration_bucket_long", "duration_bucket_short", "duration_bucket_unknown",
                  "category_id_24", "category_id_25", "publish_hour", "publish_weekday", "days_since_previous_upload",
                  "is_first_in_data", "baseline_7", *TEXT]


def kind(channel):  # two clear groups: short, frequent, category 24, small; long, rarer, category 25, large
    return "short" if channel in (T1, PEERS[0], PEERS[1]) else "long"


def title(rng, long_title):
    return f"{MARK} " + ("word " * (12 if long_title else 2)).strip() + ("?" if rng.random() < 0.3 else "")


def make_videos(rng, channel, n, first, last):
    seconds = rng.uniform(pd.Timestamp(first).value, pd.Timestamp(last).value, n)
    published = pd.to_datetime(np.sort(seconds).astype("int64"), utc=True).floor("s")
    short = kind(channel) == "short"
    duration = np.where(rng.random(n) < (0.8 if short else 0.1), rng.integers(20, 60, n), rng.integers(300, 2400, n))
    long_title = rng.random(n) < 0.5
    return pd.DataFrame({"channel_id": channel, "published_at": published, "duration_seconds": duration,
                         "category_id": "24" if short else "25", "long_title": long_title,
                         "title": [title(rng, t) for t in long_title],
                         "description": [f"{MARK} line\nhttps://example.org" if rng.random() < 0.5 else "" for _ in range(n)],
                         "tags": [["a", "b"][: int(rng.integers(0, 3))] for _ in range(n)]})


def write_snapshot(folder, config, peers=PEERS, change=None):
    rng = np.random.default_rng(1)
    parts = []
    for i, channel in enumerate(peers):
        v = make_videos(rng, channel, 220 if kind(channel) == "short" else 160, "2026-10-01T00:00Z", "2026-12-24T12:00Z")
        hour = v["published_at"].dt.tz_convert(pc.COLOMBO).dt.hour
        age = (FETCHED - v["published_at"]) / pd.Timedelta(days=1)
        views = (1000 * (3 if kind(channel) == "short" else 1) * np.where(hour.between(17, 22), 4, 1)
                 * np.where(v["long_title"], 2, 1) * np.log1p(age) * rng.lognormal(0, 0.3, len(v)))
        v["video_id"] = [f"p{i}{n:09d}" for n in range(len(v))]
        v["view_count"] = views.round().astype("int64")
        parts.append(v)
    v = pd.concat(parts, ignore_index=True)
    subs = {c: (20_000 if kind(c) == "short" else 900_000) for c in peers}
    table = pa.table({
        "channel_id": v["channel_id"], "channel_title": v["channel_id"].map(lambda c: f"Synthetic peer {c[2]}"),
        "subscriber_count": v["channel_id"].map(subs), "video_id": v["video_id"],
        "published_at": v["published_at"], "title": v["title"], "description": v["description"], "tags": v["tags"],
        "category_id": v["category_id"], "duration_seconds": v["duration_seconds"].astype("int64"),
        "view_count": v["view_count"], "like_count": v["view_count"] // 50, "comment_count": v["view_count"] // 500,
        "fetched_at": [FETCHED] * len(v)}, schema=snap.OUT_SCHEMA)
    channels = [{"channel_id": c, "channel_title": f"Synthetic peer {c[2]}", "subscriber_count": subs[c]} for c in peers]
    if change:
        channels = change(channels)
    snap.write_output(table, channels, snap.Usage(), config, folder / snap.OUT_NAME, folder / snap.MANIFEST_NAME,
                      started=FETCHED.to_pydatetime(), finished=FETCHED.to_pydatetime())


def derana_data():
    """Synthetic freeze rows, run 5 inputs and labels for the two targets."""
    rng = np.random.default_rng(2)
    parts = []
    for i, channel in enumerate((T1, T2)):
        v = make_videos(rng, channel, 260, "2026-08-01T00:00Z", "2026-12-12T00:00Z")
        v["video_id"] = [f"d{i}{n:09d}" for n in range(len(v))]
        parts.append(v)
    v = pd.concat(parts, ignore_index=True)
    obs = pd.DataFrame({"video_id": v["video_id"], "channel_id": v["channel_id"], "published_at": v["published_at"],
                        "observed_at": v["published_at"] + pd.Timedelta(days=7), "duration_seconds": v["duration_seconds"],
                        "category_id": v["category_id"], "channel_observed_at": pd.Timestamp("2026-12-10T00:00Z"),
                        "subscriber_count": v["channel_id"].map({T1: 30_000, T2: 800_000})})
    local = v["published_at"].dt.tz_convert(pc.COLOMBO)
    inputs = pd.DataFrame({"duration_seconds": v["duration_seconds"].astype("float64"),
                           "duration_bucket_long": (v["duration_seconds"] > 60).astype(float),
                           "duration_bucket_short": (v["duration_seconds"] <= 60).astype(float),
                           "duration_bucket_unknown": 0.0, "category_id_24": (v["category_id"] == "24").astype(float),
                           "category_id_25": (v["category_id"] == "25").astype(float),
                           "publish_hour": local.dt.hour.astype(float), "publish_weekday": local.dt.weekday.astype(float),
                           "days_since_previous_upload": v.groupby("channel_id")["published_at"].diff() / pd.Timedelta(days=1),
                           "is_first_in_data": 0.0, "baseline_7": rng.normal(3, 0.5, len(v))})
    text = pc.text_features.text_features(v[["video_id", "title", "description", "tags"]]).drop(columns="video_id")
    inputs = pd.concat([inputs, text], axis=1).set_index(pd.Index(v["video_id"], name="video_id"))[DERANA_COLUMNS]
    label = ((inputs["publish_hour"].between(17, 22)) ^ (rng.random(len(v)) < 0.2)).astype(int).to_numpy()
    test_rows = v["published_at"] >= pd.Timestamp("2026-11-30T00:00Z")
    return obs, inputs, label, v["channel_id"].to_numpy(), test_rows.to_numpy()


def write_run5(folder, inputs, label, owners, test_rows, settings=pc.RUN5_SETTINGS, tamper=False):
    import xgboost
    (folder / "models").mkdir(parents=True)
    train, test = inputs[~test_rows], inputs[test_rows]
    train.to_parquet(folder / "models/inputs_base_train.parquet")
    test.to_parquet(folder / "models/inputs_base_test.parquet")
    index, saved = [], []
    for channel in (T1, T2):
        model = xgboost.train({"objective": "binary:logistic", "max_depth": 2, "seed": 0, "nthread": 1},
                              xgboost.DMatrix(train.to_numpy(), label[~test_rows], feature_names=DERANA_COLUMNS), 15)
        file = f"similarity_weighted__{channel}.json"
        model.save_model(folder / "models" / file)
        index.append({"strategy": "similarity_weighted", "channel_id": channel, "file": file, "train_rows": len(train),
                      "inputs": "base", "settings": settings})
        own = test[owners[test_rows] == channel]
        score = model.predict(xgboost.DMatrix(own.to_numpy(), feature_names=DERANA_COLUMNS))
        saved.append(pd.DataFrame({"video_id": own.index, "channel_id": channel, "algorithm": "xgboost",
                                   "strategy": "similarity_weighted", "score": score + (0.01 if tamper else 0)}))
    index.insert(0, {"strategy": "channel_only", "channel_id": T1, "file": "x.json", "train_rows": 1, "inputs": "base",
                     "settings": "max_depth=4, min_child_weight=1"})
    pd.DataFrame(index).to_csv(folder / "models/index.csv", index=False)
    pd.concat(saved).to_csv(folder / "test_predictions.csv", index=False)
    (folder / "run.json").write_text(json.dumps({"content_sha256": "c" * 64, "git_commit": "5" * 40}), encoding="utf-8")


class PeerComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.config = cls.root / "peers.json"
        cls.config.write_text(json.dumps({"channel_ids": PEERS}), encoding="utf-8")
        cls.snapshot = cls.root / "snapshot"
        write_snapshot(cls.snapshot, cls.config)
        cls.obs, cls.inputs, cls.label, cls.owners, cls.test_rows = derana_data()
        cls.run5 = cls.root / "run5_text"
        write_run5(cls.run5, cls.inputs, cls.label, cls.owners, cls.test_rows)
        cls.plan = ROOT / "docs/component_1_peer_plan.md"
        cls.out = cls.root / "peer_comparison"
        cls.code, cls.stdout, cls.stderr = cls.run_main([], out=cls.out)

    @classmethod
    def run_main(cls, argv, out=None, **changes):
        options = dict(plan_path=cls.plan, load_freeze=lambda: (cls.obs, {"freeze_id": "synthetic", "content_sha256": "c" * 64,
                                                                        "cutoff": {"exclusive_utc": CUTOFF}}),
                       run5_dir=cls.run5, snapshot_dir=cls.snapshot, config_path=cls.config,
                       out_dir=out or cls.root / "never_written", log=lambda text: print(f"[peers] {text}"))
        options.update(changes)
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = pc.main(argv, **options)
        return code, stdout.getvalue(), stderr.getvalue()

    def files(self):
        return {p.name: p.read_text(encoding="utf-8") for p in self.out.iterdir()}

    # The full run --------------------------------------------------------------------------

    def test_the_run_writes_every_file_once_and_names_peers_by_letter(self):
        self.assertEqual((self.code, self.stderr), (0, ""))
        self.assertEqual(set(self.files()), {"profiles.csv", "similarity.csv", "matches.csv", "peer_labels.csv", "sanity.csv",
                                             "effects.csv", "classes.csv", "suggestions.csv", "peer_key.csv", "run.json",
                                             "summary.md"})
        for name, text in self.files().items():
            self.assertNotIn(MARK, text, name)  # no title or description
            self.assertNotIn("p0000000000", text, name)  # no peer video id
            self.assertNotIn("d0000000000", text, name)  # no Derana video id
            if name != "peer_key.csv":
                self.assertFalse([c for c in PEERS if c in text], name)
                self.assertNotIn("Synthetic peer", text, name)
        key = pd.read_csv(self.out / "peer_key.csv")
        self.assertEqual(list(key["peer"]), [f"Peer channel {c}" for c in "ABCD"])
        self.assertEqual(list(key["channel_id"]), PEERS)
        self.assertNotIn(MARK, self.stdout)
        self.assertFalse([c for c in PEERS if c in self.stdout])
        code, _, err = self.run_main([], out=self.out)  # never twice
        self.assertEqual(code, 2)
        self.assertIn("runs once", err)

    def test_matching_follows_the_profile_groups(self):
        matches = pd.read_csv(self.out / "matches.csv")
        kept = matches[matches["matched"]]
        self.assertEqual(set(kept.loc[kept["target"] == T1, "peer"]), {"Peer channel A", "Peer channel B"})
        self.assertEqual(set(kept.loc[kept["target"] == T2, "peer"]), {"Peer channel C", "Peer channel D"})
        self.assertTrue((kept["similarity"] >= 0.5).all())
        self.assertTrue((matches.groupby("target").size() <= 3).all())
        profile = pd.read_csv(self.out / "profiles.csv")
        self.assertNotIn("log_videos", profile.columns)
        self.assertNotIn("log_views_per_video", profile.columns)
        self.assertIn("log_uploads_per_week", profile.columns)
        self.assertEqual(sorted(profile["kind"].unique()), ["raw", "z"])

    def test_sanity_effects_classes_and_suggestions_follow_the_plan(self):
        sanity = pd.read_csv(self.out / "sanity.csv")
        self.assertEqual(list(sanity["target"]), [T1, T2])
        self.assertTrue((sanity["newest_videos"] >= 20).all())
        effects = pd.read_csv(self.out / "effects.csv")
        passed = set(sanity.loc[~sanity["weak"], "target"])
        self.assertTrue(passed)
        self.assertEqual(set(effects["target"]), passed)
        for r in effects.itertuples():
            self.assertEqual(r[effects.columns.get_loc("class") + 1], pc.classify(r.derana_effect, r.peer_effect))
        self.assertEqual(set(effects["practice"]) & {"length", "hour", "weekday", "gap", "title_chars", "tag_count"},
                         {"length", "hour", "weekday", "gap", "title_chars", "tag_count"})
        self.assertEqual(len(effects[(effects["practice"] == "hour")]) / len(passed), 24)
        picks = pd.read_csv(self.out / "suggestions.csv")
        for target, own in picks.groupby("target"):
            self.assertLessEqual(len(own), 3)
            self.assertEqual(own["practice"].nunique(), len(own))
            self.assertEqual(list(own["smaller_effect"]), sorted(own["smaller_effect"], reverse=True))
            self.assertTrue((own[["derana_effect", "peer_effect"]] > pc.MARGIN).all().all())
        run = json.loads((self.out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["settings"]["max_depth"], 4)
        self.assertEqual(run["settings"]["alpha"], 0.25)
        self.assertIn("not causal", run["notes"]["causal"])
        self.assertIn("Peer channel A", self.stdout)
        self.assertIn("suggestion", self.stdout)

    # Dry run and refusals ---------------------------------------------------------------------

    def test_dry_run_prints_the_anonymized_table_and_writes_nothing(self):
        out = self.root / "dry"
        code, stdout, _ = self.run_main(["--dry-run"], out=out)
        self.assertEqual(code, 0)
        self.assertIn("Peer channel A", stdout)
        self.assertIn("planned peer model fits", stdout)
        self.assertFalse([c for c in PEERS if c in stdout])
        self.assertNotIn(MARK, stdout)
        self.assertFalse(out.exists())

    def test_inconsistent_inputs_are_refused_before_anything_is_written(self):
        out = self.root / "refused"
        bad = self.root / "bad"
        bad_snapshot = bad / "snapshot"
        write_snapshot(bad_snapshot, self.config)
        (bad_snapshot / snap.OUT_NAME).write_bytes((bad_snapshot / snap.OUT_NAME).read_bytes() + b"x")
        other_order = bad / "other_order"
        write_snapshot(other_order, self.config, change=lambda c: c[::-1])
        tampered, settings = bad / "tampered" / "run5_text", bad / "settings" / "run5_text"
        write_run5(tampered, self.inputs, self.label, self.owners, self.test_rows, tamper=True)
        write_run5(settings, self.inputs, self.label, self.owners, self.test_rows, settings="max_depth=3, min_child_weight=5, alpha=0.25, k=all")
        cases = [({"snapshot_dir": bad_snapshot}, "does not match its manifest"),
                 ({"snapshot_dir": other_order}, "channels of the peer config"),
                 ({"run5_dir": tampered}, "do not reproduce"),
                 ({"run5_dir": settings}, "settings are not those of the plan"),
                 ({"plan_path": bad / "no_plan.md"}, "peer_plan.md is not in place"),
                 ({"load_freeze": lambda: (self.obs, {"freeze_id": "x", "content_sha256": "d" * 64,
                                                      "cutoff": {"exclusive_utc": CUTOFF}})}, "another freeze")]
        for change, message in cases:
            with self.subTest(message=message):
                code, stdout, err = self.run_main([], out=out, **change)
                self.assertEqual(code, 2)
                self.assertIn(message, err)
                self.assertFalse(out.exists())
        out.mkdir()
        code, _, err = self.run_main(["--dry-run"], out=out)
        self.assertEqual(code, 2)
        self.assertIn("runs once", err)

    # Units --------------------------------------------------------------------------------------

    def test_classes(self):
        self.assertEqual([pc.classify(d, p) for d, p in ((0.03, 0.03), (-0.03, -0.03), (0.0, 0.03), (-0.01, 0.05),
                                                         (0.01, 0.05), (0.03, 0.02), (0.02, 0.03))],
                         [pc.WORKS, pc.AVOID, pc.PEER_ONLY, pc.PEER_ONLY, pc.UNCLEAR, pc.UNCLEAR, pc.UNCLEAR])

    def test_peer_label_bins(self):
        fetched = pd.Timestamp("2026-12-31T00:00Z")
        ages = [6.9] + [7.0] * 3 + [13.9] * 2 + [14.0] * 4  # 6.9 days dropped; bin 7 has 5; bin 14 has 4 (dropped)
        views = [999, 10, 20, 30, 40, 30, 1, 2, 3, 4]
        videos = pd.DataFrame({"video_id": [f"v{i}" for i in range(10)], "channel_id": "UCx", "fetched_at": fetched,
                               "published_at": [fetched - pd.Timedelta(days=a) for a in ages], "view_count": views})
        kept, summary = pc.peer_labels(videos, {"UCx": "Peer channel A"})
        self.assertEqual(list(summary["bin_start"]), [7, 14])
        self.assertEqual(list(summary["kept"]), [True, False])
        self.assertEqual(list(summary["peer"]), ["Peer channel A"] * 2)
        self.assertEqual(list(kept["bin_start"]), [7] * 5)
        self.assertEqual(list(kept["above_peer_baseline"]), [0, 0, 0, 1, 0])  # median 30: a video at it is 0

    def test_matches_keep_three_at_least_half_in_config_order(self):
        s = pd.DataFrame([[1, 0.9, 0.5, 0.49, 0.9, -0.2]], index=["T"], columns=["T", "P1", "P2", "P3", "P4", "P5"])
        self.assertEqual(pc.matches(s, ["T"], ["P1", "P2", "P3", "P4", "P5"])["T"], [("P1", 0.9), ("P4", 0.9), ("P2", 0.5)])
        s.loc["T", ["P1", "P4"]] = 0.4
        self.assertEqual(pc.matches(s, ["T"], ["P1", "P2", "P3", "P4", "P5"])["T"], [("P2", 0.5)])
        s.loc["T", "P2"] = 0.1
        self.assertEqual(pc.matches(s, ["T"], ["P1", "P2", "P3", "P4", "P5"])["T"], [])

    def test_practices_use_the_refinement_1_grid_and_the_text_bins(self):
        own = self.inputs[(self.owners == T1) & ~self.test_rows]
        found = {p.name: p for p in pc.practices(own)}
        length = found["length"]
        np.testing.assert_array_equal(length.values, pc.counterfactuals._quantiles(own["duration_seconds"],
                                                                                  pc.counterfactuals.LENGTH_QUANTILES))
        self.assertEqual(found["hour"].typical, own["publish_hour"].mode().min())
        self.assertEqual(list(found["title_question_count"].values), [0, 1, 2, 3])
        self.assertEqual(found["title_question_count"].bin_of(7), 3)  # 3 or more
        self.assertEqual(list(found["title_sinhala_share"].values), [0, 0.25, 0.5, 0.75, 1])
        chars = found["title_chars"]
        self.assertTrue(chars.edges is not None and len(chars.values) == len(chars.edges) + 1)
        self.assertEqual(chars.typical_bin, chars.bin_of(own["title_chars"].median()))
        row = own.head(3)
        set_long = pc.with_value(row, length, 120.0)
        self.assertTrue((set_long[["duration_bucket_long", "duration_bucket_short"]].to_numpy() == [1, 0]).all())
        set_short = pc.with_value(row, length, 30.0)
        self.assertTrue((set_short[["duration_bucket_long", "duration_bucket_short"]].to_numpy() == [0, 1]).all())
        self.assertTrue(set_short.drop(columns=["duration_seconds", "duration_bucket_long", "duration_bucket_short",
                                                "duration_bucket_unknown"]).equals(
            row.drop(columns=["duration_seconds", "duration_bucket_long", "duration_bucket_short", "duration_bucket_unknown"])))

    def test_suggestions_keep_one_per_practice_outside_the_typical_bin(self):
        table = pd.DataFrame([
            {"practice": "hour", "bin": 18, "value": 18, "typical_bin": False, "derana_effect": 0.05, "peer_effect": 0.04, "class": pc.WORKS},
            {"practice": "hour", "bin": 19, "value": 19, "typical_bin": False, "derana_effect": 0.06, "peer_effect": 0.03, "class": pc.WORKS},
            {"practice": "gap", "bin": 2, "value": 1.5, "typical_bin": True, "derana_effect": 0.09, "peer_effect": 0.09, "class": pc.WORKS},
            {"practice": "tag_count", "bin": 1, "value": 4, "typical_bin": False, "derana_effect": 0.03, "peer_effect": 0.08, "class": pc.WORKS},
            {"practice": "length", "bin": 1, "value": 60, "typical_bin": False, "derana_effect": 0.2, "peer_effect": 0.01, "class": pc.UNCLEAR},
            {"practice": "weekday", "bin": 1, "value": 1, "typical_bin": False, "derana_effect": 0.025, "peer_effect": 0.03, "class": pc.WORKS},
            {"practice": "title_chars", "bin": 1, "value": 30, "typical_bin": False, "derana_effect": 0.021, "peer_effect": 0.9, "class": pc.WORKS},
        ])
        practices = [pc.Practice(n, n, np.array([0.0]), 1.0, 0, None) for n in ("hour", "gap", "tag_count", "length", "weekday", "title_chars")]
        got = pc.suggestions(table, practices)
        self.assertEqual(list(got["practice"]), ["hour", "tag_count", "weekday"])  # gap is typical; length unclear
        self.assertEqual(list(got["value"]), [18, 4, 1])  # hour 18: smaller effect 0.04 beats 19's 0.03
        self.assertEqual(list(got["rank"]), [1, 2, 3])
        self.assertTrue(pc.suggestions(table.assign(**{"class": pc.UNCLEAR}), practices).empty)

    def test_a_target_with_too_few_newest_videos_is_weak(self):
        rows = pd.DataFrame({"channel_id": "UCx", "bin_start": [21] * 30 + [7] * 5, "above_peer_baseline": [0, 1] * 17 + [1]})
        got = pc.sanity(rows, {"UCx": 0.8})
        self.assertTrue(got["weak"])
        self.assertIsNone(got["roc_auc"])
        self.assertEqual(got["newest_videos"], 5)


if __name__ == "__main__":
    unittest.main()
