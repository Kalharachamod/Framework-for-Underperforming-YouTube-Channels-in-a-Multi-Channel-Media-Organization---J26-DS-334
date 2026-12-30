"""The export for the Predictions page: synthetic run, then the committed files. No DB, network, freeze or results files."""
import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


export = load("c1_export", ROOT / "research/component_1/modeling/export_dashboard.py")
runs = load("c1_final_tests", Path(__file__).with_name("test_c1_final.py"))
page = export.page
PLAN_FIELDS = {"channel_id", "channel_name", "model", "training_videos", "baselines", "n_prior", "size_band", "typical_gap_days",
               "longest_usual_gap_days", "typical_length", "usual_length", "typical_hour", "videos_per_hour", "categories",
               "suggestion_grid"}
VIDEO_FIELDS = {"video_id", "channel_id", "published_at", "duration_seconds", "probability", "predicted_above", "confidence",
                "above_baseline", "views_7_days", "usual_views_7_days", "indicators", "reasons"}
OPPORTUNITY_FIELDS = {"duration_seconds", "publish_weekday", "publish_hour", "category_id", "category", "probability",
                      "confidence", "warnings", "reasons"}
THRESHOLD = 0.4
HOLDOUT_FIELDS = {"export_id", "training_freeze", "run_git_commit", "pre_registered", "period", "profile_before", "channels_in_export",
                  "channels_scored", "channels_in_metric", "videos", "above_baseline", "threshold", "resamples", "seed", "primary",
                  "derana_test", "difference", "rules", "strategies", "classification", "f1_all_positive", "channels"}
HOLDOUT_CHANNEL_FIELDS = {"channel", "videos", "above_baseline", "counted", "roc_auc", "roc_auc_traditional_pooled", "pr_auc",
                          "neighbour", "similarity"}
SECRET = "UC_synthetic_key_of_the_numbers"


def write_holdout(folder):
    """The five files holdout.py writes, made up, plus a predictions.csv the export must never read."""
    folder.mkdir(parents=True)
    (folder / "summary.md").write_text(
        "# Refinement 3: holdout test\n\nVideos published 30 Nov to 5 Dec 2026 (Asia/Colombo): 9 scored, 2 holdout channels with "
        "scored videos, 1 with at least 10 scored videos and both classes. Holdout channels in the export: 3.\n\n"
        "Described, not tested: the Derana test week gave 0.702 for similarity_weighted (6 channels; the test period was seen "
        "once before, in run 1).\n", encoding="utf-8")
    (folder / "run.json").write_text(json.dumps({
        "holdout_export": "synthetic_export", "training_freeze": "synthetic", "git_commit": "0" * 40, "threshold": 0.4321390986,
        "period": ["2026-11-29T18:30:00+00:00", "2026-12-05T18:30:00+00:00"], "profile_end": "2026-11-21T18:30:00+00:00",
        "seed": 42, "replicates": 5000, "pre_registered": "component_1_refinement_plan.md",
        "intervals": {"b": {"estimate": 0.6, "low": 0.45, "high": 0.7, "channels": 1},
                      "b_minus_a": {"difference": 0.05, "low": -0.1, "high": 0.2, "channels": 1}},
        "decisions": {"b_generalizes": False, "similarity_helps_on_holdout": True}}), encoding="utf-8")
    (folder / "metrics.csv").write_text(
        "strategy,mean_channel_roc_auc,channels,n,positives,positive_rate,roc_auc,pr_auc\n\n"
        "similarity_weighted,0.6,1,9,4,0.44,0.61234567,0.5\n\ntraditional_pooled,0.55,1,9,4,0.44,0.58,0.48\n\n"
        "channel_only,0.5,1,9,4,0.44,0.5,0.44\n", encoding="utf-8")
    (folder / "classification.csv").write_text(
        "model,threshold,n,positives,positive_rate,roc_auc,pr_auc,predicted_positive_rate,accuracy,precision,recall,f1,"
        "balanced_accuracy,f1_all_positive\n\nsimilarity_weighted,0.43,9,4,0.44,0.61,0.5,0.33,0.67,0.67,0.5,0.57,0.65,0.62\n\n"
        "majority class,,9,4,0.44,0.5,0.44,0.0,0.56,,0.0,0.0,0.5,0.62\n", encoding="utf-8")
    (folder / "channels.csv").write_text(
        "channel,n,positives,positive_rate,roc_auc_similarity_weighted,pr_auc,counted,roc_auc_traditional_pooled,"
        "roc_auc_channel_only,neighbour,similarity\n\nchannel 1,7,3,0.43,0.6,0.5,True,0.55,0.5,Owned Channel A,0.8\n\n"
        "channel 2,2,1,0.5,,,False,,,Owned Channel B | English,0.39\n", encoding="utf-8")
    (folder / "predictions.csv").write_text(f"video_id,channel_id,channel\nsynthetic01,{SECRET},channel 1\n", encoding="utf-8")


class HoldoutExportTests(unittest.TestCase):
    """holdout.json from the five result files of the holdout test only."""
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        write_holdout(Path(cls.folder.name) / "holdout")
        cls.got = export.holdout(Path(cls.folder.name) / "holdout")

    def test_only_the_five_result_files_are_read(self):
        self.assertEqual(export.HOLDOUT_FILES, ("summary.md", "metrics.csv", "classification.csv", "channels.csv", "run.json"))
        text = json.dumps(self.got)
        self.assertNotIn(SECRET, text)
        self.assertNotIn("synthetic01", text)
        self.assertNotRegex(text, r"(?i)organi[sz]ation|maharaja|competitor")

    def test_aggregates_rules_and_days(self):
        self.assertEqual(set(self.got), HOLDOUT_FIELDS)
        self.assertEqual(self.got["period"], {"first_day": "2026-11-30", "last_day": "2026-12-05"})  # Colombo days, end excluded
        self.assertEqual(self.got["profile_before"], "2026-11-22")
        self.assertEqual((self.got["channels_in_export"], self.got["channels_scored"], self.got["channels_in_metric"]), (3, 2, 1))
        self.assertEqual((self.got["videos"], self.got["above_baseline"], self.got["threshold"]), (9, 4, 0.432139))
        self.assertEqual(self.got["primary"], {"strategy": "similarity_weighted", "estimate": 0.6, "low": 0.45, "high": 0.7})
        self.assertEqual(self.got["difference"], {"against": "traditional_pooled", "estimate": 0.05, "low": -0.1, "high": 0.2})
        self.assertEqual(self.got["derana_test"], {"estimate": 0.702, "channels": 6})
        self.assertEqual([(r["rule"], r["met"]) for r in self.got["rules"]], [("generalizes", False), ("similarity_helps", True)])
        self.assertEqual([s["strategy"] for s in self.got["strategies"]], ["similarity_weighted", "traditional_pooled", "channel_only"])
        self.assertEqual(self.got["strategies"][0]["roc_auc"], 0.612346)

    def test_classes_with_the_majority_baseline_and_undefined_as_null(self):
        majority = self.got["classification"][1]
        self.assertEqual([c["model"] for c in self.got["classification"]], ["similarity_weighted", "majority_class"])
        self.assertIsNone(majority["precision"])
        self.assertEqual((majority["accuracy"], majority["recall"], self.got["f1_all_positive"]), (0.56, 0.0, 0.62))

    def test_channels_by_number_only(self):
        rows = self.got["channels"]
        self.assertEqual([c["channel"] for c in rows], [1, 2])
        self.assertTrue(all(set(c) == HOLDOUT_CHANNEL_FIELDS for c in rows))
        self.assertEqual((rows[0]["counted"], rows[1]["counted"]), (True, False))
        self.assertEqual((rows[1]["roc_auc"], rows[1]["pr_auc"]), (None, None))
        self.assertEqual(rows[1]["neighbour"], "Owned Channel B | English")
        json.dumps(self.got, allow_nan=False)  # no NaN left

    def test_a_summary_without_the_expected_lines_stops_the_export(self):
        folder = Path(self.folder.name) / "broken"
        write_holdout(folder)
        (folder / "summary.md").write_text("# nothing here\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "expected lines"):
            export.holdout(folder)


HOLDOUT_RUN5_FIELDS = {"pre_registered", "section", "run_git_commit", "warnings", "videos", "channels_in_metric", "resamples", "seed",
                       "same_neighbours", "rules", "overall", "classes", "channels", "small_channel"}
HOLDOUT_RUN5_CHANNEL_FIELDS = {"channel", "videos", "counted", "roc_auc", "roc_auc_run4", "roc_auc_traditional_pooled"}
HOLDOUT_RUN5_SECRET = "Invented holdout title that must never be exported"
HOLDOUT_RUN5_SUMMARY = (
    "# Holdout run 5 (secondary)\n\nScored by Owned Channel A and Owned Channel B | English (made up).\n\n"
    "- B generalizes (run 5) (lower end of B's 95% interval above 0.5): **yes**\n"
    "- Similarity helps on the holdout (run 5) (B minus A entirely above 0): **no**\n"
    "- Text-style features help on the holdout (B run 5 minus B run 4 entirely above 0): **no**\n")


def write_holdout_run5(folder):
    """The five files holdout_run5.py writes, made up and consistent with write_holdout(): channel 1 counted (B 0.7
    with run 5, 0.6 with run 4; A 0.6 with run 5), channel 2 not counted. Plus a predictions.csv and a text_missing.csv
    the export must never read."""
    folder.mkdir(parents=True)
    (folder / "summary.md").write_text(HOLDOUT_RUN5_SUMMARY, encoding="utf-8")
    (folder / "run.json").write_text(json.dumps({
        "holdout_export": "synthetic_export", "training_freeze": "synthetic", "git_commit": "6" * 40,
        "pre_registered": "component_1_run5_plan.md, Holdout run 5 (secondary)",
        "holdout_seen_before": "The holdout was seen before (made up).", "assumption": "Upload-day text is assumed (made up).",
        "threshold_run5": 0.3721740543842315, "threshold_run4": 0.4321390986, "videos": 9, "counted_channels": 1,
        "seed": 42, "replicates": 5000,
        "intervals": {"b": {"estimate": 0.7, "low": 0.55, "high": 0.8, "channels": 1},
                      "b_minus_a": {"difference": 0.1, "low": -0.05, "high": 0.25, "channels": 1},
                      "text": {"difference": 0.1, "low": -0.02, "high": 0.2, "channels": 1}},
        "decisions": {"b_generalizes_run5": True, "similarity_helps_on_holdout_run5": False, "text_helps_on_holdout": False},
        "run4_recomputed": {"intervals": {"b": {"estimate": 0.6, "low": 0.45, "high": 0.7, "channels": 1},
                                          "b_minus_a": {"difference": 0.05, "low": -0.1, "high": 0.2, "channels": 1}},
                            "decisions": {"b_generalizes": False, "similarity_helps_on_holdout": True}, "equals_recorded": True}}),
        encoding="utf-8")
    (folder / "metrics.csv").write_text(
        "run,strategy,mean_channel_roc_auc,channels,n,positives,positive_rate,roc_auc,pr_auc\n\n"
        "run 5,similarity_weighted,0.7,1,9,4,0.44,0.58,0.52\n\nrun 5,traditional_pooled,0.6,1,9,4,0.44,0.57,0.5\n\n"
        "run 4 (recomputed),similarity_weighted,0.6,1,9,4,0.44,0.61234567,0.5\n\n"
        "run 4 (recomputed),traditional_pooled,0.55,1,9,4,0.44,0.58,0.48\n", encoding="utf-8")
    (folder / "classification.csv").write_text(
        "model,threshold,n,positives,predicted_positive_rate,accuracy,balanced_accuracy,precision,recall,f1\n\n"
        "similarity_weighted,0.3721740543842315,9,4,0.777778,0.444444,0.5,0.428571,0.75,0.545455\n\n"
        "majority class,,9,4,0.0,0.555556,0.5,,0.0,0.0\n", encoding="utf-8")
    (folder / "channels.csv").write_text(
        "channel,n,positives,positive_rate,roc_auc_similarity_weighted,pr_auc,counted,roc_auc_traditional_pooled,"
        "roc_auc_channel_only,neighbour,similarity,roc_auc_similarity_weighted_run4,roc_auc_traditional_pooled_run4\n\n"
        "channel 1,7,3,0.43,0.7,0.6,True,0.6,0.5,Owned Channel A,0.8,0.6,0.55\n\n"
        "channel 2,2,1,0.5,,,False,,,Owned Channel B | English,0.39,,\n", encoding="utf-8")
    (folder / "predictions.csv").write_text(f"video_id,channel_id,channel\nsynthetic01,{SECRET},channel 1\n", encoding="utf-8")
    (folder / "text_missing.csv").write_text(f"video_id,title\nsynthetic01,{HOLDOUT_RUN5_SECRET}\n", encoding="utf-8")


class HoldoutRun5ExportTests(unittest.TestCase):
    """The "run5" block of holdout.json, from the five result files of run5_text/holdout/ only."""
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.root = Path(cls.folder.name)
        write_holdout(cls.root / "holdout")
        write_holdout_run5(cls.root / "run5")
        cls.original = export.holdout(cls.root / "holdout")
        cls.full = export.holdout(cls.root / "holdout", cls.root / "run5")
        cls.got = cls.full["run5"]

    def copy(self, change):
        """A copy of the run 5 holdout folder with change(folder) applied."""
        folder = Path(tempfile.mkdtemp(dir=self.folder.name)) / "run5"
        write_holdout_run5(folder)
        change(folder)
        return folder

    def test_without_the_run_5_folder_the_result_is_as_before(self):
        self.assertEqual({k: v for k, v in self.full.items() if k != "run5"}, self.original)
        self.assertNotIn("run5", self.original)
        self.assertEqual(set(self.full), HOLDOUT_FIELDS | {"run5"})

    def test_only_the_five_result_files_are_read_and_no_neighbour_is_named(self):
        self.assertEqual(export.HOLDOUT_RUN5_FILES, ("summary.md", "metrics.csv", "classification.csv", "channels.csv", "run.json"))
        text = json.dumps(self.got)
        for secret in (SECRET, "synthetic01", HOLDOUT_RUN5_SECRET, "Owned Channel", "\"neighbour\"", "\"similarity\""):
            self.assertNotIn(secret, text)
        self.assertNotRegex(text, r"(?i)organi[sz]ation|maharaja|competitor|UC[\w-]{22}|video_id|channel_id")

    def test_predictions_and_missing_text_are_never_opened(self):
        def unreadable(folder):  # a read of either would now fail
            for name in ("predictions.csv", "text_missing.csv"):
                (folder / name).unlink()
                (folder / name).mkdir()
                (folder / name / "secret.txt").write_text(HOLDOUT_RUN5_SECRET, encoding="utf-8")
        self.assertEqual(export.holdout(self.root / "holdout", self.copy(unreadable))["run5"], self.got)

    def test_the_block_has_its_plan_warnings_and_counts(self):
        self.assertEqual(set(self.got), HOLDOUT_RUN5_FIELDS)
        self.assertEqual((self.got["pre_registered"], self.got["section"]), ("docs/component_1_run5_plan.md", "Holdout run 5 (secondary)"))
        self.assertEqual(self.got["run_git_commit"], "6" * 40)
        self.assertEqual(self.got["warnings"], {"holdout_seen_before": "The holdout was seen before (made up).",
                                                "upload_day_text": "Upload-day text is assumed (made up)."})
        self.assertEqual((self.got["videos"], self.got["channels_in_metric"], self.got["resamples"], self.got["seed"]), (9, 1, 5000, 42))
        self.assertIs(self.got["same_neighbours"], True)
        json.dumps(self.got, allow_nan=False)  # no NaN left

    def test_the_three_rules_with_values_and_intervals(self):
        self.assertEqual(self.got["rules"], [
            {"rule": "generalizes_run5", "label": "B generalizes (run 5)", "criterion": "The lower end of B's 95% interval is above 0.5",
             "met": True, "estimate": 0.7, "low": 0.55, "high": 0.8},
            {"rule": "similarity_helps_run5", "label": "Similarity helps on the holdout (run 5)",
             "criterion": "The 95% interval of B minus A is entirely above 0", "met": False, "estimate": 0.1, "low": -0.05, "high": 0.25},
            {"rule": "text_helps", "label": "Text-style features help on the holdout",
             "criterion": "The 95% interval of B (run 5) minus B (run 4), on the same videos, is entirely above 0", "met": False,
             "estimate": 0.1, "low": -0.02, "high": 0.2}])
        self.assertEqual([r["met"] for r in self.full["rules"]], [False, True])  # the original rules are unchanged

    def test_overall_classes_and_channels_by_number_only(self):
        self.assertEqual(self.got["overall"], {"run5": {"mean_channel_roc_auc": 0.7, "roc_auc": 0.58},
                                               "run4": {"mean_channel_roc_auc": 0.6, "roc_auc": 0.612346}})
        self.assertEqual(self.got["classes"], {"threshold": 0.372174, "predicted_positive_rate": 0.777778, "accuracy": 0.444444,
                                               "majority_accuracy": 0.555556})
        self.assertEqual(self.got["channels"], [
            {"channel": 1, "videos": 7, "counted": True, "roc_auc": 0.7, "roc_auc_run4": 0.6, "roc_auc_traditional_pooled": 0.6},
            {"channel": 2, "videos": 2, "counted": False, "roc_auc": None, "roc_auc_run4": None, "roc_auc_traditional_pooled": None}])
        self.assertTrue(all(set(c) == HOLDOUT_RUN5_CHANNEL_FIELDS for c in self.got["channels"]))

    def test_the_small_channel_note_is_exploratory(self):
        small = self.got["small_channel"]
        self.assertEqual(small, {"channel": 1, "videos": 7, "run5": 0.7, "run4": 0.6, "contribution": 0.1, "gain": 0.1,
                                 "others": {"channels": 0, "run5": None, "run4": None}, "pre_registered": False})

    def test_the_largest_contribution_to_the_change_of_the_mean(self):
        rows = pd.DataFrame({"channel": [1, 3, 5], "videos": [40, 12, 30], "run5": [0.65, 0.5, 0.6], "run4": [0.6, 0.0, 0.62]})
        got = export.largest_contribution(rows)
        self.assertEqual((got["channel"], got["videos"], got["run5"], got["run4"]), (3, 12, 0.5, 0.0))
        self.assertEqual((got["contribution"], got["gain"]), (round(0.5 / 3, 6), round(0.53 / 3, 6)))
        self.assertEqual(got["others"], {"channels": 2, "run5": 0.625, "run4": 0.61})
        self.assertIs(got["pre_registered"], False)
        falls = export.largest_contribution(rows.assign(run4=[0.6, 0.45, 0.9]))  # the largest change may be a fall
        self.assertEqual((falls["channel"], falls["contribution"]), (5, round(-0.3 / 3, 6)))
        self.assertIsNone(export.largest_contribution(rows.iloc[:0]))

    def test_files_that_disagree_stop_the_export(self):
        def run_json(**changes):
            def change(folder):
                run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
                for path, value in changes.items():
                    *parents, key = path.split(".")
                    target = run
                    for p in parents:
                        target = target[p]
                    target[key] = value
                (folder / "run.json").write_text(json.dumps(run), encoding="utf-8")
            return change

        def replace(name, old, new):
            def change(folder):
                text = (folder / name).read_text(encoding="utf-8")
                self.assertIn(old, text)
                (folder / name).write_text(text.replace(old, new), encoding="utf-8")
            return change

        cases = (
            (run_json(training_freeze="another"), "another freeze or holdout export"),
            (run_json(holdout_export="another"), "another freeze or holdout export"),
            (run_json(pre_registered="component_1_run5_plan.md, Another section"), "not run under its plan section"),
            (run_json(pre_registered="another_plan.md, Holdout run 5 (secondary)"), "not run under its plan section"),
            (run_json(**{"run4_recomputed.equals_recorded": False}), "is not the original holdout result"),
            (run_json(**{"run4_recomputed.intervals.b.low": 0.44}), "is not the original holdout result"),
            (run_json(**{"run4_recomputed.decisions.b_generalizes": True}), "is not the original holdout result"),
            (run_json(videos=10), "scored other videos"),
            (replace("channels.csv", "channel 1,7,3", "channel 1,8,3"), "channel rows differ"),
            (replace("channels.csv", "channel 1,7,3", "channel 1,7,2"), "channel rows differ"),
            (replace("channels.csv", "0.8,0.6,0.55", "0.8,0.65,0.55"), "channel rows differ"),
            (replace("channels.csv", "0.8,0.6,0.55", "0.8,0.6,0.5"), "channel rows differ"),
            (replace("channels.csv", "Owned Channel A", "Owned Channel C"), "neighbours differ"),
            (replace("metrics.csv", "run 5,similarity_weighted,0.7", "run 5,similarity_weighted,0.71"), "metrics.csv"),
            (replace("metrics.csv", "0.61234567", "0.62"), "metrics.csv"),
            (run_json(**{"decisions.b_generalizes_run5": False}), "do not follow its rules"),
            (run_json(**{"decisions.text_helps_on_holdout": True}), "do not follow its rules"),
            (replace("summary.md", "(run 5) (lower end of B's 95% interval above 0.5): **yes**",
                     "(run 5) (lower end of B's 95% interval above 0.5): **no**"), "expected rule lines"),
            (replace("summary.md", "- Text-style features help", "Text-style features help"), "expected rule lines"),
            (run_json(counted_channels=2), "counts other channels"),
            (run_json(**{"intervals.text.difference": 0.2}), "does not match its channel rows"),
            (replace("classification.csv", "0.3721740543842315", "0.4321390986"), "does not use its run 5 threshold"),
        )
        for change, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                export.holdout(self.root / "holdout", self.copy(change))
        with self.assertRaisesRegex(ValueError, "decisions do not follow"):  # the bar is strict: a lower end of 0 is not above 0
            export.holdout(self.root / "holdout", self.copy(run_json(**{"decisions.text_helps_on_holdout": True,
                                                                         "intervals.text.low": 0.0})))


RUN5_FIELDS = {"freeze_id", "run_git_commit", "plan", "train_videos", "test_videos", "text_features", "warnings", "primary",
               "strategies", "comparisons", "shap"}
RUN5_SECRET = "Invented title that must never be exported"


def write_run4_minimal(run4_dir):
    """The two run 4 files run5() reads: run.json and test_metrics.csv (made up)."""
    run4_dir.mkdir(parents=True)
    (run4_dir / "run.json").write_text(json.dumps({"content_sha256": "c" * 64}), encoding="utf-8")
    pd.DataFrame([{"algorithm": a, "strategy": s, "scope": scope, "group": "all", "mean_channel_roc_auc": v,
                   "channels": 6.0, "n": 634, "positives": 243, "positive_rate": 0.38, "roc_auc": v + 0.01, "pr_auc": v - 0.05}
                  for a in ("xgboost", "lightgbm") for scope in ("overall", "size_band")
                  for s, v in (("channel_only", 0.66), ("traditional_pooled", 0.65), ("similarity_weighted", 0.70),
                               ("traditional_pooled_bstar", 0.646), ("similarity_weighted_bstar", 0.666))]
                 ).to_csv(run4_dir / "test_metrics.csv", index=False)


def write_run5(folder, run4_dir, gain=0.03):
    """The five run 5 result files, made up and consistent with run4_dir, plus files the export must never read."""
    (folder / "shap").mkdir(parents=True)
    (folder / "models").mkdir()
    four = pd.read_csv(run4_dir / "test_metrics.csv")
    five = four.copy()
    five.loc[five["scope"] == "overall", ["mean_channel_roc_auc", "roc_auc"]] += gain
    five.to_csv(folder / "test_metrics.csv", index=False)
    pick = lambda t: float(t.query("algorithm == 'xgboost' and scope == 'overall' and strategy == 'similarity_weighted'")
                           ["mean_channel_roc_auc"].iloc[0])
    features = [*export.TEXT_LABELS, *export.OTHER_LABELS]
    values = pd.Series(np.linspace(0.6, 0.01, len(features)), index=sorted(features))  # text and run 4 inputs mixed
    values.rename("mean_abs_shap").rename_axis("feature").to_csv(folder / "shap/shap_importance_similarity_weighted.csv")
    share = float(values[list(export.TEXT_LABELS)].sum() / values.sum())
    (folder / "primary_comparison.json").write_text(json.dumps({
        "algorithm": "xgboost", "strategy": "similarity_weighted", "metric": "mean_channel_roc_auc", "run5": pick(five),
        "run4": pick(four), "difference": gain, "low": gain - 0.02, "high": gain + 0.04, "channels": 6, "videos": 634,
        "replicates": 5000, "seed": 42, "text_helps": gain - 0.02 > 0, "text_hurts": False, "rule": "made up",
        "shap_text_share": share}), encoding="utf-8")
    pd.DataFrame({"algorithm": "xgboost", "comparison": ["similarity_weighted - traditional_pooled", "similarity_weighted - channel_only"],
                  "difference": [0.025, 0.114], "low": [-0.069, 0.032], "high": [0.106, 0.2], "channels": 6, "evaluation": "test"}
                 ).to_csv(folder / "bootstrap_intervals.csv", index=False)
    (folder / "run.json").write_text(json.dumps({
        "freeze_id": "synthetic", "content_sha256": json.loads((run4_dir / "run.json").read_text(encoding="utf-8"))["content_sha256"],
        "git_commit": "5" * 40, "train_videos": 3441, "test_videos": 634,
        "test_week_reused": "The test week is reused (made up).", "assumption": "Upload-day text is assumed (made up)."}), encoding="utf-8")
    (folder / "test_predictions.csv").write_text(f"video_id,channel_id,score\nsynthetic01,{SECRET},0.5\n", encoding="utf-8")
    (folder / "models/secret.json").write_text(json.dumps({"title": RUN5_SECRET}), encoding="utf-8")


RUN5_THRESHOLD = 0.37


def write_run5_models(folder, run4_dir):
    """Tiny run 5 similarity_weighted models, one per run 4 model channel, on the run 4 inputs plus 20 made-up
    text-style columns, the inputs they score, their test scores and the classification file, as run5_text.py
    writes them. Replaces the planted test_predictions.csv of write_run5()."""
    import xgboost
    rng = np.random.default_rng(5)
    text = list(export.TEXT_LABELS)

    def with_text(inputs):
        added = pd.DataFrame(rng.integers(0, 40, (len(inputs), len(text))).astype("float64"), index=inputs.index, columns=text)
        added["title_sinhala_share"] = np.where(rng.random(len(inputs)) < 0.1, np.nan, rng.random(len(inputs)))
        added["text_missing"] = (rng.random(len(inputs)) < 0.05).astype("float64")  # as in the data: all NaN, missing 1
        added.loc[added["text_missing"] == 1, text[:-1]] = np.nan
        return pd.concat([inputs, added], axis=1)

    train, test = (with_text(pd.read_parquet(run4_dir / f"models/inputs_base_{p}.parquet")) for p in ("train", "test"))
    train.to_parquet(folder / "models/inputs_base_train.parquet")
    test.to_parquet(folder / "models/inputs_base_test.parquet")
    columns = list(train.columns)
    rows = pd.read_csv(run4_dir / "test_predictions.csv", dtype={"video_id": str, "channel_id": str}).query(
        "algorithm == 'xgboost' and strategy == 'similarity_weighted'")
    index, scores = [], []
    for c in sorted(pd.read_csv(run4_dir / "models/index.csv").query("strategy == 'similarity_weighted'")["channel_id"]):
        y = (train["title_chars"] + rng.normal(0, 5, len(train)) > 20).astype(int)
        model = xgboost.train({"objective": "binary:logistic", "max_depth": 2, "nthread": 1, "seed": 0},
                              xgboost.DMatrix(train.to_numpy(), y, feature_names=columns), 5)
        model.save_model(folder / f"models/similarity_weighted__{c}.json")
        index.append({"strategy": "similarity_weighted", "channel_id": c, "file": f"similarity_weighted__{c}.json",
                      "train_rows": len(train), "inputs": "base", "settings": "{}"})
        own = rows[rows["channel_id"] == c]
        scores.append(own.assign(score=model.predict(xgboost.DMatrix(test.loc[own["video_id"]].to_numpy(), feature_names=columns))))
    index.append({**index[0], "strategy": "channel_only", "file": "not_exported.json"})
    pd.DataFrame(index).to_csv(folder / "models/index.csv", index=False)
    scored = pd.concat(scores)
    pd.concat([scored, scored.assign(algorithm="lightgbm", score=0.5)]).to_csv(folder / "test_predictions.csv", index=False)
    pd.DataFrame({"strategy": ["channel_only", "similarity_weighted", "majority_class"], "threshold": [0.2, RUN5_THRESHOLD, np.nan],
                  "accuracy": 0.5}).to_csv(folder / "classification_metrics.csv", index=False)


class Run5ExportTests(unittest.TestCase):
    """run5.json from the five run 5 result files only."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.run4, self.run5 = self.base / "run4_final", self.base / "run5_text"
        write_run4_minimal(self.run4)
        write_run5(self.run5, self.run4)

    def test_only_the_five_result_files_are_read_and_nothing_of_a_video(self):
        self.assertEqual(export.RUN5_FILES, ("primary_comparison.json", "test_metrics.csv", "bootstrap_intervals.csv",
                                             "shap/shap_importance_similarity_weighted.csv", "run.json"))
        text = json.dumps(export.run5(self.run5, self.run4))
        for secret in (SECRET, RUN5_SECRET, "synthetic01"):
            self.assertNotIn(secret, text)
        self.assertNotRegex(text, r"(?i)holdout|organi[sz]ation|maharaja|competitor|video_id|channel_id")

    def test_primary_comparison_beside_run_4_and_the_rule(self):
        got = export.run5(self.run5, self.run4)
        self.assertEqual(set(got), RUN5_FIELDS)
        self.assertEqual(got["primary"], {"strategy": "similarity_weighted", "run5": 0.73, "run4": 0.7, "difference": 0.03,
                                          "low": 0.01, "high": 0.07, "channels": 6, "videos": 634, "resamples": 5000, "seed": 42,
                                          "met": True})
        self.assertEqual([s["strategy"] for s in got["strategies"]], list(export.SHOWN))
        pooled = next(s for s in got["strategies"] if s["strategy"] == "traditional_pooled")
        self.assertEqual(pooled, {"strategy": "traditional_pooled", "run5": {"mean_channel_roc_auc": 0.68, "roc_auc": 0.69, "pr_auc": 0.6},
                                  "run4": {"mean_channel_roc_auc": 0.65, "roc_auc": 0.66, "pr_auc": 0.6}})
        self.assertEqual(got["comparisons"], [{"against": "traditional_pooled", "difference": 0.025, "low": -0.069, "high": 0.106},
                                              {"against": "channel_only", "difference": 0.114, "low": 0.032, "high": 0.2}])
        self.assertEqual((got["train_videos"], got["test_videos"], got["text_features"], got["plan"]),
                         (3441, 634, 20, "docs/component_1_run5_plan.md"))
        self.assertEqual(got["warnings"], {"test_week_reused": "The test week is reused (made up).",
                                           "upload_day_text": "Upload-day text is assumed (made up)."})
        json.dumps(got, allow_nan=False)

    def test_shap_share_of_the_text_columns_and_the_largest_inputs_in_words(self):
        got = export.run5(self.run5, self.run4)["shap"]
        values = pd.read_csv(self.run5 / "shap/shap_importance_similarity_weighted.csv").set_index("feature")["mean_abs_shap"]
        self.assertAlmostEqual(got["text_share"], values[list(export.TEXT_LABELS)].sum() / values.sum(), places=6)
        self.assertEqual(len(got["top"]), export.TOP_FEATURES)
        self.assertEqual([f["feature"] for f in got["top"]], list(values.sort_values(ascending=False).index[:10]))
        self.assertTrue(all(f["label"] and f["text"] == (f["feature"] in export.TEXT_LABELS) for f in got["top"]))
        self.assertEqual({f["text"] for f in got["top"]}, {True, False})
        self.assertEqual([f["value"] for f in got["top"]], sorted((f["value"] for f in got["top"]), reverse=True))

    def test_the_text_labels_are_the_20_features_of_text_features_py(self):
        text_features = load("c1_text_features_for_export_test", ROOT / "research/component_1/preprocessing/text_features.py")
        self.assertEqual(list(export.TEXT_LABELS), list(text_features.FEATURE_COLUMNS))
        self.assertFalse(set(export.TEXT_LABELS) & set(export.OTHER_LABELS))

    def test_a_rule_not_met_is_exported_as_not_met(self):
        write_run4_minimal(self.base / "other4")
        write_run5(self.base / "other5", self.base / "other4", gain=0.01)  # low end -0.01
        self.assertFalse(export.run5(self.base / "other5", self.base / "other4")["primary"]["met"])

    def test_inconsistent_files_stop_the_export(self):
        def edit(name, change):
            path = self.run5 / name
            data = json.loads(path.read_text(encoding="utf-8"))
            change(data)
            path.write_text(json.dumps(data), encoding="utf-8")

        cases = {
            "another freeze": lambda: edit("run.json", lambda d: d.update(content_sha256="x")),
            "does not match the test metrics": lambda: edit("primary_comparison.json", lambda d: d.update(run5=0.9)),
            "does not follow its rule": lambda: edit("primary_comparison.json", lambda d: d.update(text_helps=False)),
            "SHAP share": lambda: edit("primary_comparison.json", lambda d: d.update(shap_text_share=0.1)),
            "other features": lambda: (self.run5 / "shap/shap_importance_similarity_weighted.csv").write_text(
                "feature,mean_abs_shap\nduration_seconds,0.5\nnew_feature,0.1\n", encoding="utf-8"),
        }
        for message, break_it in cases.items():
            with self.subTest(message=message):
                self.setUp()
                break_it()
                with self.assertRaisesRegex(ValueError, message):
                    export.run5(self.run5, self.run4)


class WordingTests(unittest.TestCase):
    ROW = {"duration_seconds": 1132.0, "publish_hour": 20.0, "publish_weekday": 2.0, "days_since_previous_upload": 0.25,
           "is_first_in_data": 0.0, "baseline_7": 3.0, "n_prior_7": 10.0, "category_id_24": 0.0, "category_id_25": 1.0,
           "size_band_backfilled": 1.0, "size_band_large": 0.0, "size_band_small": 1.0}

    def test_every_model_input_belongs_to_one_reason(self):
        self.assertEqual({page.reason_of(c) for c in self.ROW}, set(page.REASONS))
        for column in export.tuning.BASE:
            column = f"{column}_x" if column in export.tuning.strategies.CATEGORICAL else column
            self.assertEqual(sum(column.startswith(prefixes) for _, _, prefixes in page.REASONS.values()), 1, column)

    def test_reasons_in_plain_words(self):
        pushes = {"length": 2.0, "hour": -1.0, "weekday": 0.9, "category": -0.8, "gap": 0.7, "usual_views": -0.6,
                  "earlier_videos": 0.5, "size": 0.4}
        got = page.reasons(self.ROW, pushes, 8)
        self.assertEqual([r["text"] for r in got], [
            "A length of 18 min 52 s raised the estimate.", "Publishing between 20:00 and 20:59 lowered the estimate.",
            "Publishing on a Wednesday raised the estimate.", "The category News & Politics lowered the estimate.",
            "Publishing 6.0 hours after the previous upload raised the estimate.",
            "The channel's usual views (about 999 after 7 days) lowered the estimate.",
            "The channel's number of earlier videos raised the estimate.", "The channel's size (small) raised the estimate."])
        self.assertEqual([r["kind"] for r in got], ["choice"] * 5 + ["history"] * 3)

    def test_strongest_first_and_reasons_without_effect_left_out(self):
        pushes = {**dict.fromkeys(page.REASONS, 0.0), "size": 0.1, "hour": -0.3}
        self.assertEqual([r["reason"] for r in page.reasons(self.ROW, pushes, 3)], ["hour", "size"])

    def test_missing_values_have_words_too(self):
        row = {**self.ROW, "duration_seconds": np.nan, "days_since_previous_upload": np.nan, "baseline_7": np.nan,
               "category_id_25": 0.0}
        for reason in ("length", "gap", "usual_views", "category"):
            self.assertRegex(page.subject(reason, row), "unknown|first video")

    def test_category_names_are_those_of_the_shap_figures(self):
        explain = load("c1_explain", ROOT / "research/component_1/modeling/explain.py")
        self.assertEqual((page.CATEGORIES, page.DAYS), (explain.CATEGORIES, explain.DAYS))


class IndicatorTests(unittest.TestCase):
    def test_by_hand_at_the_seven_day_snapshot(self):
        syn = runs.helpers.syn
        published = syn.FIRST_NIGHT - pd.Timedelta(hours=12)
        times = syn.nights(count=20)
        obs = syn.frame(syn.video_rows("v1", "UCsyn", published, times, lambda age: 1000 * age, subscribers=2000)
                        + syn.video_rows("v2", "UCsyn", published, times, lambda age: 0, subscribers=0)
                        + syn.video_rows("late", "UCsyn", times[-1], times, lambda age: 5))
        obs["like_count"], obs["comment_count"] = obs["view_count"] * 0.02, np.nan
        got = export.indicators(obs, syn.CUTOFF)
        self.assertEqual(set(got.index), {"v1", "v2"})  # "late" has no 7-day snapshot
        # the snapshot nearest to 7 days is the earlier of those at 6.5 and 7.5 days
        self.assertAlmostEqual(got.at["v1", "views_per_subscriber"], 3.25)
        self.assertAlmostEqual(got.at["v1", "views_per_day"], 1000)
        self.assertAlmostEqual(got.at["v1", "likes_per_1000_views"], 20)
        self.assertEqual(export._values(got.loc["v1"])["comments_per_1000_views"], None)  # hidden comments are not 0
        self.assertEqual(export._values(got.loc["v2"]), {"views_per_subscriber": None, "views_per_day": 0.0,
                                                         "likes_per_1000_views": None, "comments_per_1000_views": None})

    def test_indicators_are_not_model_inputs(self):
        for name in export.INDICATORS:
            self.assertFalse([c for c in export.tuning.BASE if name in c or "like" in c or "comment" in c], name)


@unittest.skipUnless(runs.helpers.HAS_MODELS, "modeling packages are not installed")
class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs.FinalRunTests.setUpClass()
        cls.obs = runs.FinalRunTests.obs
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.run_dir = Path(cls.folder.name) / "run4_final"
        runs.final.write_results(runs.FinalRunTests.result, runs.MANIFEST, cls.run_dir, {})
        pd.DataFrame({"strategy": ["similarity_weighted", "majority_class"], "threshold": [THRESHOLD, np.nan],
                      **{m: 0.5 for m in ("accuracy", "balanced_accuracy", "precision", "recall", "f1")}}
                     ).to_csv(cls.run_dir / "classification_metrics.csv", index=False)
        pd.DataFrame({"level": ["High", "Medium", "Low"], "videos": [3, 2, 0], "correct": [2, 1, 0]}
                     ).to_csv(cls.run_dir / "confidence_validation.csv", index=False)
        cls.names = {c: f"Channel {c}" for c in sorted(cls.obs["channel_id"].unique())} | {"UCnone": "Channel without videos"}
        write_holdout(cls.run_dir / "holdout")
        cls.run5_dir = cls.run_dir.parent / "run5_text"
        write_run5(cls.run5_dir, cls.run_dir)
        write_run5_models(cls.run5_dir, cls.run_dir)
        write_holdout_run5(cls.run5_dir / "holdout")
        cls.files = export.build(cls.run_dir, cls.obs, runs.CUTOFF, cls.names)
        cls.results, cls.plan, cls.best = (json.loads(cls.files[f"{n}.json"]) for n in ("predictions", "plan", "opportunities"))
        cls.rows = pd.read_csv(cls.run_dir / "test_predictions.csv").query(
            "algorithm == 'xgboost' and strategy == 'similarity_weighted'").set_index("video_id")

    def test_videos_carry_the_saved_score_and_result(self):
        videos = {v["video_id"]: v for v in self.results["videos"]}
        self.assertEqual(set(videos), set(self.rows.index))
        for video_id, v in videos.items():
            self.assertEqual(set(v), VIDEO_FIELDS)
            self.assertAlmostEqual(v["probability"], self.rows.at[video_id, "score"], places=4)
            self.assertEqual(v["above_baseline"], bool(self.rows.at[video_id, runs.LABEL]))
            self.assertLessEqual(len(v["reasons"]), 3)
            self.assertGreaterEqual(v["views_7_days"] - v["usual_views_7_days"], 0 if v["above_baseline"] else -1e12)
        days = [v["published_at"] for v in self.results["videos"]]
        self.assertEqual(days, sorted(days, reverse=True))

    def test_class_from_the_saved_threshold_and_confidence_from_the_training_videos(self):
        self.assertEqual(self.results["classification"]["threshold"], THRESHOLD)
        self.assertEqual(self.results["confidence_check"][0], {"level": "High", "videos": 3, "correct": 2})
        counts = runs.FinalRunTests.result["data"].train["channel_id"].value_counts()
        plans = {c["channel_id"]: c for c in self.plan["channels"]}
        local = lambda v: int(pd.Timestamp(v["published_at"]).tz_convert("+05:30").hour)
        for v in self.results["videos"]:
            self.assertEqual(v["predicted_above"], self.rows.at[v["video_id"], "score"] >= THRESHOLD)
            n, usual = counts.get(v["channel_id"], 0), plans.get(v["channel_id"])
            if usual is None or not usual["usual_length"][0] <= v["duration_seconds"] <= usual["usual_length"][1] \
                    or usual["videos_per_hour"][local(v)] < 5:
                self.assertEqual(v["confidence"], "Low")
            else:  # inside, unless the gap is unusual
                self.assertIn(v["confidence"], {"High" if n >= 100 else "Medium", "Low"})
        self.assertGreater(len({v["confidence"] for v in self.results["videos"]}), 1)

    def test_channel_medians_of_the_indicators(self):
        measured = export.indicators(self.obs, runs.CUTOFF)
        self.assertEqual(sum(c["videos"] for c in self.results["indicators"]), len(measured))
        for c in self.results["indicators"]:
            own = measured[measured["channel_id"] == c["channel_id"]]
            self.assertAlmostEqual(c["views_per_day"], own["views_per_day"].median(), places=5)
            self.assertIsNone(c["comments_per_1000_views"])  # the synthetic data has no comment counts
        video = self.results["videos"][0]
        self.assertAlmostEqual(video["indicators"]["views_per_day"], measured.at[video["video_id"], "views_per_day"], places=5)

    def test_opportunities_are_the_best_predicted_above_plans_once_per_slot(self):
        listed = 0
        self.assertEqual([c["channel_id"] for c in self.best["channels"]], [c["channel_id"] for c in self.plan["channels"]])
        for c, usual in zip(self.best["channels"], self.plan["channels"]):
            self.assertEqual(c["plans_scored"], len(export.LENGTHS) * 24 * 7 * len(usual["categories"]))
            self.assertLessEqual(len(c["inside"]), 10)
            self.assertLessEqual(len(c["outside"]), 5)
            for group, inside in (("inside", True), ("outside", False)):
                rows = c[group]
                chances = [r["probability"] for r in rows]
                self.assertEqual(chances, sorted(chances, reverse=True))
                slots = [(r["duration_seconds"], r["publish_hour"], r["category_id"]) for r in rows]
                self.assertEqual(len(slots), len(set(slots)))
                for r in rows:
                    listed += 1
                    self.assertEqual(set(r), OPPORTUNITY_FIELDS)
                    self.assertGreaterEqual(r["probability"], THRESHOLD - 1e-4)
                    self.assertEqual(r["warnings"] == [], inside)
                    self.assertEqual(r["confidence"], page.confidence(usual["training_videos"], inside))
                    self.assertTrue({x["reason"] for x in r["reasons"]} <= {"length", "hour", "weekday", "category"})
        self.assertGreater(listed, 0)

    def test_an_opportunity_is_the_best_weekday_of_its_slot(self):
        c, usual = next((b, p) for b, p in zip(self.best["channels"], self.plan["channels"]) if b["inside"] + b["outside"])
        row, columns = (c["inside"] + c["outside"])[0], self.plan["columns"]
        out = Path(self.folder.name) / "one.json"
        out.write_bytes(self.files[usual["model"]])
        week = [page.plan_row(columns, usual, row["duration_seconds"], row["category_id"], d, row["publish_hour"], usual["typical_gap_days"])
                for d in range(7)]
        chances, _ = page.score(page.load_model(out), columns, [[r[n] for n in columns] for r in week])
        self.assertAlmostEqual(row["probability"], max(chances), places=4)
        self.assertEqual(row["publish_weekday"], int(np.argmax(chances)))

    def test_grouped_pushes_still_add_up_to_the_score(self):
        index = pd.read_csv(self.run_dir / "models/index.csv").query("strategy == 'similarity_weighted'")
        entry = index.iloc[0]
        inputs = pd.read_parquet(self.run_dir / "models/inputs_base_test.parquet")
        own = inputs.loc[self.rows.index[self.rows["channel_id"] == entry["channel_id"]]]
        model = page.load_model(self.run_dir / "models" / entry["file"])
        probabilities, pushes = page.score(model, own.columns, own.to_numpy())
        logits = np.log(probabilities) - np.log1p(-np.array(probabilities))
        average = logits - [sum(p.values()) for p in pushes]
        np.testing.assert_allclose(average, average[0], atol=1e-4)  # what is left is the same for every video

    def test_summary_and_track_record(self):
        overall = runs.FinalRunTests.result["metrics"].query("algorithm == 'xgboost' and scope == 'overall'").set_index("strategy")
        for row in self.results["summary"]["strategies"]:
            self.assertAlmostEqual(row["test"], overall.at[row["strategy"], export.PRIMARY], places=4)
        self.assertEqual({(c["evaluation"], c["against"]) for c in self.results["summary"]["comparisons"]},
                         {(e, a) for e in ("test", "cold_start") for a in ("traditional_pooled", "channel_only")})
        for band in self.results["track_record"]:
            own = self.rows[(self.rows["score"] >= band["low"]) & (self.rows["score"] < band["high"])]
            self.assertEqual((band["videos"], band["above_baseline"]), (len(own), int(own[runs.LABEL].sum())))
        self.assertEqual(sum(b["videos"] for b in self.results["track_record"]), len(self.rows))

    def test_only_channels_with_a_model_and_twenty_training_videos_are_offered(self):
        train = runs.FinalRunTests.result["data"].train
        counts = train["channel_id"].value_counts()
        modelled = set(self.rows["channel_id"])
        expected = {c for c in modelled if counts.get(c, 0) >= 20}
        self.assertEqual({c["channel_id"] for c in self.plan["channels"]}, expected)
        self.assertTrue(expected)
        self.assertEqual({c["channel_id"] for c in self.plan["not_enough_history"]}, set(self.names) - expected)
        self.assertEqual({n for n in self.files if n.startswith("models/")}, {f"models/{c}.json" for c in expected})

    def test_channel_state_and_the_cap_on_earlier_videos(self):
        train = runs.FinalRunTests.result["data"].train
        ages = runs.dataset.labels.views_at_age(self.obs, runs.CUTOFF)
        capped = 0
        for c in self.plan["channels"]:
            self.assertEqual(set(c), PLAN_FIELDS)
            own = train[train["channel_id"] == c["channel_id"]]
            for a in (7, 14, 30):
                known = ages[(ages["channel_id"] == c["channel_id"]) & (ages["horizon"] == a) & (ages["status"] == "ok")]
                self.assertEqual(c["n_prior"][str(a)], min(len(known), int(own[f"n_prior_{a}"].max())))
                capped += len(known) > own[f"n_prior_{a}"].max()
                self.assertAlmostEqual(c["baselines"][str(a)], known["log_views"].median(), places=5)
            self.assertEqual({k["category_id"] for k in c["categories"]}, set(own["category_id"].astype(str)))
            self.assertEqual(sum(c["videos_per_hour"]), len(own))
            self.assertAlmostEqual(c["typical_gap_days"], own["days_since_previous_upload"].median(), places=5)
        self.assertGreater(capped, 0)

    def test_the_suggestion_grid_is_that_of_refinement_1(self):
        inputs = pd.read_parquet(self.run_dir / "models/inputs_base_train.parquet")
        owner = runs.FinalRunTests.table.set_index("video_id").loc[inputs.index, "channel_id"].to_numpy()
        for c in self.plan["channels"]:
            grid = export.suggest.channel_range(c["channel_id"], inputs[owner == c["channel_id"]]).grid
            self.assertEqual(c["suggestion_grid"], {"lengths": grid.length.tolist(), "gaps": grid.gap.tolist()})
            self.assertEqual(max(c["suggestion_grid"]["gaps"]), c["longest_usual_gap_days"])

    def test_a_second_export_is_identical_and_checksums_match(self):
        self.assertEqual(export.build(self.run_dir, self.obs, runs.CUTOFF, self.names), self.files)
        manifest = json.loads(self.files["manifest.json"])
        self.assertEqual(manifest["files"], {n: hashlib.sha256(b).hexdigest() for n, b in self.files.items() if n != "manifest.json"})
        self.assertEqual(json.loads(self.files["holdout.json"]), export.holdout(self.run_dir / "holdout", self.run5_dir / "holdout"))
        self.assertIn("run5", json.loads(self.files["holdout.json"]))
        out = Path(self.folder.name) / "artifacts"
        (out / "models").mkdir(parents=True)
        (out / "models/old.json").write_text("{}")
        export.write(self.files, out)
        self.assertEqual({p.relative_to(out).as_posix() for p in out.rglob("*.json")}, set(self.files))
        self.assertEqual(len(page.PredictionStore(out).overview()["channels"]), self.rows["channel_id"].nunique())
        self.assertEqual(page.PredictionStore(out).holdout()["channels_in_export"], 3)
        self.assertEqual(page.PredictionStore(out).holdout()["run5"], json.loads(self.files["holdout.json"])["run5"])
        self.assertEqual(json.loads(self.files["run5.json"]), export.run5(self.run_dir.parent / "run5_text", self.run_dir))
        self.assertEqual(page.PredictionStore(out).run5(), json.loads(self.files["run5.json"]))

    def test_run_5_sits_beside_run_4_and_changes_none_of_its_files(self):
        got = json.loads(self.files["run5.json"])
        overall = runs.FinalRunTests.result["metrics"].query("algorithm == 'xgboost' and scope == 'overall'").set_index("strategy")
        self.assertAlmostEqual(got["primary"]["run4"], overall.at["similarity_weighted", export.PRIMARY], places=6)
        self.assertAlmostEqual(got["primary"]["run5"], got["primary"]["run4"] + 0.03, places=6)
        alone = Path(self.folder.name) / "alone/run4_final"
        for path in self.run_dir.rglob("*"):
            if path.is_file():
                (alone / path.relative_to(self.run_dir)).parent.mkdir(parents=True, exist_ok=True)
                (alone / path.relative_to(self.run_dir)).write_bytes(path.read_bytes())
        files = export.build(alone, self.obs, runs.CUTOFF, self.names)
        self.assertNotIn("run5.json", files)
        self.assertFalse([n for n in files if n.startswith("run5_models/")])
        run5_only = lambda n: n in ("manifest.json", "run5.json", "plan.json", "holdout.json") or n.startswith("run5_models/")
        self.assertEqual({n: b for n, b in files.items() if not run5_only(n)},
                         {n: b for n, b in self.files.items() if not run5_only(n)})  # byte for byte
        compact = lambda d: json.dumps(d, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        without = {k: v for k, v in self.plan.items() if k != "run5"}
        self.assertEqual(files["plan.json"], compact(without))
        holdout_without = {k: v for k, v in json.loads(self.files["holdout.json"]).items() if k != "run5"}
        self.assertEqual(files["holdout.json"], compact(holdout_without))  # the original holdout result, unchanged
        self.assertEqual(list(json.loads(files["manifest.json"])["files"]),
                         [n for n in json.loads(self.files["manifest.json"])["files"]
                          if not run5_only(n) or n in ("plan.json", "holdout.json")])
        out = Path(self.folder.name) / "alone/artifacts"
        export.write(self.files, out)
        export.write(files, out)  # an export without run 5 removes the run 5 models
        self.assertFalse((out / "run5_models").exists())
        self.assertEqual({p.relative_to(out).as_posix() for p in out.rglob("*.json")}, set(files) | {"run5.json"})
        (out / "run5.json").unlink()
        self.assertEqual(page.PredictionStore(out).holdout()["channels_in_export"], 3)  # the rest still reads
        with self.assertRaises(page.NotExported):
            page.PredictionStore(out).run5()

    def test_the_run_5_plan_part_and_models(self):
        part, saved = self.plan["run5"], pd.read_csv(self.run5_dir / "models/index.csv").query("strategy == 'similarity_weighted'")
        self.assertEqual(set(part), {"columns", "threshold", "models", "typical", "track_record", "track_record_note"})
        self.assertEqual(part["columns"], [*self.plan["columns"], *export.TEXT_LABELS])  # the saved order
        self.assertEqual(part["threshold"], RUN5_THRESHOLD)
        offered = [c["channel_id"] for c in self.plan["channels"]]
        self.assertEqual(part["models"], {c: f"run5_models/{c}.json" for c in offered})
        self.assertEqual({n for n in self.files if n.startswith("run5_models/")}, set(part["models"].values()))
        files = saved.set_index("channel_id")["file"]
        for c in offered:
            self.assertEqual(self.files[part["models"][c]], (self.run5_dir / "models" / files[c]).read_bytes())
        self.assertNotEqual(self.files[part["models"][offered[0]]], self.files[f"models/{offered[0]}.json"])
        self.assertTrue(all(set(c) == PLAN_FIELDS for c in self.plan["channels"]))  # no run 5 field per channel

    def test_the_typical_text_features_are_the_channel_medians_of_its_run_5_training_rows_with_text(self):
        typical, train = self.plan["run5"]["typical"], pd.read_parquet(self.run5_dir / "models/inputs_base_train.parquet")
        owner = runs.FinalRunTests.table.set_index("video_id").loc[train.index, "channel_id"].to_numpy()
        self.assertEqual(list(typical), [c["channel_id"] for c in self.plan["channels"]])
        for c, medians in typical.items():
            self.assertEqual(list(medians), list(export.TEXT_LABELS))
            own = train[(owner == c) & (train["text_missing"] == 0)]
            for name, value in medians.items():
                self.assertAlmostEqual(value, own[name].median(), places=6)
            self.assertEqual(medians["text_missing"], 0)
        self.assertGreater((train["text_missing"] == 1).sum(), 0)  # rows without text exist and are left out
        json.dumps(typical, allow_nan=False)  # numbers only

    def test_the_run_5_track_record_is_from_the_run_5_test_scores_on_the_reused_test_week(self):
        part = self.plan["run5"]
        rows = pd.read_csv(self.run5_dir / "test_predictions.csv").query("algorithm == 'xgboost' and strategy == 'similarity_weighted'")
        self.assertEqual([(b["low"], b["high"]) for b in part["track_record"]],
                         [(b["low"], b["high"]) for b in self.results["track_record"]])  # the run 4 bands
        for band in part["track_record"]:
            own = rows[(rows["score"] >= band["low"]) & (rows["score"] < band["high"])]
            self.assertEqual((band["videos"], band["above_baseline"]), (len(own), int(own[runs.LABEL].sum())))
        self.assertEqual(sum(b["videos"] for b in part["track_record"]), len(rows))
        self.assertNotEqual(part["track_record"], self.results["track_record"])  # run 5 scores, not run 4
        self.assertIn("reused test week", part["track_record_note"])
        self.assertIn("not a fresh test", part["track_record_note"])

    def test_the_run_5_estimate_is_the_saved_run_5_model_on_the_plan_and_its_text(self):
        import xgboost
        out = Path(self.folder.name) / "run5_store"
        export.write(self.files, out)
        store = page.PredictionStore(out)
        c = self.plan["channels"][0]
        plan = dict(channel_id=c["channel_id"], duration_seconds=c["typical_length"], category_id=c["categories"][0]["category_id"],
                    publish_weekday=2, publish_hour=c["typical_hour"], days_since_previous_upload=None)
        columns, typical = self.plan["run5"]["columns"], self.plan["run5"]["typical"][c["channel_id"]]
        model = xgboost.Booster()
        model.load_model(self.run5_dir / "models" / f"similarity_weighted__{c['channel_id']}.json")
        for text, used in ((("Invented title", "Invented\nlines", 3), ("Invented title", "Invented\nlines", 3)),
                           (("", " \n", None), (None, None, None)), (("Invented title", "", 0), ("Invented title", None, 0))):
            got = store.plan_run5(**plan, title=text[0], description=text[1], tag_count=text[2])
            row = page.plan_row(columns, c, c["typical_length"], plan["category_id"], 2, c["typical_hour"], c["typical_gap_days"])
            row |= page.text_style.features(*used, typical)  # a blank field takes the channel's medians
            expected = float(model.predict(xgboost.DMatrix(np.array([[row[n] for n in columns]]), feature_names=columns))[0])
            self.assertAlmostEqual(got["probability"], expected, places=4)
            self.assertEqual((got["threshold"], got["predicted_above"]), (RUN5_THRESHOLD, expected >= RUN5_THRESHOLD))
            self.assertTrue({r["reason"] for r in got["reasons"]} <= {"title", "description", "tags"})
            self.assertEqual({r["reason"] for r in got["reasons"] if r["typical"]},
                             {g for g, u in zip(("title", "description", "tags"), used) if u is None} & {r["reason"] for r in got["reasons"]})
            self.assertTrue(got["track_record"]["low"] <= got["probability"] < got["track_record"]["high"])
            self.assertIn(got["track_record"], self.plan["run5"]["track_record"])
            self.assertNotIn("Invented", json.dumps(got))

    def test_run_5_models_that_do_not_fit_stop_the_export(self):
        without = {k: v for k, v in self.plan.items() if k != "run5"}

        def broken(change):
            folder = Path(tempfile.mkdtemp(dir=self.folder.name)) / "run5_text"
            for path in self.run5_dir.rglob("*"):
                if path.is_file():
                    (folder / path.relative_to(self.run5_dir)).parent.mkdir(parents=True, exist_ok=True)
                    (folder / path.relative_to(self.run5_dir)).write_bytes(path.read_bytes())
            change(folder)
            return folder

        def scores(folder):
            path = folder / "test_predictions.csv"
            rows = pd.read_csv(path)
            rows.loc[rows["algorithm"] == "xgboost", "score"] = 1 - rows["score"]
            rows.to_csv(path, index=False)

        def no_model(folder):  # an offered channel without its run 5 model
            path = folder / "models/index.csv"
            index = pd.read_csv(path)
            index[index["channel_id"] != without["channels"][0]["channel_id"]].to_csv(path, index=False)

        def columns(folder):
            path = folder / "models/inputs_base_train.parquet"
            pd.read_parquet(path).drop(columns="tag_count").to_parquet(path)

        for change, message in ((scores, "do not reproduce the saved run 5 test scores"), (no_model, "has no run 5 model"),
                                (columns, "not the run 4 columns plus the 20 text columns")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                export.run5_plan(broken(change), without, runs.FinalRunTests.table.set_index("video_id")["channel_id"])
        owners = runs.FinalRunTests.table.set_index("video_id")["channel_id"]
        first = pd.read_parquet(self.run5_dir / "models/inputs_base_train.parquet").index[0]
        with self.assertRaisesRegex(ValueError, "training row has no channel"):
            export.run5_plan(self.run5_dir, without, owners.drop(first))

    def test_without_a_holdout_folder_there_is_no_holdout_file(self):
        folder = Path(self.folder.name) / "without_holdout"
        for path in self.run_dir.rglob("*"):
            if path.is_file() and "holdout" not in path.relative_to(self.run_dir).parts:
                (folder / path.relative_to(self.run_dir)).parent.mkdir(parents=True, exist_ok=True)
                (folder / path.relative_to(self.run_dir)).write_bytes(path.read_bytes())
        files = export.build(folder, self.obs, runs.CUTOFF, self.names)  # run5_text/holdout/ is still beside it
        self.assertNotIn("holdout.json", files)
        self.assertNotIn("holdout.json", json.loads(files["manifest.json"])["files"])
        self.assertEqual({n: b for n, b in files.items() if n != "manifest.json"},
                         {n: b for n, b in self.files.items() if n not in ("manifest.json", "holdout.json")})

    def test_changed_scores_stop_the_export(self):
        index = pd.read_csv(self.run_dir / "models/index.csv").query("strategy == 'similarity_weighted'")
        with self.assertRaisesRegex(ValueError, "do not reproduce"):
            export.scored(self.run_dir, self.rows.assign(score=1 - self.rows["score"]), index)


class CommittedFilesTests(unittest.TestCase):
    """The files in backend/services/component_1/artifacts/."""
    @classmethod
    def setUpClass(cls):
        cls.files = {p.relative_to(page.ARTIFACTS).as_posix(): p.read_bytes() for p in page.ARTIFACTS.rglob("*.json")}
        cls.results, cls.plan, cls.best = (json.loads(cls.files[f"{n}.json"]) for n in ("predictions", "plan", "opportunities"))

    def test_the_classes_give_the_documented_test_metrics(self):
        videos, saved = self.results["videos"], self.results["classification"]
        self.assertAlmostEqual(saved["threshold"], 0.432139, places=6)
        self.assertAlmostEqual(sum(v["predicted_above"] == v["above_baseline"] for v in videos) / len(videos), saved["accuracy"], places=6)

    def test_checksums_match_and_nothing_else_is_there(self):
        files = json.loads(self.files["manifest.json"])["files"]
        self.assertEqual(set(files), set(self.files) - {"manifest.json"})
        for name, expected in files.items():
            self.assertEqual(hashlib.sha256(self.files[name]).hexdigest(), expected, name)

    def test_only_the_planned_fields(self):
        for v in self.results["videos"]:
            self.assertEqual(set(v), VIDEO_FIELDS)
        for c in self.plan["channels"]:
            self.assertEqual(set(c), PLAN_FIELDS)
        self.assertEqual(set(self.results), {"freeze_id", "data_up_to", "summary", "classification", "confidence_check", "indicators",
                                             "importance", "track_record", "channels", "videos"})
        for c in self.best["channels"]:
            for row in c["inside"] + c["outside"]:
                self.assertEqual(set(row), OPPORTUNITY_FIELDS)
        self.assertEqual(len(self.best["channels"]), 8)
        self.assertEqual(len(self.plan["channels"]), 8)

    def test_no_other_organisation_and_no_secrets(self):
        boot = (ROOT / "research/component_1/sql/004_bootstrap_v0_3_0.sql").read_text(encoding="utf-8")
        roles = dict(re.findall(r"\('component_1_derana_vs_cm', '0\.3\.0', '(UC[\w-]{22})', '(\w+)'\)", boot))
        seeds = re.findall(r"\('(UC[\w-]{22})', '(\w+)', '((?:[^']|'')+)'\)", boot)
        others = {c for c, role in roles.items() if role != "owned"}
        names = {name.replace("''", "'").strip().lower() for c, _, name in seeds if c in others}
        self.assertEqual((len(others), len(names)), (23, 23))
        for name, content in self.files.items():
            text = content.decode("utf-8")
            self.assertFalse([c for c in others if c in text], name)
            self.assertFalse([n for n in names if n in text.lower()], name)
            self.assertNotRegex(text, r"(?i)maharaja|competitor|organi[sz]ation|postgres|password|supabase", name)
            if name not in ("holdout.json", "manifest.json"):  # the manifest names holdout.json; nothing else mentions it
                self.assertNotRegex(text, r"(?i)holdout", name)

    def test_the_holdout_file_is_aggregate_and_anonymized(self):
        """The documented results of 28 Dec 2026 (docs/component_1_model_data.md); no channel id, video or observation."""
        text = self.files["holdout.json"].decode("utf-8")
        got = json.loads(text)
        self.assertEqual(set(got) - {"run5"}, HOLDOUT_FIELDS)  # "run5" only once the holdout run 5 is exported
        self.assertNotRegex(text, r"UC[\w-]{22}")
        self.assertNotRegex(text, r"video_id|channel_id|observed_at|view_count|published_at")
        self.assertEqual([c["channel"] for c in got["channels"]], list(range(1, 13)))
        self.assertTrue(all(set(c) == HOLDOUT_CHANNEL_FIELDS for c in got["channels"]))
        self.assertEqual((got["channels_in_export"], got["channels_scored"], got["channels_in_metric"], got["videos"]), (15, 12, 8, 560))
        self.assertEqual([round(got["primary"][k], 3) for k in ("estimate", "low", "high")], [0.555, 0.48, 0.619])
        self.assertEqual([round(got["difference"][k], 3) for k in ("estimate", "low", "high")], [0.003, -0.072, 0.079])
        self.assertEqual(got["derana_test"], {"estimate": 0.702, "channels": 6})
        self.assertEqual([r["met"] for r in got["rules"]], [False, False])
        self.assertEqual(got["threshold"], round(self.results["classification"]["threshold"], 6))  # the same, not re-tuned

    def test_the_holdout_run_5_block_has_the_documented_results_and_no_neighbour(self):
        """The holdout run 5 of 29 Dec 2026 (docs/component_1_model_data.md), secondary; channels by number only."""
        got = json.loads(self.files["holdout.json"])
        if "run5" not in got:
            self.skipTest("the holdout run 5 is not exported yet")
        five = got["run5"]
        self.assertEqual(set(five), HOLDOUT_RUN5_FIELDS)
        self.assertEqual((five["pre_registered"], five["section"]), ("docs/component_1_run5_plan.md", "Holdout run 5 (secondary)"))
        self.assertIn("no longer unseen", five["warnings"]["holdout_seen_before"])
        self.assertIn("upload day", five["warnings"]["upload_day_text"])
        self.assertEqual((five["videos"], five["channels_in_metric"], five["resamples"], five["seed"]), (560, 8, 5000, 42))
        rounded = lambda r: [round(r[k], 3) for k in ("estimate", "low", "high")]
        self.assertEqual([(r["rule"], r["met"], rounded(r)) for r in five["rules"]], [
            ("generalizes_run5", True, [0.606, 0.523, 0.68]), ("similarity_helps_run5", False, [0.054, -0.021, 0.131]),
            ("text_helps", False, [0.051, -0.043, 0.145])])
        self.assertEqual([r["met"] for r in got["rules"]], [False, False])  # the original stays as it was
        self.assertEqual({k: round(v["roc_auc"], 3) for k, v in five["overall"].items()}, {"run5": 0.579, "run4": 0.641})
        self.assertEqual(five["overall"]["run4"]["mean_channel_roc_auc"], got["primary"]["estimate"])
        self.assertEqual(round(five["classes"]["threshold"], 6), 0.372174)
        self.assertEqual([round(five["classes"][k], 3) for k in ("predicted_positive_rate", "accuracy", "majority_accuracy")],
                         [0.752, 0.5, 0.52])
        self.assertEqual([c["channel"] for c in five["channels"]], [c["channel"] for c in got["channels"]])
        self.assertTrue(all(set(c) == HOLDOUT_RUN5_CHANNEL_FIELDS for c in five["channels"]))
        self.assertEqual([c["roc_auc_run4"] for c in five["channels"]], [c["roc_auc"] for c in got["channels"]])
        small = five["small_channel"]
        self.assertEqual((small["channel"], small["videos"], small["run4"], small["run5"]), (3, 12, 0.0, 0.5))
        self.assertEqual((round(small["contribution"], 4), round(small["gain"], 6)), (0.0625, 0.050686))
        self.assertEqual((small["others"]["channels"], round(small["others"]["run5"], 3), round(small["others"]["run4"], 3)), (7, 0.621, 0.635))
        self.assertIs(small["pre_registered"], False)
        neighbours = {c["neighbour"] for c in got["channels"]}
        text = json.dumps(five)
        self.assertFalse([n for n in neighbours if n in text])
        self.assertNotIn("\"neighbour\"", text)

    def test_the_run_5_plan_part_has_its_columns_threshold_and_a_model_per_offered_channel(self):
        if "run5" not in self.plan:
            self.skipTest("the run 5 models are not exported yet")
        part = self.plan["run5"]
        run4 = self.plan["columns"]
        self.assertEqual([c for c in part["columns"] if c in run4], run4)  # the run 4 columns, same relative order
        self.assertEqual(sorted(c for c in part["columns"] if c not in run4), sorted(export.TEXT_LABELS))  # plus the 20
        self.assertEqual(len(part["columns"]), len(run4) + len(export.TEXT_LABELS))
        saved = ROOT / "research/component_1/results/modeling" / json.loads(self.files["manifest.json"])["freeze_id"] \
            / "run5_text/models/inputs_base_train.parquet"
        if saved.is_file():  # column names only; the order the run 5 models were trained on
            self.assertEqual(part["columns"], list(pd.read_parquet(saved).columns))
        self.assertEqual(round(part["threshold"], 6), 0.372174)
        self.assertEqual(part["models"], {c["channel_id"]: f"run5_models/{c['channel_id']}.json" for c in self.plan["channels"]})
        self.assertEqual({n for n in self.files if n.startswith("run5_models/")}, set(part["models"].values()))
        self.assertEqual(list(part["typical"]), [c["channel_id"] for c in self.plan["channels"]])
        for medians in part["typical"].values():
            self.assertEqual(list(medians), list(export.TEXT_LABELS))
            self.assertTrue(all(v is None or isinstance(v, (int, float)) for v in medians.values()))  # numbers only
            self.assertEqual(medians["text_missing"], 0)
        bands = part["track_record"]
        self.assertEqual([(b["low"], b["high"]) for b in bands], [(b["low"], b["high"]) for b in self.results["track_record"]])
        self.assertEqual(sum(b["videos"] for b in bands), sum(b["videos"] for b in self.results["track_record"]))  # 634
        self.assertIn("reused test week", part["track_record_note"])

    def test_the_run_5_file_gives_the_documented_results_beside_run_4(self):
        """The run 5 results of 29 Dec 2026 (docs/component_1_model_data.md), on the reused test week."""
        if "run5.json" not in self.files:
            self.skipTest("run5.json is not exported yet")
        text = self.files["run5.json"].decode("utf-8")
        got = json.loads(text)
        self.assertEqual(set(got), RUN5_FIELDS)
        self.assertNotRegex(text, r"UC[\w-]{22}")
        self.assertNotRegex(text, r"\"(title|description|tags|video_id|channel_id|published_at)\"\s*:")  # keys, not SHAP labels
        primary = got["primary"]
        self.assertEqual([round(primary[k], 3) for k in ("run5", "run4", "difference", "low", "high")],
                         [0.782, 0.702, 0.081, 0.007, 0.159])
        run4_test_videos = sum(b["videos"] for b in self.results["track_record"])
        self.assertEqual((primary["met"], primary["channels"], primary["videos"], got["test_videos"]),
                         (True, 6, run4_test_videos, run4_test_videos))  # the same test week as run 4
        self.assertAlmostEqual(primary["run4"], next(s["test"] for s in self.results["summary"]["strategies"]
                                                     if s["strategy"] == "similarity_weighted"), places=4)
        self.assertEqual(round(got["shap"]["text_share"], 3), 0.462)
        self.assertEqual({c["against"]: [round(c[k], 3) for k in ("difference", "low", "high")] for c in got["comparisons"]},
                         {"traditional_pooled": [0.025, -0.069, 0.106], "channel_only": [0.114, 0.032, 0.2]})
        self.assertTrue(got["warnings"]["test_week_reused"] and got["warnings"]["upload_day_text"])
        self.assertEqual(got["text_features"], 20)


if __name__ == "__main__":
    unittest.main()
