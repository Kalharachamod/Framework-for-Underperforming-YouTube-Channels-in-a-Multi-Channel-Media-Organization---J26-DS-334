"""The secondary top-quartile check, on synthetic data only. No DB, network or results files."""
import importlib.util
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "c1_top_quartile", Path(__file__).resolve().parents[2] / "research/component_1/modeling/top_quartile.py")
top = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(top)


class TopQuartileTests(unittest.TestCase):
    def test_overall_and_mean_per_channel(self):
        n = 10  # both channels count; "few" has too few videos for the mean
        channel = ["good"] * n + ["bad"] * n + ["few"] * 3
        scores = pd.DataFrame({"video_id": [f"v{i}" for i in range(len(channel))], "channel_id": channel,
                               "score": [*np.linspace(0, 1, n), *np.linspace(1, 0, n), 0.1, 0.2, 0.3]})
        label = [i >= 8 for i in range(n)] * 2 + [False, False, True]  # good: ranked perfectly, bad: exactly wrong
        table = pd.DataFrame({"video_id": scores["video_id"], top.OUTCOME: pd.array(label, dtype="boolean")})
        got = top.measure("validation", scores, table.sample(frac=1, random_state=0))
        self.assertEqual((got["videos"], got["top_quartile"], got["channels"]), (23, 5, 2))
        self.assertAlmostEqual(got["mean_channel_roc_auc"], 0.5)
        y, s = np.array(label), scores["score"].to_numpy()
        pairs = [(a > b) + 0.5 * (a == b) for a in s[y] for b in s[~y]]
        self.assertAlmostEqual(got["roc_auc"], np.mean(pairs))


if __name__ == "__main__":
    unittest.main()
