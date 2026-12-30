"""Export the final run for the dashboard's Predictions page. Documented in docs/component_1_dashboard.md.

Reads run4_final (XGBoost, similarity_weighted) and the verified freeze; trains and
chooses nothing. Writes to backend/services/component_1/artifacts/, which is committed:

predictions.json  summary metrics, SHAP importance, track record of the probabilities,
                  every test video with its probability, class, confidence, result, normalized
                  indicators and top 3 reasons, and the median indicators per channel
plan.json         per channel with a saved model and at least 20 training videos: its
                  state at the freeze cutoff, what its training videos look like, and the
                  length and gap grid of Refinement 1 for "How to improve this plan"
                  (counterfactuals.channel_range(), so both use the same values). With run 5 also
                  "run5": its columns in their saved order, its validation threshold, the path of
                  each offered channel's run 5 model, each channel's median text features (for a
                  blank field) and the run 5 track record on the reused test week, for the run 5
                  estimate of "Plan a video"
opportunities.json  per offered channel: the best of a fixed grid of planned videos
models/<channel>.json  the saved similarity_weighted models of those channels
holdout.json      the holdout test (Refinement 3) for the "Holdout validation" page, if run4_final/holdout/
                  exists: aggregate results and the anonymized channel rows (channel 1..n) of its
                  summary.md, metrics.csv, classification.csv, channels.csv and run.json only. Never its
                  predictions.csv, which holds video ids and the key to the channel numbers. If
                  run5_text/holdout/ exists, also "run5": the holdout test repeated with the run 5 models (a
                  secondary look), from the same five files of that folder only (holdout_run5()): its rules
                  with their intervals, B's metrics beside run 4, the classes, the channel rows by number
                  without neighbour names, and an exploratory note on the channel that moves the mean most.
                  Never that folder's predictions.csv or text_missing.csv. Without it, holdout.json is as before
run5.json         run 5 (text-style features, an added experiment) for a card beside the run 4 results, if
                  run5_text/ exists next to run4_final: the primary comparison, three strategies beside run 4, the
                  paired intervals, the SHAP share of the text columns and the two warnings, from RUN5_FILES only.
                  No model, score, video or text of a video
run5_models/<channel>.json  with run 5: the saved run 5 similarity_weighted models of the offered channels,
                  after checking that they reproduce every saved run 5 test score (run5_plan()). They take
                  the 20 text-style features as numbers; no text of any video is exported
manifest.json     the freeze, the run's commit and a SHA-256 checksum of every file

In plan.json the counts of earlier videos (n_prior_7/14/30) are capped at the highest
count among the channel's own training videos, because the counts at the cutoff are
beyond what the model has seen.

Only the fields named here are exported. The output depends only on the inputs, so a
second export writes the same bytes. Without run5_text/, every file is as before run 5 was
added. The script stops if the models do not reproduce the saved test scores. Classes use
the saved validation threshold, confidence levels the rule in predictions.py; neither
looks at a test result.

Usage (after classification.py and confidence.py; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/export_dashboard.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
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
trust = _load("c1_confidence_for_export", Path(__file__).with_name("confidence.py"))
page = trust.page
suggest = _load("c1_counterfactuals_for_export", Path(__file__).with_name("counterfactuals.py"))

STRATEGY = "similarity_weighted"
SHOWN = ("similarity_weighted", "channel_only", "traditional_pooled")
EDGES = trust.EDGES
LABEL, PRIMARY = final.LABEL, final.PRIMARY
# The grid of planned videos: one length per band (under 1, 1-5, 5-15, 15-30, 30-60 minutes), every
# hour and weekday, and the channel's own categories, at the channel's typical upload gap.
LENGTHS = (45, 180, 600, 1350, 2700)
GRID_REASONS = ("length", "hour", "weekday", "category")
TOP_INSIDE, TOP_OUTSIDE = 10, 5
INDICATORS = ("views_per_subscriber", "views_per_day", "likes_per_1000_views", "comments_per_1000_views")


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


def classification(run_dir: Path) -> dict[str, float]:
    """The threshold chosen on the validation period and the test metrics of the class it gives."""
    saved = pd.read_csv(run_dir / "classification_metrics.csv").set_index("strategy")
    return {"threshold": float(saved.at[STRATEGY, "threshold"]),
            **{name: round(float(saved.at[STRATEGY, name]), 6) for name in ("accuracy", "balanced_accuracy", "precision", "recall", "f1")},
            "majority_accuracy": round(float(saved.at["majority_class", "accuracy"]), 6)}


def indicators(obs: pd.DataFrame, cutoff) -> pd.DataFrame:
    """Size-independent indicators of every video at its 7-day snapshot, NaN where a count is missing or zero
    views make a rate meaningless. Known only after publication: descriptive, never model inputs."""
    at = dataset.labels.views_at_age(obs, cutoff)
    at = at.loc[(at["horizon"] == dataset.HORIZON) & (at["status"] == "ok"), ["video_id", "channel_id", "published_at", "observed_at"]]
    at = at.merge(obs[["video_id", "observed_at", "view_count", "like_count", "comment_count", "subscriber_count"]],
                  on=["video_id", "observed_at"], how="left", validate="one_to_one")
    seen, likes, comments, subscribers = (at[f"{n}_count"].astype("float64") for n in ("view", "like", "comment", "subscriber"))
    some = seen.where(seen > 0)
    return pd.DataFrame({
        "video_id": at["video_id"], "channel_id": at["channel_id"],
        "views_per_subscriber": seen / subscribers.where(subscribers > 0),
        "views_per_day": seen / ((at["observed_at"] - at["published_at"]) / pd.Timedelta(days=1)),
        "likes_per_1000_views": 1000 * likes / some, "comments_per_1000_views": 1000 * comments / some,
    }).set_index("video_id")


def _values(row: Mapping[str, float]) -> dict[str, float | None]:
    return {n: None if pd.isna(row[n]) else round(float(row[n]), 6) for n in INDICATORS}


def results(run_dir: Path, table: pd.DataFrame, index: pd.DataFrame, names: Mapping[str, str],
            measured: pd.DataFrame) -> dict[str, Any]:
    rows = _main(run_dir / "test_predictions.csv").query("strategy == @STRATEGY").set_index("video_id")
    details = scored(run_dir, rows, index)
    facts = table.set_index("video_id").loc[rows.index]
    size = pd.DataFrame(details["pushes"].tolist()).abs().mean().sort_values(ascending=False)
    band = np.clip(np.digitize(rows["score"], EDGES) - 1, 0, len(EDGES) - 2)
    channel_metrics = _main(run_dir / "test_metrics.csv").query("strategy == @STRATEGY and scope == 'channel'").set_index("group")
    counts = rows.groupby("channel_id")[LABEL].agg(["size", "sum"]).sort_values("size", ascending=False, kind="stable")
    published = pd.to_datetime(rows["published_at"], utc=True)
    classes = classification(run_dir)
    train = table.set_index("video_id").loc[pd.read_parquet(run_dir / "models/inputs_base_train.parquet").index]
    level = trust.levels(facts, train)
    check = pd.read_csv(run_dir / "confidence_validation.csv")
    per_channel = measured.groupby("channel_id")
    medians = per_channel[list(INDICATORS)].median()
    videos = [{
        "video_id": v, "channel_id": rows.at[v, "channel_id"], "published_at": published[v].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": None if pd.isna(facts.at[v, "duration_seconds"]) else int(facts.at[v, "duration_seconds"]),
        "probability": round(details.at[v, "probability"], 4),
        "predicted_above": bool(rows.at[v, "score"] >= classes["threshold"]), "confidence": level[v],
        "above_baseline": bool(rows.at[v, LABEL]),
        "views_7_days": page.views(facts.at[v, "log_views_7"]), "usual_views_7_days": page.views(facts.at[v, "baseline_7"]),
        "indicators": _values(measured.loc[v]),
        "reasons": page.reasons(details.at[v, "inputs"], details.at[v, "pushes"], page.TOP_RESULT),
    } for v in published.sort_values(ascending=False, kind="stable").index]
    return {
        "summary": summary(run_dir, rows),
        "classification": classes,
        "confidence_check": [{"level": r.level, "videos": int(r.videos), "correct": int(r.correct)} for r in check.itertuples()],
        "indicators": [{"channel_id": c, "channel_name": names[c], "videos": int(n), **_values(medians.loc[c])}
                       for c, n in per_channel.size().sort_values(ascending=False, kind="stable").items()],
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
        usual, grid = trust.usual_range(own), suggest.channel_range(c, own).grid
        channels.append({
            "channel_id": c, "channel_name": names[c], "model": f"models/{c}.json", "training_videos": len(own),
            "baselines": {str(a): round(float(now.at[a, "baseline"]), 6) for a in horizons},
            "n_prior": {str(a): int(min(now.at[a, "n_prior"], own[f"n_prior_{a}"].max())) for a in horizons},
            "size_band": str(band[c]),
            "typical_gap_days": round(float(own["days_since_previous_upload"].median()), 6),
            "longest_usual_gap_days": usual["longest_usual_gap_days"],
            "typical_length": int(own["duration_seconds"].median()), "usual_length": usual["usual_length"],
            "typical_hour": int(hours.sort_index().idxmax()), "videos_per_hour": usual["videos_per_hour"],
            "categories": [{"category_id": k, "name": page.CATEGORIES.get(k, f"Category {k}"), "videos": int(n)}
                           for k, n in used.items()],
            "suggestion_grid": {"lengths": [int(v) for v in grid.length], "gaps": [float(v) for v in grid.gap]},
        })
    others = [{"channel_id": c, "channel_name": name, "training_videos": int(counts.get(c, 0))}
              for c, name in names.items() if c not in offered]
    return {"columns": list(inputs.columns), "channels": channels,
            "not_enough_history": sorted(others, key=lambda o: (-o["training_videos"], o["channel_name"]))}


def opportunities(run_dir: Path, planned: Mapping[str, Any], index: pd.DataFrame, threshold: float) -> dict[str, Any]:
    """Per offered channel the best plans of the grid that are predicted above baseline: one row per length, hour
    and category with its best weekday, up to 10 inside the channel's usual range and up to 5 outside it."""
    files, columns, channels = index.set_index("channel_id")["file"], planned["columns"], []
    for c in planned["channels"]:
        gap, best = c["typical_gap_days"], {}
        grid = [(length, hour, category["category_id"], category["name"], weekday) for length in LENGTHS for hour in range(24)
                for category in c["categories"] for weekday in range(7)]
        rows = [page.plan_row(columns, c, length, category, weekday, hour, gap) for length, hour, category, _, weekday in grid]
        model = page.load_model(run_dir / "models" / files[c["channel_id"]])
        probabilities, pushes = page.score(model, columns, [[row[name] for name in columns] for row in rows])
        for i, choice in enumerate(grid):
            slot = choice[:3]  # everything but the weekday; a tie keeps the earlier weekday
            if slot not in best or probabilities[i] > probabilities[best[slot]]:
                best[slot] = i
        inside, outside = [], []
        for i in sorted(best.values(), key=lambda i: -probabilities[i]):
            if probabilities[i] < threshold:
                continue
            length, hour, category, name, weekday = grid[i]
            notes = page.warnings(c, length, hour, gap)
            (outside if notes else inside).append({
                "duration_seconds": length, "publish_weekday": weekday, "publish_hour": hour, "category_id": category,
                "category": name, "probability": round(probabilities[i], 4),
                "confidence": page.confidence(c["training_videos"], not notes), "warnings": notes,
                "reasons": page.reasons(rows[i], {r: pushes[i][r] for r in GRID_REASONS}, page.TOP_RESULT)})
        channels.append({"channel_id": c["channel_id"], "channel_name": c["channel_name"], "plans_scored": len(grid),
                         "days_since_previous_upload": gap, "inside": inside[:TOP_INSIDE], "outside": outside[:TOP_OUTSIDE]})
    return {"lengths": list(LENGTHS), "channels": channels}


HOLDOUT_FILES = ("summary.md", "metrics.csv", "classification.csv", "channels.csv", "run.json")
HOLDOUT_STRATEGIES = ("similarity_weighted", "traditional_pooled", "channel_only")
HOLDOUT_RULES = (  # the success rules of docs/component_1_refinement_plan.md, "Holdout test: pre-registered"
    ("generalizes", "b_generalizes", "The similarity-weighted model generalizes",
     "The lower end of its 95% interval is above 0.5"),
    ("similarity_helps", "similarity_helps_on_holdout", "Similarity helps on unseen channels",
     "The 95% interval of similarity-weighted minus traditional pooling is entirely above 0"),
)


def holdout(folder: Path, run5_folder: Path | None = None) -> dict[str, Any]:
    """The holdout test for the dashboard, from the files of HOLDOUT_FILES only: aggregate results and the
    anonymized channel rows. No channel id, video id or observation is in them. With run5_folder (run5_text/holdout/)
    also "run5", the secondary look with the run 5 models (holdout_run5()); without it the result is as before."""
    result = _holdout(folder)
    if run5_folder is not None:
        result["run5"] = holdout_run5(run5_folder, result)
    return result


def _holdout(folder: Path) -> dict[str, Any]:
    read = {name: (folder / name).read_text(encoding="utf-8") for name in HOLDOUT_FILES if not name.endswith(".csv")}
    run = json.loads(read["run.json"])
    metrics, classes, channels = (pd.read_csv(folder / f"{name}.csv").set_index(key) for name, key in
                                  (("metrics", "strategy"), ("classification", "model"), ("channels", "channel")))
    exported = re.search(r"channels in the export: (\d+)\.", read["summary.md"])
    reference = re.search(r"Derana test week gave (\d\.\d+) for similarity_weighted \((\d+) channels", read["summary.md"])
    if exported is None or reference is None:
        raise ValueError("summary.md does not have the expected lines")
    number = lambda v: None if pd.isna(v) else round(float(v), 6)
    local = lambda iso, back=pd.Timedelta(0): (pd.Timestamp(iso) - back).tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    b, diff = run["intervals"]["b"], run["intervals"]["b_minus_a"]
    ours = metrics.loc[STRATEGY]
    return {
        "export_id": run["holdout_export"], "training_freeze": run["training_freeze"], "run_git_commit": run["git_commit"],
        "pre_registered": f"docs/{run['pre_registered']}",
        "period": {"first_day": local(run["period"][0]), "last_day": local(run["period"][1], pd.Timedelta(seconds=1))},
        "profile_before": local(run["profile_end"]),
        "channels_in_export": int(exported.group(1)), "channels_scored": len(channels), "channels_in_metric": int(b["channels"]),
        "videos": int(ours["n"]), "above_baseline": int(ours["positives"]),
        "threshold": number(run["threshold"]), "resamples": int(run["replicates"]), "seed": int(run["seed"]),
        "primary": {"strategy": STRATEGY, "estimate": number(b["estimate"]), "low": number(b["low"]), "high": number(b["high"])},
        "derana_test": {"estimate": float(reference.group(1)), "channels": int(reference.group(2))},
        "difference": {"against": "traditional_pooled", "estimate": number(diff["difference"]),
                       "low": number(diff["low"]), "high": number(diff["high"])},
        "rules": [{"rule": rule, "label": label, "criterion": criterion, "met": bool(run["decisions"][key])}
                  for rule, key, label, criterion in HOLDOUT_RULES],
        "strategies": [{"strategy": s, "mean_channel_roc_auc": number(metrics.at[s, "mean_channel_roc_auc"]),
                        "roc_auc": number(metrics.at[s, "roc_auc"]), "pr_auc": number(metrics.at[s, "pr_auc"])}
                       for s in HOLDOUT_STRATEGIES],
        "classification": [{"model": model.replace(" ", "_"), **{m: number(r[m]) for m in (
                                "predicted_positive_rate", "accuracy", "balanced_accuracy", "precision", "recall", "f1")}}
                           for model, r in classes.iterrows()],
        "f1_all_positive": number(classes["f1_all_positive"].iloc[0]),
        "channels": [{"channel": int(re.fullmatch(r"channel (\d+)", name).group(1)), "videos": int(r["n"]),
                      "above_baseline": int(r["positives"]), "counted": str(r["counted"]) == "True",
                      "roc_auc": number(r["roc_auc_similarity_weighted"]), "roc_auc_traditional_pooled": number(r["roc_auc_traditional_pooled"]),
                      "pr_auc": number(r["pr_auc"]), "neighbour": str(r["neighbour"]), "similarity": number(r["similarity"])}
                     for name, r in channels.iterrows()],
    }


HOLDOUT_RUN5_FILES = HOLDOUT_FILES  # of run5_text/holdout/; never its predictions.csv (the key) or text_missing.csv
HOLDOUT_RUN5_SECTION = "Holdout run 5 (secondary)"
HOLDOUT_RUN5_RULES = (  # docs/component_1_run5_plan.md, "Holdout run 5 (secondary)": rule, run.json key, interval
    ("generalizes_run5", "b_generalizes_run5", "b", 0.5, "B generalizes (run 5)",
     "The lower end of B's 95% interval is above 0.5"),
    ("similarity_helps_run5", "similarity_helps_on_holdout_run5", "b_minus_a", 0.0, "Similarity helps on the holdout (run 5)",
     "The 95% interval of B minus A is entirely above 0"),
    ("text_helps", "text_helps_on_holdout", "text", 0.0, "Text-style features help on the holdout",
     "The 95% interval of B (run 5) minus B (run 4), on the same videos, is entirely above 0"),
)
SAME = 1e-6  # numbers of the holdout run 5 against the original holdout result, both rounded to 6 decimals here


def largest_contribution(rows: pd.DataFrame) -> dict[str, Any] | None:
    """Exploratory, not pre-registered: the counted channel whose change from run 4 to run 5 moves the mean per-channel
    ROC-AUC most, its share of the change (its change divided by the number of counted channels), and the mean of the
    other counted channels with each run. rows: one per counted channel, with channel, videos, run5 and run4."""
    if rows.empty:
        return None
    number = lambda v: None if pd.isna(v) else round(float(v), 6)
    share = (rows["run5"] - rows["run4"]) / len(rows)
    top = share.abs().idxmax()
    others = rows.drop(index=top)
    return {"channel": int(rows.at[top, "channel"]), "videos": int(rows.at[top, "videos"]),
            "run5": number(rows.at[top, "run5"]), "run4": number(rows.at[top, "run4"]), "contribution": number(share[top]),
            "gain": number(share.sum()),
            "others": {"channels": len(others), "run5": number(others["run5"].mean()), "run4": number(others["run4"].mean())},
            "pre_registered": False}


def holdout_run5(folder: Path, original: Mapping[str, Any]) -> dict[str, Any]:
    """The holdout test repeated with the run 5 models (secondary; the original result stays primary), from the files
    of HOLDOUT_RUN5_FILES of run5_text/holdout/ only. original: holdout() of the original test, which it must match: the
    same freeze and export, run 4 recomputed to the original result, the same channel rows and the same neighbours.
    Neighbour names are compared, never exported. Stops if the files disagree with each other or with the original."""
    summary = (folder / "summary.md").read_text(encoding="utf-8")
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    metrics = pd.read_csv(folder / "metrics.csv").set_index(["run", "strategy"])
    classes = pd.read_csv(folder / "classification.csv").set_index("model")
    channels = pd.read_csv(folder / "channels.csv")
    number = lambda v: None if pd.isna(v) else round(float(v), 6)
    same = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= SAME)
    if (run["training_freeze"], run["holdout_export"]) != (original["training_freeze"], original["export_id"]):
        raise ValueError("the holdout run 5 was made on another freeze or holdout export")
    plan, _, section = str(run["pre_registered"]).partition(", ")
    if f"docs/{plan}" != RUN5_PLAN or section != HOLDOUT_RUN5_SECTION:
        raise ValueError("the holdout run 5 was not run under its plan section")
    four, spans = run["run4_recomputed"], run["intervals"]
    recorded = {"b": original["primary"], "b_minus_a": original["difference"]}
    if four.get("equals_recorded") is not True or not all(
            same(number(four["intervals"][part][key]), recorded[part]["estimate" if key in ("estimate", "difference") else key])
            for part in recorded for key in four["intervals"][part] if key != "channels"):
        raise ValueError("the run 4 result recomputed by the holdout run 5 is not the original holdout result")
    met = {r["rule"]: r["met"] for r in original["rules"]}
    if {rule: four["decisions"].get(key) for rule, key, *_ in HOLDOUT_RULES} != met:
        raise ValueError("the run 4 result recomputed by the holdout run 5 is not the original holdout result")
    if int(run["videos"]) != original["videos"]:
        raise ValueError("the holdout run 5 scored other videos than the original holdout test")
    counted = channels["counted"].astype(str) == "True"
    rows = [{"channel": int(re.fullmatch(r"channel (\d+)", str(r["channel"])).group(1)), "videos": int(r["n"]),
             "counted": bool(c), "roc_auc": number(r["roc_auc_similarity_weighted"]),
             "roc_auc_run4": number(r["roc_auc_similarity_weighted_run4"]),
             "roc_auc_traditional_pooled": number(r["roc_auc_traditional_pooled"])}
            for (_, r), c in zip(channels.iterrows(), counted)]
    before = original["channels"]
    if ([(r["channel"], r["videos"], r["counted"]) for r in rows] != [(c["channel"], c["videos"], c["counted"]) for c in before]
            or list(channels["positives"].astype(int)) != [c["above_baseline"] for c in before]
            or not all(same(r["roc_auc_run4"], c["roc_auc"]) for r, c in zip(rows, before))
            or not all(same(number(r), c["roc_auc_traditional_pooled"])
                       for r, c in zip(channels["roc_auc_traditional_pooled_run4"], before))):
        raise ValueError("the holdout run 5 channel rows differ from the original holdout test")
    if list(channels["neighbour"].astype(str)) != [c["neighbour"] for c in before]:
        raise ValueError("the holdout run 5 neighbours differ from the original holdout test")
    b5, b4 = metrics.loc[("run 5", STRATEGY)], metrics.loc[("run 4 (recomputed)", STRATEGY)]
    ours = next(s for s in original["strategies"] if s["strategy"] == STRATEGY)
    if not (same(number(b5["mean_channel_roc_auc"]), number(spans["b"]["estimate"]))
            and same(number(b4["mean_channel_roc_auc"]), original["primary"]["estimate"])
            and same(number(b4["roc_auc"]), ours["roc_auc"])):
        raise ValueError("metrics.csv of the holdout run 5 does not match its run.json or the original holdout result")
    rules = []
    for rule, key, part, bar, label, criterion in HOLDOUT_RUN5_RULES:
        span = spans[part]
        estimate = span["estimate"] if part == "b" else span["difference"]
        met = bool(run["decisions"][key])
        if met != bool(np.isfinite(span["low"]) and span["low"] > bar):
            raise ValueError("the holdout run 5 decisions do not follow its rules")
        stated = re.search(rf"^- {re.escape(label)} \(.*\): \*\*(yes|no)\*\*$", summary, re.MULTILINE)
        if stated is None or (stated.group(1) == "yes") != met:
            raise ValueError("summary.md of the holdout run 5 does not have the expected rule lines")
        rules.append({"rule": rule, "label": label, "criterion": criterion, "met": met, "estimate": number(estimate),
                      "low": number(span["low"]), "high": number(span["high"])})
    table = pd.DataFrame({"channel": [r["channel"] for r in rows], "videos": channels["n"].astype(int).to_numpy(),
                          "run5": channels["roc_auc_similarity_weighted"].astype(float).to_numpy(),
                          "run4": channels["roc_auc_similarity_weighted_run4"].astype(float).to_numpy()})[counted.to_numpy()]
    table = table.reset_index(drop=True)  # the counted channels, unrounded
    if len(table) != int(run["counted_channels"]) or len(table) != original["channels_in_metric"]:
        raise ValueError("the holdout run 5 counts other channels than the original holdout test")
    if len(table) and not same(number(table["run5"].mean() - table["run4"].mean()), number(spans["text"]["difference"])):
        raise ValueError("the run 5 minus run 4 difference of the holdout run 5 does not match its channel rows")
    ours5 = classes.loc[STRATEGY]
    if not same(number(ours5["threshold"]), number(run["threshold_run5"])):
        raise ValueError("classification.csv of the holdout run 5 does not use its run 5 threshold")
    return {
        "pre_registered": RUN5_PLAN, "section": HOLDOUT_RUN5_SECTION, "run_git_commit": run["git_commit"],
        "warnings": {"holdout_seen_before": run["holdout_seen_before"], "upload_day_text": run["assumption"]},
        "videos": int(run["videos"]), "channels_in_metric": len(table), "resamples": int(run["replicates"]), "seed": int(run["seed"]),
        "same_neighbours": True,
        "rules": rules,
        "overall": {name: {"mean_channel_roc_auc": number(r["mean_channel_roc_auc"]), "roc_auc": number(r["roc_auc"])}
                    for name, r in (("run5", b5), ("run4", b4))},
        "classes": {"threshold": number(ours5["threshold"]), "predicted_positive_rate": number(ours5["predicted_positive_rate"]),
                    "accuracy": number(ours5["accuracy"]), "majority_accuracy": number(classes.loc["majority class", "accuracy"])},
        "channels": rows,
        "small_channel": largest_contribution(table),
    }


RUN5_NAME = "run5_text"
RUN5_FILES = ("primary_comparison.json", "test_metrics.csv", "bootstrap_intervals.csv",
              "shap/shap_importance_similarity_weighted.csv", "run.json")
RUN5_PLAN = "docs/component_1_run5_plan.md"
TOP_FEATURES = 10
# Words for the model inputs of the run 5 SHAP table (categories joined); the 20 text-style features are marked text.
# The text labels are those of the backend's text_style.py, so the page and Plan a video use the same words.
TEXT_LABELS = dict(page.text_style.LABELS)
OTHER_LABELS = {
    "duration_seconds": "Video length", "duration_bucket": "Short or long video", "publish_hour": "Publish hour",
    "publish_weekday": "Publish weekday", "category_id": "Category", "days_since_previous_upload": "Time since previous upload",
    "is_first_in_data": "First video in the data", "baseline_7": "Channel's usual views (7 days)",
    "baseline_14": "Channel's usual views (14 days)", "baseline_30": "Channel's usual views (30 days)",
    "n_prior_7": "Number of earlier videos (7-day count)", "n_prior_14": "Number of earlier videos (14-day count)",
    "n_prior_30": "Number of earlier videos (30-day count)", "size_band": "Channel size", "size_band_backfilled": "Channel size estimated",
}


def run5(folder: Path, run4_dir: Path) -> dict[str, Any]:
    """Run 5 (text-style features, an added experiment) for a card beside the run 4 results, from RUN5_FILES only:
    the primary comparison, the three shown strategies beside run 4, the paired intervals, the SHAP share of the text
    columns and the two warnings, copied from run.json. Never a model, a score, a video or any text of a video."""
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    primary = json.loads((folder / "primary_comparison.json").read_text(encoding="utf-8"))
    run4 = json.loads((run4_dir / "run.json").read_text(encoding="utf-8"))
    if run["content_sha256"] != run4["content_sha256"]:
        raise ValueError("run 5 was made on another freeze than run 4")
    overall = lambda d: _main(d / "test_metrics.csv").query("scope == 'overall'").set_index("strategy")
    five, four = overall(folder), overall(run4_dir)
    if not (abs(primary["run5"] - five.at[STRATEGY, PRIMARY]) < 1e-9 and abs(primary["run4"] - four.at[STRATEGY, PRIMARY]) < 1e-9):
        raise ValueError("primary_comparison.json does not match the test metrics of run 5 and run 4")
    if primary["text_helps"] != (primary["low"] > 0):
        raise ValueError("primary_comparison.json does not follow its rule")
    importance = pd.read_csv(folder / "shap/shap_importance_similarity_weighted.csv").set_index("feature")["mean_abs_shap"]
    unknown = set(importance.index) - set(TEXT_LABELS) - set(OTHER_LABELS)
    if unknown or set(TEXT_LABELS) - set(importance.index):
        raise ValueError("the run 5 SHAP table has other features than expected")
    share = float(importance[list(TEXT_LABELS)].sum() / importance.sum())
    if abs(share - primary["shap_text_share"]) > 1e-6:
        raise ValueError("the SHAP share of the text columns does not match primary_comparison.json")
    intervals = _main(folder / "bootstrap_intervals.csv").query("evaluation == 'test'")
    number = lambda v: round(float(v), 6)
    metrics = lambda table, s: {m: number(table.at[s, m]) for m in (PRIMARY, "roc_auc", "pr_auc")}
    top = importance.sort_values(ascending=False, kind="stable").head(TOP_FEATURES)
    return {
        "freeze_id": run["freeze_id"], "run_git_commit": run["git_commit"], "plan": RUN5_PLAN,
        "train_videos": int(run["train_videos"]), "test_videos": int(run["test_videos"]), "text_features": len(TEXT_LABELS),
        "warnings": {"test_week_reused": run["test_week_reused"], "upload_day_text": run["assumption"]},
        "primary": {"strategy": STRATEGY, "run5": number(primary["run5"]), "run4": number(primary["run4"]),
                    "difference": number(primary["difference"]), "low": number(primary["low"]), "high": number(primary["high"]),
                    "channels": int(primary["channels"]), "videos": int(primary["videos"]),
                    "resamples": int(primary["replicates"]), "seed": int(primary["seed"]), "met": bool(primary["text_helps"])},
        "strategies": [{"strategy": s, "run5": metrics(five, s), "run4": metrics(four, s)} for s in SHOWN],
        "comparisons": [{"against": r.comparison.split(" - ")[1], "difference": number(r.difference), "low": number(r.low),
                         "high": number(r.high)} for r in intervals.itertuples()],
        "shap": {"text_share": number(share),
                 "top": [{"feature": f, "label": TEXT_LABELS.get(f) or OTHER_LABELS[f], "text": f in TEXT_LABELS,
                          "value": round(float(v), 4)} for f, v in top.items()]},
    }


RUN5_MODELS = "run5_models"
RUN5_TRACK_NOTE = ("Test videos of the reused test week, the same week as run 4 (seen before), scored by the run 5 "
                   "models: not a fresh test.")


def run5_plan(folder: Path, planned: Mapping[str, Any], owners: pd.Series) -> tuple[dict[str, Any], dict[str, bytes]]:
    """The run 5 part of plan.json for "Plan a video" with text, and the run 5 similarity_weighted models of the
    offered channels. Stops unless every offered channel has a run 5 model, the run 5 columns are the run 4 columns
    in their order plus the 20 text columns, and the saved models reproduce every saved run 5 test score.

    `typical`: per offered channel the median of each text feature over its run 5 training rows with text (owners
    maps a video id to its channel), used for a field the planner leaves blank; numbers only, null where nothing
    was counted. `track_record`: how often run 5 test videos in each range of probabilities were above baseline,
    the bands of the run 4 track record, on the reused test week."""
    index = pd.read_csv(folder / "models/index.csv", dtype={"channel_id": str}).query("strategy == @STRATEGY")
    files = index.set_index("channel_id")["file"]
    offered = [c["channel_id"] for c in planned["channels"]]
    if not set(offered) <= set(files.index):
        raise ValueError("a channel offered in Plan a video has no run 5 model")
    train = pd.read_parquet(folder / "models/inputs_base_train.parquet")
    columns = list(train.columns)
    test = pd.read_parquet(folder / "models/inputs_base_test.parquet")
    added = [c for c in columns if c not in planned["columns"]]
    if [c for c in columns if c in planned["columns"]] != list(planned["columns"]) or sorted(added) != sorted(TEXT_LABELS) \
            or list(test.columns) != columns:
        raise ValueError("the run 5 columns are not the run 4 columns plus the 20 text columns")
    rows = pd.read_csv(folder / "test_predictions.csv", dtype={"video_id": str, "channel_id": str}).query(
        "algorithm == @final.MAIN and strategy == @STRATEGY").set_index("video_id")
    if not set(rows["channel_id"]) <= set(files.index):
        raise ValueError("a run 5 test score has no saved run 5 model")
    for channel, file in files.items():
        own = rows[rows["channel_id"] == channel]
        got = page._probabilities(page.load_model(folder / "models" / file), columns, test.loc[own.index].to_numpy())
        if not np.allclose(got, own["score"], atol=1e-6):
            raise ValueError("the saved run 5 models do not reproduce the saved run 5 test scores")
    threshold = pd.read_csv(folder / "classification_metrics.csv").set_index("strategy").at[STRATEGY, "threshold"]
    if not train.index.isin(owners.index).all():
        raise ValueError("a run 5 training row has no channel")
    owner, has_text = owners.loc[train.index].to_numpy(), train["text_missing"].to_numpy() == 0
    typical = {}
    for c in offered:
        medians = train.loc[has_text & (owner == c), list(TEXT_LABELS)].median()
        if medians.isna().all():
            raise ValueError("an offered channel has no run 5 training row with text")
        typical[c] = {f: None if pd.isna(v) else round(float(v), 6) for f, v in medians.items()}
    band = np.clip(np.digitize(rows["score"], EDGES) - 1, 0, len(EDGES) - 2)
    track = [{"low": EDGES[i], "high": EDGES[i + 1], "videos": int((band == i).sum()),
              "above_baseline": int(rows[LABEL].to_numpy()[band == i].sum())} for i in range(len(EDGES) - 1)]
    models = {c: f"{RUN5_MODELS}/{c}.json" for c in offered}
    return ({"columns": columns, "threshold": float(threshold), "models": models, "typical": typical,
             "track_record": track, "track_record_note": RUN5_TRACK_NOTE},
            {models[c]: (folder / "models" / files[c]).read_bytes() for c in offered})


def build(run_dir: Path, obs: pd.DataFrame, cutoff, names: Mapping[str, str]) -> dict[str, bytes]:
    """The content of every exported file by its path in the artifacts folder."""
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    index = pd.read_csv(run_dir / "models/index.csv").query("strategy == @STRATEGY")
    table, _ = dataset.build_dataset(obs, cutoff)
    last_day = (pd.Timestamp(cutoff) - pd.Timedelta(seconds=1)).tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    planned = plan(run_dir, obs, cutoff, table, index, names)
    dump = lambda data: json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    found = results(run_dir, table, index, names, indicators(obs, cutoff))
    run5_dir, run5_results, run5_models = run_dir.parent / RUN5_NAME, None, {}
    if (run5_dir / "run.json").is_file():
        run5_results = run5(run5_dir, run_dir)
        owners = table.set_index("video_id")["channel_id"]
        planned["run5"], run5_models = run5_plan(run5_dir, planned, owners)  # without run 5, plan.json is as before
    files = {"predictions.json": dump({"freeze_id": run["freeze_id"], "data_up_to": last_day, **found}),
             "plan.json": dump(planned),
             "opportunities.json": dump(opportunities(run_dir, planned, index, found["classification"]["threshold"]))}
    if (run_dir / "holdout").is_dir():
        second = run_dir.parent / RUN5_NAME / "holdout"  # the secondary look with the run 5 models, if it was run
        files["holdout.json"] = dump(holdout(run_dir / "holdout", second if second.is_dir() else None))
    if run5_results is not None:
        files["run5.json"] = dump(run5_results)
    saved = index.set_index("channel_id")["file"]
    files |= {c["model"]: (run_dir / "models" / saved[c["channel_id"]]).read_bytes() for c in planned["channels"]}
    files |= run5_models
    files["manifest.json"] = json.dumps({
        "freeze_id": run["freeze_id"], "run": f"{run_dir.name}, {final.MAIN}, {STRATEGY}", "run_git_commit": run["git_commit"],
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}}, indent=2).encode("utf-8")
    return files


def write(files: Mapping[str, bytes], folder: Path) -> None:
    for models in ("models", RUN5_MODELS):
        (folder / models).mkdir(parents=True, exist_ok=True)
        for old in (folder / models).glob("*.json"):
            old.unlink()  # a channel may no longer be offered, or run 5 no longer exported
    if not any(name.startswith(f"{RUN5_MODELS}/") for name in files):
        (folder / RUN5_MODELS).rmdir()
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
