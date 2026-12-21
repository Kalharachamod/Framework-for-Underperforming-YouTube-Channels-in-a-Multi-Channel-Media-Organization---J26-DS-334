"""features.py on synthetic observations only (tests/component_1/c1_synthetic.py). No DB, network or files."""
import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


features = load("c1_features", ROOT / "research/component_1/preprocessing/features.py")
syn = load("c1_synthetic", Path(__file__).with_name("c1_synthetic.py"))

UTC = timezone.utc
DAY = timedelta(days=1)
NIGHT = syn.FIRST_NIGHT + 10 * DAY


def build(rows):
    out = features.build_features(syn.frame(rows), syn.CUTOFF)
    return out.set_index("video_id")


def known_at(obs, t):
    """What is known at time t: catalogue facts of videos published by t and measurements observed
    by t. Videos published later are removed; every count observed after t is replaced."""
    known = obs[obs["published_at"] <= t].copy()
    late = known["observed_at"] > t
    for column in ("view_count", "like_count", "comment_count"):
        known.loc[late, column] = known.loc[late, column].fillna(0) * 1000 + 7
    late_channel = known["channel_observed_at"] > t
    known.loc[late_channel, "subscriber_count"] = known.loc[late_channel, "subscriber_count"] * 97 + 3
    return known


class ColumnTests(unittest.TestCase):
    def test_only_publish_time_feature_columns(self):
        self.assertEqual(set(features.FEATURE_COLUMNS), {
            "duration_seconds", "duration_bucket", "category_id", "publish_hour", "publish_weekday",
            "days_since_previous_upload", "is_first_in_data", "size_band", "size_band_backfilled",
            "baseline_7", "n_prior_7", "baseline_14", "n_prior_14", "baseline_30", "n_prior_30"})
        out = features.build_features(syn.random_dataset(), syn.CUTOFF)
        self.assertEqual(list(out.columns), list(features.ID_COLUMNS) + list(features.FEATURE_COLUMNS))
        self.assertEqual(len(out), out["video_id"].nunique())
        for column in out.columns:
            self.assertNotRegex(column, r"view|like|comment|subscriber")


class FeatureRuleTests(unittest.TestCase):
    def test_publish_time_in_asia_colombo(self):
        published = datetime(2026, 11, 1, 20, 0, tzinfo=UTC)  # Monday 2 Nov 01:30 Asia/Colombo
        row = build(syn.video_rows("v1", "UCx", published, [published + DAY], {published + DAY: 5})).loc["v1"]
        self.assertEqual((row["publish_hour"], row["publish_weekday"]), (1, 0))

    def test_duration_bucket_boundary_is_60_seconds(self):
        rows = []
        for name, seconds in (("s0", 0), ("s60", 60), ("s61", 61), ("none", None)):
            rows += syn.video_rows(name, "UCx", NIGHT - DAY, [NIGHT], {NIGHT: 5}, duration=seconds)
        out = build(rows)["duration_bucket"]
        self.assertEqual(out.to_dict(), {"s0": "short", "s60": "short", "s61": "long", "none": "unknown"})

    def test_days_since_previous_upload(self):
        p = NIGHT - 5 * DAY
        rows = []
        for name, published in (("a", p), ("b", p + 1.5 * DAY), ("c", p + 4 * DAY)):
            rows += syn.video_rows(name, "UCx", published, [NIGHT], {NIGHT: 5})
        rows += syn.video_rows("other", "UCy", p + 2 * DAY, [NIGHT], {NIGHT: 5})
        out = build(rows)
        self.assertTrue(np.isnan(out.loc["a", "days_since_previous_upload"]))
        self.assertEqual(out["is_first_in_data"].to_dict(), {"a": True, "b": False, "c": False, "other": True})
        self.assertEqual((out.loc["b", "days_since_previous_upload"], out.loc["c", "days_since_previous_upload"]),
                         (1.5, 2.5))

    def test_size_band_boundaries(self):
        bands = features.size_band(pd.Series([49_999, 50_000, 500_000, 500_001, np.nan]))
        self.assertEqual(list(bands), ["small", "medium", "medium", "large", "unknown"])

    def test_size_band_uses_latest_snapshot_at_or_before_publish(self):
        subs = {NIGHT: 40_000, NIGHT + DAY: 60_000, NIGHT + 2 * DAY: 600_000}
        times = list(subs)
        rows = (syn.video_rows("tracker", "UCx", NIGHT - DAY, times, dict.fromkeys(times, 5),
                               subscribers=lambda t: subs[t])
                + syn.video_rows("between", "UCx", NIGHT + 0.5 * DAY, times, dict.fromkeys(times, 5),
                                 subscribers=lambda t: subs[t])
                + syn.video_rows("exact", "UCx", NIGHT + DAY, times, dict.fromkeys(times, 5),
                                 subscribers=lambda t: subs[t]))
        out = build(rows)
        self.assertEqual((out.loc["between", "size_band"], out.loc["between", "size_band_backfilled"]), ("small", False))
        self.assertEqual((out.loc["exact", "size_band"], out.loc["exact", "size_band_backfilled"]), ("medium", False))
        # Published before the channel's first snapshot: the documented backfill exception.
        self.assertEqual((out.loc["tracker", "size_band"], out.loc["tracker", "size_band_backfilled"]), ("small", True))

    def test_baselines_match_the_label_rule(self):
        obs = syn.random_dataset()
        out = features.build_features(obs, syn.CUTOFF)
        ages = features.labels.views_at_age(obs, syn.CUTOFF)
        for a in features.labels.HORIZONS:
            query = out[["channel_id"]].assign(horizon=a, as_of=out["published_at"])
            expected = features.labels.prior_baselines(ages, query)
            np.testing.assert_array_equal(out[f"baseline_{a}"].to_numpy(), expected["baseline"].to_numpy())
            np.testing.assert_array_equal(out[f"n_prior_{a}"].to_numpy(), expected["n_prior"].to_numpy())
        self.assertGreater(int(out["baseline_7"].notna().sum()), 20)


class NoLeakageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = syn.random_dataset()
        cls.full = features.build_features(cls.obs, syn.CUTOFF).set_index("video_id")

    def test_features_equal_those_known_at_publication(self):
        """Truncation: every video's features are unchanged when everything observed after its
        publication is replaced and later uploads removed. Only size_band may differ, and only
        where size_band_backfilled is true (the documented exception)."""
        compared = [c for c in features.FEATURE_COLUMNS if c != "size_band"]
        backfilled = 0
        for video, row in self.full.iterrows():
            known = features.build_features(known_at(self.obs, row["published_at"]), syn.CUTOFF)
            known = known.set_index("video_id").loc[video]
            pd.testing.assert_series_equal(known[compared], row[compared], check_names=False, obj=video)
            if row["size_band_backfilled"]:
                backfilled += 1
            else:
                self.assertEqual(known["size_band"], row["size_band"], video)
        self.assertGreater(backfilled, 0)            # the exception is exercised
        self.assertLess(backfilled, len(self.full))  # and so is the normal rule
        self.assertGreater(int(self.full["n_prior_7"].gt(0).sum()), 50)

    def test_only_videos_before_the_first_snapshot_are_backfilled(self):
        first = self.obs.groupby("channel_id")["channel_observed_at"].min()
        expected = self.full["published_at"] < self.full["channel_id"].map(first)
        pd.testing.assert_series_equal(self.full["size_band_backfilled"], expected, check_names=False)


if __name__ == "__main__":
    unittest.main()
