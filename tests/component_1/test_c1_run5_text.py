"""run5_text.py on synthetic data only. No DB, network, frozen data, text file or results files.

TEST DATA (synthetic): the observations of test_c1_modeling.py, invented titles, descriptions
and tags for every synthetic video, and a synthetic run 4 written by the unchanged run 4 code
(final.py) into a temporary folder. The real models use a one-setting XGBoost grid so the
tests stay fast; the stand-in model of test_c1_modeling.py checks the tuning loop.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyarrow as pa


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = Path(__file__).resolve().parents[2]
run5 = load("c1_run5_text", ROOT / "research/component_1/modeling/run5_text.py")
finals = load("c1_final_tests_for_run5", Path(__file__).with_name("test_c1_final.py"))
helpers, final4 = finals.helpers, finals.final  # final4: run 4 code with the run 4 columns
tuning, dataset, split, algorithms, evaluate = run5.tuning, run5.dataset, run5.split, run5.algorithms, run5.evaluate
tf = run5.text_features
LABEL, CUTOFF = dataset.LABEL, finals.CUTOFF
GRID = [{"max_depth": 2, "min_child_weight": 1}]
SMALL = algorithms.Algorithm(GRID, algorithms.xgboost_fit)
MANIFEST = {**finals.MANIFEST, "cutoff": {"exclusive_utc": CUTOFF.isoformat()}}
TEXT_MANIFEST = {"files": {"parquet": "derana_text_2026-12-29.parquet", "parquet_sha256": "a" * 64},
                 "content_sha256": "b" * 64}


def text_rows(video_ids):
    """Invented text for every video; every 37th from the 6th on was 'not returned'."""
    rows = []
    for n, video in enumerate(sorted(video_ids)):
        if n % 37 == 5:
            rows.append((video, None, None, None))
            continue
        rows.append((video, f"SYNTHETIC title {n} " + "!" * (n % 3) + ("?" if n % 4 == 0 else ""),
                     "SYNTHETIC line\n" * (n % 5) + ("0:00 start" if n % 6 == 0 else ""),
                     [f"SYNTHETIC-{i}" for i in range(n % 4)]))
    return pd.DataFrame(rows, columns=["video_id", "title", "description", "tags"])


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def predictions(score, n=40):
    """Two channels of n/2 videos with alternating labels; score(y) gives the scores."""
    y = np.arange(n) % 2
    return pd.DataFrame({"video_id": [f"v{i:03d}" for i in range(n)], "channel_id": np.where(np.arange(n) < n // 2, "UCa", "UCb"),
                         LABEL: y, "score": score(y), "algorithm": "xgboost", "strategy": "similarity_weighted"})


@unittest.skipUnless(helpers.HAS_MODELS, "modeling packages are not installed")
class Run5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.obs = helpers.observations()
        table, _ = dataset.build_dataset(cls.obs, CUTOFF)
        cls.periods = split.choose_split(dataset.labelled(table)["published_at"], dataset.HORIZON)
        cls.text = text_rows(cls.obs["video_id"].unique())
        cls.features = tf.text_features(cls.text)
        small4 = {"xgboost": final4.algorithms.Algorithm(GRID, final4.algorithms.xgboost_fit)}
        chosen4 = final4.load_settings(finals.settings_file(root, small4), finals.MANIFEST, small4)
        cls.result4 = final4.run(cls.obs, CUTOFF, final4.final_fold(cls.periods, CUTOFF), chosen4, small4)
        cls.run4 = root / "run4_source" / "modeling/synthetic" / final4.RUN_NAME
        final4.write_results(cls.result4, finals.MANIFEST, cls.run4, {})
        cls.result = run5.run(cls.obs, cls.features, cls.periods, CUTOFF, SMALL, jobs=1)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def fresh_results(self):
        """A results folder holding a copy of the synthetic run 4."""
        folder = Path(tempfile.mkdtemp(dir=self.tmp.name)) / "results"
        shutil.copytree(self.run4, folder / "modeling/synthetic" / final4.RUN_NAME)
        return folder

    # Inputs and settings ------------------------------------------------------------------------

    def test_columns_are_run4_plus_the_twenty_text_features(self):
        base = final4.tuning.COLUMNS
        self.assertEqual(list(run5.COLUMNS), list(base))
        for strategy, columns in base.items():
            self.assertEqual(run5.COLUMNS[strategy], (*columns, *tf.FEATURE_COLUMNS))
        self.assertIs(tuning.COLUMNS, run5.COLUMNS)
        self.assertEqual(len(run5.TEXT), 20)
        self.assertNotIn("title_chars", final4.tuning.COLUMNS["traditional_pooled"])  # run 4's code is unchanged
        self.assertEqual(run5.explain.FEATURES[-20:], run5.TEXT)

    def test_xgboost_only_with_the_run3_grid(self):
        self.assertEqual(run5.MAIN, "xgboost")
        self.assertIs(run5.ALGORITHM, algorithms.ALGORITHMS["xgboost"])
        self.assertEqual(len(run5.ALGORITHM.grid), 9)
        self.assertEqual({s: len(tuning.settings(run5.ALGORITHM.grid, s)) for s in run5.COLUMNS},
                         {"channel_only": 9, "traditional_pooled": 9, "similarity_weighted": 72,
                          "traditional_pooled_bstar": 9, "similarity_weighted_bstar": 72})
        self.assertEqual(set(self.result["predictions"]["algorithm"]), {"xgboost"})

    def test_tuning_loop_equals_tuning_tune(self):
        recorder = helpers.RecordingFit()
        stand_in = algorithms.Algorithm(algorithms.ALGORITHMS["lightgbm"].grid, recorder.fit_for)
        mine = run5.tune(self.result["prepared"], stand_in, "stand_in", 1)
        reference, _ = tuning.tune(self.result["prepared"], "stand_in", stand_in, 1)
        pd.testing.assert_frame_equal(mine, reference)
        self.assertTrue(set(run5.TEXT) <= set(recorder.calls[0][0].columns))

    def test_tuning_and_threshold_need_nothing_from_the_test_start_on(self):
        stand_in = algorithms.Algorithm(GRID, helpers.RecordingFit().fit_for)
        one = run5.tune_and_threshold(self.obs, self.features, self.periods, stand_in)
        changed = self.obs.copy()
        late = changed["observed_at"] >= self.periods.test_start
        self.assertTrue(late.any())
        changed.loc[late, "view_count"] = changed.loc[late, "view_count"] * 50
        two = run5.tune_and_threshold(changed, self.features, self.periods, stand_in)
        pd.testing.assert_frame_equal(one["grid"], two["grid"])
        pd.testing.assert_frame_equal(one["validation"], two["validation"])
        self.assertLess(one["prepared"][-1].held["published_at"].max(), self.periods.test_start)

    def test_final_uses_the_run4_training_and_test_videos(self):
        data, data4 = self.result["data"], self.result4["data"]
        self.assertEqual(sorted(data.train["video_id"]), sorted(data4.train["video_id"]))
        held = sorted(data.held["video_id"])
        self.assertEqual(held, sorted(data4.held["video_id"]))
        for strategy, own in self.result["predictions"].groupby("strategy"):
            self.assertEqual(sorted(own["video_id"]), held, strategy)
        run5.check_same_inputs_as_run4(data, self.run4)

    def test_changed_run4_inputs_are_refused(self):
        folder = self.fresh_results() / "modeling/synthetic" / final4.RUN_NAME
        path = folder / "models/inputs_base_test.parquet"
        saved = pd.read_parquet(path)
        saved.iloc[0, 0] = saved.iloc[0, 0] + 1
        saved.to_parquet(path)
        with self.assertRaisesRegex(run5.Run5Error, "differ from the saved run 4 inputs"):
            run5.check_same_inputs_as_run4(self.result["data"], folder)

    def test_test_labels_do_not_reach_the_scores(self):
        data, chosen = self.result["data"], self.result["chosen"]
        flipped = data._replace(held=data.held.assign(**{LABEL: 1 - data.held[LABEL]}))
        for strategy in run5.COLUMNS:
            setting = tuning.settings(GRID, strategy)[chosen.at[("xgboost", strategy), "setting"]]
            one, two = (tuning.score(strategy, setting, d, SMALL.fit_for) for d in (data, flipped))
            np.testing.assert_array_equal(one["score"], two["score"])

    def test_threshold_comes_from_the_validation_week(self):
        validation = self.result["validation"]
        self.assertEqual(sorted(validation.drop_duplicates("video_id")["video_id"]),
                         sorted(self.result["prepared"][-1].held["video_id"]))
        classes = self.result["classification"].set_index("strategy")
        for strategy in run5.COLUMNS:
            own = validation[validation["strategy"] == strategy]
            self.assertEqual(classes.at[strategy, "threshold"],
                             evaluate.choose_threshold(own[LABEL].to_numpy(), own["score"].to_numpy()))

    def test_text_missing_counts_by_class(self):
        missing = self.result["text_missing"]
        self.assertEqual(int(missing["videos"].sum()), len(self.result["data"].held))
        self.assertEqual(set(missing["text_missing"]) <= {0, 1}, True)

    def test_planned_fits_match_the_real_tuning(self):
        recorder = helpers.RecordingFit()
        stand_in = algorithms.Algorithm(GRID, recorder.fit_for)
        planned = run5.planned_fits(self.obs, self.periods, CUTOFF, stand_in)
        run5.tune(self.result["prepared"], stand_in, "stand_in", 1)
        self.assertEqual(planned["tuning_tasks"], len(self.result["grid"]))
        self.assertLessEqual(abs(planned["tuning"] - len(recorder.calls)), 0.2 * len(recorder.calls))
        self.assertEqual(planned["test_videos"], len(self.result["data"].held))
        self.assertEqual(planned["total"], planned["tuning"] + planned["threshold"] + planned["final"])

    # Run 4 reproduction and the primary comparison -------------------------------------------------

    def test_run4_reproduces_from_its_saved_models(self):
        saved = run5.read_predictions(self.run4)
        expected = int(((saved["algorithm"] == "xgboost") & saved["source"].str.startswith("model")).sum())
        self.assertEqual(run5.reproduce_run4(self.run4), expected)
        folder = self.fresh_results() / "modeling/synthetic" / final4.RUN_NAME
        changed = run5.read_predictions(folder)
        first = changed.index[changed["source"].str.startswith("model")][0]
        changed.loc[first, "score"] += 0.01
        changed.to_csv(folder / "test_predictions.csv", index=False)
        with self.assertRaisesRegex(run5.Run5Error, "do not reproduce"):
            run5.reproduce_run4(folder)

    def test_primary_comparison_is_the_paired_bootstrap(self):
        four = run5.read_predictions(self.run4)
        got = run5.primary_comparison(self.result["predictions"], four)
        pick = lambda p: p[(p["algorithm"] == "xgboost") & (p["strategy"] == "similarity_weighted")].set_index("video_id").sort_index()
        five, old = pick(self.result["predictions"]), pick(four)
        direct = evaluate.bootstrap_difference(five[LABEL].to_numpy(), five["channel_id"].to_numpy(),
                                               five["score"].to_numpy(), old["score"].to_numpy())
        self.assertEqual((got["difference"], got["low"], got["high"], got["channels"]),
                         (direct["difference"], direct["low"], direct["high"], direct["channels"]))
        self.assertEqual((got["replicates"], got["seed"]), (5000, 42))
        self.assertEqual(got["text_helps"], got["low"] > 0)

    def test_primary_rule_by_hand(self):
        rng = np.random.default_rng(0)
        good = predictions(lambda y: y + rng.uniform(0, 0.01, len(y)))  # ROC-AUC 1 in each channel
        flat = predictions(lambda y: np.full(len(y), 0.5))  # ROC-AUC 0.5
        bad = predictions(lambda y: 1 - y)  # ROC-AUC 0
        helps = run5.primary_comparison(good, flat)
        self.assertAlmostEqual(helps["difference"], 0.5)
        self.assertTrue(helps["text_helps"] and not helps["text_hurts"])
        self.assertEqual(run5.verdict(helps), "met: the interval is entirely above 0")
        same = run5.primary_comparison(flat, flat)
        self.assertEqual((same["difference"], same["low"], same["high"]), (0.0, 0.0, 0.0))
        self.assertFalse(same["text_helps"] or same["text_hurts"])
        self.assertEqual(run5.verdict(same), "not met: the interval includes 0")
        hurts = run5.primary_comparison(bad, flat)
        self.assertEqual(run5.verdict(hurts), "not met: the interval is entirely below 0")

    def test_primary_comparison_needs_the_same_videos_labels_and_channels(self):
        good, flat = predictions(lambda y: y * 1.0), predictions(lambda y: np.full(len(y), 0.5))
        with self.assertRaisesRegex(run5.Run5Error, "same test videos"):
            run5.primary_comparison(good, flat.iloc[1:])
        with self.assertRaisesRegex(run5.Run5Error, "labels or channels"):
            run5.primary_comparison(good, flat.assign(**{LABEL: 1 - flat[LABEL]}))
        few = predictions(lambda y: y * 1.0, n=8)
        with self.assertRaisesRegex(run5.Run5Error, "no test channel"):
            run5.primary_comparison(few, few)

    # Writing ---------------------------------------------------------------------------------------

    def test_results_are_written_once_and_run4_is_never_written(self):
        before = snapshot(self.run4)
        out = Path(tempfile.mkdtemp(dir=self.tmp.name)) / run5.RUN_NAME
        primary = run5.primary_comparison(self.result["predictions"], run5.read_predictions(self.run4))
        primary = run5.write_results(self.result, primary, MANIFEST, TEXT_MANIFEST, self.run4, out, reproduced=7)
        for name in ("tuning_grid.csv", "validation_scores.csv", "test_predictions.csv", "test_metrics.csv",
                     "bootstrap_intervals.csv", "classification_metrics.csv", "text_missing_test.csv", "settings.json",
                     "primary_comparison.json", "run.json", "summary.md", "models/index.csv",
                     "shap/shap_importance_similarity_weighted.csv", "shap/shap_values_similarity_weighted.csv"):
            self.assertTrue((out / name).is_file(), name)
        self.assertFalse(list(out.parent.glob(".*partial")))
        self.assertTrue(0 <= primary["shap_text_share"] <= 1)
        info = json.loads((out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((info["test_week_reused"], info["assumption"], info["run4_scores_reproduced"]),
                         (run5.SEEN, run5.ASSUMPTION, 7))
        settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(set(settings["final_run_settings"]), set(run5.COLUMNS))
        self.assertEqual(set(settings["thresholds"]), set(run5.COLUMNS))
        summary = (out / "summary.md").read_text(encoding="utf-8")
        for text in (run5.SEEN, run5.ASSUMPTION, "## Primary comparison", "\"Text-style features help\""):
            self.assertIn(text, summary)
        for path in out.rglob("*"):
            if path.suffix in (".csv", ".json", ".md"):
                self.assertNotIn("SYNTHETIC", path.read_text(encoding="utf-8"), path.name)
        index = pd.read_csv(out / "models/index.csv")
        scores = self.result["predictions"]
        from xgboost import XGBClassifier
        for entry in index.itertuples():
            model = XGBClassifier()
            model.load_model(out / "models" / entry.file)
            inputs = pd.read_parquet(out / f"models/inputs_{entry.inputs}_test.parquet")
            self.assertTrue(set(run5.TEXT) <= set(inputs.columns))
            own = scores[(scores["strategy"] == entry.strategy) & scores["source"].str.startswith("model")]
            if entry.channel_id != final4.POOLED:
                own = own[own["channel_id"] == entry.channel_id]
            np.testing.assert_array_equal(model.predict_proba(inputs.loc[own["video_id"]])[:, 1], own["score"])
        with self.assertRaisesRegex(run5.Run5Error, "exists"):
            run5.write_results(self.result, primary, MANIFEST, TEXT_MANIFEST, self.run4, out, reproduced=7)
        self.assertEqual(snapshot(self.run4), before)

    def test_run4_folder_is_refused_as_output(self):
        for out in (self.run4, self.run4 / "inside", self.run4.parent):
            with self.subTest(out=out.name), self.assertRaisesRegex(run5.Run5Error, "run4_final"):
                run5.check_out_dir(out, self.run4)

    # Command line ------------------------------------------------------------------------------------

    def run_main(self, *argv, results, algorithm=SMALL, run=None, plan=None, text_source="0"):
        out, err = io.StringIO(), io.StringIO()
        table = pa.Table.from_pandas(self.text, preserve_index=False)
        with contextlib.ExitStack() as stack:
            loaded = stack.enter_context(patch.object(dataset.freeze, "load_frozen", return_value=(self.obs, MANIFEST)))
            stack.enter_context(patch.object(dataset.freeze, "RESULTS", results))
            stack.enter_context(patch.object(tf, "load_derana_text", return_value=(
                table, TEXT_MANIFEST, {"freeze_id": "synthetic", "content_sha256": text_source})))
            stack.enter_context(patch.object(run5, "PERIODS", self.periods))
            stack.enter_context(patch.object(run5, "ALGORITHM", algorithm))
            stack.enter_context(patch.object(run5, "run", side_effect=run or AssertionError("nothing is trained")))
            if plan is not None:
                stack.enter_context(patch.object(run5, "PLAN", plan))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            code = run5.main(list(argv))
        return code, out.getvalue(), err.getvalue(), loaded

    def test_dry_run_checks_and_counts_without_training_or_writing(self):
        results = self.fresh_results()
        never = algorithms.Algorithm(GRID, lambda **s: (_ for _ in ()).throw(AssertionError("no fit in a dry run")))
        before = snapshot(results)
        code, out, err, _ = self.run_main("--dry-run", results=results, algorithm=never)
        self.assertEqual(code, 0, err)
        for text in ("run 4 reproduced:", "dry run: all checks passed; nothing trained, nothing written",
                     "model fits, about:", "rough time:"):
            self.assertIn(text, out)
        self.assertEqual(snapshot(results), before)

    def test_real_run_prints_progress_then_only_the_primary_result(self):
        results = self.fresh_results()
        run4_dir = results / "modeling/synthetic" / final4.RUN_NAME
        before = snapshot(run4_dir)
        code, out, err, _ = self.run_main(results=results, run=lambda *a, **k: self.result)
        self.assertEqual(code, 0, err)
        lines = out.strip().splitlines()
        self.assertTrue(lines[-4].startswith("Primary result (xgboost similarity_weighted, mean_channel_roc_auc"))
        self.assertTrue(lines[-3].startswith("  run 5 ") and "run 4" in lines[-3] and "95% interval" in lines[-3])
        self.assertTrue(lines[-2].startswith("  \"Text-style features help\": "))
        self.assertEqual(lines[-1], f"written to {run5.RUN_NAME}")
        self.assertTrue(all(line.startswith("[run 5] ") for line in lines[:-4]))
        self.assertNotIn("SYNTHETIC", out + err)
        self.assertTrue((results / "modeling/synthetic" / run5.RUN_NAME / "primary_comparison.json").is_file())
        self.assertEqual(snapshot(run4_dir), before)
        code, _, err, _ = self.run_main(results=results, run=lambda *a, **k: self.result)
        self.assertEqual(code, 2)
        self.assertIn("exists: run 5 scores the test week once", err)

    def test_refusals_before_any_training(self):
        missing_plan = Path(self.tmp.name) / "no_plan.md"
        code, _, err, loaded = self.run_main(results=self.fresh_results(), plan=missing_plan)
        self.assertEqual(code, 2)
        self.assertIn("run5_plan.md", err)
        loaded.assert_not_called()

        code, _, err, _ = self.run_main(results=self.fresh_results(), text_source="1")
        self.assertEqual(code, 2)
        self.assertIn("another freeze", err)

        results = self.fresh_results()
        info_path = results / "modeling/synthetic" / final4.RUN_NAME / "run.json"
        info = json.loads(info_path.read_text(encoding="utf-8"))
        info_path.write_text(json.dumps({**info, "content_sha256": "1"}), encoding="utf-8")
        code, _, err, _ = self.run_main("--dry-run", results=results)
        self.assertEqual(code, 2)
        self.assertIn("run 4 was made on another freeze", err)

        results = self.fresh_results()
        (results / "modeling/synthetic" / run5.RUN_NAME).mkdir()
        code, _, err, _ = self.run_main("--dry-run", results=results)
        self.assertEqual(code, 2)
        self.assertIn("exists", err)


if __name__ == "__main__":
    unittest.main()
