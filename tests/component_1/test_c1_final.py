"""The final run's code on synthetic data only. No DB, network, frozen data or results files."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


final = load("c1_final", Path(__file__).resolve().parents[2] / "research/component_1/modeling/final.py")
helpers = load("c1_modeling_tests", Path(__file__).with_name("test_c1_modeling.py"))
tuning, dataset, split = final.tuning, final.dataset, final.split
LABEL, WINDOW, CUTOFF = dataset.LABEL, helpers.WINDOW, pd.Timestamp(helpers.syn.CUTOFF)
MANIFEST = {"freeze_id": "synthetic", "content_sha256": "0"}


def settings_file(folder, models, pick=-1, **changes):
    """A settings.json that chose the last (least simple) setting of every grid."""
    chosen = {name: {s: {**tuning.settings(a.grid, s)[pick], "mean_roc_auc": 0.6} for s in tuning.COLUMNS}
              for name, a in models.items()}
    path = Path(folder) / "settings.json"
    path.write_text(json.dumps({**MANIFEST, "final_run_settings": chosen, **changes}), encoding="utf-8")
    return path


class FinalRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = helpers.observations()
        cls.table, _ = dataset.build_dataset(cls.obs, CUTOFF)
        cls.rows = dataset.labelled(cls.table)
        cls.periods = split.choose_split(cls.rows["published_at"], dataset.HORIZON)
        cls.fold = final.final_fold(cls.periods, CUTOFF)
        real = {"xgboost": final.MODELS["xgboost"]} if helpers.HAS_MODELS else {}
        cls.models = {**real, "stand_in": final.algorithms.Algorithm(final.MODELS["lightgbm"].grid,
                                                                     helpers.RecordingFit().fit_for)}
        with tempfile.TemporaryDirectory() as folder:
            cls.chosen = final.load_settings(settings_file(folder, cls.models), MANIFEST, cls.models)
        cls.result = final.run(cls.obs, CUTOFF, cls.fold, cls.chosen, cls.models)

    def test_trains_on_every_labelled_video_whose_window_closes_before_the_test_start(self):
        start = self.periods.test_start
        expected = self.rows[self.rows["published_at"] + WINDOW < start]
        part = self.periods.assign(expected["published_at"])
        self.assertEqual(set(part), {"train", "validation", "embargo"})  # the gap before validation is used too
        self.assertEqual(set(self.result["data"].train["video_id"]), set(expected["video_id"]))
        test = self.rows[self.rows["published_at"] >= start]
        self.assertGreater(len(test), 20)
        for _, own in self.result["predictions"].groupby(["algorithm", "strategy"]):
            self.assertEqual(sorted(own["video_id"]), sorted(test["video_id"]))

    def test_training_needs_nothing_observed_from_the_test_start_on(self):
        start, data = self.periods.test_start, self.result["data"]
        known = self.obs[self.obs["observed_at"] < start]
        table, _ = dataset.build_dataset(known, start)
        again = tuning.prepare(known, table, dataset.labels.views_at_age(known, start), self.fold)
        pd.testing.assert_frame_equal(again.profiles, data.profiles)
        self.assertEqual(again.neighbours, data.neighbours)
        np.testing.assert_array_equal(again.train[LABEL], data.train[LABEL])
        for strategy in tuning.COLUMNS:
            pd.testing.assert_frame_equal(again.matrices[strategy][0], data.matrices[strategy][0])

    def test_test_labels_do_not_reach_the_scores(self):
        data = self.result["data"]
        flipped = data._replace(held=data.held.assign(**{LABEL: 1 - data.held[LABEL]}))
        for (name, strategy), i in self.chosen["setting"].items():
            setting = tuning.settings(self.models[name].grid, strategy)[i]
            one, two = (tuning.score(strategy, setting, d, self.models[name].fit_for) for d in (data, flipped))
            np.testing.assert_array_equal(one["score"], two["score"])

    def test_settings_are_the_saved_ones(self):
        for (name, strategy), row in self.chosen.iterrows():
            self.assertEqual(row["settings"], tuning.setting_text(tuning.settings(self.models[name].grid, strategy)[-1]))
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "another freeze"):
                final.load_settings(settings_file(folder, self.models, content_sha256="1"), MANIFEST, self.models)
            path = settings_file(folder, self.models)
            path.write_text(path.read_text(encoding="utf-8").replace('"num_leaves": 31', '"num_leaves": 32'), encoding="utf-8")
            with self.assertRaises(ValueError):  # not a setting of the grid
                final.load_settings(path, MANIFEST, self.models)

    def test_cold_start_covers_every_channel_with_ten_test_videos(self):
        counts = self.result["data"].held["channel_id"].value_counts()
        for _, own in self.result["cold_predictions"].groupby(["algorithm", "strategy"]):
            self.assertEqual(own["channel_id"].value_counts().to_dict(), counts[counts >= 10].to_dict())
        self.assertEqual(set(self.result["intervals"]["evaluation"]), {"test", "cold_start"})

    def test_a_second_final_run_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "modeling/synthetic" / final.RUN_NAME).mkdir(parents=True)
            with patch.object(dataset.freeze, "load_frozen", return_value=(self.obs, MANIFEST)), \
                    patch.object(dataset.freeze, "RESULTS", Path(folder)), patch.object(final, "run") as run, \
                    self.assertRaisesRegex(SystemExit, "already been scored"):
                final.main()
            run.assert_not_called()

    def test_main_algorithm_comes_first_and_nothing_is_left_out(self):
        self.assertEqual(list(final.MODELS)[0], "xgboost")
        self.assertEqual(final.MODELS, final.algorithms.ALGORITHMS)

    @unittest.skipUnless(helpers.HAS_MODELS, "modeling packages are not installed")
    def test_saved_models_reproduce_the_scores_from_the_saved_inputs(self):
        from xgboost import XGBClassifier
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / final.RUN_NAME
            final.write_results(self.result, MANIFEST, out, {})
            text = (out / "summary.md").read_text(encoding="utf-8")
            self.assertIn("The test period was seen once before", text)
            self.assertTrue(json.loads((out / "run.json").read_text(encoding="utf-8"))["test_period_used"])
            with self.assertRaises(FileExistsError):
                final.write_results(self.result, MANIFEST, out, {})
            index = pd.read_csv(out / "models/index.csv")
            predictions = self.result["predictions"].query("algorithm == 'xgboost'")
            checked = 0
            for entry in index.itertuples():
                model = XGBClassifier()
                model.load_model(out / "models" / entry.file)
                inputs = pd.read_parquet(out / f"models/inputs_{entry.inputs}_test.parquet")
                own = predictions[(predictions["strategy"] == entry.strategy) & predictions["source"].str.startswith("model")]
                if entry.channel_id != final.POOLED:
                    own = own[own["channel_id"] == entry.channel_id]
                np.testing.assert_array_equal(model.predict_proba(inputs.loc[own["video_id"]])[:, 1], own["score"])
                checked += len(own)
            self.assertEqual(checked, int(predictions["source"].str.startswith("model").sum()))
            self.assertEqual(set(index["strategy"]), set(tuning.COLUMNS))


if __name__ == "__main__":
    unittest.main()
