"""Parity: "How to improve this plan" (backend) gives the suggestions of Refinement 1 (counterfactuals.py).

Uses the committed artifacts: the 8 saved models offered in "Plan a video" and their exported grids. No DB,
network, freeze or results files. Each plan is searched twice, by predictions.improvement() and by
counterfactuals.evaluate_video() (method usual_range), from the same model inputs.
"""
import importlib.util
import json
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("c1_counterfactuals_parity", ROOT / "research/component_1/modeling/counterfactuals.py")
cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cf)
page = cf.page  # backend/services/component_1/predictions.py
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None


def research_channel(c):
    """The channel of counterfactuals.py, built from its plan.json entry."""
    usual = {k: c[k] for k in ("usual_length", "videos_per_hour", "longest_usual_gap_days")}
    low, high = c["usual_length"]
    grid = cf.Grid(np.asarray(c["suggestion_grid"]["lengths"], dtype="float64"), cf.HOURS, cf.WEEKDAYS,
                   np.asarray(c["suggestion_grid"]["gaps"], dtype="float64"))
    return cf.Channel(c["channel_id"], c["training_videos"], usual, grid, float(np.log10(1 + high) - np.log10(1 + low)),
                      float(np.log10(1 + 24 * c["longest_usual_gap_days"])))


def plans_for(c):
    """A few plans per channel: its typical video, a short one at 03:00, a long one in the evening, a long wait."""
    low, high = c["usual_length"]
    return [(c["typical_length"], c["typical_hour"], 0, c["typical_gap_days"]), (low, 3, 6, c["typical_gap_days"]),
            (high, 20, 4, c["typical_gap_days"]), (c["typical_length"], c["typical_hour"], 2, 2 * c["longest_usual_gap_days"])]


@unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
class ParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = page.ARTIFACTS
        cls.plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        cls.threshold = json.loads((folder / "predictions.json").read_text(encoding="utf-8"))["classification"]["threshold"]
        cls.models = {c["channel_id"]: page.load_model(folder / c["model"]) for c in cls.plan["channels"]}

    def test_the_threshold_is_that_of_refinement_1(self):
        self.assertAlmostEqual(self.threshold, 0.432139, places=6)

    def test_the_exported_grid_is_inside_the_usual_range(self):
        for c in self.plan["channels"]:
            lengths, gaps = c["suggestion_grid"]["lengths"], c["suggestion_grid"]["gaps"]
            self.assertTrue(len(lengths) <= 19 and len(gaps) <= 11, c["channel_name"])
            self.assertTrue(all(c["usual_length"][0] <= v <= c["usual_length"][1] for v in lengths), c["channel_name"])
            self.assertEqual(max(gaps), c["longest_usual_gap_days"], c["channel_name"])

    def test_the_backend_gives_the_suggestions_of_counterfactuals_py(self):
        columns, seen = self.plan["columns"], {}
        for c in self.plan["channels"]:
            model, channel = self.models[c["channel_id"]], research_channel(c)
            category = c["categories"][0]["category_id"]
            for length, hour, weekday, gap in plans_for(c):
                with self.subTest(channel=c["channel_name"], length=length, hour=hour, weekday=weekday, gap=gap):
                    row = page.plan_row(columns, c, length, category, weekday, hour, gap)
                    start = page.score(model, columns, [[row[n] for n in columns]])[0][0]
                    backend = page.improvement(model, columns, c, row, start, self.threshold)
                    research = cf.evaluate_video(cf.predictor(model, columns), columns, np.array([row[n] for n in columns]),
                                                 channel, channel.grid, self.threshold)
                    self.assertAlmostEqual(research["probability"], start, places=6)
                    seen[backend["status"]] = seen.get(backend["status"], 0) + 1
                    if research["probability"] >= self.threshold:  # not in Refinement 1; an outside plan is a dashboard addition
                        outside = page.outside_usual(c, length, hour, gap)
                        self.assertIn(backend["status"], ("outside_suggestions", "outside_none_reach") if outside else ("already_above",))
                        continue
                    usual = research["methods"]["usual_range"]
                    expected = {cf.SUGGESTION: "suggestions", cf.NOT_REACHED: "none_reach", cf.NO_PLAN: "none_reach"}
                    self.assertEqual(backend["status"], expected[usual["status"]])
                    if np.isnan(usual["best_probability"]):
                        self.assertIsNone(backend["best_probability"])
                    else:
                        self.assertAlmostEqual(backend["best_probability"], usual["best_probability"], places=4)
                    got = [(s["duration_seconds"], s["publish_hour"], s["publish_weekday"], s["days_since_previous_upload"],
                            "+".join(x["feature"] for x in s["changes"])) for s in backend["suggestions"]]
                    want = [(int(s["duration_seconds"]), int(s["publish_hour"]), int(s["publish_weekday"]),
                             s["days_since_previous_upload"], s["changed"]) for s in usual["suggestions"]]
                    self.assertEqual(got, want)
                    for b, r in zip(backend["suggestions"], usual["suggestions"]):
                        self.assertAlmostEqual(b["probability"], r["probability"], places=4)
                        self.assertEqual(b["confidence"], r["confidence"])
        self.assertGreater(seen.get("suggestions", 0), 5, seen)  # the comparison is not empty

    def test_fewer_than_twenty_training_videos_get_no_suggestion_in_both(self):
        c = {**self.plan["channels"][0], "training_videos": 19}
        columns, model = self.plan["columns"], self.models[c["channel_id"]]
        row = page.plan_row(columns, c, c["typical_length"], c["categories"][0]["category_id"], 0, c["typical_hour"],
                            c["typical_gap_days"])
        self.assertEqual(page.improvement(model, columns, c, row, 0.0, self.threshold)["status"], "not_enough_history")
        research = cf.evaluate_video(cf.predictor(model, columns), columns, np.array([row[n] for n in columns]),
                                     research_channel(c), research_channel(c).grid, 1.0)  # 1.0: always below
        self.assertEqual(research["methods"]["usual_range"]["status"], cf.NO_PLAN)


if __name__ == "__main__":
    unittest.main()
