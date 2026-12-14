"""Export the final run for the dashboard's Predictions page. Documented in docs/component_1_dashboard.md.

Reads run4_final (XGBoost, similarity_weighted) and the verified freeze; trains and
chooses nothing. Writes to backend/services/component_1/artifacts/, which is committed:

predictions.json  summary metrics, SHAP importance, track record of the probabilities,
                  and every test video with its probability, result and top 3 reasons
plan.json         per channel with a saved model and at least 20 training videos: its
                  state at the freeze cutoff and what its training videos look like
models/<channel>.json  the saved similarity_weighted models of those channels
manifest.json     the freeze, the run's commit and a SHA-256 checksum of every file

In plan.json the counts of earlier videos (n_prior_7/14/30) are capped at the highest
count among the channel's own training videos, because the counts at the cutoff are
beyond what the model has seen.

Only the fields named here are exported. The output depends only on the inputs, so a
second export writes the same bytes. The script stops if the models do not reproduce
the saved test scores.

Usage (packages: research/component_1/requirements-modeling.txt; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/export_dashboard.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


final = _load("c1_final_for_export", Path(__file__).with_name("final.py"))
tuning, dataset, split = final.tuning, final.dataset, final.split
page = _load("c1_predictions", dataset.freeze.ROOT / "backend/services/component_1/predictions.py")

STRATEGY = "similarity_weighted"
SHOWN = ("similarity_weighted", "channel_only", "traditional_pooled")
EDGES = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
LABEL, PRIMARY = final.LABEL, final.PRIMARY


def _main(path: Path) -> pd.DataFrame:
    return pd.read_csv(path).query("algorithm == @final.MAIN")


def scored(run_dir: Path, rows: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame:
    """The push of each reason, the inputs and the score of every test video, from the saved models."""
    inputs = pd.read_parquet(run_dir / "models/inputs_base_test.parquet").loc[rows.index]
    out = []
    for entry in index.itertuples():
        own = inputs[rows["channel_id"] == entry.channel_id]
        model = page.load_model(run_dir / "models" / entry.file)
        probabilities, pushes = page.score(model, inputs.columns, own.to_numpy())
        out += [{"video_id": video, "inputs": dict(zip(own.columns, values)), "pushes": push, "probability": p}
                for video, values, push, p in zip(own.index, own.to_numpy().tolist(), pushes, probabilities)]
    out = pd.DataFrame(out).set_index("video_id").loc[rows.index]
    if not np.allclose(out["probability"], rows["score"], atol=1e-6):
        raise ValueError("the saved models do not reproduce the saved test scores")
    return out


def summary(run_dir: Path, rows: pd.DataFrame) -> dict[str, Any]:
    """Primary metric and cold start of the three main strategies, the intervals and the test period."""
    test, cold = (_main(run_dir / f"{name}_metrics.csv").query("scope == 'overall'").set_index("strategy")
                  for name in ("test", "cold_start"))
    intervals = _main(run_dir / "bootstrap_intervals.csv")
    days = pd.to_datetime(rows["published_at"], utc=True).dt.tz_convert(split.COLOMBO).dt.strftime("%Y-%m-%d")
    number = lambda v: round(float(v), 6)  # the page rounds to 3
    return {
        "strategies": [{"strategy": s, "test": number(test.at[s, PRIMARY]), "cold_start": number(cold.at[s, PRIMARY])}
                       for s in SHOWN],
        "comparisons": [{"evaluation": r.evaluation, "against": r.comparison.split(" - ")[1],
                         "difference": number(r.difference), "low": number(r.low), "high": number(r.high)}
                        for r in intervals.itertuples()],
        "test_period": {"first_day": days.min(), "last_day": days.max(), "videos": len(rows),
                        "above_baseline": int(rows[LABEL].sum()), "channels": int(rows["channel_id"].nunique()),
                        "channels_in_metric": int(test.at[STRATEGY, "channels"])},
    }


def results(run_dir: Path, table: pd.DataFrame, index: pd.DataFrame, names: Mapping[str, str]) -> dict[str, Any]:
    rows = _main(run_dir / "test_predictions.csv").query("strategy == @STRATEGY").set_index("video_id")
    details = scored(run_dir, rows, index)
    facts = table.set_index("video_id").loc[rows.index]
    size = pd.DataFrame(details["pushes"].tolist()).abs().mean().sort_values(ascending=False)
    band = np.clip(np.digitize(rows["score"], EDGES) - 1, 0, len(EDGES) - 2)
    channel_metrics = _main(run_dir / "test_metrics.csv").query("strategy == @STRATEGY and scope == 'channel'").set_index("group")
    counts = rows.groupby("channel_id")[LABEL].agg(["size", "sum"]).sort_values("size", ascending=False, kind="stable")
    published = pd.to_datetime(rows["published_at"], utc=True)
    videos = [{
        "video_id": v, "channel_id": rows.at[v, "channel_id"], "published_at": published[v].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": None if pd.isna(facts.at[v, "duration_seconds"]) else int(facts.at[v, "duration_seconds"]),
        "probability": round(details.at[v, "probability"], 4), "above_baseline": bool(rows.at[v, LABEL]),
        "views_7_days": page.views(facts.at[v, "log_views_7"]), "usual_views_7_days": page.views(facts.at[v, "baseline_7"]),
        "reasons": page.reasons(details.at[v, "inputs"], details.at[v, "pushes"], page.TOP_RESULT),
    } for v in published.sort_values(ascending=False, kind="stable").index]
    return {
        "summary": summary(run_dir, rows),
        "importance": [{"reason": r, "label": page.REASONS[r][0], "value": round(float(v), 4)} for r, v in size.items()],
        "track_record": [{"low": EDGES[i], "high": EDGES[i + 1], "videos": int((band == i).sum()),
                          "above_baseline": int(rows[LABEL].to_numpy()[band == i].sum())} for i in range(len(EDGES) - 1)],
        "channels": [{"channel_id": c, "channel_name": names[c], "test_videos": int(r["size"]), "above_baseline": int(r["sum"]),
                      "roc_auc": round(float(channel_metrics.at[c, "roc_auc"]), 6)
                      if str(channel_metrics.at[c, "counted"]) == "True" else None} for c, r in counts.iterrows()],
        "videos": videos,
    }


def plan(run_dir: Path, obs: pd.DataFrame, cutoff, table: pd.DataFrame, index: pd.DataFrame,
         names: Mapping[str, str]) -> dict[str, Any]:
    """Each offered channel's state at the cutoff, and the shape of its training videos."""
    inputs = pd.read_parquet(run_dir / "models/inputs_base_train.parquet")
    facts = table.set_index("video_id").loc[inputs.index]
    counts = facts["channel_id"].value_counts()
    files = index.set_index("channel_id")["file"]
    offered = [c for c in counts.index if c in files.index and counts[c] >= tuning.strategies.MIN_CHANNEL_TRAIN]
    features = dataset.features
    snapshots = features.channel_snapshots(obs)
    band = features.size_band(snapshots.drop_duplicates("channel_id", keep="last").set_index("channel_id")["subscriber_count"])
    ages, horizons = dataset.labels.views_at_age(obs, cutoff), list(dataset.labels.HORIZONS)
    channels = []
    for c in offered:
        own, own_facts = inputs[facts["channel_id"] == c], facts[facts["channel_id"] == c]
        now = dataset.labels.prior_baselines(ages, pd.DataFrame(
            {"channel_id": c, "horizon": horizons, "as_of": pd.Timestamp(cutoff)})).set_index(pd.Index(horizons))
        used = own_facts["category_id"].astype("string").value_counts()
        hours = own["publish_hour"].astype(int).value_counts()
        low, high = own["duration_seconds"].quantile([0.05, 0.95])
        channels.append({
            "channel_id": c, "channel_name": names[c], "model": f"models/{c}.json", "training_videos": len(own),
            "baselines": {str(a): round(float(now.at[a, "baseline"]), 6) for a in horizons},
            "n_prior": {str(a): int(min(now.at[a, "n_prior"], own[f"n_prior_{a}"].max())) for a in horizons},
            "size_band": str(band[c]),
            "typical_gap_days": round(float(own["days_since_previous_upload"].median()), 6),
            "longest_usual_gap_days": round(float(own["days_since_previous_upload"].quantile(0.95)), 6),
            "typical_length": int(own["duration_seconds"].median()), "usual_length": [int(low), int(np.ceil(high))],
            "typical_hour": int(hours.sort_index().idxmax()), "videos_per_hour": [int(hours.get(h, 0)) for h in range(24)],
            "categories": [{"category_id": k, "name": page.CATEGORIES.get(k, f"Category {k}"), "videos": int(n)}
                           for k, n in used.items()],
        })
    others = [{"channel_id": c, "channel_name": name, "training_videos": int(counts.get(c, 0))}
              for c, name in names.items() if c not in offered]
    return {"columns": list(inputs.columns), "channels": channels,
            "not_enough_history": sorted(others, key=lambda o: (-o["training_videos"], o["channel_name"]))}


def build(run_dir: Path, obs: pd.DataFrame, cutoff, names: Mapping[str, str]) -> dict[str, bytes]:
    """The content of every exported file by its path in the artifacts folder."""
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    index = pd.read_csv(run_dir / "models/index.csv").query("strategy == @STRATEGY")
    table, _ = dataset.build_dataset(obs, cutoff)
    last_day = (pd.Timestamp(cutoff) - pd.Timedelta(seconds=1)).tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    planned = plan(run_dir, obs, cutoff, table, index, names)
    dump = lambda data: json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    files = {"predictions.json": dump({"freeze_id": run["freeze_id"], "data_up_to": last_day,
                                       **results(run_dir, table, index, names)}),
             "plan.json": dump(planned)}
    saved = index.set_index("channel_id")["file"]
    files |= {c["model"]: (run_dir / "models" / saved[c["channel_id"]]).read_bytes() for c in planned["channels"]}
    files["manifest.json"] = json.dumps({
        "freeze_id": run["freeze_id"], "run": f"{run_dir.name}, {final.MAIN}, {STRATEGY}", "run_git_commit": run["git_commit"],
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}}, indent=2).encode("utf-8")
    return files


def write(files: Mapping[str, bytes], folder: Path) -> None:
    (folder / "models").mkdir(parents=True, exist_ok=True)
    for old in (folder / "models").glob("*.json"):
        old.unlink()  # a channel may no longer be offered
    for name, content in files.items():
        (folder / name).write_bytes(content)


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    run_dir = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / final.RUN_NAME
    if json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["content_sha256"] != manifest["content_sha256"]:
        raise SystemExit("the final run was made on another freeze")
    files = build(run_dir, obs, dataset.freeze.manifest_cutoff(manifest), dataset.channel_names())
    write(files, page.ARTIFACTS)
    for name, content in files.items():
        print(f"{len(content):>9,} bytes  {name}")
    print(f"written to {page.ARTIFACTS.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
