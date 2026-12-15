"""The confidence rule and the calibration table, on synthetic data only. No DB, network or results files."""
import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("c1_confidence", ROOT / "research/component_1/modeling/confidence.py")
confidence = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(confidence)
page, LABEL = confidence.page, confidence.LABEL
USUAL = {"usual_length": [30, 600], "videos_per_hour": [0] * 17 + [4, 5, 60] + [0] * 4, "longest_usual_gap_days": 2.0}


def train(channel, n, hour=18):
    return pd.DataFrame({"channel_id": channel, "duration_seconds": np.linspace(30, 600, n), "publish_hour": hour,
                         "days_since_previous_upload": np.linspace(0.1, 2, n)})


class RuleTests(unittest.TestCase):
    def test_level_by_training_videos_and_usual_range(self):
        got = {(n, inside): page.confidence(n, inside) for n in (0, 19, 20, 99, 100, 5000) for inside in (True, False)}
        self.assertEqual({k: v for k, v in got.items() if v != "Low"},
                         {(20, True): "Medium", (99, True): "Medium", (100, True): "High", (5000, True): "High"})

    def test_usual_range_edges(self):
        self.assertEqual(page.outside_usual(USUAL, 30, 18, 2.0), [])
        self.assertEqual(page.outside_usual(USUAL, 600, 19, 0.0), [])
        self.assertEqual(page.outside_usual(USUAL, 29, 18, 0.1), ["length"])
        self.assertEqual(page.outside_usual(USUAL, 601, 17, 2.01), ["length", "hour", "gap"])  # 4 videos at 17:00

    def test_unknown_length_is_outside_and_unknown_gap_is_not_counted(self):
        self.assertEqual(page.outside_usual(USUAL, float("nan"), 18, float("nan")), ["length"])

    def test_one_level_per_video_from_its_own_channel(self):
        videos = pd.DataFrame([("big", 300, 18, 1.0), ("big", 300, 3, 1.0), ("middle", 300, 18, 1.0), ("middle", 5000, 18, 1.0),
                               ("small", 300, 18, 1.0), ("new", 300, 18, np.nan)],
                              columns=["channel_id", "duration_seconds", "publish_hour", "days_since_previous_upload"])
        known = pd.concat([train("big", 100), train("middle", 99), train("small", 19)], ignore_index=True)
        self.assertEqual(list(confidence.levels(videos, known)), ["High", "Low", "Medium", "Low", "Low", "Low"])


class TableTests(unittest.TestCase):
    ROWS = pd.DataFrame({"score": [0.1, 0.5, 0.55, 0.9, 1.0], LABEL: [0, 1, 0, 1, 0]})

    def test_accuracy_by_level(self):
        level = pd.Series(["High", "High", "Low", "Low", "Low"])
        got = confidence.by_level(self.ROWS, level, 0.5).set_index("level")
        self.assertEqual(list(got.index), ["High", "Medium", "Low"])
        self.assertEqual(got["videos"].tolist(), [2, 0, 3])
        self.assertEqual(got["correct"].tolist(), [2, 0, 1])
        self.assertAlmostEqual(got.at["Low", "accuracy"], 1 / 3)
        self.assertTrue(np.isnan(got.at["Medium", "accuracy"]))

    def test_calibration_by_hand(self):
        got = confidence.calibration(self.ROWS)
        self.assertEqual(got["videos"].tolist(), [1, 0, 2, 0, 2])  # a chance of exactly 1 is in the last range
        self.assertAlmostEqual(got.at[2, "mean_predicted"], 0.525)
        self.assertAlmostEqual(got.at[2, "really_above"], 0.5)
        self.assertAlmostEqual(got.at[4, "difference"], 0.45)


if __name__ == "__main__":
    unittest.main()
