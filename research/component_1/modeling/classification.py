"""Accuracy, balanced accuracy, precision, recall and F1 of the final XGBoost models on the test period.

A class needs a score threshold, and the final run chose none. The threshold of each
strategy is the one with the highest F1 on the validation period (evaluate.choose_threshold),
one for all channels. The validation scores come from the same strategy with the same
final settings, trained as in run 3 on the videos published before 7 Nov 2026: the
saved final models were themselves trained on the validation period. Every observation
from the test start on is dropped before that.

The test scores are those saved by run 4 (test_predictions.csv); nothing is scored
again and nothing is chosen on the test period. The baseline always predicts "not
above baseline", the majority class; its precision is undefined.

Writes run4_final/classification_metrics.csv and run4_final/validation_scores.csv (git-ignored).
The second holds the validation scores, so confidence.py and top_quartile.py need no refit.

Usage (packages: research/component_1/requirements-modeling.txt; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/classification.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

_spec = importlib.util.spec_from_file_location("c1_final_run", Path(__file__).with_name("final.py"))
final = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(final)
tuning, dataset, split, evaluate = final.tuning, final.dataset, final.split, final.evaluate

LABEL, MAIN = final.LABEL, final.MAIN
BASELINE = "majority_class"
COLUMNS = ["accuracy", "balanced_accuracy", "precision", "recall", "f1", "predicted_positive_rate", "positive_rate", "n"]


def validation_scores(obs: pd.DataFrame, periods, chosen: pd.DataFrame, algorithm, name: str = MAIN) -> pd.DataFrame:
    """Scores of the validation period (the last tuning fold) for every strategy with its final settings."""
    known = obs[obs["observed_at"] < periods.test_start]
    table, _ = dataset.build_dataset(known, periods.test_start)
    ages = dataset.labels.views_at_age(known, periods.test_start)
    data = tuning.prepare(known, table, ages, split.rolling_folds(periods)[-1])
    return pd.concat([tuning.score(s, tuning.settings(algorithm.grid, s)[chosen.at[(name, s), "setting"]], data,
                                   algorithm.fit_for).assign(strategy=s) for s in tuning.COLUMNS], ignore_index=True)


def metrics(validation: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    """One row per strategy, with the threshold from the validation rows, and the majority-class baseline."""
    rows = []
    for strategy in tuning.COLUMNS:
        own, held = (part[part["strategy"] == strategy] for part in (validation, test))
        y, score = own[LABEL].to_numpy(), own["score"].to_numpy()
        threshold = evaluate.choose_threshold(y, score)
        rows.append({"strategy": strategy, "threshold": threshold,
                     "validation_f1": evaluate.compute_metrics(y, score, threshold)["f1"],
                     **evaluate.compute_metrics(held[LABEL].to_numpy(), held["score"].to_numpy(), threshold)})
    y = test.drop_duplicates("video_id")[LABEL].to_numpy()
    rows.append({"strategy": BASELINE, **evaluate.compute_metrics(y, np.zeros(len(y)), np.inf)})
    return pd.DataFrame(rows)[["strategy", "threshold", "validation_f1", *COLUMNS]]


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    folder = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"]
    models = {MAIN: final.MODELS[MAIN]}
    chosen = final.load_settings(folder / tuning.RUN_NAME / "settings.json", manifest, models)
    validation = validation_scores(obs, split.FREEZE_SPLIT, chosen, models[MAIN])
    test = pd.read_csv(folder / final.RUN_NAME / "test_predictions.csv").query("algorithm == @MAIN")
    out = metrics(validation, test)
    out.to_csv(folder / final.RUN_NAME / "classification_metrics.csv", index=False)
    validation.to_csv(folder / final.RUN_NAME / "validation_scores.csv", index=False)
    print(evaluate.markdown(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
