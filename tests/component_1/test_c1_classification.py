"""Classification metrics at the validation threshold, on synthetic data only. No DB, network or results files."""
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


classification = load("c1_classification", Path(__file__).resolve().parents[2] / "research/component_1/modeling/classification.py")
finals = load("c1_final_tests", Path(__file__).with_name("test_c1_final.py"))
helpers, tuning, dataset, split = finals.helpers, classification.tuning, classification.dataset, classification.split
LABEL = classification.LABEL


def rows(y, score):
    part = pd.DataFrame({"video_id": [f"v{i}" for i in range(len(y))], LABEL: y, "score": score})
    return pd.concat([part.assign(strategy=s) for s in tuning.COLUMNS], ignore_index=True)


class MetricTests(unittest.TestCase):
    VALIDATION = rows([0, 1, 0, 1, 1], [0.1, 0.4, 0.3, 0.7, 0.9])  # best F1 at 0.4

    def test_by_hand(self):
        # at 0.4 the test rows give 2 true positives, 1 false positive, 1 false negative, 4 true negatives
        test = rows([1, 1, 1, 0, 0, 0, 0, 0], [0.9, 0.4, 0.2, 0.8, 0.1, 0.1, 0.3, 0.39])
        got = classification.metrics(self.VALIDATION, test).set_index("strategy")
        self.assertEqual(list(got.index), [*tuning.COLUMNS, classification.BASELINE])
        for strategy in tuning.COLUMNS:
            row = got.loc[strategy]
            self.assertEqual((row["threshold"], row["validation_f1"], row["n"]), (0.4, 1.0, 8))
            np.testing.assert_allclose(row[["accuracy", "balanced_accuracy", "precision", "recall", "f1"]].astype(float),
                                       [6 / 8, (2 / 3 + 4 / 5) / 2, 2 / 3, 2 / 3, 2 / 3])
        base = got.loc[classification.BASELINE]
        self.assertEqual((base["accuracy"], base["balanced_accuracy"], base["recall"], base["f1"]), (5 / 8, 0.5, 0.0, 0.0))
        self.assertTrue(np.isnan(base["precision"]) and np.isnan(base["threshold"]))

    def test_the_threshold_is_not_tuned_on_the_test_rows(self):
        scores = [0.9, 0.2, 0.2, 0.1]  # 0.2 would give a perfect F1 on these test rows
        got = classification.metrics(self.VALIDATION, rows([1, 1, 1, 0], scores))
        self.assertEqual(set(got["threshold"].dropna()), {0.4})
        self.assertAlmostEqual(got["recall"].iloc[0], 1 / 3)


class ValidationScoreTests(unittest.TestCase):
    def test_validation_period_only_and_nothing_from_the_test_start_on(self):
        obs = helpers.observations()
        table, _ = dataset.build_dataset(obs, finals.CUTOFF)
        labelled = dataset.labelled(table)
        periods = split.choose_split(labelled["published_at"], dataset.HORIZON)
        recorder = helpers.RecordingFit()
        stand_in = classification.final.algorithms.Algorithm(classification.final.MODELS["lightgbm"].grid, recorder.fit_for)
        with tempfile.TemporaryDirectory() as folder:
            path = finals.settings_file(folder, {"stand_in": stand_in})
            chosen = classification.final.load_settings(path, finals.MANIFEST, {"stand_in": stand_in})
        got = classification.validation_scores(obs, periods, chosen, stand_in, "stand_in")
        expected = labelled.loc[periods.assign(labelled["published_at"]) == "validation", "video_id"]
        self.assertGreater(len(expected), 0)
        for _, own in got.groupby("strategy"):
            self.assertEqual(sorted(own["video_id"]), sorted(expected))
        changed = obs.copy()
        late = changed["observed_at"] >= periods.test_start
        self.assertTrue(late.any())
        changed.loc[late, "view_count"] = changed.loc[late, "view_count"] * 50
        pd.testing.assert_frame_equal(got, classification.validation_scores(changed, periods, chosen, stand_in, "stand_in"))


if __name__ == "__main__":
    unittest.main()
