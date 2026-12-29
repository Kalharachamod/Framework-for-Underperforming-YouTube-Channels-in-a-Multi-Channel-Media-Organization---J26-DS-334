"""holdout_run5.py (plan step 8) on synthetic data only: no freeze, no export, no text file, no database.

TEST DATA (synthetic): invented Derana channels (D1..D4), invented holdout channels (UChold...), invented videos,
invented titles and tiny XGBoost models trained here in the test, never by holdout_run5.py. The script itself
trains nothing; these tests check the pre-registered rules, that run 4 must be reproduced and the neighbours must
be equal before the run 5 models score anything, that the original key is never read, and that the output is
anonymized and written once.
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


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hr5 = _load("c1_holdout_run5", ROOT / "research/component_1/modeling/holdout_run5.py")
th = _load("c1_test_holdout_for_run5", ROOT / "tests/component_1/test_c1_holdout.py")  # synthetic helpers only
h, tf = hr5.holdout, hr5.text_features
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
LABEL, B, A, C = hr5.LABEL, hr5.SIMILARITY, hr5.POOLED_STRATEGY, hr5.CHANNEL_ONLY
SOURCE = (ROOT / "research/component_1/modeling/holdout_run5.py").read_text(encoding="utf-8")


def text_rows(video_ids, missing=()):
    """Invented titles, descriptions and tags; the ids in `missing` were "not returned"."""
    rows = []
    for i, vid in enumerate(video_ids):
        if vid in missing:
            rows.append({"video_id": vid, "title": None, "description": None, "tags": None})
        else:
            rows.append({"video_id": vid, "title": f"Invented title {i}!" + "?" * (i % 3),
                         "description": "line one\nline two" if i % 2 else "",
                         "tags": ["a", "b"][: i % 3]})
    return pd.DataFrame(rows)


def with_text(rows, missing=()):
    return tf.join_text_features(rows, tf.text_features(text_rows(rows["video_id"], missing)))


def scored_pair(sizes=(("UCholdA", 14), ("UCholdB", 12), ("UCholdC", 5))):
    """Run 4 scores (th.scored_frame, with an uninformative B) and run 5 scores on the same videos, where B
    separates the classes."""
    scored4 = th.scored_frame(sizes=sizes)
    rng = np.random.default_rng(7)
    y = scored4[LABEL].to_numpy()
    scored4[B] = rng.uniform(0, 1, len(y))
    scored5 = scored4.copy()
    scored5[B] = np.clip(0.3 + 0.4 * y + rng.normal(0, 0.02, len(y)), 0, 1)
    scored5[A] = rng.uniform(0, 1, len(y))
    scored5["text_missing"] = np.r_[1, np.zeros(len(y) - 1, dtype=int)]
    return scored5, scored4


def result4_from(scored4, neighbours=None):
    overall, per_channel = h.metric_tables(scored4)
    spans = h.intervals(scored4)
    if neighbours is None:
        neighbours = pd.DataFrame({"channel_id": sorted(scored4["channel_id"].unique()), "neighbour": "D2",
                                   "similarity": 0.9, "profile_missing": False})
    return {"scored": scored4, "neighbours": neighbours, "overall": overall, "per_channel": per_channel,
            "classification": h.classification(scored4, 0.4321390986), "intervals": spans, "decisions": h.decisions(spans),
            "threshold": 0.4321390986, "base_rate": 0.4316, "channels_with_videos": int(scored4["channel_id"].nunique()),
            "channels_in_export": 4}


def recorded_like_holdout_py(result4, names, folder):
    """The anonymized files exactly as holdout.main() writes them, read back as holdout_run5 reads them."""
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        "metrics.csv": result4["overall"].to_csv(index=False),
        "classification.csv": result4["classification"].to_csv(index=False),
        "channels.csv": result4["per_channel"].assign(neighbour=result4["per_channel"]["neighbour"].map(
            lambda c: names.get(c, c))).to_csv(index=False),
        "run.json": json.dumps({"threshold": result4["threshold"], "intervals": result4["intervals"],
                                "decisions": result4["decisions"]}, indent=2, default=float) + "\n",
    }
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return {name: hr5.read_recorded(folder, name) for name in hr5.RECORDED}


class SettingsTests(unittest.TestCase):
    def test_the_pre_registered_settings(self):
        self.assertEqual((hr5.RUN4, hr5.RUN5, hr5.OUT_NAME), ("run4_final", "run5_text", "holdout"))
        self.assertEqual(hr5.RECORDED_PRIMARY, 0.555)
        self.assertEqual(round(hr5.RUN5_THRESHOLD, 6), 0.372174)
        self.assertEqual(hr5.RUN4_THRESHOLD, 0.432139)
        self.assertEqual(len(hr5.TEXT), 20)
        self.assertEqual(hr5.COLUMNS, (*h.BASE, *tf.FEATURE_COLUMNS))
        self.assertEqual((hr5.evaluate.REPLICATES, hr5.evaluate.SEED, hr5.evaluate.MIN_CHANNEL_ROWS), (5000, 42, 10))
        self.assertEqual((h.PERIOD_START, h.PERIOD_END), (pd.Timestamp("2026-11-29T18:30Z"), pd.Timestamp("2026-12-05T18:30Z")))
        self.assertIn(hr5.PLAN_SECTION, hr5.PLAN.read_text(encoding="utf-8"))
        self.assertNotIn("predictions.csv", hr5.RECORDED)

    def test_the_script_trains_nothing_and_reuses_holdout_py(self):
        for forbidden in ("fit(", "fit_for", "XGBClassifier", "xgboost.train", ".train(", "psycopg", "load_dotenv",
                          "os.environ", "evaluation_observations", "urllib", "requests", "run4_final/holdout/predictions"):
            self.assertNotIn(forbidden, SOURCE, forbidden)
        for used in ("evaluation.load_evaluation(", "text_features.load_holdout_text(", "holdout.derana_side(",
                     "holdout.holdout_side(", "holdout.score_videos(", "holdout.nearest(", "holdout.anonymous(",
                     "holdout.intervals(", "holdout.metric_tables(", "holdout.model_inputs("):
            self.assertIn(used, SOURCE, used)
        self.assertEqual(SOURCE.count("KEY_FILE"), 2)  # defined once, used once: as a file written, never read

    def test_the_original_key_and_other_files_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "predictions.csv").write_text("video_id\n", encoding="utf-8")
            for name in ("predictions.csv", "summary.md", "../predictions.csv"):
                with self.assertRaisesRegex(hr5.HoldoutRun5Error, "is not read"):
                    hr5.read_recorded(Path(tmp), name)


class InputsTests(unittest.TestCase):
    def setUp(self):
        self.train = pd.concat([th.video_rows(20, "D1", "24"), th.video_rows(20, "D2", "25", start=20, size_band="large")],
                               ignore_index=True)
        self.rows = pd.concat([th.video_rows(4, "UCholdA", "24", start=50), th.video_rows(3, "UCholdB", "99", start=60)],
                              ignore_index=True)

    def test_run4_columns_are_holdout_py_inputs_and_text_columns_are_added(self):
        X5 = hr5.text_inputs(with_text(self.train), with_text(self.rows, missing={"UCholdA_v51"}))
        X4 = h.model_inputs(self.train, self.rows)
        hr5.check_run4_plus_text(list(X5.columns), list(X4.columns))
        pd.testing.assert_frame_equal(X5[list(X4.columns)], X4)
        self.assertEqual(list(X5.index), list(self.rows["video_id"]))
        self.assertTrue(X5.loc["UCholdA_v51", list(tf.FEATURE_COLUMNS[:-1])].isna().all())
        self.assertEqual(X5.loc["UCholdA_v51", "text_missing"], 1.0)
        self.assertEqual(X5.loc["UCholdA_v50", "text_missing"], 0.0)
        self.assertEqual(X5.loc["UCholdA_v50", "title_exclamation_count"], 1.0)
        unknown = X5.loc[X5.index.str.startswith("UCholdB"), [c for c in X5.columns if c.startswith("category_id_")]]
        self.assertTrue((unknown == 0).all().all())  # category 99: no Derana training row had it

    def test_holdout_inputs_check_against_holdout_py_and_the_saved_columns(self):
        train_t = with_text(self.train)
        X5 = hr5.text_inputs(train_t, with_text(self.rows))
        X4 = h.model_inputs(self.train, self.rows)
        side4 = {"train": self.train, "columns": list(X4.columns)}
        side5 = {"train": train_t, "columns": list(X5.columns)}
        videos_t, got = hr5.run5_holdout_inputs(self.rows, tf.text_features(text_rows(self.rows["video_id"])), side4, side5)
        pd.testing.assert_frame_equal(got, X5)
        self.assertEqual(list(videos_t["video_id"]), list(self.rows["video_id"]))
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "saved run 5 models' columns"):
            hr5.run5_holdout_inputs(self.rows, tf.text_features(text_rows(self.rows["video_id"])), side4,
                                    {**side5, "columns": list(X5.columns)[::-1]})
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "holdout.py's inputs"):
            hr5.run5_holdout_inputs(self.rows, tf.text_features(text_rows(self.rows["video_id"])),
                                    {**side4, "columns": list(X4.columns)[1:]}, side5)
        with self.assertRaises(tf.TextError):  # a holdout video without a text row
            hr5.run5_holdout_inputs(self.rows, tf.text_features(text_rows(self.rows["video_id"][1:])), side4, side5)

    def test_run4_plus_text_and_saved_input_checks_refuse_differences(self):
        X5 = hr5.text_inputs(with_text(self.train), with_text(self.train))
        run4 = list(h.model_inputs(self.train, self.train).columns)
        for columns in (list(X5.columns)[:-1], [c for c in X5.columns if c != "tag_count"], [run4[1], run4[0], *run4[2:], *hr5.TEXT]):
            with self.assertRaisesRegex(hr5.HoldoutRun5Error, "run 4 inputs plus the 20 text columns"):
                hr5.check_run4_plus_text(columns, run4)
        hr5.check_saved_inputs(X5, X5.sample(frac=1.0, random_state=0), "Derana test")  # row order does not matter
        changed = X5.copy()
        changed.iloc[3, 0] += 1
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "differ from the saved run 5 inputs"):
            hr5.check_saved_inputs(X5, changed, "Derana test")
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "saved run 5 columns"):
            hr5.check_saved_inputs(X5, X5.drop(columns=["tag_count"]), "Derana test")
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "differ from the saved run 5 inputs"):
            hr5.check_saved_inputs(X5, X5.iloc[1:], "Derana test")


@unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
class SavedModelTests(unittest.TestCase):
    def setUp(self):
        import xgboost
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        (self.run_dir / "models").mkdir()
        rng = np.random.default_rng(3)
        self.X = pd.DataFrame({"f1": rng.uniform(0, 1, 40), "f2": rng.uniform(0, 1, 40)},
                              index=pd.Index([f"v{i}" for i in range(40)], name="video_id"))
        index = []
        for strategy, channel, column in ((B, "D1", "f1"), (B, "D2", "f2"), (A, h.POOLED, "f1")):
            y = (self.X[column] > 0.5).astype(int)
            booster = xgboost.train({"objective": "binary:logistic", "max_depth": 2, "nthread": 1, "seed": 0},
                                    xgboost.DMatrix(self.X.to_numpy(), y.to_numpy(), feature_names=list(self.X.columns)), 4)
            file = f"{strategy}__{channel}.json"
            booster.save_model(self.run_dir / "models" / file)
            index.append({"strategy": strategy, "channel_id": channel, "file": file, "inputs": "base"})
        pd.DataFrame(index).to_csv(self.run_dir / "models/index.csv", index=False)
        self.models, self.pooled, _ = hr5.load_models(self.run_dir)
        ids = list(self.X.index)
        self.predictions = pd.concat([
            pd.DataFrame({"video_id": ids[:20], "channel_id": "D1", "strategy": B, "algorithm": "xgboost", "source": "model",
                          "score": h.predict(self.models["D1"], self.X.iloc[:20])}),
            pd.DataFrame({"video_id": ids[20:35], "channel_id": "D2", "strategy": B, "algorithm": "xgboost", "source": "model",
                          "score": h.predict(self.models["D2"], self.X.iloc[20:35])}),
            pd.DataFrame({"video_id": ids[35:], "channel_id": "D9", "strategy": B, "algorithm": "xgboost",
                          "source": "fallback_one_class", "score": 0.3}),
            pd.DataFrame({"video_id": ids, "channel_id": [*["D1"] * 20, *["D2"] * 15, *["D9"] * 5], "strategy": A,
                          "algorithm": "xgboost", "source": "model", "score": h.predict(self.pooled, self.X)}),
        ], ignore_index=True)

    def test_saved_models_are_loaded_by_holdout_py_rule(self):
        self.assertEqual(sorted(self.models), ["D1", "D2"])
        self.assertIsNotNone(self.pooled)

    def test_saved_scores_are_reproduced_from_the_saved_models_and_inputs(self):
        self.assertEqual(hr5.reproduce_scores(self.models, self.pooled, self.X, self.predictions), 75)

    def test_a_changed_score_or_a_score_without_a_model_is_refused(self):
        changed = self.predictions.copy()
        changed.loc[5, "score"] += 1e-4
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "do not reproduce"):
            hr5.reproduce_scores(self.models, self.pooled, self.X, changed)
        orphan = self.predictions.copy()
        orphan.loc[orphan["channel_id"] == "D9", "source"] = "model"
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "has no saved model"):
            hr5.reproduce_scores(self.models, self.pooled, self.X, orphan)


class Run4ReproducedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "holdout"
        self.names = {"D2": "Owned Channel Two"}
        self.result4 = result4_from(th.scored_frame())
        self.expected = round(self.result4["intervals"]["b"]["estimate"], 3)
        self.recorded = recorded_like_holdout_py(self.result4, self.names, self.folder)

    def check(self, recorded=None, expected=None):
        hr5.check_run4_reproduced(self.result4, recorded or self.recorded, self.names,
                                  self.expected if expected is None else expected)

    def test_the_recorded_result_is_reproduced(self):
        self.check()

    def test_another_primary_metric_is_refused(self):
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, f"not {hr5.RECORDED_PRIMARY:.3f}"):
            self.check(expected=hr5.RECORDED_PRIMARY)  # the synthetic B is not 0.555
        run = json.loads(json.dumps(self.recorded["run.json"]))
        run["intervals"]["b"]["estimate"] += 0.01
        with self.assertRaisesRegex(hr5.HoldoutRun5Error, "recorded holdout primary metric|interval \\(b\\)"):
            self.check({**self.recorded, "run.json": run})

    def test_other_intervals_rules_or_threshold_are_refused(self):
        cases = {
            "interval \\(b_minus_a\\)": lambda run: run["intervals"]["b_minus_a"].__setitem__("low", run["intervals"]["b_minus_a"]["low"] + 1e-6),
            "rules": lambda run: run["decisions"].__setitem__("b_generalizes", not run["decisions"]["b_generalizes"]),
            "threshold": lambda run: run.__setitem__("threshold", 0.5),
        }
        for message, change in cases.items():
            with self.subTest(message=message):
                run = json.loads(json.dumps(self.recorded["run.json"]))
                change(run)
                with self.assertRaisesRegex(hr5.HoldoutRun5Error, message):
                    self.check({**self.recorded, "run.json": run})

    def test_other_metrics_classes_neighbours_or_numbering_are_refused(self):
        metrics = self.recorded["metrics.csv"].copy()
        metrics.loc[0, "roc_auc"] += 1e-6
        classes = self.recorded["classification.csv"].copy()
        classes.loc[0, "accuracy"] += 1e-6
        neighbour = self.recorded["channels.csv"].copy()
        neighbour.loc[0, "neighbour"] = "Another Owned Channel"
        numbering = self.recorded["channels.csv"].copy()
        numbering.loc[[0, 1], "channel"] = numbering.loc[[1, 0], "channel"].to_numpy()
        for name, table, message in (("metrics.csv", metrics, "metrics"), ("classification.csv", classes, "classes"),
                                     ("channels.csv", neighbour, "neighbour"), ("channels.csv", numbering, "channel")):
            with self.subTest(name=name, message=message):
                with self.assertRaisesRegex(hr5.HoldoutRun5Error, message):
                    self.check({**self.recorded, name: table})

    def test_neighbours_must_equal_those_of_holdout_py(self):
        four = pd.DataFrame({"channel_id": ["UCholdA", "UCholdB"], "neighbour": ["D2", "D1"], "similarity": [0.8, 0.6],
                             "profile_missing": [False, False]})
        hr5.check_neighbours(four.copy(), four)
        for column, value in (("neighbour", "D3"), ("similarity", 0.6000001), ("profile_missing", True),
                              ("channel_id", "UCholdZ")):
            with self.subTest(column=column):
                other = four.copy()
                other.loc[1, column] = value
                with self.assertRaisesRegex(hr5.HoldoutRun5Error, "neighbours differ"):
                    hr5.check_neighbours(other, four)


class EvaluateTests(unittest.TestCase):
    def test_rules_intervals_and_tables(self):
        scored5, scored4 = scored_pair()
        result4 = result4_from(scored4)
        result = hr5.evaluate_run5(scored5, result4, hr5.RUN5_THRESHOLD)
        y, ch = scored5[LABEL].to_numpy(), scored5["channel_id"].to_numpy()
        self.assertEqual(result["intervals"]["text"],
                         hr5.evaluate.bootstrap_difference(y, ch, scored5[B].to_numpy(), scored4[B].to_numpy()))
        self.assertEqual(result["intervals"]["b"], h.intervals(scored5)["b"])
        self.assertEqual(result["intervals"]["b_minus_a"], h.intervals(scored5)["b_minus_a"])
        self.assertEqual(result["counted"], 2)
        self.assertTrue(result["decisions"]["text_helps_on_holdout"])  # run 5's B was made to separate the classes
        self.assertEqual(set(result["decisions"]),
                         {"b_generalizes_run5", "similarity_helps_on_holdout_run5", "text_helps_on_holdout"})
        per = result["per_channel"].set_index("channel")
        four = result4["per_channel"].set_index("channel")
        np.testing.assert_allclose(per[f"roc_auc_{B}_run4"], four[f"roc_auc_{B}"])
        self.assertEqual(list(per.index), ["channel 1", "channel 2", "channel 3"])
        self.assertEqual(list(result["metrics"]["run"].unique()), ["run 5", "run 4 (recomputed)"])
        self.assertEqual(result["classification"].loc[0, "threshold"], hr5.RUN5_THRESHOLD)
        self.assertEqual(int(result["text_missing"]["videos"].sum()), len(scored5))
        self.assertEqual(int(result["text_missing"].query("text_missing == 1")["videos"].sum()), 1)

    def test_rules_are_strict_and_undefined_meets_none(self):
        rule = lambda b, d, t: hr5.decisions({"b": {"low": b}, "b_minus_a": {"low": d}}, {"low": t})
        self.assertEqual(rule(0.5, 0.0, 0.0), {"b_generalizes_run5": False, "similarity_helps_on_holdout_run5": False,
                                               "text_helps_on_holdout": False})
        self.assertEqual(set(rule(0.5001, 1e-4, 1e-4).values()), {True})
        self.assertEqual(set(rule(np.nan, np.nan, np.nan).values()), {False})

    def test_no_qualifying_channel_defines_nothing_and_claims_nothing(self):
        scored5, scored4 = scored_pair(sizes=(("UCholdA", 6), ("UCholdB", 4)))
        result4 = result4_from(scored4)
        result = hr5.evaluate_run5(scored5, result4, hr5.RUN5_THRESHOLD)
        self.assertTrue(np.isnan(result["intervals"]["text"]["low"]) and np.isnan(result["intervals"]["b"]["low"]))
        self.assertEqual(set(result["decisions"].values()), {False})
        self.assertIn("no claim is made", hr5.summary_markdown(result, result4, {}))

    def test_other_videos_or_neighbours_than_run_4_are_refused(self):
        scored5, scored4 = scored_pair()
        result4 = result4_from(scored4)
        for column in ("video_id", "neighbour", LABEL):
            with self.subTest(column=column):
                other = scored5.copy()
                other.loc[0, column] = other.loc[1, column] if column != LABEL else 1 - other.loc[0, column]
                if column == "neighbour":
                    other.loc[0, column] = "D9"
                with self.assertRaisesRegex(hr5.HoldoutRun5Error, "differ"):
                    hr5.evaluate_run5(other, result4, hr5.RUN5_THRESHOLD)


class OutputTests(unittest.TestCase):
    def setUp(self):
        scored5, scored4 = scored_pair()
        self.result4 = result4_from(scored4)
        self.result = hr5.evaluate_run5(scored5, self.result4, hr5.RUN5_THRESHOLD)
        self.names = {"D2": "Owned Channel Two"}
        self.info = {"holdout_export": "evaluation_synthetic", "holdout_content_sha256": "a" * 64}

    def test_summary_is_anonymized_and_states_the_rules_and_warnings(self):
        text = hr5.summary_markdown(self.result, self.result4, self.names)
        self.assertNotIn("UChold", text)
        self.assertIn("channel 1", text)
        self.assertIn("Owned Channel Two", text)
        for line in ("B generalizes (run 5)", "Similarity helps on the holdout (run 5)",
                     "Text-style features help on the holdout", hr5.SEEN, hr5.ASSUMPTION, "stays the main holdout result",
                     "B (run 5) minus B (run 4)", f"{hr5.RUN5_THRESHOLD:.6f}"):
            self.assertIn(line, text)
        self.assertNotIn("Invented title", text)

    def test_files_are_anonymized_except_the_key_and_written_once(self):
        files = hr5.output_files(self.result, self.result4, self.names, self.info)
        self.assertEqual(sorted(files), ["channels.csv", "classification.csv", "metrics.csv", "predictions.csv", "run.json",
                                         "summary.md", "text_missing.csv"])
        for name in set(files) - {"predictions.csv"}:
            self.assertNotIn("UChold", files[name], name)
        run = json.loads(files["run.json"])
        self.assertEqual(set(run["decisions"]), {"b_generalizes_run5", "similarity_helps_on_holdout_run5", "text_helps_on_holdout"})
        self.assertEqual(set(run["intervals"]), {"b", "b_minus_a", "text"})
        self.assertTrue(run["run4_recomputed"]["equals_recorded"])
        self.assertEqual(run["threshold_run5"], hr5.RUN5_THRESHOLD)
        key = pd.read_csv(io.StringIO(files["predictions.csv"]))
        self.assertEqual(sorted(key["channel"].unique()), ["channel 1", "channel 2", "channel 3"])
        np.testing.assert_allclose(key[f"{B}_run4"], self.result4["scored"][B])
        with tempfile.TemporaryDirectory() as tmp:
            run4_dir, out = Path(tmp) / "run4_final", Path(tmp) / "run5_text" / "holdout"
            out.parent.mkdir()
            (out.parent / ".holdout.partial").mkdir()  # left by a run that stopped: replaced
            hr5.write_once(out, run4_dir, files)
            self.assertEqual(sorted(p.name for p in out.iterdir()), sorted(files))
            self.assertFalse((out.parent / ".holdout.partial").exists())
            self.assertEqual((out / "summary.md").read_bytes().count(b"\r"), 0)
            with self.assertRaisesRegex(hr5.HoldoutRun5Error, "scored once"):
                hr5.write_once(out, run4_dir, files)
            with self.assertRaisesRegex(hr5.HoldoutRun5Error, "run4_final"):
                hr5.write_once(run4_dir / "holdout_run5", run4_dir, files)


class MainTests(unittest.TestCase):
    """main(): every gate before any holdout row; run 4 reproduced and neighbours equal before the run 5 models
    score anything; the dry run scores nothing with run 5 and writes nothing; the original key is never read."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.results = base / "results"
        folder = self.results / "modeling" / "freeze_synthetic"
        self.run4, self.run5 = folder / "run4_final", folder / "run5_text"
        self.original, self.out = self.run4 / "holdout", self.run5 / "holdout"
        for d in (self.run4 / "models", self.original, self.run5 / "models"):
            d.mkdir(parents=True)
        (self.original / "predictions.csv").mkdir()  # the key: a folder here, so any attempt to read it fails
        self.manifest_d = {"freeze_id": "freeze_synthetic", "content_sha256": "d" * 64, "files": {"parquet_sha256": "e" * 64},
                           "cutoff": {"exclusive_utc": "2026-12-13T18:30:00+00:00"}}
        self.manifest_h = {"freeze_id": h.evaluation.EXPORT_NAME, "content_sha256": "a" * 64, "files": {"parquet_sha256": "b" * 64},
                           "cutoff": {"exclusive_utc": "2026-12-13T18:30:00+00:00"}}
        (self.run4 / "run.json").write_text(json.dumps({"content_sha256": "d" * 64}), encoding="utf-8")
        (self.run5 / "run.json").write_text(json.dumps({"content_sha256": "d" * 64, "text_file": {"content_sha256": "t" * 64}}),
                                            encoding="utf-8")
        index = pd.DataFrame({"strategy": [A, B], "channel_id": [h.POOLED, "D1"], "file": [f"{A}__{h.POOLED}.json", f"{B}__D1.json"]})
        for run_dir in (self.run4, self.run5):
            index.to_csv(run_dir / "models/index.csv", index=False)
            for i, file in enumerate(index["file"]):
                (run_dir / "models" / file).write_text(f"{{\"model\": {i}, \"run\": \"{run_dir.name}\"}}", encoding="utf-8")
        self.index = index
        pd.DataFrame({"strategy": [B], "threshold": [0.4321390986]}).to_csv(self.run4 / "classification_metrics.csv", index=False)
        pd.DataFrame({"strategy": [B], "threshold": [hr5.RUN5_THRESHOLD]}).to_csv(self.run5 / "classification_metrics.csv", index=False)
        (self.run5 / "settings.json").write_text(json.dumps({"thresholds": {B: hr5.RUN5_THRESHOLD}}), encoding="utf-8")
        scored5, scored4 = scored_pair()
        self.scored5, self.result4 = scored5, result4_from(scored4)
        recorded_like_holdout_py(self.result4, {}, self.original)
        run = json.loads((self.original / "run.json").read_text(encoding="utf-8"))
        run.update({"training_content_sha256": "d" * 64, "holdout_content_sha256": "a" * 64})
        (self.original / "run.json").write_text(json.dumps(run), encoding="utf-8")
        export = self.results / h.evaluation.EXPORT_NAME
        export.mkdir()
        (export / "manifest.json").write_text(json.dumps(self.manifest_h), encoding="utf-8")
        self.plan, self.doc = base / "plan.md", base / "model_data.md"
        self.plan.write_text(f"# plan\n\n{hr5.PLAN_SECTION}\n", encoding="utf-8")
        file_hash = h.dataset.freeze.file_sha256
        self.hashes = ["d" * 64, "e" * 64, "a" * 64, "b" * 64, file_hash(self.run4 / "models/index.csv"),
                       *(file_hash(self.run4 / "models" / f) for f in index["file"])]
        self.doc.write_text("\n".join(self.hashes), encoding="utf-8")
        self.calls, self.fail = [], {}
        fakes = {
            (hr5, "PLAN"): self.plan, (hr5, "MODEL_DOC"): self.doc,
            (h, "derana_side"): self.step("run 4 derana", {"columns": [f"c{i}" for i in range(22)]}),
            (tf, "load_derana_text"): self.step("derana text", ("table", {"content_sha256": "t" * 64}, {"content_sha256": "d" * 64})),
            (tf, "text_features"): lambda table: "features",
            (hr5, "run5_derana_side"): self.step("run 5 derana", {"reproduced": 7, "index": index, "models": {"D1": 0}}),
            (h.evaluation, "load_evaluation"): self.step("holdout rows read", (pd.DataFrame({"channel_id": ["UCholdA"]}), self.manifest_h)),
            (h, "holdout_side"): self.step("run 4 holdout scored", self.result4),
            (hr5, "check_run4_reproduced"): self.step("run 4 checked", None),
            (h.dataset, "channel_names"): lambda: {"D2": "Owned Channel Two"},
            (hr5, "holdout_rows"): self.step("videos", ("table", "videos")),
            (hr5, "run5_neighbours"): self.step("neighbours", self.result4["neighbours"]),
            (hr5, "check_neighbours"): self.step("neighbours checked", None),
            (tf, "load_holdout_text"): self.step("holdout text read", ("table", {"files": {"parquet_sha256": "p" * 64},
                                                                              "content_sha256": "c" * 64}, {"content_sha256": "a" * 64})),
            (hr5, "run5_holdout_inputs"): self.step("inputs", ("videos_t", pd.DataFrame(np.zeros((31, 42))))),
            (hr5, "score_run5"): self.step("run 5 scored", self.scored5),
        }
        for (module, name), value in fakes.items():
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (("RESULTS", self.results), ("load_frozen", lambda: (pd.DataFrame(), self.manifest_d))):
            patcher = patch.object(h.dataset.freeze, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def step(self, name, value):
        def fake(*args, **kwargs):
            self.calls.append(name)
            if name in self.fail:
                raise self.fail[name]
            return value
        return fake

    def run_main(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = hr5.main(list(argv), log=lambda text: None)
        self.assertEqual(list((self.original / "predictions.csv").iterdir()), [])  # the key folder was never touched
        return code, stdout.getvalue(), stderr.getvalue()

    CHECKS = ["run 4 derana", "derana text", "run 5 derana", "holdout rows read", "run 4 holdout scored", "run 4 checked",
              "videos", "neighbours", "neighbours checked", "holdout text read", "inputs"]

    def test_dry_run_checks_everything_in_order_scores_nothing_with_run_5_and_writes_nothing(self):
        before = sorted(p.name for p in self.run5.iterdir())
        code, out, err = self.run_main("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls, self.CHECKS)
        self.assertIn("dry run: all checks passed", out)
        self.assertIn("22 run 4 columns", out)
        self.assertEqual(sorted(p.name for p in self.run5.iterdir()), before)

    def test_the_run_scores_once_after_every_check_and_writes_once(self):
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls, [*self.CHECKS, "run 5 scored"])
        files = sorted(p.name for p in self.out.iterdir())
        self.assertEqual(files, ["channels.csv", "classification.csv", "metrics.csv", "predictions.csv", "run.json",
                                 "summary.md", "text_missing.csv"])
        for name in set(files) - {"predictions.csv"}:
            self.assertNotIn("UChold", (self.out / name).read_text(encoding="utf-8"), name)
        run = json.loads((self.out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((run["holdout_content_sha256"], run["training_content_sha256"]), ("a" * 64, "d" * 64))
        self.assertEqual(run["holdout_text"], {"parquet_sha256": "p" * 64, "content_sha256": "c" * 64})
        self.assertEqual(set(run["run5_models"]), {"index_sha256", *self.index["file"]})
        self.assertIn("Text-style features help on the holdout", out)
        self.calls.clear()
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("scored once", err)
        self.assertEqual(self.calls, [])

    def test_run_4_not_reproduced_or_other_neighbours_stop_before_any_run_5_score(self):
        for step in ("run 4 checked", "neighbours checked"):
            with self.subTest(step=step):
                self.calls.clear()
                self.fail = {step: hr5.HoldoutRun5Error(f"stopped at {step}")}
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertIn(f"stopped at {step}", err)
                self.assertEqual(self.calls, self.CHECKS[: self.CHECKS.index(step) + 1])
                self.assertFalse(self.out.exists())

    def test_another_text_file_stops_before_the_holdout_or_before_scoring(self):
        patcher = patch.object(tf, "load_derana_text", self.step("derana text", ("table", {"content_sha256": "x" * 64},
                                                                                 {"content_sha256": "d" * 64})))
        with patcher:
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("another Derana text file", err)
        self.assertEqual(self.calls, ["run 4 derana", "derana text"])
        self.calls.clear()
        patcher = patch.object(tf, "load_holdout_text", self.step("holdout text read", ("table", {}, {"content_sha256": "x" * 64})))
        with patcher:
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("another export", err)
        self.assertEqual(self.calls, self.CHECKS[: self.CHECKS.index("holdout text read") + 1])
        self.assertFalse(self.out.exists())

    def test_every_gate_refuses_before_any_check_reads_data(self):
        def rewrite(path, **changes):
            data = json.loads(path.read_text(encoding="utf-8"))
            data.update(changes)
            path.write_text(json.dumps(data), encoding="utf-8")

        cases = {
            "Holdout run 5 \\(secondary\\)": lambda: self.plan.write_text("# plan only", encoding="utf-8"),
            "scored once": lambda: self.out.mkdir(),
            "run 4 was made on another freeze": lambda: rewrite(self.run4 / "run.json", content_sha256="x"),
            "run 5 was made on another freeze": lambda: rewrite(self.run5 / "run.json", content_sha256="x"),
            "another training freeze": lambda: rewrite(self.original / "run.json", training_content_sha256="x"),
            "another holdout export": lambda: rewrite(self.original / "run.json", holdout_content_sha256="x"),
            "has no channels.csv": lambda: (self.original / "channels.csv").unlink(),
            "run 5 threshold is not the recorded": lambda: pd.DataFrame({"strategy": [B], "threshold": [0.5]}).to_csv(
                self.run5 / "classification_metrics.csv", index=False),
            "settings.json differs": lambda: (self.run5 / "settings.json").write_text(
                json.dumps({"thresholds": {B: 0.38}}), encoding="utf-8"),
            "run 4 threshold is not the recorded": lambda: pd.DataFrame({"strategy": [B], "threshold": [0.5]}).to_csv(
                self.run4 / "classification_metrics.csv", index=False),
            "models/sim": lambda: self.doc.write_text("\n".join(self.hashes[:-1]), encoding="utf-8"),
            "holdout export content": lambda: self.doc.write_text("\n".join(x for x in self.hashes if x != "a" * 64),
                                                                  encoding="utf-8"),
            "no manifest.json": lambda: (self.results / h.evaluation.EXPORT_NAME / "manifest.json").unlink(),
        }
        for message, break_it in cases.items():
            with self.subTest(message=message):
                self.setUp()
                break_it()
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertRegex(err, message)
                self.assertEqual(self.calls, [])
                self.assertFalse(self.out.exists() and any(self.out.iterdir()))  # nothing written


if __name__ == "__main__":
    unittest.main()
