"""Metrics for the Component 1 models. This module scores whatever rows it is given; it reads no data.

The test period was scored once, in run 1 (commit ba60cae, exploratory). Until the
final run every design choice uses the validation period only (tuning.py), and no
code here or there scores the test period.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, balanced_accuracy_score, f1_score, roc_auc_score

MIN_CHANNEL_ROWS = 10


def choose_threshold(y: np.ndarray, score: np.ndarray) -> float:
    """The score cut with the highest F1 (predict positive if score >= cut); ties take the cut nearest 0.5."""
    cuts = np.unique(score)
    f1 = np.array([f1_score(y, score >= c, zero_division=0) for c in cuts])
    best = cuts[f1 >= f1.max() - 1e-12]
    return float(best[np.argmin(np.abs(best - 0.5))])


def ranking_metrics(y: np.ndarray, score: np.ndarray) -> dict[str, Any]:
    """ROC-AUC needs both classes and PR-AUC a positive, else NaN. Random scores give PR-AUC = positive_rate."""
    positives, n = int(y.sum()), len(y)
    return {"n": n, "positives": positives, "positive_rate": positives / n,
            "roc_auc": float(roc_auc_score(y, score)) if 0 < positives < n else np.nan,
            "pr_auc": float(average_precision_score(y, score)) if positives else np.nan}


def compute_metrics(y: np.ndarray, score: np.ndarray, threshold: float) -> dict[str, Any]:
    """ranking_metrics plus F1 and balanced accuracy at a threshold; f1_all_positive predicts every video positive."""
    out = ranking_metrics(y, score)
    predicted, rate = score >= threshold, out["positive_rate"]
    return {**out, "predicted_positive_rate": float(predicted.mean()),
            "f1": float(f1_score(y, predicted, zero_division=0)) if rate > 0 else np.nan,
            "balanced_accuracy": float(balanced_accuracy_score(y, predicted)) if 0 < rate < 1 else np.nan,
            "f1_all_positive": 2 * rate / (1 + rate) if rate > 0 else np.nan}


def channel_metrics(rows: pd.DataFrame, label: str) -> pd.DataFrame:
    """ranking_metrics per channel; counted marks channels with at least 10 rows and both classes."""
    out = pd.DataFrame([{"group": c, **ranking_metrics(g[label].to_numpy(), g["score"].to_numpy())}
                        for c, g in rows.groupby("channel_id", sort=True)])
    out["counted"] = (out["n"] >= MIN_CHANNEL_ROWS) & out["roc_auc"].notna()
    return out


def mean_channel_auc(rows: pd.DataFrame, label: str) -> float:
    """Unweighted mean ROC-AUC over the counted channels."""
    per_channel = channel_metrics(rows, label)
    return float(per_channel.loc[per_channel["counted"], "roc_auc"].mean())


def markdown(df: pd.DataFrame) -> str:
    def cell(value: Any) -> str:
        if isinstance(value, float):
            return "n/a" if np.isnan(value) else f"{value:.3f}"
        return str(value).replace("|", "\\|")  # a channel name contains a pipe
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)
