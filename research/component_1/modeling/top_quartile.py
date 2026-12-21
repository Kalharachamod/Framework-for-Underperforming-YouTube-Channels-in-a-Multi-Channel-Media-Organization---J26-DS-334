"""Secondary outcome: how well the existing similarity_weighted score ranks top-quartile videos.

A video is in the top quartile if its 7-day views are above the 75th percentile of its
channel's earlier videos. There is no model for this: the score was trained for "above
baseline". Nothing is trained, tuned or scored here. Reads the validation scores saved by
classification.py and the test scores saved by run 4, and writes
run4_final/top_quartile_metrics.csv (git-ignored). It runs once: it stops if that file exists.

The two measures were fixed in docs/component_1_model_data.md before this was run.

Usage (after classification.py; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/top_quartile.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd

_spec = importlib.util.spec_from_file_location("c1_confidence", Path(__file__).with_name("confidence.py"))
confidence = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(confidence)
dataset, split, evaluate = confidence.dataset, confidence.split, confidence.evaluate

OUTCOME = f"top_quartile_{dataset.HORIZON}"


def measure(period: str, scores: pd.DataFrame, table: pd.DataFrame) -> dict[str, object]:
    """Overall and mean per-channel ROC-AUC of the score for the top-quartile label."""
    rows = scores[["video_id", "channel_id", "score"]].copy()
    rows[OUTCOME] = table.set_index("video_id").loc[rows["video_id"], OUTCOME].astype("int64").to_numpy()
    overall, channels = evaluate.ranking_metrics(rows[OUTCOME].to_numpy(), rows["score"].to_numpy()), evaluate.channel_metrics(rows, OUTCOME)
    return {"period": period, "videos": overall["n"], "top_quartile": overall["positives"], "rate": overall["positive_rate"],
            "roc_auc": overall["roc_auc"], "mean_channel_roc_auc": evaluate.mean_channel_auc(rows, OUTCOME),
            "channels": int(channels["counted"].sum())}


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    run_dir, start = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / confidence.RUN_NAME, split.FREEZE_SPLIT.test_start
    target = run_dir / "top_quartile_metrics.csv"
    if target.exists():
        raise SystemExit(f"{target.name} exists: the test scores are read once for this outcome")
    validation = pd.read_csv(run_dir / "validation_scores.csv").query("strategy == @confidence.STRATEGY")
    test = pd.read_csv(run_dir / "test_predictions.csv").query("algorithm == 'xgboost' and strategy == @confidence.STRATEGY")
    early, _ = dataset.build_dataset(obs[obs["observed_at"] < start], start)
    full, _ = dataset.build_dataset(obs, dataset.freeze.manifest_cutoff(manifest))
    out = pd.DataFrame([measure("validation", validation, early), measure("test", test, full)])
    out.to_csv(target, index=False)
    print(evaluate.markdown(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
