"""Metrics for the Component 1 models. This module scores whatever rows it is given; it reads no data.

Every design choice uses the validation period only (tuning.py). The test period was
scored in run 1 (commit ba60cae, exploratory) and is scored once more by final.py.

Primary metric: PRIMARY, the mean per-channel ROC-AUC. Fixed on 14 Dec 2026, after
the run 2 validation results and before the final run, because the research question
is channel-specific: each video is compared with its own channel's baseline. Overall
ROC-AUC and PR-AUC are secondary.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score, f1_score, precision_score,
                             recall_score, roc_auc_score)

PRIMARY = "mean_channel_roc_auc"
MIN_CHANNEL_ROWS = 10
REPLICATES = 5000
SEED = 42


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
    """ranking_metrics plus the metrics of predicting positive if score >= threshold. Precision, recall and F1 are
    those of the positive class; f1_all_positive predicts every video positive."""
    out = ranking_metrics(y, score)
    predicted, rate = score >= threshold, out["positive_rate"]
    return {**out, "predicted_positive_rate": float(predicted.mean()), "accuracy": float(accuracy_score(y, predicted)),
            "precision": float(precision_score(y, predicted)) if predicted.any() else np.nan,
            "recall": float(recall_score(y, predicted)) if rate > 0 else np.nan,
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


def bootstrap_difference(y: np.ndarray, channels: np.ndarray, first: np.ndarray, second: np.ndarray,
                         replicates: int = REPLICATES) -> dict[str, float]:
    """Mean per-channel ROC-AUC of first minus second, with a paired 95% percentile interval.

    Videos are resampled with replacement within each counted channel, the same videos for both scores. A
    resampled channel with one class is left out of that replicate, for both. The channels and the trained
    models stay fixed, so the interval does not cover other channels or other training data."""
    rng, parts, point = np.random.default_rng(SEED), [], []
    for channel in np.unique(channels):
        own = channels == channel
        target, n = y[own], int(own.sum())
        if n < MIN_CHANNEL_ROWS or not 0 < target.sum() < n:
            continue
        rows = np.vstack([np.arange(n), rng.integers(0, n, (replicates, n))])  # row 0: the videos themselves
        positive = target[rows]
        count = positive.sum(axis=1)
        pairs = (count * (n - count)).astype("float64")
        pairs[pairs == 0] = np.nan
        auc = [((rankdata(score[own][rows], axis=1) * positive).sum(axis=1) - count * (count + 1) / 2) / pairs
               for score in (first, second)]
        point.append(auc[0][0] - auc[1][0])
        parts.append((auc[0] - auc[1])[1:])
    low, high = np.nanpercentile(np.nanmean(parts, axis=0), [2.5, 97.5])
    return {"difference": float(np.mean(point)), "low": float(low), "high": float(high), "channels": len(parts)}


def markdown(df: pd.DataFrame) -> str:
    def cell(value: Any) -> str:
        if isinstance(value, float):
            return "n/a" if np.isnan(value) else f"{value:.3f}"
        return str(value).replace("|", "\\|")  # a channel name contains a pipe
    lines = ["| " + " | ".join(map(cell, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)
