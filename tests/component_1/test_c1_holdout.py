"""holdout.py (Refinement 3) on synthetic data only: no freeze, no export, no database.

TEST DATA (synthetic): invented Derana profiles (D1..D4), invented holdout channels (UChold...), invented
videos and tiny XGBoost models trained here in the test, never by holdout.py. The holdout test itself
trains nothing; these tests check the pre-registered rules, the gates that run before any holdout row is
read, and that output is anonymized and written once.
"""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("c1_holdout", ROOT / "research/component_1/modeling/holdout.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
LABEL, B, A, C = h.LABEL, h.SIMILARITY, h.POOLED_STRATEGY, h.CHANNEL_ONLY
PROFILE = ["log_subscribers", "log_videos", "log_views_per_video", "short_share", "median_log_duration",
           "log_uploads_per_week", "category_24_share", "category_25_share"]


def derana_profiles():
    return pd.DataFrame([[4.0, 3.0, 2.0, 0.1, 2.5, 1.0, 0.8, 0.2],
                         [5.0, 3.5, 3.0, 0.5, 1.8, 1.5, 0.1, 0.9],
                         [3.0, 2.0, 1.5, 0.9, 1.5, 0.5, 0.5, 0.5],
                         [6.0, 4.0, 3.5, 0.0, 3.0, 2.0, 0.0, 1.0]], index=["D1", "D2", "D3", "D4"], columns=PROFILE)


def video_rows(n, channel, category="25", start=0, size_band="small"):
    """Rows with every model input and outcome column, as dataset.build_dataset gives them."""
    rng = np.random.default_rng(start)
    rows = pd.DataFrame({
        "video_id": [f"{channel}_v{start + i}" for i in range(n)], "channel_id": channel,
        "published_at": pd.Timestamp("2026-11-01T00:00Z") + pd.to_timedelta(np.arange(n), unit="h"),
        "duration_seconds": rng.integers(20, 3000, n).astype(float), "category_id": category,
        "publish_hour": rng.integers(0, 24, n), "publish_weekday": rng.integers(0, 7, n),
        "days_since_previous_upload": rng.uniform(0.01, 2, n), "is_first_in_data": False,
        "size_band": size_band, "size_band_backfilled": False})
    rows["duration_bucket"] = np.where(rows["duration_seconds"] <= 60, "short", "long")
    for a in h.dataset.labels.HORIZONS:
        rows[f"baseline_{a}"], rows[f"n_prior_{a}"] = rng.uniform(2, 4, n), 30
    for column in h.dataset.OUTCOME_COLUMNS:
        rows[column] = "ok" if column.startswith("label_status") else 0.0
    return rows


def scored_frame(seed=0, sizes=(("UCholdA", 14), ("UCholdB", 12), ("UCholdC", 5))):
    """Holdout videos with a label and the three scores; UCholdC has too few videos to count."""
    rng, parts = np.random.default_rng(seed), []
    for channel, n in sizes:
        y = np.array([0, 1] * (n // 2) + [0] * (n % 2))
        parts.append(pd.DataFrame({
            "video_id": [f"{channel}_{i}" for i in range(n)], "channel_id": channel,
            "published_at": h.PERIOD_START, "size_band": "small", LABEL: y,
            B: np.clip(0.3 + 0.3 * y + rng.normal(0, 0.15, n), 0, 1), A: rng.uniform(0, 1, n), C: 0.4316,
            "neighbour": "D2", "similarity": 0.9}))
    return pd.concat(parts, ignore_index=True)


def synthetic_result():
    scored = scored_frame()
    overall, per_channel = h.metric_tables(scored)
    spans = h.intervals(scored)
    return {"scored": scored, "overall": overall, "per_channel": per_channel, "intervals": spans,
            "decisions": h.decisions(spans), "threshold": h.THRESHOLD, "classification": h.classification(scored, h.THRESHOLD),
            "base_rate": 0.4316, "channels_with_videos": 3, "channels_in_export": 4}


class SettingsTests(unittest.TestCase):
    def test_the_pre_registered_settings(self):
        self.assertEqual(h.PROFILE_END, pd.Timestamp("2026-11-21T18:30Z"))  # 22 Nov 00:00 Colombo
        self.assertEqual((h.PERIOD_START, h.PERIOD_END), (pd.Timestamp("2026-11-29T18:30Z"), pd.Timestamp("2026-12-05T18:30Z")))
        self.assertEqual((h.THRESHOLD, h.LABEL, h.DERANA_TEST_PRIMARY), (0.432139, "above_baseline_7", 0.702))
        self.assertEqual((h.evaluate.REPLICATES, h.evaluate.SEED, h.evaluate.MIN_CHANNEL_ROWS), (5000, 42, 10))
        self.assertEqual(h.STRATEGIES, ("similarity_weighted", "traditional_pooled", "channel_only"))
        self.assertEqual(h.evaluation.CUTOFF, h.dataset.freeze.CUTOFF)

    def test_holdout_py_trains_nothing_and_reads_the_holdout_only_through_the_export(self):
        source = (ROOT / "research/component_1/modeling/holdout.py").read_text(encoding="utf-8")
        for forbidden in ("fit(", "fit_for", "XGBClassifier", "xgboost.train", ".train(", "psycopg", "load_dotenv",
                          "evaluation_observations", "os.environ"):
            self.assertNotIn(forbidden, source, forbidden)
        self.assertIn("evaluation.load_evaluation(", source)
        self.assertNotIn("bstar", source)


class SimilarityTests(unittest.TestCase):
    def test_derana_scaling_is_that_of_the_strategy_code(self):
        d = derana_profiles()
        pd.testing.assert_frame_equal(h.similarity_to(d, d), h.strategies.similarity_matrix(d), atol=1e-12)

    def test_a_holdout_channel_like_a_derana_channel_takes_it_among_the_candidates_only(self):
        d = derana_profiles()
        holdout = d.loc[["D2"]].rename(index={"D2": "UCholdA"})
        near = h.nearest(h.similarity_to(holdout, d), ["D1", "D2", "D3"])
        self.assertEqual(near.loc[0, "neighbour"], "D2")
        self.assertAlmostEqual(near.loc[0, "similarity"], 1.0)
        self.assertFalse(near.loc[0, "profile_missing"])
        near = h.nearest(h.similarity_to(holdout, d), ["D1", "D3", "D4"])  # D2 has no saved model here
        self.assertNotEqual(near.loc[0, "neighbour"], "D2")

    def test_each_holdout_channel_is_placed_on_its_own(self):
        d = derana_profiles()
        one = pd.DataFrame([[4.5, 3.2, 2.4, 0.3, 2.0, 1.2, 0.4, 0.6]], index=["UCholdA"], columns=PROFILE)
        two = pd.concat([one, pd.DataFrame([[9.0, 9.0, 9.0, 1.0, 4.0, 3.0, 1.0, 0.0]], index=["UCholdB"], columns=PROFILE)])
        pd.testing.assert_series_equal(h.similarity_to(one, d).loc["UCholdA"], h.similarity_to(two, d).loc["UCholdA"])

    def test_missing_profile_and_ties_take_the_first_channel_id(self):
        d = derana_profiles()
        d.loc["D0"] = d.loc["D3"]  # D0 and D3 identical
        holdout = pd.DataFrame([d.loc["D3"].to_numpy(), [np.nan] * len(PROFILE)], index=["UCholdA", "UCholdB"], columns=PROFILE)
        near = h.nearest(h.similarity_to(holdout, d), ["D3", "D0", "D1"]).set_index("channel_id")
        self.assertEqual(near.loc["UCholdA", "neighbour"], "D0")  # tie: byte order
        self.assertEqual(near.loc["UCholdB", "neighbour"], "D0")  # no profile: similarity 0 with all
        self.assertTrue(near.loc["UCholdB", "profile_missing"])
        self.assertEqual(near.loc["UCholdB", "similarity"], 0.0)

    def test_holdout_profile_uses_derana_columns_and_only_data_before_the_end(self):
        end = h.PROFILE_END
        snaps = pd.DataFrame({"channel_id": ["UCholdA", "UCholdA", "UCholdB"],
                              "channel_observed_at": [end - pd.Timedelta(days=2), end, end - pd.Timedelta(days=1)],
                              "subscriber_count": [999, 10**9, 99], "channel_view_count": [10**6, 1, 10**4],
                              "channel_video_count": [100, 1, 10]})
        videos = pd.DataFrame({"channel_id": ["UCholdA"] * 3 + ["UCholdB"] * 2,
                               "published_at": [end - pd.Timedelta(days=3), end - pd.Timedelta(days=1), end,
                                                end - pd.Timedelta(days=1), end - pd.Timedelta(days=1)],
                               "duration_seconds": [30, 600, 600, 100, 200], "category_id": ["24", "10", "24", "10", "10"]})
        out = h.holdout_profiles(snaps, videos, PROFILE, ["UCholdA", "UCholdB", "UCholdC"])
        self.assertEqual(list(out.columns), PROFILE)
        self.assertAlmostEqual(out.loc["UCholdA", "log_subscribers"], np.log10(1000))  # the snapshot at the end is not used
        self.assertAlmostEqual(out.loc["UCholdA", "category_24_share"], 0.5)  # the video at the end is not used
        self.assertEqual(out.loc["UCholdA", "category_25_share"], 0.0)
        self.assertEqual(out.loc["UCholdB", "category_24_share"], 0.0)  # its category 10 has no Derana column
        self.assertTrue(out.loc["UCholdC"].isna().all())


class VideosAndInputsTests(unittest.TestCase):
    def test_only_labelled_videos_of_the_pre_registered_week(self):
        times = [h.PERIOD_START - pd.Timedelta(seconds=1), h.PERIOD_START, h.PERIOD_END - pd.Timedelta(seconds=1),
                 h.PERIOD_END, h.PERIOD_START + pd.Timedelta(days=1)]
        table = pd.DataFrame({"video_id": list("abcde"), "published_at": times, LABEL: [1, 0, 1, 0, 1],
                              h.dataset.STATUS: ["ok", "ok", "ok", "ok", "censored"]})
        self.assertEqual(list(h.holdout_videos(table)["video_id"]), ["b", "c"])

    def test_an_unknown_category_gives_zeros_and_the_columns_are_those_of_training(self):
        train = pd.concat([video_rows(20, "D1", "24"), video_rows(20, "D2", "25", start=20, size_band="large")])
        own = h.model_inputs(train, train)
        rows = video_rows(3, "UCholdA", category="99", start=50, size_band="medium")
        X = h.model_inputs(train, rows)
        self.assertEqual(list(X.columns), list(own.columns))
        categories = [c for c in X.columns if c.startswith("category_id_")]
        self.assertEqual(categories, ["category_id_24", "category_id_25"])
        self.assertTrue((X[categories] == 0).all().all())
        self.assertTrue((X[[c for c in X.columns if c.startswith("size_band_") and c != "size_band_backfilled"]] == 0).all().all())
        self.assertEqual(list(X.index), list(rows["video_id"]))


class MetricTests(unittest.TestCase):
    def test_primary_secondary_and_channel_only_at_one_half(self):
        scored = scored_frame()
        overall, per_channel = h.metric_tables(scored)
        overall = overall.set_index("strategy")
        counted = per_channel[per_channel["counted"]]
        self.assertEqual(list(counted["channel"]), ["channel 1", "channel 2"])  # UCholdC: 5 videos, not counted
        self.assertAlmostEqual(overall.at[B, h.evaluate.PRIMARY], counted[f"roc_auc_{B}"].mean())
        self.assertAlmostEqual(overall.at[C, h.evaluate.PRIMARY], 0.5)
        self.assertAlmostEqual(overall.at[C, "roc_auc"], 0.5)
        self.assertEqual(int(overall.at[B, "channels"]), 2)
        self.assertNotIn("group", per_channel.columns)
        self.assertEqual(list(per_channel["neighbour"].unique()), ["D2"])

    def test_intervals_use_the_existing_bootstrap_and_the_rules_are_strict(self):
        scored = scored_frame()
        spans = h.intervals(scored)
        y, ch = scored[LABEL].to_numpy(), scored["channel_id"].to_numpy()
        direct = h.evaluate.bootstrap_difference(y, ch, scored[B].to_numpy(), scored[A].to_numpy())
        self.assertEqual(spans["b_minus_a"], direct)
        primary = h.evaluate.mean_channel_auc(scored.assign(score=scored[B]), LABEL)
        self.assertAlmostEqual(spans["b"]["estimate"], primary)
        self.assertLessEqual(spans["b"]["low"], spans["b"]["estimate"])
        self.assertLessEqual(spans["b"]["estimate"], spans["b"]["high"])
        self.assertEqual(spans["b"]["channels"], 2)
        rule = lambda low_b, low_d: h.decisions({"b": {"low": low_b}, "b_minus_a": {"low": low_d}})
        self.assertEqual(rule(0.5, 0.0), {"b_generalizes": False, "similarity_helps_on_holdout": False})
        self.assertEqual(rule(0.5001, 0.0001), {"b_generalizes": True, "similarity_helps_on_holdout": True})

    def test_no_qualifying_channel_defines_nothing(self):
        scored = scored_frame(sizes=(("UCholdA", 6), ("UCholdB", 4)))
        spans = h.intervals(scored)
        self.assertTrue(np.isnan(spans["b"]["low"]) and np.isnan(spans["b_minus_a"]["low"]))
        self.assertEqual(h.decisions(spans), {"b_generalizes": False, "similarity_helps_on_holdout": False})

    def test_classes_at_the_existing_threshold_and_the_majority_baseline(self):
        scored = scored_frame()
        table = h.classification(scored, h.THRESHOLD).set_index("model")
        y, p = scored[LABEL].to_numpy(), scored[B].to_numpy() >= h.THRESHOLD
        self.assertAlmostEqual(table.at[B, "accuracy"], float((y == p).mean()))
        self.assertAlmostEqual(table.at[B, "recall"], float(p[y == 1].mean()))
        self.assertEqual((table.at["majority class", "recall"], table.at["majority class", "predicted_positive_rate"]), (0.0, 0.0))
        self.assertAlmostEqual(table.at["majority class", "accuracy"], 1 - y.mean())

    def test_summary_is_anonymized(self):
        text = h.summary_markdown(synthetic_result(), {"D2": "Owned Channel Two"})
        self.assertIn("channel 1", text)
        self.assertIn("Owned Channel Two", text)
        self.assertNotIn("UChold", text)
        self.assertIn("B generalizes (lower end of its interval above 0.5)", text)


@unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
class ScoringTests(unittest.TestCase):
    def test_each_channel_is_scored_by_its_neighbours_saved_model_and_no_model_changes(self):
        import xgboost
        rng = np.random.default_rng(1)
        X = pd.DataFrame({"f1": rng.uniform(0, 1, 60), "f2": rng.uniform(0, 1, 60)},
                         index=pd.Index([f"v{i}" for i in range(60)], name="video_id"))
        with tempfile.TemporaryDirectory() as tmp:
            paths = {}
            for name, column in (("D1", "f1"), ("D2", "f2"), ("pooled", "f1")):
                y = (X[column] > 0.5).astype(int) if name != "pooled" else (X["f1"] + X["f2"] > 1).astype(int)
                booster = xgboost.train({"objective": "binary:logistic", "max_depth": 2, "nthread": 1, "seed": 0},
                                        xgboost.DMatrix(X.to_numpy(), y.to_numpy(), feature_names=list(X.columns)), 5)
                paths[name] = Path(tmp) / f"{name}.json"
                booster.save_model(paths[name])
            before = {n: h.dataset.freeze.file_sha256(p) for n, p in paths.items()}
            models = {n: h._booster(paths[n]) for n in ("D1", "D2")}
            videos = pd.DataFrame({"video_id": X.index, "channel_id": ["UCholdA"] * 30 + ["UCholdB"] * 30,
                                   "published_at": h.PERIOD_START, "size_band": "small", LABEL: 0})
            neighbours = pd.DataFrame({"channel_id": ["UCholdA", "UCholdB"], "neighbour": ["D2", "D1"], "similarity": [0.8, 0.6]})
            out = h.score_videos(videos, X, neighbours, models, h._booster(paths["pooled"]), 0.4316)
            np.testing.assert_allclose(out.loc[out["channel_id"] == "UCholdA", B], h.predict(models["D2"], X.iloc[:30]))
            np.testing.assert_allclose(out.loc[out["channel_id"] == "UCholdB", B], h.predict(models["D1"], X.iloc[30:]))
            np.testing.assert_allclose(out[A], h.predict(h._booster(paths["pooled"]), X))
            self.assertTrue((out[C] == 0.4316).all())
            self.assertEqual(before, {n: h.dataset.freeze.file_sha256(p) for n, p in paths.items()})


class GateTests(unittest.TestCase):
    """main() refuses before any holdout row is read, and writes its folder once."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.results = base / "results"
        self.run_dir = self.results / "modeling" / "freeze_synthetic" / h.RUN_NAME
        (self.run_dir / "models").mkdir(parents=True)
        self.manifest_d = {"freeze_id": "freeze_synthetic", "content_sha256": "d" * 64,
                           "files": {"parquet_sha256": "e" * 64}, "cutoff": {"exclusive_utc": "2026-12-13T18:30:00+00:00"}}
        (self.run_dir / "run.json").write_text(json.dumps({"content_sha256": "d" * 64}), encoding="utf-8")
        index = pd.DataFrame({"strategy": [A, B], "channel_id": [h.POOLED, "D1"],
                              "file": [f"{A}__{h.POOLED}.json", f"{B}__D1.json"]})
        index.to_csv(self.run_dir / "models/index.csv", index=False)
        for i, file in enumerate(index["file"]):
            (self.run_dir / "models" / file).write_text(f"{{\"model\": {i}}}", encoding="utf-8")
        pd.DataFrame({"strategy": [B], "threshold": [0.4321390986]}).to_csv(self.run_dir / "classification_metrics.csv", index=False)
        export = self.results / h.evaluation.EXPORT_NAME
        export.mkdir()
        self.manifest_h = {"freeze_id": h.evaluation.EXPORT_NAME, "content_sha256": "a" * 64, "files": {"parquet_sha256": "b" * 64},
                           "cutoff": {"exclusive_utc": "2026-12-13T18:30:00+00:00"}}
        (export / "manifest.json").write_text(json.dumps(self.manifest_h), encoding="utf-8")
        self.plan, self.doc = base / "plan.md", base / "model_data.md"
        self.plan.write_text(f"{h.PREREGISTERED}\n", encoding="utf-8")
        file_hash = h.dataset.freeze.file_sha256
        self.hashes = ["d" * 64, "e" * 64, "a" * 64, "b" * 64, file_hash(self.run_dir / "models/index.csv"),
                       *(file_hash(self.run_dir / "models" / f) for f in index["file"])]
        self.doc.write_text("\n".join(self.hashes), encoding="utf-8")
        self.calls = []
        self.result = None
        for target, value in (("PLAN_DOC", self.plan), ("MODEL_DOC", self.doc),
                              ("derana_side", lambda *a: self.calls.append("derana") or {"side": True}),
                              ("holdout_side", self.fake_holdout_side)):
            patcher = patch.object(h, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target, value in (("RESULTS", self.results), ("load_frozen", lambda: (pd.DataFrame(), self.manifest_d))):
            patcher = patch.object(h.dataset.freeze, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(h.evaluation, "load_evaluation", self.fake_load_evaluation)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_load_evaluation(self, folder):
        self.calls.append("holdout rows read")
        return pd.DataFrame({"channel_id": ["UCholdA"]}), self.manifest_h

    def fake_holdout_side(self, side, obs, cutoff, threshold):
        self.calls.append("holdout scored")
        if self.result is None:
            raise h.HoldoutError("stopped by the test")
        return self.result

    def run_main(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = h.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_all_gates_pass_then_derana_checks_come_before_any_holdout_row(self):
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("stopped by the test", err)
        self.assertEqual(self.calls, ["derana", "holdout rows read", "holdout scored"])
        self.assertFalse((self.run_dir / h.OUT_NAME).exists())

    def test_a_missing_hash_refuses_before_reading_the_holdout(self):
        for missing, name in ((self.hashes[2], "holdout export content"), (self.hashes[3], "holdout export parquet"),
                              (self.hashes[-1], f"models/{B}__D1.json"), (self.hashes[0], "training freeze content")):
            self.doc.write_text("\n".join(x for x in self.hashes if x != missing), encoding="utf-8")
            code, _, err = self.run_main()
            self.assertEqual(code, 2)
            self.assertIn(name, err)
            self.assertEqual(self.calls, [])

    def test_other_gates_refuse_before_reading_the_holdout(self):
        cases = {
            "pre-registered section": lambda: self.plan.write_text("nothing here", encoding="utf-8"),
            "threshold": lambda: pd.DataFrame({"strategy": [B], "threshold": [0.5]}).to_csv(
                self.run_dir / "classification_metrics.csv", index=False),
            "another freeze": lambda: (self.run_dir / "run.json").write_text(json.dumps({"content_sha256": "x"}), encoding="utf-8"),
            "no manifest.json": lambda: (self.results / h.evaluation.EXPORT_NAME / "manifest.json").unlink(),
            "scored once": lambda: (self.run_dir / h.OUT_NAME).mkdir(),
        }
        for message, break_it in cases.items():
            with self.subTest(message=message):
                self.setUp()
                break_it()
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertIn(message, err)
                self.assertEqual(self.calls, [])

    def test_written_once_and_anonymized(self):
        self.result = synthetic_result()
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        folder = self.run_dir / h.OUT_NAME
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         ["channels.csv", "classification.csv", "metrics.csv", "predictions.csv", "run.json", "summary.md"])
        for name in ("summary.md", "channels.csv", "metrics.csv", "classification.csv"):
            self.assertNotIn("UChold", (folder / name).read_text(encoding="utf-8"), name)
        run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((run["holdout_content_sha256"], run["threshold"]), ("a" * 64, h.THRESHOLD))
        self.assertEqual(set(run["decisions"]), {"b_generalizes", "similarity_helps_on_holdout"})
        key = pd.read_csv(folder / "predictions.csv")
        self.assertEqual(sorted(key["channel"].unique()), ["channel 1", "channel 2", "channel 3"])
        self.calls.clear()
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("scored once", err)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
