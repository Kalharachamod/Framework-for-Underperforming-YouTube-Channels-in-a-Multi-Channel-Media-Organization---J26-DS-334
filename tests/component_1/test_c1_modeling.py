"""Split, strategies, tuning and metrics on synthetic data only. No DB, network, frozen data or results files.

Most tests use a stand-in model that records what it was trained on; the tests of
the real models are skipped when lightgbm or xgboost is not installed.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HAS_MODELS = all(importlib.util.find_spec(m) for m in ("lightgbm", "xgboost"))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tuning = load("c1_tuning", ROOT / "research/component_1/modeling/tuning.py")
syn = load("c1_synthetic", Path(__file__).with_name("c1_synthetic.py"))
dataset, split, strategies, evaluate = tuning.dataset, tuning.split, tuning.strategies, tuning.evaluate
algorithms = tuning.algorithms

DAY = pd.Timedelta(days=1)
WINDOW = 8 * DAY
LABEL = dataset.LABEL
TOTALS = {"UCsynA": (6_000_000, 6_000), "UCsynB": (90_000_000, 2_500), "UCsynC": (2_000_000_000, 40_000),
          "UCtiny": (700_000, 1_700)}


class RecordingFit:
    """Stand-in model: the weighted positive rate plus a small term in publish_hour. Keeps its training and
    scoring inputs. fit_for(**setting) returns itself."""

    def __init__(self):
        self.calls, self.scored, self.settings = [], [], []

    def fit_for(self, **setting):
        self.settings.append(setting)
        return self

    def __call__(self, X, y, weight):
        self.calls.append((X, np.asarray(y), np.asarray(weight)))
        rate = float(np.average(y, weights=weight))

        def score(rows):
            self.scored.append(rows)
            return 0.9 * rate + rows["publish_hour"].to_numpy() / 1000
        return score


def stand_in(fit):
    return {"stand_in": algorithms.Algorithm(algorithms.ALGORITHMS["lightgbm"].grid, fit.fit_for)}


def observations():
    """Three channels with many uploads and one with few, with channel totals for the similarity."""
    obs = pd.concat([syn.random_dataset(seed=3, videos_per_channel=160),
                     syn.random_dataset(seed=4, channels=("UCtiny",), videos_per_channel=22)], ignore_index=True)
    obs["channel_view_count"] = obs["channel_id"].map(lambda c: TOTALS[c][0]).astype("float64")
    obs["channel_video_count"] = obs["channel_id"].map(lambda c: TOTALS[c][1]).astype("float64")
    return obs


def hand_rows(counts, labels=lambda i: i % 2):
    """Design matrix, labels and channels with constant features except publish_hour; counts = {channel: videos}."""
    rows = pd.DataFrame([{"channel_id": c, "publish_hour": float(i % 24), "duration_seconds": 300.0, LABEL: labels(i)}
                         for c, n in counts.items() for i in range(n)])
    return rows[["publish_hour", "duration_seconds"]], rows[LABEL], rows["channel_id"]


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

    def test_rolling_folds_keep_the_embargo_and_stay_before_the_test_period(self):
        for periods in (self.split, split.FREEZE_SPLIT):
            folds = split.rolling_folds(periods)
            self.assertEqual(len(folds), 3)
            for fold in folds:
                self.assertEqual(fold.train_end + periods.window, fold.start)
                self.assertLess(fold.start, fold.end)
                self.assertLessEqual(fold.end + periods.window, periods.test_start)
            for earlier, later in zip(folds, folds[1:]):
                self.assertEqual(earlier.end, later.start)
            self.assertEqual(folds[-1], (periods.train_end, periods.validation_start, periods.validation_end))


class SimilarityTests(unittest.TestCase):
    END = pd.Timestamp(syn.FIRST_NIGHT) + 10 * DAY  # exactly at a nightly snapshot

    @classmethod
    def setUpClass(cls):
        cls.obs = observations()
        cls.videos = dataset.features.catalogue(cls.obs)

    def test_size_uses_only_snapshots_before_the_training_end(self):
        before = strategies.size_profile(self.obs, self.END)
        counts = ["subscriber_count", "channel_view_count", "channel_video_count"]
        later = self.obs["channel_observed_at"] >= self.END
        self.assertTrue((self.obs["channel_observed_at"] == self.END).any())  # the boundary itself is exercised
        changed = self.obs.copy()
        changed.loc[later, counts] = changed.loc[later, counts] * 50 + 1
        pd.testing.assert_frame_equal(before, strategies.size_profile(changed, self.END))
        earlier = self.obs.copy()
        earlier.loc[~later, counts] = earlier.loc[~later, counts] * 50 + 1
        self.assertFalse(before.equals(strategies.size_profile(earlier, self.END)))

    def test_content_uses_only_training_period_videos(self):
        end = self.videos["published_at"].sort_values().iloc[300]  # a video published exactly at the end
        before = strategies.content_profile(self.videos, end)
        later = self.videos["published_at"] >= end
        changed = self.videos.copy()
        changed.loc[later, "duration_seconds"] = 5
        changed.loc[later, "category_id"] = "99"
        pd.testing.assert_frame_equal(before, strategies.content_profile(changed, end))
        pd.testing.assert_frame_equal(before, strategies.content_profile(self.videos[~later], end))
        changed = self.videos.copy()
        changed.loc[~later, "duration_seconds"] = 5
        self.assertFalse(before.equals(strategies.content_profile(changed, end)))

    def test_content_profile_by_hand(self):
        end = pd.Timestamp("2026-11-15", tz="UTC")
        videos = pd.DataFrame({
            "channel_id": ["a"] * 4 + ["b"] * 2 + ["late"],
            "published_at": [end - d * DAY for d in (14, 10, 5, 1)] + [end - 3 * DAY, end - 2 * DAY] + [end],
            "duration_seconds": [60, 61, 99, 999, 9, 9, 9], "category_id": ["25", "25", "25", "10"] + ["24"] * 2 + ["1"]})
        got = strategies.content_profile(videos, end)
        self.assertEqual(list(got.index), ["a", "b"])
        self.assertEqual(got["short_share"].to_dict(), {"a": 0.25, "b": 1.0})
        self.assertAlmostEqual(got.at["a", "median_log_duration"], (np.log10(62) + 2) / 2)
        self.assertAlmostEqual(got.at["a", "log_uploads_per_week"], np.log10(1 + 4 / 2))
        self.assertAlmostEqual(got.at["b", "log_uploads_per_week"], np.log10(1 + 2 / 1))  # at least one week
        self.assertEqual(got["category_25_share"].to_dict(), {"a": 0.75, "b": 0.0})
        self.assertEqual({c for c in got if c.startswith("category_")},
                         {"category_10_share", "category_24_share", "category_25_share"})

    def test_cosine_of_standardized_profiles(self):
        profiles = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [2.0, 2.0, 2.0], "c": [5.0, 1.0, np.nan]}, index=list("xyz"))
        z = ((profiles - profiles.mean()) / profiles.std(ddof=0).replace(0, 1)).fillna(0)
        got = strategies.similarity_matrix(profiles)
        expected = z.loc["x"] @ z.loc["z"] / (np.linalg.norm(z.loc["x"]) * np.linalg.norm(z.loc["z"]))
        self.assertAlmostEqual(got.at["x", "z"], expected)
        self.assertEqual(got.at["y", "x"], got.at["x", "y"])

    def test_nearest_candidates_clipped_to_zero_one(self):
        names = list("abcdef")
        similarity = pd.DataFrame(np.eye(6), index=names, columns=names)
        similarity.loc["a"] = [1.0, 0.9, 0.5, -0.4, 0.8, 0.7]
        near = strategies.nearest_channels(similarity, ["a", "b", "c", "d", "e"])  # f has no training videos
        self.assertEqual(near["a"], {"b": 0.9, "e": 0.8, "c": 0.5})
        self.assertEqual(strategies.nearest_channels(similarity, names, None)["a"],
                         {"b": 0.9, "e": 0.8, "f": 0.7, "c": 0.5, "d": 0.0})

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
    CHANNELS = pd.Series(["a", "a", "b", "c", "d"])

    def test_soft_weights_by_hand(self):
        near = {"b": 0.8, "c": 0.0}  # d is not among the k nearest
        np.testing.assert_allclose(strategies.sample_weights(self.CHANNELS, "a", near, 0.25), [1, 1, 0.85, 0.25, 0.25])
        np.testing.assert_allclose(strategies.sample_weights(self.CHANNELS, "a", near, 0.0), [1, 1, 0.8, 0, 0])

    def test_alpha_one_equals_traditional_pooling(self):
        for near in ({}, {"b": 0.8, "c": 0.0}, {"b": 0.1, "c": 0.2, "d": 1.0}):
            np.testing.assert_array_equal(strategies.sample_weights(self.CHANNELS, "a", near, 1.0), np.ones(5))
        X, y, channels = hand_rows({"a": 40, "b": 40, "c": 40}, labels=lambda i: int(i % 24 > 11))
        S, _, held = hand_rows({"a": 24, "c": 24, "new": 24})
        fit, pooled_fit = RecordingFit(), RecordingFit()
        weighted = strategies.score_weighted(X, y, channels, S, held, {"a": {"b": 0.3}, "c": {}}, 1.0, fit)
        pooled = strategies.score_pooled(X, y, S, pooled_fit)
        pd.testing.assert_frame_equal(weighted, pooled)
        for X_used, y_used, weight in fit.calls:
            pd.testing.assert_frame_equal(X_used, pooled_fit.calls[0][0])
            np.testing.assert_array_equal(weight, pooled_fit.calls[0][2])
        for algorithm in algorithms.ALGORITHMS.values() if HAS_MODELS else ():
            model = algorithm.fit_for(**algorithm.grid[-1])
            pd.testing.assert_frame_equal(strategies.score_weighted(X, y, channels, S, held, {}, 1.0, model),
                                          strategies.score_pooled(X, y, S, model))

    def test_zero_weight_rows_are_dropped(self):
        X, y, channels = hand_rows({"a": 30, "b": 30, "c": 30})
        S, _, held = hand_rows({"a": 2, "new": 1})
        fit = RecordingFit()
        out = strategies.score_weighted(X, y, channels, S, held, {"a": {"b": 0.7, "c": 0.0}}, 0.0, fit)
        self.assertEqual(set(channels[fit.calls[0][0].index]), {"a", "b"})
        self.assertEqual(list(out["source"]), ["model", "model", "fallback_no_training_videos"])

    def test_channel_only_fallbacks(self):
        parts = [hand_rows({"enough": 20}), hand_rows({"few": 19}, lambda i: int(i < 5)), hand_rows({"one": 30}, lambda i: 1)]
        X, y, channels = (pd.concat([p[i] for p in parts], ignore_index=True) for i in range(3))
        S, _, held = hand_rows({"enough": 3, "few": 2, "one": 2, "new": 2})
        out = strategies.score_channel_only(X, y, channels, S, held, RecordingFit())
        self.assertEqual(list(out.index), list(S.index))
        own = out.groupby(held)
        self.assertEqual(own["source"].unique().str[0].to_dict(), {
            "enough": "model", "few": "fallback_few_videos", "one": "fallback_one_class",
            "new": "fallback_no_training_videos"})
        self.assertEqual(own["train_rows"].first().to_dict(), {"enough": 20, "few": 19, "one": 30, "new": 0})
        self.assertEqual(own["score"].first()[["few", "one", "new"]].to_dict(), {"few": 5 / 19, "one": 1.0, "new": y.mean()})

    @unittest.skipUnless(HAS_MODELS, "modeling packages are not installed")
    def test_lightgbm_constant_model_is_flagged(self):
        X, y, _ = hand_rows({"a": 25})
        constant = strategies.score_pooled(X, y, X, algorithms.lightgbm_fit(min_child_samples=20, num_leaves=31))
        self.assertEqual(set(constant["source"]), {"model_constant"})


class TuningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = observations()
        cutoff = syn.CUTOFF
        table, _ = dataset.build_dataset(cls.obs, cutoff)
        cls.rows = dataset.labelled(table)
        cls.periods = split.choose_split(cls.rows["published_at"], dataset.HORIZON)
        cls.fit = RecordingFit()
        cls.result = tuning.run(cls.obs, cls.periods, stand_in(cls.fit))

    def test_every_strategy_gets_the_same_model_settings_and_features(self):
        for algorithm in algorithms.ALGORITHMS.values():
            models = {tuple(m.items()) for m in algorithm.grid}
            for strategy in tuning.COLUMNS:
                tried = tuning.settings(algorithm.grid, strategy)
                own = [{k: v for k, v in t.items() if k not in ("alpha", "k")} for t in tried]
                self.assertEqual({tuple(m.items()) for m in own}, models)
                weights = {(t.get("alpha"), t.get("k")) for t in tried}
                self.assertEqual(len(tried), len(models) * len(weights))
                self.assertEqual(weights, {(a, k) for a in (0, 0.25, 0.5, 0.75) for k in (3, "all")}
                                 if strategy.startswith("similarity_weighted") else {(None, None)})
        base = set(dataset.FEATURE_COLUMNS)
        self.assertIn("baseline_7", base)
        for strategy in ("channel_only", "traditional_pooled", "similarity_weighted"):
            self.assertEqual(set(tuning.COLUMNS[strategy]), base)
        for strategy in ("traditional_pooled_bstar", "similarity_weighted_bstar"):
            self.assertEqual(set(tuning.COLUMNS[strategy]), base | {strategies.B_STAR})

    def test_no_test_row_is_used_anywhere(self):
        """Changing every test-period video and observation, or removing them, changes nothing."""
        start = self.periods.test_start
        late = self.obs["observed_at"] >= start
        self.assertGreater(int((self.rows["published_at"] >= start).sum()), 20)
        changed = self.obs.copy()
        numbers = ["view_count", "subscriber_count", "channel_view_count", "channel_video_count"]
        changed.loc[late, numbers] = changed.loc[late, numbers] * 1000 + 7
        changed.loc[self.obs["published_at"] >= start, "duration_seconds"] = 1
        for obs in (changed, self.obs[~late]):
            other = tuning.run(obs, self.periods, stand_in(RecordingFit()))
            for name in ("grid", "reported", "final", "predictions", "metrics", "cold_predictions", "cold_metrics",
                         "intervals"):
                pd.testing.assert_frame_equal(other[name], self.result[name])

    def test_folds_train_and_score_only_their_own_periods(self):
        test_videos = set(self.rows.loc[self.rows["published_at"] >= self.periods.test_start, "video_id"])
        for data in self.result["prepared"]:
            self.assertLess((data.train["published_at"] + WINDOW).max(), data.fold.start)
            self.assertTrue(data.held["published_at"].between(data.fold.start, data.fold.end, inclusive="left").all())
            self.assertFalse((set(data.train["video_id"]) | set(data.held["video_id"])) & test_videos)
            self.assertGreater(len(data.held), 10)
        allowed = set().union(*(set(d.matrices[c][0].columns) for d in self.result["prepared"] for c in d.matrices))
        self.assertEqual(allowed, {*dataset.FEATURE_COLUMNS, strategies.B_STAR})
        self.assertFalse(allowed & set(dataset.OUTCOME_COLUMNS))

    def test_training_inputs_need_nothing_observed_after_the_fold_starts(self):
        """Truncation: each fold's training rows, labels, B* and profiles are the same if the data ends at its start."""
        for data in self.result["prepared"]:
            known = self.obs[self.obs["observed_at"] < data.fold.start]
            table, _ = dataset.build_dataset(known, data.fold.start)
            ages = dataset.labels.views_at_age(known, data.fold.start)
            again = tuning.prepare(known, table, ages, data.fold)
            pd.testing.assert_frame_equal(again.profiles, data.profiles)
            columns = [*dataset.FEATURE_COLUMNS, strategies.B_STAR, LABEL]
            pd.testing.assert_frame_equal(again.train.set_index("video_id")[columns],
                                          data.train.set_index("video_id")[columns])

    def test_validation_labels_do_not_change_the_settings_behind_the_validation_table(self):
        grid = self.result["grid"].copy()
        last = grid["fold"] == grid["fold"].max()
        rng = np.random.default_rng(0)
        grid["roc_auc"] = rng.random(len(grid))
        other = grid.copy()
        other.loc[last, "roc_auc"] = rng.random(int(last.sum()))
        pd.testing.assert_frame_equal(tuning.choose(grid, [1, 2]), tuning.choose(other, [1, 2]))
        self.assertFalse(tuning.choose(grid, [1, 2, 3]).equals(tuning.choose(other, [1, 2, 3])))
        best = tuning.choose(grid, [1, 2])
        for strategy in tuning.COLUMNS:
            means = grid[(grid["strategy"] == strategy) & ~last].groupby("setting")["roc_auc"].mean()
            self.assertEqual(best.at[("stand_in", strategy), "setting"], means.idxmax())

    def test_run_reports_settings_from_the_earlier_folds_and_reads_nothing_from_the_test_start_on(self):
        rng = np.random.default_rng(1)
        grid = self.result["grid"].assign(roc_auc=rng.random(len(self.result["grid"])))
        rows = self.result["predictions"].query("strategy == 'channel_only'").drop(columns=["algorithm", "strategy"])
        with patch.object(tuning, "tune", return_value=(grid, {(s, i): rows for s in tuning.COLUMNS for i in range(72)})), \
                patch.object(dataset, "build_dataset", wraps=dataset.build_dataset) as build:
            result = tuning.run(self.obs, self.periods, stand_in(self.fit))
        pd.testing.assert_frame_equal(result["reported"], tuning.choose(grid, [1, 2]))
        pd.testing.assert_frame_equal(result["final"], tuning.choose(grid, [1, 2, 3]))
        self.assertFalse(result["reported"]["setting"].equals(result["final"]["setting"]))
        self.assertLess(build.call_args.args[0]["observed_at"].max(), self.periods.test_start)

    def test_ties_keep_the_first_and_simplest_setting(self):
        grid = self.result["grid"].assign(roc_auc=0.5)
        self.assertTrue((tuning.choose(grid, [1, 2])["setting"] == 0).all())
        first = {name: a.grid[0] for name, a in algorithms.ALGORITHMS.items()}
        self.assertEqual(first, {"lightgbm": {"num_leaves": 7, "min_child_samples": 20},
                                 "xgboost": {"max_depth": 2, "min_child_weight": 10},
                                 "random_forest": {"max_depth": 4, "min_samples_leaf": 20},
                                 "logistic_regression": {"C": 0.01}})

    def test_settings_are_tuned_on_overall_auc_and_strategies_compared_per_channel(self):
        self.assertEqual(evaluate.PRIMARY, "mean_channel_roc_auc")
        grid = self.result["grid"].assign(**{evaluate.PRIMARY: 0.0})
        pd.testing.assert_frame_equal(tuning.choose(grid, [1, 2]), self.result["reported"])
        row = self.result["metrics"].query("scope == 'overall' and strategy == 'channel_only'").iloc[0]
        own = self.result["predictions"].query("strategy == 'channel_only'")
        self.assertEqual(row[evaluate.PRIMARY], evaluate.mean_channel_auc(own, LABEL))

    def test_every_validation_video_is_scored_and_the_summary_is_complete(self):
        held = set(self.result["prepared"][-1].held["video_id"])
        for _, own in self.result["predictions"].groupby("strategy"):
            self.assertEqual(set(own["video_id"]), held)
            self.assertEqual(len(own), len(held))
        self.assertTrue(self.result["predictions"]["score"].notna().all())
        overall = self.result["metrics"].query("scope == 'overall'")
        self.assertEqual(list(overall["strategy"]), list(tuning.COLUMNS))
        text = tuning.summary_markdown(self.result, "synthetic", {"UCsynA": "Synthetic | A"})
        for expected in ("Synthetic \\| A", "neighbour 3", "per size band", "mean_channel_roc_auc", "No test video", "Cold start", "95% intervals"):
            self.assertIn(expected, text)

    @unittest.skipUnless(HAS_MODELS, "modeling packages are not installed")
    def test_real_models_use_weights_and_are_repeatable(self):
        data = self.result["prepared"][-1]
        X, S = data.matrices["similarity_weighted_bstar"]
        y = data.train[LABEL].to_numpy()
        self.assertTrue(X.isna().any().any())  # missing baselines reach every model
        weight = np.where(y == 1, 1.0, 0.2)
        for name, algorithm in algorithms.ALGORITHMS.items():
            with self.subTest(name):
                fit = algorithm.fit_for(**algorithm.grid[-1])
                plain, again, weighted = fit(X, y, np.ones(len(y)))(S), fit(X, y, np.ones(len(y)))(S), fit(X, y, weight)(S)
                np.testing.assert_array_equal(plain, again)
                self.assertTrue(((plain >= 0) & (plain <= 1)).all() and np.ptp(plain) > 0)
                self.assertGreater(weighted.mean(), plain.mean())  # negatives count less

    @unittest.skipUnless(HAS_MODELS, "modeling packages are not installed")
    def test_parallel_processes_give_the_same_scores(self):
        data, model = self.result["prepared"][:1], algorithms.ALGORITHMS["logistic_regression"]
        model = model._replace(grid=model.grid[:1])
        for one, two in zip(tuning.tune(data, "lr", model), tuning.tune(data, "lr", model, jobs=2)):
            if isinstance(one, dict):
                one, two = pd.concat(one), pd.concat(two)
            pd.testing.assert_frame_equal(one, two)

    @unittest.skipUnless(HAS_MODELS, "modeling packages are not installed")  # their versions are recorded
    def test_written_settings_match_the_chosen_ones(self):
        models = stand_in(self.fit)
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            tuning.write_results(self.result, {"freeze_id": "synthetic", "content_sha256": "0"}, out, {}, models)
            saved = json.loads((out / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual({p.name for p in out.iterdir()}, {
                "tuning_grid.csv", "validation_metrics.csv", "validation_predictions.csv", "cold_start_metrics.csv",
                "cold_start_predictions.csv", "bootstrap_intervals.csv", "channel_similarity.csv", "settings.json",
                "summary.md"})
        for name, best in (("validation_table_settings", "reported"), ("final_run_settings", "final")):
            for strategy in tuning.COLUMNS:
                i = self.result[best].at[("stand_in", strategy), "setting"]
                got = {k: v for k, v in saved[name]["stand_in"][strategy].items() if k != "mean_roc_auc"}
                self.assertEqual(got, tuning.settings(models["stand_in"].grid, strategy)[i])
        self.assertFalse(saved["test_period_used"])

    def test_dataset_summary_counts(self):
        table, report = dataset.build_dataset(self.obs, syn.CUTOFF)
        info = dataset.summarize(table, report)
        self.assertEqual(info["total"]["videos"], self.obs["video_id"].nunique())
        self.assertEqual(sum(v["labelled"] for v in info["per_channel"].values()), info["exclusion_report"]["7"]["ok"])


class ColdStartTests(unittest.TestCase):
    """The hidden channel keeps its metadata and snapshots; nothing that depends on its views is used."""
    HIDDEN = "UCsynA"

    @classmethod
    def setUpClass(cls):
        cls.obs = observations()
        table, _ = dataset.build_dataset(cls.obs, syn.CUTOFF)
        cls.periods = split.choose_split(dataset.labelled(table)["published_at"], dataset.HORIZON)
        cls.fold = split.rolling_folds(cls.periods)[-1]
        cls.warm, cls.cold = cls.prepared(cls.obs, None), cls.prepared(cls.obs, cls.HIDDEN)

    @classmethod
    def prepared(cls, obs, hidden):
        known = obs[obs["observed_at"] < cls.periods.test_start]
        table, _ = dataset.build_dataset(known, cls.periods.test_start)
        return tuning.prepare(known, table, dataset.labels.views_at_age(known, cls.periods.test_start), cls.fold, hidden)

    def scores(self, data, strategy, fit):
        setting = {"num_leaves": 7, "min_child_samples": 5, "alpha": 0.5, "k": "all"}
        return tuning.score(strategy, setting, data, fit.fit_for)

    def test_no_label_of_the_hidden_channel_reaches_training(self):
        own = set(self.warm.train.loc[self.warm.train["channel_id"] == self.HIDDEN, "video_id"])
        self.assertGreater(len(own), 20)  # there is something to hide
        self.assertEqual(len(self.cold.train), len(self.warm.train) - len(own))
        self.assertEqual(set(self.cold.held["channel_id"]), {self.HIDDEN})
        for strategy in tuning.COLUMNS:
            fit = RecordingFit()
            self.scores(self.cold, strategy, fit)
            self.assertEqual(len(fit.calls), 0 if strategy == "channel_only" else 1)
            for X, y, _ in fit.calls:
                rows = self.cold.train.loc[X.index]
                self.assertNotIn(self.HIDDEN, set(rows["channel_id"]))
                self.assertFalse(set(rows["video_id"]) & own)
                np.testing.assert_array_equal(y, rows[LABEL])

    def test_the_hidden_channels_views_change_nothing(self):
        """New views (and so new labels and baselines) for the hidden channel leave inputs and scores the same."""
        changed = self.obs.copy()
        own = changed["channel_id"] == self.HIDDEN
        changed.loc[own, "view_count"] = np.random.default_rng(5).integers(1, 10**7, int(own.sum()))
        other = self.prepared(changed, self.HIDDEN)
        self.assertEqual(list(other.held["video_id"]), list(self.cold.held["video_id"]))
        self.assertFalse((other.held[LABEL] == self.cold.held[LABEL]).all())  # its labels did change
        models = [RecordingFit] + ([lambda: algorithms.ALGORITHMS["lightgbm"]] if HAS_MODELS else [])
        for strategy in tuning.COLUMNS:
            for a, b in zip(self.cold.matrices[strategy], other.matrices[strategy]):
                pd.testing.assert_frame_equal(a, b)
            for model in models:
                a, b = (self.scores(d, strategy, model()).drop(columns=LABEL) for d in (self.cold, other))
                pd.testing.assert_frame_equal(a, b)

    def test_own_baselines_are_hidden_and_b_star_is_the_neighbour_baseline(self):
        for strategy, columns in tuning.COLUMNS.items():
            for matrix in self.cold.matrices[strategy]:
                self.assertEqual(set(matrix.columns), {c for c in columns if not c.startswith(("baseline_", "n_prior_"))})
        held = self.cold.held
        self.assertTrue(held[["baseline_7", "baseline_14", "baseline_30"]].isna().all().all())
        self.assertTrue((held[["n_prior_7", "n_prior_14", "n_prior_30"]] == 0).all().all())
        known = self.obs[self.obs["observed_at"] < self.periods.test_start]
        ages = dataset.labels.views_at_age(known, self.periods.test_start)
        near = pd.Series(self.cold.neighbours[3][self.HIDDEN])
        values = pd.DataFrame({c: dataset.labels.prior_baselines(ages, pd.DataFrame({
            "channel_id": c, "horizon": 7, "as_of": held["published_at"].to_numpy()}))["baseline"].to_numpy() for c in near.index})
        weights = values.notna() * near
        np.testing.assert_allclose(held[strategies.B_STAR], (values.fillna(0) * weights).sum(axis=1) / weights.sum(axis=1))

    def test_other_channels_do_not_use_the_hidden_channels_baseline(self):
        for near in self.cold.neighbours.values():
            self.assertFalse(any(self.HIDDEN in n for n in near.values()))
        self.assertTrue(any(self.HIDDEN in n for n in self.warm.neighbours[3].values()))
        with patch.object(strategies, "shrinkage_baseline", wraps=strategies.shrinkage_baseline) as b_star:
            self.prepared(self.obs, self.HIDDEN)
        self.assertEqual(b_star.call_count, 2)  # training and scored rows
        for call in b_star.call_args_list:
            self.assertNotIn(self.HIDDEN, set(call.args[1]["channel_id"]))

    def test_metadata_and_snapshots_stay_in_the_similarity_profile(self):
        pd.testing.assert_frame_equal(self.cold.profiles, self.warm.profiles)
        pd.testing.assert_frame_equal(self.cold.similarity, self.warm.similarity)

    def test_channel_only_falls_back_to_the_rate_of_the_other_channels(self):
        out = self.scores(self.cold, "channel_only", RecordingFit())
        self.assertEqual(set(out["source"]), {"fallback_no_training_videos"})
        others = self.warm.train[self.warm.train["channel_id"] != self.HIDDEN]
        np.testing.assert_allclose(out["score"], others[LABEL].mean())

    def test_every_channel_with_ten_validation_videos_is_hidden_once(self):
        result = tuning.run(self.obs, self.periods, stand_in(RecordingFit()))
        counts = self.warm.held["channel_id"].value_counts()
        expected = counts[counts >= 10]
        self.assertGreater(len(expected), 1)
        for _, rows in result["cold_predictions"].groupby(["algorithm", "strategy"]):
            self.assertEqual(rows["channel_id"].value_counts().to_dict(), expected.to_dict())
        overall = result["cold_metrics"].query("scope == 'overall' and strategy == 'channel_only'")
        self.assertEqual(list(overall[evaluate.PRIMARY]), [0.5])


class MetricTests(unittest.TestCase):
    def test_markdown_escapes_pipes_in_headers_and_cells(self):
        got = evaluate.markdown(pd.DataFrame({"News | English (24)": ["a | b", 0.5]}))
        self.assertEqual(got, "| News \\| English (24) |\n|---|\n| a \\| b |\n| 0.500 |")

    def test_bootstrap_difference(self):
        rng = np.random.default_rng(0)
        channels = np.repeat(["a", "b", "nine", "one_class"], [60, 12, 9, 12])
        y = np.r_[rng.integers(0, 2, 60), [0, 1] * 6, [0, 1, 0, 1, 0, 1, 0, 1, 1], np.ones(12, int)]
        good, noise = y + rng.normal(0, 0.7, len(y)), np.round(rng.normal(size=len(y)), 1)  # noise has ties
        got = evaluate.bootstrap_difference(y, channels, good, noise, 2000)
        mean = lambda s: evaluate.mean_channel_auc(pd.DataFrame({"channel_id": channels, LABEL: y, "score": s}), LABEL)
        self.assertAlmostEqual(got["difference"], mean(good) - mean(noise))
        self.assertEqual(got["channels"], 2)
        self.assertTrue(0 < got["low"] < got["difference"] < got["high"])
        self.assertEqual(got, evaluate.bootstrap_difference(y, channels, good, noise, 2000))  # fixed seed
        same = evaluate.bootstrap_difference(y, channels, good, good * 2 + 1, 200)
        self.assertEqual((same["difference"], same["low"], same["high"]), (0, 0, 0))  # paired: same ranking, no spread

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
        self.assertTrue(all(np.isnan(negative[k]) for k in ("roc_auc", "pr_auc", "f1", "balanced_accuracy")))
        positive = evaluate.compute_metrics(np.ones(3), np.array([0.1, 0.2, 0.9]), 0.5)
        self.assertTrue(np.isnan(positive["roc_auc"]) and np.isnan(positive["balanced_accuracy"]))

    def test_mean_channel_auc_counts_channels_with_ten_rows_and_both_classes(self):
        def rows(channel, y, score):
            return pd.DataFrame({"channel_id": channel, LABEL: y, "score": score})
        data = pd.concat([rows("perfect", [0] * 5 + [1] * 5, np.arange(10)), rows("random", [0, 1] * 5, 0.5),
                          rows("nine", [1] * 4 + [0] * 5, np.arange(9)), rows("one_class", [1] * 12, np.arange(12))])
        self.assertEqual(evaluate.mean_channel_auc(data, LABEL), 0.75)
        counted = evaluate.channel_metrics(data, LABEL).set_index("group")["counted"]
        self.assertEqual(counted.to_dict(), {"nine": False, "one_class": False, "perfect": True, "random": True})


if __name__ == "__main__":
    unittest.main()
