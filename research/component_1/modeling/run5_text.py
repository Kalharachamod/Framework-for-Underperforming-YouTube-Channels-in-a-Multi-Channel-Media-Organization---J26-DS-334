"""Run 5 (plan steps 4 to 6): run 4 with the 20 text-style features added, XGBoost only.

Every rule is fixed in docs/component_1_run5_plan.md ("Run 5 on Derana" and "Primary
comparison, fixed now"), written before any run 5 result. Everything except the inputs is
that of runs 3 and 4:

- the training freeze, the run 4 periods and the three rolling folds of runs 2 and 3;
- the label above_baseline_7 and the five strategies of run 4;
- the run 3 XGBoost grid (max_depth 2, 3, 4; min_child_weight 10, 5, 1; for
  similarity_weighted* also alpha 0.75, 0.5, 0.25, 0 and k all, 3), seed 42;
- settings chosen again, because the inputs changed, by the run 3 rule: overall ROC-AUC
  averaged over the three folds, a tie taking the first, simplest setting (tuning.choose);
- the threshold of each strategy: the highest F1 on the validation week, with the fold 3
  models (classification.metrics), fixed before the test week is scored;
- final models trained on the labelled videos published before 22 Nov 2026 and scored once
  on the test week (final.final_fold). No cold start: the plan does not include it.

Inputs: the run 4 inputs, unchanged, plus the 20 text features of text_features.py, joined by
video_id. They are model inputs only: profiles, neighbours and B* are unchanged. Run 4 code
is reused from private copies of its modules loaded by this script; in those copies only,
tuning.COLUMNS holds the run 5 columns and explain.FEATURES the text columns too.

The test week is reused (SEEN), and today's text is assumed to be the upload-day text
(ASSUMPTION). Every report says both.

Primary comparison: run 5 minus run 4, XGBoost similarity_weighted, mean per-channel ROC-AUC
over the test channels with at least 10 scored videos and both classes, paired bootstrap of
5,000 resamples of videos within each channel, seed 42 (evaluate.bootstrap_difference).
"Text-style features help" only if the 95% interval is entirely above 0.

Checks before anything is trained (also with --dry-run): the plan is in place; run5_text/ does
not exist and is not inside run4_final/; the freeze is verified (load_frozen); run 4 was made
on that freeze; the Derana text file matches its manifest and the freeze
(text_features.load_derana_text; the holdout text file is never opened); and the saved run 4
models reproduce every saved run 4 XGBoost test score. Before writing: the run 4 columns of
run 5's training and test inputs equal the saved run 4 inputs.

Writes research/component_1/results/modeling/freeze_2026-12-13/run5_text/ once, through a
temporary folder renamed at the end; never writes run4_final/. Prints progress lines, and at
the end the primary result only.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/run5_text.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/modeling/run5_text.py
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd
from joblib import Parallel, delayed


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
classification = _load("c1_classification_for_run5", HERE / "classification.py")
final = classification.final
tuning, dataset, split, algorithms, evaluate = final.tuning, final.dataset, final.split, final.algorithms, final.evaluate
explain = _load("c1_explain_for_run5", HERE / "explain.py")
text_features = _load("c1_text_features_for_run5", HERE.parent / "preprocessing" / "text_features.py")

RUN_NAME = "run5_text"
RUN4 = final.RUN_NAME
MAIN = final.MAIN  # xgboost, the main algorithm fixed on 14 Dec 2026
ALGORITHM = algorithms.ALGORITHMS[MAIN]
PERIODS = split.FREEZE_SPLIT
PRIMARY_STRATEGY = "similarity_weighted"
LABEL, PRIMARY, KEYS = tuning.LABEL, tuning.PRIMARY, tuning.KEYS
TEXT = tuple(text_features.FEATURE_COLUMNS)
RUN4_COLUMNS = dict(tuning.COLUMNS)
COLUMNS = {strategy: (*columns, *TEXT) for strategy, columns in RUN4_COLUMNS.items()}
tuning.COLUMNS = COLUMNS  # this script's private copy of tuning.py only
explain.FEATURES = (*explain.FEATURES, *TEXT)  # this script's private copy of explain.py only
JOBS = 4  # processes, as in run 3; results do not depend on it
TOLERANCE = 1e-6
SECONDS_PER_FIT = (0.15, 0.6)  # a rough range for one XGBoost fit on one process, for --dry-run only
ROOT = dataset.freeze.ROOT
PLAN = ROOT / "docs/component_1_run5_plan.md"
PLAN_MARKERS = ("# Component 1 run 5 plan", "### Primary comparison, fixed now")
SEEN = ("The test week is reused: it was scored in run 1 (before the strategies were redesigned) and in run 4, and "
        "both results were known when the text features were chosen. Run 5 scores it a third time, once, with "
        "settings chosen on the folds only, so its test-week numbers are not a fresh test.")
ASSUMPTION = ("The title, description and tags fetched on 29 Dec 2026 are assumed to be those of the upload day. "
              "Edits and deletions after publication can carry later information into the features.")


class Run5Error(Exception):
    """Run 5 was refused before anything was written. The message holds no text of any video."""


def _log(text: str) -> None:
    print(f"[run 5] {text}", flush=True)


# Checks ---------------------------------------------------------------------------------------

def check_plan(path: Path | None = None) -> None:
    text = (path or PLAN).read_text(encoding="utf-8") if (path or PLAN).is_file() else ""
    if not all(marker in text for marker in PLAN_MARKERS):
        raise Run5Error("docs/component_1_run5_plan.md with its primary comparison is not in place")


def check_out_dir(out_dir: Path, run4_dir: Path) -> None:
    out, four = Path(out_dir).resolve(), Path(run4_dir).resolve()
    if out == four or four in out.parents or out in four.parents:
        raise Run5Error("run 5 must not write into run4_final/")
    if out.exists():
        raise Run5Error(f"{out.name}/ exists: run 5 scores the test week once")


def check_run4(run4_dir: Path, manifest: Mapping[str, Any]) -> dict[str, Any]:
    info = json.loads((Path(run4_dir) / "run.json").read_text(encoding="utf-8"))
    if info.get("content_sha256") != manifest["content_sha256"]:
        raise Run5Error("run 4 was made on another freeze")
    return info


def read_predictions(run_dir: Path) -> pd.DataFrame:
    return pd.read_csv(Path(run_dir) / "test_predictions.csv", dtype={"video_id": str, "channel_id": str})


def _classifier(path: Path):
    from xgboost import XGBClassifier
    model = XGBClassifier()
    model.load_model(path)
    return model


def reproduce_run4(run4_dir: Path) -> int:
    """Every saved run 4 XGBoost test score that came from a model, from the saved models and inputs."""
    run4_dir = Path(run4_dir)
    index = pd.read_csv(run4_dir / "models/index.csv", dtype={"channel_id": str})
    if set(index["strategy"]) != set(RUN4_COLUMNS):
        raise Run5Error("run4_final/models/index.csv does not hold the five strategies")
    saved = read_predictions(run4_dir)
    modelled = saved[(saved["algorithm"] == MAIN) & saved["source"].str.startswith("model")]
    inputs = {kind: pd.read_parquet(run4_dir / f"models/inputs_{kind}_test.parquet") for kind in index["inputs"].unique()}
    checked = 0
    for entry in index.itertuples():
        own = modelled[modelled["strategy"] == entry.strategy]
        if entry.channel_id != final.POOLED:
            own = own[own["channel_id"] == entry.channel_id]
        got = _classifier(run4_dir / "models" / entry.file).predict_proba(inputs[entry.inputs].loc[own["video_id"]])[:, 1]
        if not np.allclose(got, own["score"].to_numpy(), rtol=0, atol=TOLERANCE):
            raise Run5Error(f"the saved run 4 {entry.strategy} models do not reproduce the saved test scores")
        checked += len(own)
    if checked != len(modelled):
        raise Run5Error("some saved run 4 test scores have no saved model")
    return checked


def check_same_inputs_as_run4(data, run4_dir: Path) -> None:
    """The run 4 columns of run 5's training and test inputs equal the saved run 4 inputs; the rest is text."""
    for kind, strategy in (("base", "traditional_pooled"), ("bstar", "traditional_pooled_bstar")):
        for part, X, rows in zip(("train", "test"), data.matrices[strategy], (data.train, data.held)):
            mine = algorithms.one_column_per_category(X).set_index(pd.Index(rows["video_id"], name="video_id"))
            saved = pd.read_parquet(Path(run4_dir) / f"models/inputs_{kind}_{part}.parquet")
            if set(mine.columns) != set(saved.columns) | set(TEXT) or len(mine.columns) != len(saved.columns) + len(TEXT):
                raise Run5Error(f"run 5 {kind} {part} inputs are not the run 4 inputs plus the 20 text columns")
            if list(mine.index) != list(saved.index) or not np.allclose(
                    mine[list(saved.columns)].to_numpy(dtype="float64"), saved.to_numpy(dtype="float64"), equal_nan=True):
                raise Run5Error(f"run 5 {kind} {part} inputs differ from the saved run 4 inputs")


# Planned work (--dry-run) ---------------------------------------------------------------------

def _fits(train: pd.DataFrame, held: pd.DataFrame) -> dict[str, int]:
    """About how many models one setting of each strategy fits on one fold (fallbacks fit none)."""
    trained = train.groupby("channel_id")[LABEL].agg(["size", "nunique"])
    held_channels = sorted(held["channel_id"].unique())
    own = sum(1 for c in held_channels if c in trained.index and trained.at[c, "size"] >= tuning.strategies.MIN_CHANNEL_TRAIN
              and trained.at[c, "nunique"] == 2)
    pooled = int(train[LABEL].nunique() == 2)
    return {s: own if s == "channel_only" else pooled if s.startswith("traditional_pooled") else len(held_channels)
            for s in COLUMNS}


def planned_fits(obs: pd.DataFrame, periods, cutoff, algorithm=None) -> dict[str, int]:
    algorithm = algorithm or ALGORITHM
    known = obs[obs["observed_at"] < periods.test_start]
    rows = dataset.labelled(dataset.build_dataset(known, periods.test_start)[0])
    folds = [(rows[rows["published_at"] < f.train_end], rows[(rows["published_at"] >= f.start) & (rows["published_at"] < f.end)])
             for f in split.rolling_folds(periods)]
    fold = final.final_fold(periods, cutoff)
    every = dataset.labelled(dataset.build_dataset(obs, cutoff)[0])
    last = (every[every["published_at"] < fold.train_end],
            every[(every["published_at"] >= fold.start) & (every["published_at"] < fold.end)])
    options = {s: len(tuning.settings(algorithm.grid, s)) for s in COLUMNS}
    tuned = sum(options[s] * n for train, held in folds for s, n in _fits(train, held).items())
    out = {"tuning": tuned, "threshold": sum(_fits(*folds[-1]).values()), "final": sum(_fits(*last).values()),
           "tuning_tasks": sum(options[s] * len(folds) for s in COLUMNS), "test_videos": len(last[1]),
           "train_videos": len(last[0])}
    out["total"] = out["tuning"] + out["threshold"] + out["final"]
    return out


# The run --------------------------------------------------------------------------------------

def with_text(table: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    return text_features.join_text_features(table, features)


def tune(prepared: list, algorithm=None, name: str = MAIN, jobs: int = 1,
         log: Callable[[str], None] = lambda text: None) -> pd.DataFrame:
    """tuning.tune, one strategy at a time so that progress can be shown: the same rows in the same order."""
    algorithm = algorithm or ALGORITHM
    grids = []
    for n, strategy in enumerate(COLUMNS, 1):
        options = tuning.settings(algorithm.grid, strategy)
        tasks = [(i, setting, f) for i, setting in enumerate(options) for f in range(len(prepared))]
        started = time.monotonic()
        scored = Parallel(n_jobs=jobs)(delayed(tuning.score)(strategy, setting, prepared[f], algorithm.fit_for)
                                       for _, setting, f in tasks)
        grids.append(pd.DataFrame([{
            "algorithm": name, "strategy": strategy, "setting": i, "settings": tuning.setting_text(setting), "fold": f + 1,
            "train_rows": len(prepared[f].train),
            **evaluate.ranking_metrics(rows[LABEL].to_numpy(), rows["score"].to_numpy()),
            PRIMARY: evaluate.mean_channel_auc(rows, LABEL)} for (i, setting, f), rows in zip(tasks, scored)]))
        log(f"tuning {n}/{len(COLUMNS)} {strategy}: {len(options)} settings x {len(prepared)} folds in "
            f"{(time.monotonic() - started) / 60:.1f} min")
    return pd.concat(grids, ignore_index=True)


def tune_and_threshold(obs: pd.DataFrame, features: pd.DataFrame, periods, algorithm=None, jobs: int = 1,
                       log: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Tuning on the three folds and the validation scores for the threshold. Every observation from the test
    start on is dropped first, as in run 3 and classification.py."""
    algorithm = algorithm or ALGORITHM
    known = obs[obs["observed_at"] < periods.test_start]
    table = with_text(dataset.build_dataset(known, periods.test_start)[0], features)
    ages = dataset.labels.views_at_age(known, periods.test_start)
    prepared = [tuning.prepare(known, table, ages, fold) for fold in split.rolling_folds(periods)]
    log("folds prepared (test week dropped)")
    grid = tune(prepared, algorithm, MAIN, jobs, log)
    chosen = tuning.choose(grid, sorted(grid["fold"].unique()))
    setting = {s: tuning.settings(algorithm.grid, s)[chosen.at[(MAIN, s), "setting"]] for s in COLUMNS}
    validation = pd.concat([tuning.score(s, setting[s], prepared[-1], algorithm.fit_for).assign(strategy=s)
                            for s in COLUMNS], ignore_index=True)
    log("validation week scored with the chosen settings (for the threshold)")
    return {"prepared": prepared, "grid": grid, "chosen": chosen, "setting": setting, "validation": validation}


def run(obs: pd.DataFrame, features: pd.DataFrame, periods, cutoff, algorithm=None, jobs: int = 1,
        log: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    algorithm = algorithm or ALGORITHM
    tuned = tune_and_threshold(obs, features, periods, algorithm, jobs, log)
    prepared, grid, chosen, setting, validation = (tuned[k] for k in ("prepared", "grid", "chosen", "setting", "validation"))
    # Final: train before 22 Nov 2026, score the test week once (final.run without its cold start).
    fold = final.final_fold(periods, cutoff)
    table_f = with_text(dataset.build_dataset(obs, cutoff)[0], features)
    data = tuning.prepare(obs, table_f, dataset.labels.views_at_age(obs, cutoff), fold)
    parts, fitted = [], []
    for strategy in COLUMNS:
        kept: list = []
        rows = tuning.score(strategy, setting[strategy], data, final.keep_models(algorithm.fit_for, kept))
        parts.append(rows.assign(algorithm=MAIN, strategy=strategy))
        scored = rows[rows["source"].str.startswith("model")]
        targets = [final.POOLED] if strategy.startswith("traditional_pooled") else sorted(scored["channel_id"].unique())
        size = scored.groupby("channel_id")["train_rows"].first()
        fitted += [{"strategy": strategy, "channel_id": c, "model": m,
                    "train_rows": len(data.train) if c == final.POOLED else int(size[c])}
                   for c, m in zip(targets, kept, strict=True)]
    predictions = pd.concat(parts, ignore_index=True)
    log(f"test week scored once: {len(data.held)} videos")
    missing = (data.held.groupby(["text_missing", LABEL]).size().rename("videos").reset_index()
               .rename(columns={LABEL: "above_baseline"}))
    return {"algorithm": algorithm, "prepared": prepared, "grid": grid, "chosen": chosen, "validation": validation,
            "data": data,
            "predictions": predictions, "models": fitted, "metrics": tuning.metric_table(predictions),
            "intervals": tuning.intervals(predictions).assign(evaluation="test"),
            "classification": classification.metrics(validation, predictions), "text_missing": missing}


def primary_comparison(run5: pd.DataFrame, run4: pd.DataFrame) -> dict[str, Any]:
    """Run 5 minus run 4 for XGBoost similarity_weighted on the same test videos, with the paired interval."""
    pick = lambda p: (p[(p["algorithm"] == MAIN) & (p["strategy"] == PRIMARY_STRATEGY)]
                      .set_index("video_id").sort_index())
    five, four = pick(run5), pick(run4)
    if list(five.index) != list(four.index):
        raise Run5Error("run 5 and run 4 did not score the same test videos")
    if not (np.array_equal(five[LABEL].to_numpy(), four[LABEL].to_numpy())
            and np.array_equal(five["channel_id"].to_numpy(), four["channel_id"].to_numpy())):
        raise Run5Error("run 5 and run 4 differ in the labels or channels of the test videos")
    counted = evaluate.channel_metrics(five.reset_index(), LABEL)["counted"]
    if not counted.any():
        raise Run5Error("no test channel has at least 10 scored videos and both classes")
    y, channels = five[LABEL].to_numpy(), five["channel_id"].to_numpy()
    span = evaluate.bootstrap_difference(y, channels, five["score"].to_numpy(), four["score"].to_numpy())
    return {"algorithm": MAIN, "strategy": PRIMARY_STRATEGY, "metric": PRIMARY,
            "run5": evaluate.mean_channel_auc(five.reset_index(), LABEL),
            "run4": evaluate.mean_channel_auc(four.reset_index(), LABEL),
            "difference": span["difference"], "low": span["low"], "high": span["high"], "channels": span["channels"],
            "videos": len(five), "replicates": evaluate.REPLICATES, "seed": evaluate.SEED,
            "text_helps": bool(span["low"] > 0), "text_hurts": bool(span["high"] < 0),
            "rule": "\"Text-style features help\" only if the 95% interval of run 5 minus run 4 is entirely above 0"}


def verdict(primary: Mapping[str, Any]) -> str:
    if primary["text_helps"]:
        return "met: the interval is entirely above 0"
    if primary["text_hurts"]:
        return "not met: the interval is entirely below 0"
    return "not met: the interval includes 0"


def shap_text_share(run_dir: Path, strategy: str = PRIMARY_STRATEGY):
    """Mean |SHAP| per feature (categories joined) of the saved run 5 models, and the share of the total on text."""
    e = explain.explain(Path(run_dir), strategy)  # stops if the SHAP values do not add up to the saved scores
    importance = explain.importance(e.values)["all"].sort_values(ascending=False)
    return importance, float(importance[list(TEXT)].sum() / importance.sum()), e


# Output ---------------------------------------------------------------------------------------

def summary_markdown(result: Mapping[str, Any], primary: Mapping[str, Any], share: float, importance: pd.Series,
                     run4_metrics: pd.DataFrame, freeze_id: str) -> str:
    table = lambda df: evaluate.markdown(df.reset_index(drop=True))
    overall = result["metrics"][result["metrics"]["scope"] == "overall"].set_index("strategy")
    four = run4_metrics[(run4_metrics["scope"] == "overall") & (run4_metrics["algorithm"] == MAIN)].set_index("strategy")
    side = pd.DataFrame({"strategy": list(COLUMNS),
                         **{f"run 5 {c}": [overall.at[s, c] for s in COLUMNS] for c in (PRIMARY, "roc_auc", "pr_auc")},
                         **{f"run 4 {c}": [four.at[s, c] if s in four.index else np.nan for s in COLUMNS]
                            for c in (PRIMARY, "roc_auc", "pr_auc")},
                         "settings": [result["chosen"].at[(MAIN, s), "settings"] for s in COLUMNS]})
    span = result["intervals"][["comparison", "difference", "low", "high"]]
    classes = result["classification"][["strategy", "threshold", "accuracy", "balanced_accuracy", "precision", "recall",
                                        "f1", "predicted_positive_rate"]]
    top = importance.head(10).rename("mean |SHAP|").reset_index().rename(columns={"index": "feature"})
    data = result["data"]
    return "\n\n".join([
        f"# Run 5: text-style features ({freeze_id})",
        "Pre-registered in docs/component_1_run5_plan.md. An added experiment, reported beside run 4; run 4 and the "
        "holdout result stay the main results.",
        f"**{SEEN}**", f"**{ASSUMPTION}**",
        f"XGBoost only. Trained on {len(data.train)} labelled videos, tested on {len(data.held)}. Inputs: the run 4 inputs "
        "plus the 20 text-style features.",
        "## Primary comparison",
        table(pd.DataFrame([{"comparison": "run 5 - run 4", "strategy": PRIMARY_STRATEGY, "run 5": primary["run5"],
                             "run 4": primary["run4"], "difference": primary["difference"], "low": primary["low"],
                             "high": primary["high"], "channels": primary["channels"], "videos": primary["videos"]}])),
        f"Paired bootstrap, {primary['replicates']} resamples of videos within each counted channel, seed "
        f"{primary['seed']}. \"Text-style features help\": **{verdict(primary)}**.",
        "## Secondary, described, not tested", "### Test week, beside run 4", table(side),
        "### Run 5 paired intervals between strategies", table(span),
        "### Classes at the run 5 thresholds (from the validation week)", table(classes),
        "### Test videos without text, by class", table(result["text_missing"]),
        f"### SHAP ({PRIMARY_STRATEGY}): share of mean |SHAP| on the 20 text columns: {share:.3f}", table(top),
        "The intervals are not corrected for the number of comparisons. None of these changes the primary rule.",
    ]) + "\n"


def write_results(result: Mapping[str, Any], primary: Mapping[str, Any], manifest: Mapping[str, Any],
                  text_manifest: Mapping[str, Any], run4_dir: Path, out_dir: Path, reproduced: int,
                  log: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Every file to a temporary folder, SHAP from the saved models there, then the folder is renamed."""
    check_out_dir(out_dir, run4_dir)
    tmp = Path(out_dir).with_name(f".{Path(out_dir).name}.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for name, key in (("tuning_grid", "grid"), ("validation_scores", "validation"), ("test_predictions", "predictions"),
                      ("test_metrics", "metrics"), ("bootstrap_intervals", "intervals"),
                      ("classification_metrics", "classification"), ("text_missing_test", "text_missing")):
        result[key].to_csv(tmp / f"{name}.csv", index=False)
    result["data"].similarity.to_csv(tmp / "channel_similarity.csv")
    grid = result["algorithm"].grid
    chosen = {s: {**tuning.settings(grid, s)[result["chosen"].at[(MAIN, s), "setting"]],
                  "mean_roc_auc": float(result["chosen"].at[(MAIN, s), "mean_roc_auc"])} for s in COLUMNS}
    thresholds = result["classification"].set_index("strategy")["threshold"]
    (tmp / "settings.json").write_text(json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"], "algorithm": MAIN,
        "seed": algorithms.SEED, "rule": "overall ROC-AUC averaged over the three folds; a tie takes the first setting",
        "folds": json.loads(tuning.fold_table(result["prepared"]).to_json(orient="records")),
        "final_run_settings": chosen, "thresholds": {s: float(thresholds[s]) for s in COLUMNS},
    }, indent=2) + "\n", encoding="utf-8")
    final.write_models(result, tmp / "models")
    log("models saved; computing SHAP")
    importance, share, e = shap_text_share(tmp)
    (tmp / "shap").mkdir()
    importance.rename("mean_abs_shap").rename_axis("feature").to_csv(tmp / "shap/shap_importance_similarity_weighted.csv")
    e.values.assign(base_value=e.base, channel_id=e.rows["channel_id"], score=e.rows["score"]).to_csv(
        tmp / "shap/shap_values_similarity_weighted.csv")
    primary = {**primary, "shap_text_share": share}
    (tmp / "primary_comparison.json").write_text(json.dumps(primary, indent=2) + "\n", encoding="utf-8")
    data = result["data"]
    (tmp / "run.json").write_text(json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"],
        "text_file": {"parquet": text_manifest["files"]["parquet"], "parquet_sha256": text_manifest["files"]["parquet_sha256"],
                      "content_sha256": text_manifest["content_sha256"]},
        "plan": "docs/component_1_run5_plan.md", "git_commit": dataset.freeze.git_commit(), "seed": algorithms.SEED,
        "algorithm": MAIN, "primary_metric": PRIMARY, "test_period_used": True, "test_week_reused": SEEN,
        "assumption": ASSUMPTION, "run4_scores_reproduced": reproduced, "inputs": "run 4 inputs plus " + ", ".join(TEXT),
        "versions": {p: importlib.metadata.version(p) for p in ("xgboost", "scikit-learn", "shap", "pandas", "numpy")},
        "train_before": data.fold.train_end.isoformat(), "test_start": data.fold.start.isoformat(),
        "cutoff": data.fold.end.isoformat(), "train_videos": len(data.train), "test_videos": len(data.held),
        "settings": {s: result["chosen"].at[(MAIN, s), "settings"] for s in COLUMNS},
    }, indent=2) + "\n", encoding="utf-8")
    run4_metrics = pd.read_csv(Path(run4_dir) / "test_metrics.csv")
    (tmp / "summary.md").write_text(summary_markdown(result, primary, share, importance, run4_metrics,
                                                     manifest["freeze_id"]), encoding="utf-8")
    tmp.rename(out_dir)
    return primary


# Command line ---------------------------------------------------------------------------------

def main(argv: list[str] | None = None, log: Callable[[str], None] = _log) -> int:
    parser = argparse.ArgumentParser(description="Run 5: run 4 with the 20 text-style features, XGBoost only.")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every check and count the model fits; train nothing, write nothing")
    parser.add_argument("--jobs", type=int, default=JOBS, help=f"processes for tuning (default {JOBS})")
    args = parser.parse_args(argv)
    errors = (Run5Error, text_features.TextError, dataset.freeze.FreezeError, text_features.freeze.FreezeError)
    try:
        log("1/6 checking the plan and loading the verified freeze")
        check_plan()
        obs, manifest = dataset.freeze.load_frozen()
        folder = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"]
        run4_dir, out_dir = folder / RUN4, folder / RUN_NAME
        check_out_dir(out_dir, run4_dir)
        check_run4(run4_dir, manifest)
        log("2/6 checking the Derana text file against its manifest and the freeze")
        text_table, text_manifest, source = text_features.load_derana_text()
        if source["content_sha256"] != manifest["content_sha256"]:
            raise Run5Error("the text file was made for another freeze")
        log("3/6 checking that the saved run 4 models reproduce the run 4 test scores")
        reproduced = reproduce_run4(run4_dir)
        log(f"run 4 reproduced: {reproduced} test scores")
        cutoff = dataset.freeze.manifest_cutoff(manifest)
        if args.dry_run:
            log("counting the planned model fits (nothing is trained)")
            fits = planned_fits(obs, PERIODS, cutoff)
            low, high = (fits["total"] * s / max(args.jobs, 1) / 60 for s in SECONDS_PER_FIT)
            print(f"dry run: all checks passed; nothing trained, nothing written")
            print(f"text file: {text_manifest['files']['parquet']}, {text_table.num_rows} videos; inputs: run 4 plus "
                  f"{len(TEXT)} text columns")
            print(f"model fits, about: {fits['total']} (tuning {fits['tuning']} in {fits['tuning_tasks']} setting x "
                  f"fold tasks, threshold {fits['threshold']}, final {fits['final']})")
            print(f"final run: {fits['train_videos']} training videos, {fits['test_videos']} test videos")
            print(f"rough time: {low:.0f} to {high:.0f} minutes with {args.jobs} processes "
                  f"({SECONDS_PER_FIT[0]} to {SECONDS_PER_FIT[1]} s per fit), plus a few minutes for data and SHAP")
            return 0
        log("4/6 computing the text features and tuning on the three folds")
        features = text_features.text_features(text_table)
        result = run(obs, features, PERIODS, cutoff, ALGORITHM, args.jobs, log)
        log("5/6 checking run 5 inputs against run 4 and making the primary comparison")
        check_same_inputs_as_run4(result["data"], run4_dir)
        primary = primary_comparison(result["predictions"], read_predictions(run4_dir))
        log("6/6 writing results")
        primary = write_results(result, primary, manifest, text_manifest, run4_dir, out_dir, reproduced, log)
    except errors as exc:
        print(f"run 5 refused: {exc}", file=sys.stderr)
        return 2
    print(f"Primary result ({MAIN} {PRIMARY_STRATEGY}, {PRIMARY}, {primary['channels']} test-week channels, "
          f"{primary['videos']} videos; the test week is reused):")
    print(f"  run 5 {primary['run5']:.3f}, run 4 {primary['run4']:.3f}, run 5 - run 4 {primary['difference']:+.3f} "
          f"(95% interval {primary['low']:.3f} to {primary['high']:.3f})")
    print(f"  \"Text-style features help\": {verdict(primary)}")
    shown = out_dir.relative_to(ROOT).as_posix() if ROOT in out_dir.resolve().parents else out_dir.name
    print(f"written to {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
