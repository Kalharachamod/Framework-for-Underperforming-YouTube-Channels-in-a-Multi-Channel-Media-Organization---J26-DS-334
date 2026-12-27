"""Refinement 1 (counterfactual plans) on synthetic data and hand-written models only.

No DB, network, frozen data, saved models or results files. Each model is a formula of the
four actionable inputs, so the best plans are known by hand.
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("c1_counterfactuals", ROOT / "research/component_1/modeling/counterfactuals.py")
cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cf)
page, LABEL = cf.page, cf.LABEL
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None

COLS = ["duration_seconds", "publish_hour", "publish_weekday", "days_since_previous_upload", "is_first_in_data",
        "baseline_7", "duration_bucket_long", "duration_bucket_short", "category_id_25"]
AT = {c: i for i, c in enumerate(COLS)}
THRESHOLD = 0.432139


def own(n=100):
    """Training rows of one channel: lengths 30 to 600 s, gaps 0.1 to 2 days; 17:00 to 20:00 usual, 03:00 not."""
    hours = [17] * 20 + [18] * 30 + [19] * 25 + [20] * 23 + [3] * 2 if n == 100 else [18] * n
    return pd.DataFrame({"duration_seconds": np.linspace(30, 600, n), "publish_hour": hours,
                         "publish_weekday": np.arange(n) % 7, "days_since_previous_upload": np.linspace(0.1, 2, n)})


BIG, THIN, FREE = cf.channel_range("big", own(100)), cf.channel_range("thin", own(10)), cf.free_grid(own(100))


def row(length=300.0, hour=18, weekday=2, gap=0.5):
    out = np.zeros(len(COLS))
    out[[AT["duration_seconds"], AT["publish_hour"], AT["publish_weekday"], AT["days_since_previous_upload"]]] = \
        length, hour, weekday, gap
    out[AT["is_first_in_data"]], out[AT["baseline_7"]], out[AT["category_id_25"]] = float(np.isnan(gap)), 3.2, 1
    if not np.isnan(length):
        out[AT["duration_bucket_short" if length <= 60 else "duration_bucket_long"]] = 1
    return out


def model(fn):
    """A predict function from a formula of length, hour, weekday and gap."""
    return lambda rows: np.asarray(fn(*(np.asarray(rows)[:, AT[c]] for c in cf.COLUMNS.values())), dtype="float64") \
        * np.ones(len(rows))


def run(fn, channel=BIG, **start):
    return cf.evaluate_video(model(fn), COLS, row(**start), channel, FREE, THRESHOLD)


def first(result, method="usual_range"):
    return result["methods"][method]["suggestions"][0]


class UsualRangeTests(unittest.TestCase):
    def test_the_range_is_that_of_the_confidence_rule(self):
        self.assertEqual(BIG.usual["usual_length"], [58, 572])
        self.assertAlmostEqual(BIG.usual["longest_usual_gap_days"], 1.905)
        self.assertEqual(len(BIG.grid.length), 19)
        self.assertEqual(len(BIG.grid.gap), 11)
        self.assertTrue(((BIG.grid.length >= 58) & (BIG.grid.length <= 572)).all())
        self.assertEqual(BIG.grid.gap.max(), BIG.usual["longest_usual_gap_days"])  # the limit itself is tried

    def test_inside_agrees_with_outside_usual_and_needs_twenty_videos(self):
        rng = np.random.default_rng(0)
        planned = np.column_stack([rng.uniform(0, 800, 3000), rng.integers(0, 24, 3000), rng.integers(0, 7, 3000),
                                   rng.uniform(0, 3, 3000)])
        edges = np.array([[58, 18, 0, 1.905], [572, 17, 6, 0], [57, 18, 0, 1], [573, 18, 0, 1], [300, 18, 0, 1.906],
                          [300, 3, 0, 1], [np.nan, 18, 0, 1], [300, 18, 0, np.nan]], dtype="float64")
        planned = np.vstack([planned, edges])
        expected = [page.outside_usual(BIG.usual, l, int(h), g) == [] for l, h, _, g in planned]
        np.testing.assert_array_equal(cf.inside(planned, BIG), expected)
        self.assertEqual(page.outside_usual(THIN.usual, 300, 18, 0.5), [])  # inside its own range, but
        self.assertFalse(cf.inside(planned, THIN).any())  # fewer than 20 training videos: never inside

    def test_every_combination_with_the_start_added(self):
        planned = cf.plans(cf.start_plan(COLS, row(length=333, gap=0.77)), BIG.grid)
        self.assertEqual(len(planned), 20 * 24 * 7 * 12)
        self.assertIn(333, planned[:, cf.LENGTH])
        self.assertEqual(len(np.unique(planned, axis=0)), len(planned))
        first_video = cf.plans(cf.start_plan(COLS, row(length=315, gap=np.nan)), BIG.grid)  # 315 s is a grid value
        self.assertTrue(np.isnan(first_video[:, cf.GAP]).all())  # the first video in the data keeps no gap
        self.assertEqual(len(first_video), 19 * 24 * 7)

    def test_model_rows_rebuild_the_start_and_follow_the_length(self):
        start = row(length=300, gap=0.5)
        np.testing.assert_array_equal(cf.model_rows(COLS, start, cf.start_plan(COLS, start)[None, :])[0], start)
        out = cf.model_rows(COLS, start, np.array([[60, 18, 2, 0.5], [61, 3, 5, 9], [np.nan, 18, 2, 0.5]]))
        np.testing.assert_array_equal(out[:, AT["duration_bucket_short"]], [1, 0, 0])
        np.testing.assert_array_equal(out[:, AT["duration_bucket_long"]], [0, 1, 0])
        for fixed in ("baseline_7", "category_id_25", "is_first_in_data"):
            self.assertTrue((out[:, AT[fixed]] == start[AT[fixed]]).all())

    def test_proximity_by_hand(self):
        start = np.array([300, 23, 6, 0.5])
        planned = np.array([[300, 1, 0, 0.5], [600, 23, 6, 1.0], [5000, 23, 6, 0.5], [np.nan, 23, 6, 0.5],
                            [300, 23, 6, 0.5]])
        span, scale = np.log10(573) - np.log10(59), np.log10(1 + 24 * 1.905)
        np.testing.assert_allclose(cf.proximity(planned, start, BIG), [
            (2 / 12 + 1 / 3) / 4,  # 23:00 to 01:00 and Sunday to Monday, around the circle
            ((np.log10(601) - np.log10(301)) / span + (np.log10(25) - np.log10(13)) / scale) / 4,
            1 / 4, 1 / 4, 0])  # capped at 1; a change to an unknown length counts 1; no change counts 0


class SearchTests(unittest.TestCase):
    def test_fewest_changes_then_largest_gain_and_one_per_set_of_features(self):
        got = run(lambda l, h, w, g: 0.1 + 0.4 * (h == 20) + 0.45 * (l >= 500))
        found = got["methods"]["usual_range"]["suggestions"]
        self.assertEqual([s["changed"] for s in found], ["length", "hour", "length+hour"])
        self.assertAlmostEqual(found[0]["gain"], 0.45)
        self.assertEqual(found[0]["duration_seconds"], BIG.grid.length[BIG.grid.length >= 500].min())  # the nearest
        self.assertAlmostEqual(found[2]["probability"], 0.95)
        self.assertTrue(all(s["inside_usual_range"] and s["confidence"] == "High" for s in found))  # 100 videos

    def test_ties_take_the_smaller_value(self):
        found = first(run(lambda l, h, w, g: np.where((h == 17) | (h == 19), 0.9, 0.1)))
        self.assertEqual((found["changed"], found["publish_hour"]), ("hour", 17.0))

    def test_a_start_outside_the_usual_range_has_to_change(self):
        got = run(lambda l, h, w, g: np.where(l >= 500, 0.9, 0.1), hour=3)  # 03:00 has 2 training videos
        found = first(got)
        self.assertEqual((found["changed"], found["publish_hour"]), ("length+hour", 20.0))  # 20:00 is nearest to 03:00
        self.assertTrue(found["inside_usual_range"])
        for method in ("one_at_a_time", "unconstrained"):
            loose = first(got, method)
            self.assertEqual(loose["changed"], "length")
            self.assertFalse(loose["inside_usual_range"])
            self.assertEqual(loose["confidence"], "Low")

    def test_the_unconstrained_grid_can_leave_the_range(self):
        got = run(lambda l, h, w, g: np.where(h == 3, 0.9, 0.1))
        self.assertEqual(got["methods"]["usual_range"]["status"], cf.NOT_REACHED)
        self.assertEqual(first(got, "unconstrained")["publish_hour"], 3.0)
        self.assertAlmostEqual(got["methods"]["usual_range"]["best_probability"], 0.1)

    def test_a_channel_without_a_usual_range_gets_no_feasible_plan(self):
        got = run(lambda l, h, w, g: np.where(h == 20, 0.9, 0.1), channel=THIN)
        self.assertEqual(got["methods"]["usual_range"]["status"], cf.NO_PLAN)
        self.assertEqual(got["methods"]["one_at_a_time"]["status"], cf.NO_PLAN)
        self.assertEqual(got["methods"]["unconstrained"]["status"], cf.SUGGESTION)
        self.assertIsNone(got["target"])
        self.assertTrue(np.isnan(got["methods"]["usual_range"]["best_probability"]))

    def test_nothing_reaches_the_threshold_and_a_plan_above_it_gets_no_search(self):
        got = run(lambda l, h, w, g: 0.2)
        self.assertEqual({m: r["status"] for m, r in got["methods"].items()}, dict.fromkeys(cf.METHODS, cf.NOT_REACHED))
        self.assertEqual(got["methods"]["usual_range"]["suggestions"], [])
        self.assertEqual(run(lambda l, h, w, g: 0.5)["methods"], {})

    def test_reaching_exactly_the_threshold_counts(self):
        self.assertEqual(first(run(lambda l, h, w, g: np.where(h == 19, THRESHOLD, 0.1)))["publish_hour"], 19.0)

    def test_the_first_video_in_the_data_keeps_its_gap_missing(self):
        got = run(lambda l, h, w, g: np.where(h == 20, 0.9, 0.1), gap=np.nan)
        for method in cf.METHODS:
            self.assertTrue(all(np.isnan(s["days_since_previous_upload"]) for s in got["methods"][method]["suggestions"]))

    def test_one_at_a_time_takes_the_best_value_of_each_feature(self):
        got = run(lambda l, h, w, g: 0.1 + 0.4 * (w == 4) + 0.45 * (h == 20))
        found = got["methods"]["one_at_a_time"]["suggestions"]
        self.assertEqual([(s["changed"], s["n_changed"]) for s in found], [("hour", 1), ("weekday", 1)])

    def test_the_backtest_target_is_the_best_feasible_plan_with_the_start_included(self):
        by_hour = lambda l, h, w, g: 0.1 + 0.01 * h
        kept = run(by_hour, hour=20)["target"]
        self.assertEqual((kept["proximity"], kept["n_changed"]), (0.0, 0))
        self.assertAlmostEqual(kept["probability"], 0.3)
        moved = run(by_hour, hour=18)["target"]
        self.assertEqual(moved["n_changed"], 1)
        self.assertAlmostEqual(moved["proximity"], 2 / 12 / 4)

    def test_a_second_search_gives_the_same_suggestions(self):
        fn = lambda l, h, w, g: 0.05 + 0.1 * (h == 19) + 0.2 * (w == 5) + 0.15 * (l > 400) + 0.1 * (g < 0.3)
        self.assertEqual(run(fn), run(fn))
        self.assertEqual(first(run(fn))["n_changed"], 3)  # at most 0.40 with two changes


class WeekTests(unittest.TestCase):
    def test_one_row_per_video_and_method_and_channels_without_a_model(self):
        inputs = pd.DataFrame([row(), row(hour=19), row()], index=pd.Index(["a", "b", "c"], name="video_id"), columns=COLS)
        videos = pd.DataFrame({"video_id": ["a", "b", "c"], "channel_id": ["big", "big", "none"]})
        predict = model(lambda l, h, w, g: np.where(h == 19, 0.6, 0.1) + 0 * l)
        done = cf.evaluate_week("test", videos, inputs, {"big": BIG}, {"big": predict}, FREE, THRESHOLD)
        status = done["status"].set_index(["video_id", "method"])
        self.assertEqual(len(status), 9)
        self.assertEqual(set(status.loc["c", "status"]), {cf.NO_MODEL})
        self.assertFalse(status.loc["b", "below"].any())  # already above: no search
        self.assertEqual(status.at[("a", "usual_range"), "status"], cf.SUGGESTION)
        self.assertEqual(list(done["suggestions"].columns), cf.SUGGESTION_COLUMNS)
        self.assertEqual(done["videos"].set_index("video_id").at["b", "target_proximity"], 0.0)

    def test_the_saved_scores_must_be_reproduced(self):
        saved = pd.Series([0.1, 0.2], index=["a", "b"])
        cf.check_reproduces(saved + 1e-7, saved)
        with self.assertRaisesRegex(SystemExit, "do not reproduce"):
            cf.check_reproduces(saved + 1e-5, saved)


class MetricsTests(unittest.TestCase):
    STATUS = pd.DataFrame({"week": "test", "method": "usual_range", "video_id": list("abcd"),
                           "channel_id": ["big", "big", "big", "none"], "below": [True, True, False, False],
                           "status": [cf.SUGGESTION, cf.NOT_REACHED, None, cf.NO_MODEL],
                           "best_probability": [0.6, 0.3, np.nan, np.nan]})
    FOUND = pd.DataFrame({"week": "test", "method": "usual_range", "video_id": ["a", "a"], "channel_id": "big",
                          "rank": [1, 2], "gain": [0.2, 0.3], "n_changed": [1, 2], "proximity": [0.1, 0.2],
                          "duration_seconds": [300.0, 400.0], "publish_hour": [18.0, 19.0], "publish_weekday": 2.0,
                          "days_since_previous_upload": 0.5, "inside_usual_range": True, "confidence": "High"})

    def test_metrics_by_hand(self):
        got = cf.summarize(self.STATUS, self.FOUND)
        expected = {"videos": 4, "no_saved_model": 1, "below_threshold": 2, "with_suggestion": 1, "validity": 0.5,
                    "no_feasible_plan": 0, "nothing_reaches": 1, "other_status": 0, "mean_gain_points_first": 20.0,
                    "mean_gain_points_all": 25.0, "sparsity_first": 1.0, "share_one_change": 1.0, "proximity_first": 0.1,
                    "plausibility": 1.0, "confidence_high": 1.0, "confidence_medium": 0.0, "confidence_low": 0.0,
                    "diversity": 2.0,
                    "share_two_or_more": 1.0, "mean_best_probability": 0.45}
        self.assertEqual(set(got), set(expected))
        for key, value in expected.items():
            self.assertAlmostEqual(got[key], value, msg=key)

    def test_scopes_leave_out_channels_without_a_usual_range(self):
        status = pd.concat([self.STATUS, self.STATUS.iloc[[0]].assign(video_id="e", channel_id="thin", status=cf.NO_PLAN)])
        out = cf.metrics(status, self.FOUND, {"big": BIG, "thin": THIN})
        one = lambda scope, column: out.loc[out["scope"] == scope, column].item()
        self.assertAlmostEqual(one("all channels", "validity"), 1 / 3)
        self.assertAlmostEqual(one("channels with at least 20 training videos", "validity"), 0.5)
        self.assertEqual(out.loc[out["channel_id"] == "thin", "no_feasible_plan"].item(), 1)
        self.assertEqual(sorted(out.loc[out["scope"] == "channel", "channel_id"]), ["big", "none", "thin"])


class BacktestTests(unittest.TestCase):
    def test_rate_difference_by_hand(self):
        point, low, high = cf.rate_difference([True, True, False, False], [1, 0, 0, 0], ["a"] * 4)
        self.assertAlmostEqual(point, 0.5)
        self.assertTrue(-1 <= low <= high <= 1)
        self.assertTrue(np.isnan(cf.rate_difference([True, True], [1, 0], ["a", "a"])[0]))  # no other videos

    def test_strata_cuts_and_the_mean_over_channels(self):
        near, far = [0.0] * 10, [0.5] * 10
        videos = pd.DataFrame({"channel_id": ["a"] * 20 + ["b"] * 20 + ["c"],
                               LABEL: [1] * 10 + [0] * 10 + [1, 0] * 5 + [1, 0] * 5 + [1],
                               "start_probability": [0.6] * 10 + [0.2] * 10 + [0.6] * 10 + [0.2] * 10 + [0.9],
                               "target_proximity": near + far + near + far + [np.nan]})
        got = cf.backtest(videos, THRESHOLD)
        self.assertEqual(len(got), 9)
        main = got[got["primary"] & (got["stratum"] == "all")].iloc[0]
        self.assertEqual((main["videos"], main["close"], main["others"]), (40, 20, 20))  # no target: left out
        self.assertAlmostEqual(main["difference"], 0.75 - 0.25)
        self.assertAlmostEqual(main["mean_channel_difference"], (1.0 + 0.0) / 2)
        self.assertEqual(main["channels_in_mean"], 2)
        above = got[got["primary"] & (got["stratum"] == "at or above threshold")].iloc[0]
        self.assertEqual((above["close"], above["others"]), (20, 0))
        self.assertEqual(sorted(got["cut"].unique()), [0.05, 0.10, 0.20])


class RunTests(unittest.TestCase):
    def test_a_second_run_is_refused_before_any_work(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "modeling/synthetic" / cf.RUN_NAME / cf.OUT_NAME).mkdir(parents=True)
            with patch.object(cf.dataset.freeze, "load_frozen", return_value=(None, {"freeze_id": "synthetic"})), \
                    patch.object(cf.dataset.freeze, "RESULTS", Path(folder)), \
                    patch.object(cf, "evaluate_week") as search, self.assertRaisesRegex(SystemExit, "runs once"):
                cf.main([])
            search.assert_not_called()

    def test_the_output_folder_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            cf.write(Path(folder) / "out", {"a.txt": "1"})
            with self.assertRaises(FileExistsError):
                cf.write(Path(folder) / "out", {"a.txt": "2"})
            self.assertEqual((Path(folder) / "out/a.txt").read_text(encoding="utf-8"), "1")

    @unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
    def test_the_predictor_gives_the_probabilities_of_predictions_score(self):
        import xgboost
        rng = np.random.default_rng(1)
        X = np.vstack([row(rng.uniform(30, 600), rng.integers(0, 24), rng.integers(0, 7), rng.uniform(0, 2)) for _ in range(200)])
        booster = xgboost.train({"max_depth": 2, "objective": "binary:logistic", "seed": 42},
                                xgboost.DMatrix(X, label=(X[:, AT["publish_hour"]] > 12).astype(float), feature_names=COLS), 5)
        np.testing.assert_array_equal(cf.predictor(booster, COLS)(X), page.score(booster, COLS, X)[0])


if __name__ == "__main__":
    unittest.main()
