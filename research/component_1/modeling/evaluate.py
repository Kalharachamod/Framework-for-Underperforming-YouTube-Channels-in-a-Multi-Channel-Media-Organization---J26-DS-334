"""Compare the three learning strategies on the frozen training data.

Reads only the verified freeze (freeze.load_frozen(); no database, no .env) and
writes to research/component_1/results/modeling/<freeze_id>/ (git-ignored):
dataset.parquet, dataset_summary.json, predictions.csv, metrics.csv,
metrics.json and summary.md. A rerun replaces these files.

Models are trained on the training period. One F1-maximizing threshold per
strategy is chosen on the validation period only. The test period is scored once
and its labels are used only to compute the metrics.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/evaluate.py
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, balanced_accuracy_score, f1_score, roc_auc_score


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"c1_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dataset = _load("dataset")
split = _load("split")
strategies = _load("strategies")

METRICS = ("roc_auc", "pr_auc", "f1", "balanced_accuracy")
BANDS = ("small", "medium", "large")


def choose_threshold(y: np.ndarray, score: np.ndarray) -> float:
    """The score cut with the highest F1 (predict positive if score >= cut); ties take the cut nearest 0.5."""
    cuts = np.unique(score)
    f1 = np.array([f1_score(y, score >= c, zero_division=0) for c in cuts])
    best = cuts[f1 >= f1.max() - 1e-12]
    return float(best[np.argmin(np.abs(best - 0.5))])


def compute_metrics(y: np.ndarray, score: np.ndarray, threshold: float) -> dict[str, Any]:
    """Metrics of one group; ROC-AUC and balanced accuracy need both classes, PR-AUC and F1 a positive.
    References: PR-AUC of random scores is positive_rate; f1_all_positive predicts every video positive."""
    positives, n = int(y.sum()), len(y)
    both = 0 < positives < n
    predicted = score >= threshold
    rate = positives / n
    return {
        "n": n, "positives": positives, "positive_rate": rate, "predicted_positive_rate": float(predicted.mean()),
        "roc_auc": float(roc_auc_score(y, score)) if both else np.nan,
        "pr_auc": float(average_precision_score(y, score)) if positives else np.nan,
        "f1": float(f1_score(y, predicted, zero_division=0)) if positives else np.nan,
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)) if both else np.nan,
        "f1_all_positive": 2 * rate / (1 + rate) if positives else np.nan,
    }


def run(obs: pd.DataFrame, cutoff: datetime, fit=None) -> dict[str, Any]:
    """Dataset, split, similarity, predictions, thresholds and test metrics."""
    fit = fit or strategies.fit_lightgbm
    horizon, label = dataset.HORIZON, dataset.LABEL
    table, report = dataset.build_dataset(obs, cutoff)
    rows = dataset.labelled(table)
    periods = split.choose_split(rows["published_at"], horizon)
    rows["part"] = periods.assign(rows["published_at"])

    train = rows[rows["part"] == "train"]
    profiles = strategies.channel_profiles(obs, periods.train_end)
    similarity = strategies.similarity_matrix(profiles)
    neighbours = strategies.nearest_channels(similarity, sorted(train["channel_id"].unique()))
    ages = dataset.labels.views_at_age(obs, cutoff)
    rows[strategies.B_STAR] = strategies.shrinkage_baseline(
        rows, ages, neighbours, dataset.labels.prior_baselines, horizon)

    train = rows[rows["part"] == "train"]
    held = rows[rows["part"].isin(["validation", "test"])]
    predictions = strategies.run_strategies(
        train, label, held.drop(columns=list(dataset.OUTCOME_COLUMNS)), dataset.FEATURE_COLUMNS, neighbours, fit)
    predictions = predictions.merge(held[["video_id", "part", "published_at", "size_band", label]], on="video_id")

    thresholds = {}
    for name in strategies.STRATEGIES:
        validation = predictions[(predictions["strategy"] == name) & (predictions["part"] == "validation")]
        thresholds[name] = choose_threshold(validation[label].to_numpy(), validation["score"].to_numpy())
    predictions["predicted"] = (predictions["score"] >= predictions["strategy"].map(thresholds)).astype("int64")
    return {"table": table, "report": report, "rows": rows, "split": periods, "similarity": similarity,
            "neighbours": neighbours, "predictions": predictions, "thresholds": thresholds,
            "metrics": test_metrics(predictions, label, thresholds)}


def test_metrics(predictions: pd.DataFrame, label: str, thresholds: dict[str, float]) -> pd.DataFrame:
    """Test-period metrics per strategy: overall, per size band and per channel."""
    test = predictions[predictions["part"] == "test"]
    out = []
    for name in strategies.STRATEGIES:
        own = test[test["strategy"] == name]
        groups = [("overall", "all", own)]
        groups += [("size_band", b, own[own["size_band"] == b]) for b in BANDS]
        groups += [("channel", c, g) for c, g in own.groupby("channel_id", sort=True)]
        for scope, group, g in groups:
            if len(g):
                out.append({"strategy": name, "scope": scope, "group": group,
                            **compute_metrics(g[label].to_numpy(), g["score"].to_numpy(), thresholds[name]),
                            "source": "+".join(sorted(g["source"].unique()))})
    return pd.DataFrame(out)


# Output -----------------------------------------------------------------------------------------

def _cell(value: Any) -> str:
    if isinstance(value, float):
        return "n/a" if np.isnan(value) else f"{value:.3f}"
    return str(value).replace("|", "\\|")  # a channel name contains a pipe


def _markdown(df: pd.DataFrame) -> str:
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def split_summary(result: dict[str, Any]) -> pd.DataFrame:
    rows, periods = result["rows"], result["split"]
    bounds = {"train": (None, periods.train_end), "validation": (periods.validation_start, periods.validation_end),
              "test": (periods.test_start, None)}
    local = lambda t: "" if t is None else t.tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    out = []
    used = int((rows["part"] != "embargo").sum())
    for part in (*split.PARTS, "embargo"):
        g = rows[rows["part"] == part]
        start, end = bounds.get(part, (None, None))
        out.append({"part": part, "published_from": local(start), "published_before": local(end), "videos": len(g),
                    "share": len(g) / used if part != "embargo" else float("nan"),
                    "channels": g["channel_id"].nunique(), "above_baseline_rate": float(g[dataset.LABEL].mean())})
    return pd.DataFrame(out)


def summary_markdown(result: dict[str, Any], manifest: dict[str, Any], names: dict[str, str]) -> str:
    named = lambda c: names.get(c, c)
    info = dataset.summarize(result["table"], result["report"])
    parts = result["rows"].groupby(["channel_id", "part"]).size().unstack(fill_value=0)
    per_channel = pd.DataFrame([{
        "channel": named(c), "videos": v["videos"], "labelled": v["labelled"],
        "above_baseline_rate": float("nan") if v["above_baseline_rate"] is None else v["above_baseline_rate"],
        **{p: int(parts.at[c, p]) if c in parts.index and p in parts.columns else 0 for p in split.PARTS},
    } for c, v in info["per_channel"].items()]).sort_values("labelled", ascending=False)
    report = result["report"].reset_index().rename(columns={"horizon": "age_days"})
    neighbours = pd.DataFrame([{"channel": named(c), "similar channels (weight)":
                                ", ".join(f"{named(k)} ({w:.2f})" for k, w in n.items())}
                               for c, n in result["neighbours"].items()])
    metrics = result["metrics"].copy()
    metrics.loc[metrics["scope"] == "channel", "group"] = metrics["group"].map(named)
    columns = ["strategy", "n", "positive_rate", *METRICS, "predicted_positive_rate", "f1_all_positive"]
    overall = metrics.loc[metrics["scope"] == "overall", columns].assign(
        threshold=lambda d: d["strategy"].map(result["thresholds"]))
    sections = [
        f"# Learning strategies, {dataset.LABEL} ({manifest['freeze_id']})",
        "LightGBM with default settings. Trained on the training period, threshold per strategy chosen on validation "
        "(best F1), metrics on the test period.",
        "## Test metrics, overall", _markdown(overall),
        "References: random scores give ROC-AUC 0.5 and PR-AUC = positive_rate; f1_all_positive is the F1 of "
        "predicting every video positive.",
        "## Test metrics, per size band",
        _markdown(metrics.loc[metrics["scope"] == "size_band", ["group", *columns[:-1]]]),
        "## Test metrics, per channel",
        _markdown(metrics.loc[metrics["scope"] == "channel", ["group", *columns[:-1], "source"]]
                  .sort_values(["n", "group", "strategy"], ascending=[False, True, True])),
        "## Split by published_at (Asia/Colombo)", _markdown(split_summary(result)),
        "## Dataset", _markdown(per_channel), "Label exclusion report:", _markdown(report),
        "## Similar channels", _markdown(neighbours),
    ]
    return "\n\n".join(sections) + "\n"


def write_results(result: dict[str, Any], manifest: dict[str, Any], out_dir: Path, names: dict[str, str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result["table"].to_parquet(out_dir / "dataset.parquet", index=False)
    periods = result["split"]
    context = {
        "freeze_id": manifest["freeze_id"], "practice": manifest["practice"],
        "content_sha256": manifest["content_sha256"], "git_commit": dataset.freeze.git_commit(),
        "seed": strategies.SEED,
        "versions": {p: importlib.metadata.version(p) for p in ("lightgbm", "scikit-learn", "pandas", "numpy")},
        "split": {"train_end": periods.train_end.isoformat(), "validation_start": periods.validation_start.isoformat(),
                  "validation_end": periods.validation_end.isoformat(), "test_start": periods.test_start.isoformat(),
                  "parts": json.loads(split_summary(result).to_json(orient="records"))},
    }
    (out_dir / "dataset_summary.json").write_text(json.dumps(
        {**context, **dataset.summarize(result["table"], result["report"])}, indent=2) + "\n", encoding="utf-8")
    result["predictions"].to_csv(out_dir / "predictions.csv", index=False)
    result["metrics"].to_csv(out_dir / "metrics.csv", index=False)
    (out_dir / "metrics.json").write_text(json.dumps(
        {**context, "thresholds": result["thresholds"], "neighbours": result["neighbours"],
         "metrics": json.loads(result["metrics"].to_json(orient="records"))}, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(result, manifest, names), encoding="utf-8")


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    result = run(obs, dataset.freeze.manifest_cutoff(manifest))
    out_dir = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"]
    write_results(result, manifest, out_dir, dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"written to {out_dir.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
