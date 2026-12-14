"""SHAP explanations on synthetic data and models only. No DB, network, frozen data or results files."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


explain = load("c1_explain", Path(__file__).resolve().parents[2] / "research/component_1/modeling/explain.py")
runs = load("c1_final_tests", Path(__file__).with_name("test_c1_final.py"))
LABEL = explain.LABEL
HAS_SHAP = runs.helpers.HAS_MODELS and importlib.util.find_spec("shap") is not None


class ExplainTests(unittest.TestCase):
    def test_category_columns_are_joined_into_one_feature(self):
        columns = [c for c in explain.FEATURES if c not in explain.CATEGORICAL]
        columns += ["duration_bucket_long", "duration_bucket_short", "category_id_24", "category_id_25", "size_band_small"]
        inputs = pd.DataFrame(0.0, index=["v1", "v2"], columns=columns)
        inputs.loc["v1", ["duration_bucket_short", "category_id_25", "size_band_small"]] = 1.0  # v2 has no known category
        inputs["size_band_backfilled"] = [1.0, 0.0]
        values = np.arange(2 * len(columns), dtype=float).reshape(2, -1)
        data, shap_values = explain.group_columns(inputs, values)
        self.assertEqual(list(data.columns), list(explain.FEATURES))
        self.assertEqual(list(data.loc["v1", ["duration_bucket", "category_id", "size_band"]]), ["short", "25", "small"])
        self.assertTrue(pd.isna(data.at["v2", "category_id"]))
        self.assertEqual(data["size_band_backfilled"].tolist(), [1.0, 0.0])  # its own feature, not a size band
        at = {c: i for i, c in enumerate(columns)}
        self.assertEqual(shap_values.at["v1", "category_id"], values[0, at["category_id_24"]] + values[0, at["category_id_25"]])
        np.testing.assert_allclose(shap_values.sum(axis=1), values.sum(axis=1))

    def test_examples_follow_the_rule(self):
        rows = pd.DataFrame([("a", "small", 0.7, 1), ("b", "small", 0.9, 1), ("c", "small", 0.95, 0), ("d", "large", 0.6, 1),
                             ("e", "large", 0.8, 1), ("f", "large", 0.02, 1), ("g", "medium", 0.99, 1), ("h", "small", 0.1, 0)],
                            columns=["video_id", "size_band", "score", LABEL]).set_index("video_id")
        self.assertEqual(explain.examples(rows), {"correct_small_channel": "b", "correct_large_channel": "e",
                                                  "wrong_prediction": "f"})  # 0.48 from the cut; c is 0.45

    def test_importance_by_band_is_the_mean_absolute_value(self):
        values = pd.DataFrame({"publish_hour": [1.0, -3.0, 2.0]}, index=list("xyz"))
        bands = pd.Series(["small", "small", "large"], index=list("xyz"))
        self.assertEqual(explain.importance(values).at["publish_hour", "all"], 2.0)
        self.assertEqual(explain.importance(values, bands).loc["publish_hour"].to_dict(), {"small": 2.0, "large": 2.0})

    def test_waterfall_steps_run_from_the_base_value_to_the_prediction(self):
        steps = explain.waterfall_steps(pd.Series({"a": 0.1, "b": -2.0, "c": 0.5, "d": -0.1, "e": 0.05}), base=-0.3, n=3)
        self.assertEqual(list(steps.index), ["b", "c", "a", "rest"])
        np.testing.assert_allclose(steps["push"], [-2.0, 0.5, 0.1, -0.05])
        np.testing.assert_allclose(steps["start"], [0.25, -0.25, -0.35, -0.3])
        self.assertAlmostEqual(steps["start"].iloc[0] + steps["push"].iloc[0], -0.3 - 1.45)

    def test_value_texts(self):
        got = [explain.value_text(f, v) for f, v in (
            ("duration_seconds", 54.0), ("duration_seconds", 75.0), ("duration_seconds", 7260.0), ("publish_weekday", 0.0), ("publish_hour", 7.0),
            ("baseline_7", 3.0), ("baseline_30", np.nan), ("category_id", "25"), ("days_since_previous_upload", 0.5))]
        self.assertEqual(got, ["54 s", "1 min 15 s", "2 h 1 min", "Monday", "07:00-07:59", "999 views", "not known",
                               "News & Politics", "12.0 hours"])
        self.assertEqual(set(explain.NAMES), set(explain.FEATURES))

    @unittest.skipUnless(HAS_SHAP, "modeling packages are not installed")
    def test_saved_run_is_explained_by_the_models_that_scored_it(self):
        runs.FinalRunTests.setUpClass()
        with tempfile.TemporaryDirectory() as folder:
            run_dir = Path(folder) / "run"
            runs.final.write_results(runs.FinalRunTests.result, runs.MANIFEST, run_dir, {})
            for strategy in explain.STRATEGIES:  # explain() itself checks that the values add up to the scores
                e = explain.explain(run_dir, strategy)
                self.assertEqual(len(e.values), len(e.rows))
                self.assertEqual(e.base.nunique() > 1, strategy == "similarity_weighted")  # one model per channel
            saved = pd.read_csv(run_dir / "test_predictions.csv")
            saved["score"] = 1 - saved["score"]
            saved.to_csv(run_dir / "test_predictions.csv", index=False)
            with self.assertRaisesRegex(ValueError, "do not add up"):
                explain.explain(run_dir, "traditional_pooled")


if __name__ == "__main__":
    unittest.main()
