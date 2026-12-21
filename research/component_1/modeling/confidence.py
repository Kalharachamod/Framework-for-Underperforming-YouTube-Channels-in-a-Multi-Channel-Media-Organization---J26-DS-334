"""The confidence levels and the calibration of the probabilities, checked on the validation period only.

The rule itself is confidence() and outside_usual() in backend/services/component_1/predictions.py,
so the dashboard and this check use the same code. Documented in docs/component_1_model_data.md.

Reads the validation scores saved by classification.py: similarity_weighted with the final
settings, trained on the videos published before 7 Nov 2026. A channel's usual range and its
number of training videos come from those same training videos. Every observation from the
test start on is dropped first; no test video is read and nothing is trained.

Writes run4_final/confidence_validation.csv and run4_final/calibration_validation.csv (git-ignored).

Usage (after classification.py; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/confidence.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_here = Path(__file__).parent
dataset, split = _load("c1_dataset", _here / "dataset.py"), _load("c1_split", _here / "split.py")
evaluate = _load("c1_evaluate", _here / "evaluate.py")
page = _load("c1_predictions", dataset.freeze.ROOT / "backend/services/component_1/predictions.py")

LABEL, STRATEGY, RUN_NAME = dataset.LABEL, "similarity_weighted", "run4_final"
LEVELS = ("High", "Medium", "Low")
EDGES = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)


def usual_range(own: pd.DataFrame) -> dict[str, Any]:
    """What one channel's training videos usually look like; the fields outside_usual() needs."""
    low, high = own["duration_seconds"].quantile([0.05, 0.95])
    hours = own["publish_hour"].astype(int).value_counts()
    return {"usual_length": [int(low), int(np.ceil(high))], "videos_per_hour": [int(hours.get(h, 0)) for h in range(24)],
            "longest_usual_gap_days": round(float(own["days_since_previous_upload"].quantile(0.95)), 6)}


def levels(videos: pd.DataFrame, train: pd.DataFrame) -> pd.Series:
    """The confidence level of each video, from the training videos of its channel."""
    by_channel = dict(list(train.groupby("channel_id")))
    out = []
    for v in videos.itertuples():
        own = by_channel.get(v.channel_id, train.iloc[:0])
        inside = len(own) >= page.MIN_MEDIUM and not page.outside_usual(  # below that the level is Low anyway
            usual_range(own), v.duration_seconds, v.publish_hour, v.days_since_previous_upload)
        out.append(page.confidence(len(own), inside))
    return pd.Series(out, index=videos.index, dtype="object")


def by_level(rows: pd.DataFrame, level: pd.Series, threshold: float) -> pd.DataFrame:
    """Accuracy of the predicted class per level."""
    correct = (rows["score"] >= threshold) == (rows[LABEL] == 1)
    out = [{"level": name, "videos": int((level == name).sum()), "correct": int(correct[level == name].sum()),
            "accuracy": float(correct[level == name].mean()) if (level == name).any() else np.nan,
            "above_baseline_rate": float(rows.loc[level == name, LABEL].mean()) if (level == name).any() else np.nan}
           for name in LEVELS]
    return pd.DataFrame(out)


def calibration(rows: pd.DataFrame) -> pd.DataFrame:
    """Mean predicted chance against the share really above baseline, per range of the predicted chance."""
    band = np.clip(np.digitize(rows["score"], EDGES) - 1, 0, len(EDGES) - 2)
    out = []
    for i in range(len(EDGES) - 1):
        own = rows[band == i]
        predicted, actual = (own["score"].mean(), own[LABEL].mean()) if len(own) else (np.nan, np.nan)
        out.append({"low": EDGES[i], "high": EDGES[i + 1], "videos": len(own), "mean_predicted": predicted,
                    "really_above": actual, "difference": predicted - actual})
    return pd.DataFrame(out)


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    run_dir, periods = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / RUN_NAME, split.FREEZE_SPLIT
    rows = pd.read_csv(run_dir / "validation_scores.csv").query("strategy == @STRATEGY").reset_index(drop=True)
    threshold = pd.read_csv(run_dir / "classification_metrics.csv").set_index("strategy").at[STRATEGY, "threshold"]
    if not np.isclose(evaluate.choose_threshold(rows[LABEL].to_numpy(), rows["score"].to_numpy()), threshold, atol=1e-9):
        raise SystemExit("the saved validation scores do not give the saved threshold")
    table, _ = dataset.build_dataset(obs[obs["observed_at"] < periods.test_start], periods.test_start)
    train = dataset.labelled(table)
    train = train[train["published_at"] < split.rolling_folds(periods)[-1].train_end]
    level = levels(table.set_index("video_id").loc[rows["video_id"]].reset_index(), train)
    for name, out in (("confidence", by_level(rows, level, threshold)), ("calibration", calibration(rows))):
        out.to_csv(run_dir / f"{name}_validation.csv", index=False)
        print(evaluate.markdown(out), end="\n\n")
    print(f"threshold {threshold:.6f}, {len(rows)} validation videos, ROC-AUC "
          f"{evaluate.ranking_metrics(rows[LABEL].to_numpy(), rows['score'].to_numpy())['roc_auc']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
