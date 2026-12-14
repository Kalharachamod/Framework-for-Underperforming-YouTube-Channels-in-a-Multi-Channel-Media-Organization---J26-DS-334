"""Split, strategies and evaluation on synthetic data only. No DB, network, frozen data or results files.

Most tests use a stand-in model that records what it was trained on; the LightGBM
tests are skipped when the package is not installed.
"""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HAS_LIGHTGBM = importlib.util.find_spec("lightgbm") is not None


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


evaluate = load("c1_evaluate", ROOT / "research/component_1/modeling/evaluate.py")
syn = load("c1_synthetic", Path(__file__).with_name("c1_synthetic.py"))
dataset, split, strategies = evaluate.dataset, evaluate.split, evaluate.strategies

DAY = pd.Timedelta(days=1)
WINDOW = 8 * DAY
LABEL = dataset.LABEL
TOTALS = {"UCsynA": (6_000_000, 6_000), "UCsynB": (90_000_000, 2_500), "UCsynC": (2_000_000_000, 40_000),
          "UCtiny": (700_000, 1_700)}


class RecordingFit:
    """Stand-in model: the weighted positive rate plus a small term in publish_hour. Keeps its training inputs."""

    def __init__(self):
        self.calls = []

    def __call__(self, X, y, weight):
        self.calls.append((X, np.asarray(y), np.asarray(weight)))
        rate = float(np.average(y, weights=weight))
        return lambda rows: 0.9 * rate + rows["publish_hour"].to_numpy() / 1000


def observations():
    """Three channels with many uploads and one with few, with channel totals for the similarity."""
    obs = pd.concat([syn.random_dataset(seed=3, videos_per_channel=160),
                     syn.random_dataset(seed=4, channels=("UCtiny",), videos_per_channel=22)], ignore_index=True)
    obs["channel_view_count"] = obs["channel_id"].map(lambda c: TOTALS[c][0]).astype("float64")
    obs["channel_video_count"] = obs["channel_id"].map(lambda c: TOTALS[c][1]).astype("float64")
    return obs


def hand_table(counts, start="2026-11-01", labels=lambda i: i % 2):
    """Rows with constant features except publish_hour; counts = {channel: videos}."""
    rows = []
    for channel, n in counts.items():
        for i in range(n):
            rows.append({"video_id": f"{channel}-{start}-{i}", "channel_id": channel,
                         "published_at": pd.Timestamp(start, tz="UTC") + i * pd.Timedelta(hours=1),
                         "duration_seconds": 300, "duration_bucket": "long", "category_id": "24",
                         "publish_hour": i % 24, "publish_weekday": 1, "days_since_previous_upload": 1.0,
                         "is_first_in_data": False, "size_band": "small", "size_band_backfilled": False,
                         **{f"baseline_{a}": 3.0 for a in (7, 14, 30)}, **{f"n_prior_{a}": 9 for a in (7, 14, 30)},
                         strategies.B_STAR: 3.0, LABEL: labels(i)})
    return pd.DataFrame(rows)


class SplitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(1)
        minutes = np.sort(rng.integers(0, 46 * 24 * 60, 3000))
        cls.published = pd.Series(pd.Timestamp("2026-10-20T18:30", tz="UTC") + pd.to_timedelta(minutes, unit="m"))
        cls.split = split.choose_split(cls.published, horizon=7)
        cls.part = cls.split.assign(cls.published)

    def test_parts_are_disjoint_and_in_time_order(self):
        self.assertEqual(set(self.part), {"train", "validation", "test", "embargo"})
        at = {p: self.published[self.part == p] for p in split.PARTS}
        self.assertLess(at["train"].max(), at["validation"].min())
        self.assertLess(at["validation"].max(), at["test"].min())

    def test_label_windows_close_before_the_next_part_starts(self):
        at = {p: self.published[self.part == p] for p in split.PARTS}
        self.assertLess(at["train"].max() + WINDOW, self.split.validation_start)
        self.assertLess(at["validation"].max() + WINDOW, self.split.test_start)
        self.assertGreaterEqual(at["validation"].min(), self.split.validation_start)
        self.assertGreaterEqual(at["test"].min(), self.split.test_start)

    def test_window_closing_exactly_at_validation_start_is_embargoed(self):
        v, t, second = self.split.validation_start, self.split.test_start, pd.Timedelta(seconds=1)
        times = pd.Series([v - WINDOW - second, v - WINDOW, v - second, v, t - WINDOW - second, t - WINDOW, t])
        self.assertEqual(list(self.split.assign(times)),
                         ["train", "embargo", "embargo", "validation", "validation", "embargo", "test"])

    def test_boundaries_are_colombo_midnights_near_60_20_20(self):
        for boundary in (self.split.validation_start, self.split.test_start):
            local = boundary.tz_convert("+05:30")
            self.assertEqual(local, local.normalize())
        kept = self.part[self.part != "embargo"].value_counts(normalize=True)
        for part, share in zip(split.PARTS, split.FRACTIONS):
            self.assertAlmostEqual(kept[part], share, delta=0.05)

    def test_too_short_a_period_is_refused(self):
        with self.assertRaises(ValueError):
            split.choose_split(self.published[self.published < self.published.min() + 10 * DAY], horizon=7)


class SimilarityTests(unittest.TestCase):
    END = pd.Timestamp(syn.FIRST_NIGHT) + 10 * DAY  # exactly at a nightly snapshot

    def test_only_snapshots_before_the_training_end_are_used(self):
        obs = observations()
        before = strategies.channel_profiles(obs, self.END)
        counts = ["subscriber_count", "channel_view_count", "channel_video_count"]
        later = obs["channel_observed_at"] >= self.END
        self.assertTrue((obs["channel_observed_at"] == self.END).any())  # the boundary itself is exercised
        changed = obs.copy()
        changed.loc[later, counts] = changed.loc[later, counts] * 50 + 1
        pd.testing.assert_frame_equal(before, strategies.channel_profiles(changed, self.END))
        pd.testing.assert_frame_equal(before, strategies.channel_profiles(obs[~later], self.END))
        earlier = obs.copy()
        earlier.loc[~later, counts] = earlier.loc[~later, counts] * 50 + 1
        self.assertFalse(before.equals(strategies.channel_profiles(earlier, self.END)))

    def test_cosine_of_standardized_profiles(self):
        profiles = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [2.0, 2.0, 2.0], "c": [5.0, 1.0, 0.0]}, index=list("xyz"))
        z = (profiles - profiles.mean()) / profiles.std(ddof=0).replace(0, 1)
        got = strategies.similarity_matrix(profiles)
        expected = z.loc["x"] @ z.loc["y"] / (np.linalg.norm(z.loc["x"]) * np.linalg.norm(z.loc["y"]))
        self.assertAlmostEqual(got.at["x", "y"], expected)
        np.testing.assert_allclose(np.diag(got), 1.0)

    def test_top_three_candidates_clipped_at_zero(self):
        names = list("abcdef")
        similarity = pd.DataFrame(np.eye(6), index=names, columns=names)
        similarity.loc["a"] = [1.0, 0.9, 0.5, -0.4, 0.8, 0.7]
        near = strategies.nearest_channels(similarity, ["a", "b", "c", "d", "e"])  # f has no training videos
        self.assertEqual(near["a"], {"b": 0.9, "e": 0.8, "c": 0.5})
        self.assertEqual(strategies.nearest_channels(similarity, ["b", "c", "d"])["a"], {"b": 0.9, "c": 0.5, "d": 0.0})

    def test_shrinkage_baseline_by_hand(self):
        table = pd.DataFrame({"channel_id": ["own"] * 4 + ["alone"],
                              "published_at": pd.Timestamp("2026-11-20", tz="UTC"),
                              "baseline_7": [4.0, 4.0, np.nan, 4.0, 2.0], "n_prior_7": [10, 30, 0, 0, 10]})
        near = {"own": {"k1": 0.6, "k2": 0.2, "k3": 0.5}, "alone": {}}
        values = {"k1": 3.0, "k2": 5.0, "k3": np.nan}  # k3 has no baseline yet and is left out

        def prior(ages, queries):
            return pd.DataFrame({"baseline": [values.get(c, np.nan) for c in queries["channel_id"]]})
        got = strategies.shrinkage_baseline(table, None, near, prior, 7)
        mean = (0.6 * 3 + 0.2 * 5) / 0.8  # 3.5
        np.testing.assert_allclose(got, [0.5 * 4 + 0.5 * mean, 0.75 * 4 + 0.25 * mean, mean, mean, 2.0])


class StrategyTests(unittest.TestCase):
    def run_hand(self, train, score, near):
        fit = RecordingFit()
        out = strategies.run_strategies(train, LABEL, score.drop(columns=LABEL), dataset.FEATURE_COLUMNS, near, fit)
        return out, fit

    def test_channel_only_fallbacks(self):
        train = pd.concat([hand_table({"enough": 20}), hand_table({"few": 19}, labels=lambda i: int(i < 5)),
                           hand_table({"one": 30}, labels=lambda i: 1)], ignore_index=True)
        score = hand_table({"enough": 3, "few": 2, "one": 2, "new": 2}, start="2026-12-01")
        out, _ = self.run_hand(train, score, {})
        own = out[out["strategy"] == "channel_only"].groupby("channel_id")
        self.assertEqual(own["source"].unique().str[0].to_dict(), {
            "enough": "model", "few": "fallback_few_videos", "one": "fallback_one_class",
            "new": "fallback_no_training_videos"})
        self.assertEqual(own["train_rows"].first().to_dict(), {"enough": 20, "few": 19, "one": 30, "new": 0})
        self.assertTrue((own.get_group("few")["score"] == 5 / 19).all())
        self.assertTrue((own.get_group("one")["score"] == 1.0).all())
        np.testing.assert_allclose(own.get_group("new")["score"], train[LABEL].mean())

    def test_every_row_gets_one_score_per_strategy(self):
        train = hand_table({"a": 40, "b": 5})
        score = hand_table({"a": 4, "b": 3, "new": 2}, start="2026-12-01")
        out, _ = self.run_hand(train, score, {"a": {"b": 0.5}, "b": {"a": 0.0}})
        self.assertEqual(len(out), 3 * len(score))
        self.assertFalse(out.duplicated(["strategy", "video_id"]).any())
        self.assertEqual(out.groupby("strategy")["video_id"].apply(set).to_dict(),
                         dict.fromkeys(strategies.STRATEGIES, set(score["video_id"])))
        self.assertTrue(out["score"].notna().all())

    def test_sample_weights(self):
        train = hand_table({"a": 30, "b": 30, "c": 30, "d": 30})
        score = hand_table({"a": 1}, start="2026-12-01")
        _, fit = self.run_hand(train, score, {"a": {"b": 0.7, "c": 0.0}})
        pooled, channel_only, weighted = fit.calls
        self.assertTrue((pooled[2] == 1).all() and len(pooled[2]) == 120)
        self.assertEqual(set(train.loc[channel_only[0].index, "channel_id"]), {"a"})
        weights = pd.Series(weighted[2], index=train.loc[weighted[0].index, "channel_id"])
        self.assertEqual(weights.groupby(level=0).unique().str[0].to_dict(), {"a": 1.0, "b": 0.7})  # c and d: 0
        self.assertIn(strategies.B_STAR, weighted[0].columns)
        self.assertNotIn(strategies.B_STAR, pooled[0].columns)

    def test_rows_to_score_must_not_carry_the_label(self):
        train = hand_table({"a": 30})
        with self.assertRaises(ValueError):
            strategies.run_strategies(train, LABEL, train, dataset.FEATURE_COLUMNS, {}, RecordingFit())

    @unittest.skipUnless(HAS_LIGHTGBM, "lightgbm is not installed")
    def test_lightgbm_constant_model_is_flagged(self):
        out = strategies.run_strategies(hand_table({"a": 25}), LABEL, hand_table({"a": 2}).drop(columns=LABEL),
                                        dataset.FEATURE_COLUMNS, {}, strategies.fit_lightgbm)
        self.assertEqual(set(out[out["strategy"] == "channel_only"]["source"]), {"model_constant"})


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = observations()
        cls.fit = RecordingFit()
        cls.result = evaluate.run(cls.obs, syn.CUTOFF, cls.fit)
        cls.rows = cls.result["rows"]

    def run_with_flipped_labels(self, part):
        """The same run with every label of one part inverted."""
        original = dataset.build_dataset
        flipped_ids = set(self.rows.loc[self.rows["part"] == part, "video_id"])
        self.assertGreater(len(flipped_ids), 20)

        def flipped(obs, cutoff):
            table, report = original(obs, cutoff)
            hit = table["video_id"].isin(flipped_ids)
            table.loc[hit, LABEL] = ~table.loc[hit, LABEL]
            return table, report
        with patch.object(dataset, "build_dataset", flipped):
            return evaluate.run(self.obs, syn.CUTOFF, RecordingFit())

    def test_every_test_video_is_predicted_by_every_strategy(self):
        test = set(self.rows.loc[self.rows["part"] == "test", "video_id"])
        predicted = self.result["predictions"].query("part == 'test'")
        self.assertEqual(len(predicted), 3 * len(test))
        for _, own in predicted.groupby("strategy"):
            self.assertEqual(set(own["video_id"]), test)
        self.assertTrue(predicted["score"].notna().all())

    def test_models_see_training_rows_and_publish_time_features_only(self):
        train = set(self.rows.index[self.rows["part"] == "train"])
        self.assertGreater(len(self.fit.calls), 3)
        for X, y, _ in self.fit.calls:
            self.assertLessEqual(set(X.index), train)
            np.testing.assert_array_equal(y, self.rows.loc[X.index, LABEL])
            self.assertLessEqual(set(X.columns), {*dataset.FEATURE_COLUMNS, strategies.B_STAR})
            self.assertFalse(set(X.columns) & set(dataset.OUTCOME_COLUMNS))

    def test_test_labels_change_neither_scores_nor_thresholds(self):
        other = self.run_with_flipped_labels("test")
        self.assertEqual(other["thresholds"], self.result["thresholds"])
        pd.testing.assert_frame_equal(other["predictions"].drop(columns=LABEL),
                                      self.result["predictions"].drop(columns=LABEL))
        self.assertFalse(other["metrics"]["roc_auc"].equals(self.result["metrics"]["roc_auc"]))

    def test_validation_labels_change_thresholds_but_not_scores(self):
        other = self.run_with_flipped_labels("validation")
        self.assertNotEqual(other["thresholds"], self.result["thresholds"])
        pd.testing.assert_series_equal(other["predictions"]["score"], self.result["predictions"]["score"])

    def test_training_inputs_need_nothing_observed_after_validation_starts(self):
        """Truncation: training rows, their labels and B* are the same when the data ends at validation start."""
        start = self.result["split"].validation_start
        known = self.obs[self.obs["observed_at"] < start]
        table, _ = dataset.build_dataset(known, start)
        rows = dataset.labelled(table)
        ages = dataset.labels.views_at_age(known, start)
        rows[strategies.B_STAR] = strategies.shrinkage_baseline(
            rows, ages, self.result["neighbours"], dataset.labels.prior_baselines, dataset.HORIZON)
        columns = [*dataset.FEATURE_COLUMNS, strategies.B_STAR, LABEL]
        train = self.rows[self.rows["part"] == "train"].set_index("video_id")[columns]
        pd.testing.assert_frame_equal(rows.set_index("video_id").loc[train.index, columns], train)

    @unittest.skipUnless(HAS_LIGHTGBM, "lightgbm is not installed")
    def test_lightgbm_run_is_repeatable(self):
        first, second = (evaluate.run(self.obs, syn.CUTOFF) for _ in range(2))
        pd.testing.assert_frame_equal(first["predictions"], second["predictions"])
        self.assertIn("model", set(first["predictions"]["source"]))

    def test_summary_covers_dataset_split_and_metrics(self):
        manifest = {"freeze_id": "synthetic"}
        text = evaluate.summary_markdown(self.result, manifest, {"UCsynA": "Synthetic | A"})
        for expected in ("Synthetic \\| A","per size band", "insufficient_history", "embargo", "traditional_pooled"):
            self.assertIn(expected, text)
        info = dataset.summarize(self.result["table"], self.result["report"])
        self.assertEqual(info["total"]["videos"], self.obs["video_id"].nunique())
        self.assertEqual(sum(v["labelled"] for v in info["per_channel"].values()), info["exclusion_report"]["7"]["ok"])


class MetricTests(unittest.TestCase):
    def test_threshold_maximizes_f1(self):
        y, score = np.array([0, 0, 1, 1, 1]), np.array([0.1, 0.6, 0.4, 0.7, 0.8])
        self.assertEqual(evaluate.choose_threshold(y, score), 0.4)  # F1 6/7; 0.7 gives 4/5
        self.assertEqual(evaluate.choose_threshold(np.array([1, 1]), np.array([0.2, 0.2])), 0.2)

    def test_metrics_by_hand(self):
        m = evaluate.compute_metrics(np.array([0, 1, 0, 1]), np.array([0.2, 0.3, 0.6, 0.9]), 0.5)
        self.assertEqual((m["n"], m["positives"], m["roc_auc"], m["f1"], m["balanced_accuracy"]), (4, 2, 0.75, 0.5, 0.5))
        self.assertAlmostEqual(m["pr_auc"], (1 + 2 / 3) / 2)
        self.assertAlmostEqual(m["f1_all_positive"], 2 / 3)

    def test_one_class_groups_are_not_scored(self):
        negative = evaluate.compute_metrics(np.zeros(3), np.array([0.1, 0.2, 0.3]), 0.5)
        self.assertTrue(all(np.isnan(negative[k]) for k in evaluate.METRICS))
        positive = evaluate.compute_metrics(np.ones(3), np.array([0.1, 0.2, 0.9]), 0.5)
        self.assertTrue(np.isnan(positive["roc_auc"]) and np.isnan(positive["balanced_accuracy"]))


if __name__ == "__main__":
    unittest.main()
