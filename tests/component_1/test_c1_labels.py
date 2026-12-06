"""labels.py on synthetic observations only (tests/component_1/c1_synthetic.py). No DB, network or files."""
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


labels = load("c1_labels", ROOT / "research/component_1/preprocessing/labels.py")
syn = load("c1_synthetic", Path(__file__).with_name("c1_synthetic.py"))

UTC = timezone.utc
DAY = timedelta(days=1)
P = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
T7 = P + 7 * DAY


def one_video(snapshots, published=P, video="vidX", channel="UCx"):
    return syn.frame(syn.video_rows(video, channel, published, list(snapshots), dict(snapshots)))


def age(obs, horizon=7, video="vidX", cutoff=syn.CUTOFF):
    ages = labels.views_at_age(obs, cutoff)
    return ages[(ages["video_id"] == video) & (ages["horizon"] == horizon)].iloc[0]


def history(views_at_7, channel="UCx", first=datetime(2026, 10, 1, 8, 0, tzinfo=UTC)):
    """Earlier videos of one channel, each with one snapshot exactly at age 7 days."""
    rows = []
    for i, views in enumerate(views_at_7):
        published = first + i * DAY
        rows += syn.video_rows(f"{channel}-old{i}", channel, published, [published + 7 * DAY],
                               {published + 7 * DAY: views})
    return rows


class NearestSnapshotTests(unittest.TestCase):
    def test_nearest_snapshot_within_one_day(self):
        row = age(one_video({T7 - timedelta(hours=13.5): 100, T7 + timedelta(hours=10.5): 200}))
        self.assertEqual((row["status"], row["view_count"], row["offset_hours"]), ("ok", 200, 10.5))

    def test_window_includes_both_ends_only(self):
        for when, status in ((T7 + DAY, "ok"), (T7 - DAY, "ok"),
                             (T7 + DAY + timedelta(seconds=1), "no_snapshot"),
                             (T7 - DAY - timedelta(seconds=1), "no_snapshot")):
            self.assertEqual(age(one_video({when: 5})).status, status, when)

    def test_tie_takes_the_earlier_snapshot(self):
        row = age(one_video({T7 - timedelta(hours=5): 100, T7 + timedelta(hours=5): 200}))
        self.assertEqual((row["view_count"], row["offset_hours"]), (100, -5.0))

    def test_snapshot_without_view_count_is_not_used(self):
        row = age(one_video({T7: None, T7 + timedelta(hours=20): 300}))
        self.assertEqual((row["status"], row["view_count"]), ("ok", 300))
        self.assertEqual(age(one_video({T7: None})).status, "no_snapshot")

    def test_window_must_close_before_cutoff(self):
        closes_at_cutoff = syn.CUTOFF - 8 * DAY
        obs = one_video({closes_at_cutoff + 7 * DAY: 10}, published=closes_at_cutoff)
        row = age(obs)
        self.assertEqual(row["status"], "censored")
        self.assertTrue(np.isnan(row["view_count"]))
        earlier = closes_at_cutoff - timedelta(seconds=1)
        self.assertEqual(age(one_video({earlier + 7 * DAY: 10}, published=earlier)).status, "ok")

    def test_missing_published_at(self):
        obs = syn.frame(syn.video_rows("vidX", "UCx", None, [T7], {T7: 5}))
        self.assertEqual(set(labels.views_at_age(obs, syn.CUTOFF)["status"]), {"no_published_at"})

    def test_log10_of_one_plus_views(self):
        self.assertEqual(age(one_video({T7: 999}))["log_views"], 3.0)
        np.testing.assert_allclose(labels.log_views([0, 9, 99999]), [0.0, 1.0, 5.0])


class BaselineTests(unittest.TestCase):
    def table(self, prior_views, target_views, extra_rows=()):
        rows = history(prior_views) + syn.video_rows("vidX", "UCx", P, [T7], {T7: target_views}) + list(extra_rows)
        out = labels.label_table(syn.frame(rows), syn.CUTOFF)
        return out[(out["video_id"] == "vidX") & (out["horizon"] == 7)].iloc[0]

    def test_median_and_q75_of_earlier_closed_windows(self):
        row = self.table([9, 99, 999, 9999, 99999, 999999], 9999)  # log10(1 + v) = 1..6; target 4
        self.assertEqual((row["status"], row["n_prior"]), ("ok", 6))
        self.assertAlmostEqual(row["baseline"], 3.5)
        self.assertAlmostEqual(row["q75"], np.quantile([1, 2, 3, 4, 5, 6], 0.75))  # 4.75
        self.assertTrue(row["above_baseline"])
        self.assertFalse(row["top_quartile"])

    def test_labels_are_strictly_greater(self):
        at_median = self.table([9, 99, 999, 9999, 99999], 999)  # baseline 3, q75 4, target 3
        self.assertAlmostEqual(at_median["baseline"], 3.0)
        self.assertFalse(at_median["above_baseline"])
        at_q75 = self.table([9, 99, 999, 9999, 99999], 9999)    # target 4 = q75
        self.assertAlmostEqual(at_q75["q75"], 4.0)
        self.assertTrue(at_q75["above_baseline"])
        self.assertFalse(at_q75["top_quartile"])

    def test_fewer_than_min_prior_gives_no_label(self):
        row = self.table([9, 99, 999, 9999], 9999)
        self.assertEqual((row["status"], row["n_prior"]), ("insufficient_history", 4))
        self.assertTrue(pd.isna(row["above_baseline"]) and pd.isna(row["baseline"]))
        rows = history([9, 99, 999, 9999]) + syn.video_rows("vidX", "UCx", P, [T7], {T7: 9999})
        self.assertNotIn("vidX", set(labels.make_labels(syn.frame(rows), syn.CUTOFF)["video_id"]))

    def test_window_closing_exactly_at_prediction_date_is_not_prior(self):
        at = P - 8 * DAY                            # window closes exactly at P
        before = at - timedelta(seconds=1)          # closes 1 s before P
        rows = (syn.video_rows("u_at", "UCx", at, [at + 7 * DAY], {at + 7 * DAY: 99})
                + syn.video_rows("u_before", "UCx", before, [before + 7 * DAY], {before + 7 * DAY: 9}))
        ages = labels.views_at_age(syn.frame(rows), syn.CUTOFF)
        query = pd.DataFrame({"channel_id": ["UCx"], "horizon": [7], "as_of": [pd.Timestamp(P)]})
        result = labels.prior_baselines(ages, query, min_prior=1).iloc[0]
        self.assertEqual(result["n_prior"], 1)
        self.assertAlmostEqual(result["baseline"], 1.0)  # only u_before: log10(10)

    def test_other_channels_never_enter_the_baseline(self):
        alone = self.table([9, 99, 999, 9999, 99999, 999999], 9999)
        other = history([10**9] * 8, channel="UCother")
        mixed = self.table([9, 99, 999, 9999, 99999, 999999], 9999, extra_rows=other)
        self.assertEqual((alone["n_prior"], alone["baseline"], alone["q75"]),
                         (mixed["n_prior"], mixed["baseline"], mixed["q75"]))


class NoLeakageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = syn.random_dataset()
        cls.ages = labels.views_at_age(cls.obs, syn.CUTOFF)
        cls.queries = cls.ages[["video_id", "channel_id", "horizon"]].assign(as_of=cls.ages["published_at"])

    def test_baselines_equal_those_from_data_observed_before_publication(self):
        """Truncation: for every video v, dropping every observation at or after published_at(v)
        leaves its baselines unchanged, so no observation from the future can affect them."""
        full = labels.prior_baselines(self.ages, self.queries, min_prior=1)
        checked = 0
        for video, published in labels.videos(self.obs)[["video_id", "published_at"]].itertuples(index=False):
            truncated = self.obs[self.obs["observed_at"] < published]
            ages = labels.views_at_age(truncated, syn.CUTOFF)
            query = self.queries[self.queries["video_id"] == video]
            pd.testing.assert_frame_equal(labels.prior_baselines(ages, query, min_prior=1), full.loc[query.index])
            checked += int(full.loc[query.index, "n_prior"].gt(0).sum())
        self.assertGreater(checked, 100)  # the comparison is not vacuous

    def test_future_views_and_uploads_do_not_change_earlier_baselines(self):
        t = pd.Timestamp(syn.FIRST_NIGHT + 25 * DAY)
        changed = self.obs.copy()
        later = changed["observed_at"] >= t
        changed.loc[later, "view_count"] = changed.loc[later, "view_count"] * 1000
        future = syn.random_dataset(seed=99, channels=("UCsynA", "UCsynB"), videos_per_channel=15)
        future = future[future["published_at"] >= t].assign(video_id=lambda d: "future-" + d["video_id"])
        changed = pd.concat([changed, future], ignore_index=True)
        queries = self.queries[self.queries["as_of"] <= t]
        before = labels.prior_baselines(self.ages, queries)
        after = labels.prior_baselines(labels.views_at_age(changed, syn.CUTOFF), queries)
        pd.testing.assert_frame_equal(before, after)
        self.assertGreater(int(before["baseline"].notna().sum()), 20)

    def test_label_table_baseline_is_the_prior_baseline_at_publication(self):
        table = labels.label_table(self.obs, syn.CUTOFF)
        expected = labels.prior_baselines(self.ages, self.queries)
        pd.testing.assert_series_equal(table["baseline"], expected["baseline"])
        ok = table[table["status"] == "ok"]
        self.assertTrue((ok["above_baseline"] == (ok["log_views"] > ok["baseline"])).all())


class ReportTests(unittest.TestCase):
    def test_exclusion_report_and_labelled_rows(self):
        obs = syn.random_dataset()
        table = labels.label_table(obs, syn.CUTOFF)
        report = labels.exclusion_report(table)
        self.assertEqual(list(report.columns), list(labels.STATUSES))
        self.assertEqual(list(report.index), [7, 14, 30])
        self.assertEqual(int(report.to_numpy().sum()), obs["video_id"].nunique() * 3)
        self.assertTrue((report[["ok", "censored", "no_snapshot", "insufficient_history"]].sum() > 0).all())
        made = labels.make_labels(obs, syn.CUTOFF)
        self.assertEqual(len(made), int(report["ok"].sum()))
        self.assertEqual((made["above_baseline"].dtype, made["top_quartile"].dtype), (bool, bool))
        self.assertTrue((made["n_prior"] >= labels.MIN_PRIOR).all())


if __name__ == "__main__":
    unittest.main()
