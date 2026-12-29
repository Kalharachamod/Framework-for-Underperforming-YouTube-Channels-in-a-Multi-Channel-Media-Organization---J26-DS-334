"""Holdout run 5 (plan step 8): the holdout test of 28 Dec 2026 repeated once with the saved run 5 models.

Every rule is fixed in docs/component_1_run5_plan.md, "Holdout run 5 (secondary)", written before any run 5
result existed. The original holdout result (run4_final/holdout/) stays primary; this is a second look at the
same videos (SEEN). Every rule of "Holdout test: pre-registered" applies unchanged except the models and inputs,
so the code of holdout.py is reused from a private copy:

- B: each holdout channel scored by the saved run 5 similarity_weighted model of its most similar Derana channel.
  The neighbours are computed as by holdout.py and must equal those it recorded, or the script refuses.
- A: the saved run 5 traditional_pooled model. channel_only: the all-channel training positive rate.
- Videos, label and counted channels as pre-registered (holdout.holdout_videos, evaluate.channel_metrics).
- Inputs: the run 4 inputs built as by holdout.py, plus the 20 text-style features of the verified holdout text
  file (text_features.load_holdout_text), joined by video_id. Nothing is trained or tuned here.
- Threshold: the run 5 similarity_weighted threshold from the Derana validation week (0.372174), not re-tuned.
- Intervals: 5,000 resamples of videos within each counted channel, seed 42, paired (evaluate.bootstrap_difference).

Rules, reported whatever the result: "B generalizes (run 5)" if the lower end of B's interval is above 0.5;
"Similarity helps on the holdout (run 5)" if the B minus A interval is entirely above 0; "Text-style features help
on the holdout" if the interval of B (run 5) minus B (run 4), on the same videos, is entirely above 0. With no
counted channel no interval is defined and no claim is made.

Order (also with --dry-run, which stops before the run 5 models score the holdout and writes nothing):
1. the plan section is in place; run5_text/holdout/ does not exist; run 4 and run 5 were made on the verified
   training freeze; the original holdout result was made on that freeze and on the verified export; the hashes
   holdout.py required are still in docs/component_1_model_data.md; both thresholds are the recorded ones;
2. run 4 on Derana, as holdout.py checks it (inputs, saved models, similarity), before any holdout row;
3. the Derana text file and run 5 on Derana: the inputs built here equal the saved run 5 inputs, the saved run 5
   models reproduce the saved run 5 test scores, and the run 5 neighbour candidates and similarity equal run 4's;
4. the verified holdout export is read and the run 4 holdout scores are recomputed from the saved run 4 models
   (holdout.holdout_side). They must reproduce the recorded result (primary 0.555, intervals, rules, metrics,
   classes and the anonymized channel rows) before anything else is done;
5. the run 5 neighbours equal the recorded ones, the videos are the same;
6. the holdout text file is verified and the run 5 holdout inputs are built; their run 4 columns equal holdout.py's;
7. the holdout is scored once with the run 5 models and run5_text/holdout/ is written once (through a temporary
   folder renamed at the end).

Of the original holdout folder only run.json, metrics.csv, classification.csv and channels.csv are read (all
anonymized). Its predictions.csv, the key, is never read. The output is anonymized as channel 1..n with the
numbering of the original holdout test (channel id byte order, holdout.anonymous); only this run's own
predictions.csv (git-ignored, like the original) holds the key. No title, description or tag is printed or
written: only the 20 numeric features enter the models. No database, .env or network.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/holdout_run5.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/modeling/holdout_run5.py
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
holdout = _load("c1_holdout_for_holdout_run5", HERE / "holdout.py")
final, tuning, dataset, algorithms, evaluate = holdout.final, holdout.tuning, holdout.dataset, holdout.algorithms, holdout.evaluate
strategies, evaluation = holdout.strategies, holdout.evaluation
text_features = _load("c1_text_features_for_holdout_run5", HERE.parent / "preprocessing" / "text_features.py")

RUN4, RUN5, OUT_NAME = holdout.RUN_NAME, "run5_text", "holdout"
LABEL, SIMILARITY, POOLED_STRATEGY, CHANNEL_ONLY = holdout.LABEL, holdout.SIMILARITY, holdout.POOLED_STRATEGY, holdout.CHANNEL_ONLY
TEXT = tuple(text_features.FEATURE_COLUMNS)
COLUMNS = (*holdout.BASE, *TEXT)  # the run 5 inputs before one column per category: run 4's, then the 20 text columns
RUN4_THRESHOLD = holdout.THRESHOLD  # 0.432139, run 4, pre-registered for the original holdout test
RUN5_THRESHOLD = 0.37217405438423157  # run5_text/classification_metrics.csv, similarity_weighted (Derana validation week)
RECORDED_PRIMARY = 0.555  # the original holdout test, B, mean per-channel ROC-AUC (run4_final/holdout/run.json)
TOLERANCE = holdout.TOLERANCE  # scores of saved models against saved scores
EXACT = 1e-9  # recomputed results against recorded results: the same code on the same data
ROOT = dataset.freeze.ROOT
PLAN = ROOT / "docs/component_1_run5_plan.md"
MODEL_DOC = holdout.MODEL_DOC
PLAN_SECTION = "## Holdout run 5 (secondary)"
RECORDED = ("run.json", "metrics.csv", "classification.csv", "channels.csv")  # the only files read from run4_final/holdout/
KEY_FILE = "predictions.csv"  # written here (git-ignored); the original one is never read
SEEN = ("The holdout is no longer unseen: it was scored on 28 Dec 2026 with the run 4 models, and that result was known "
        "when the text features were chosen. This is a second look at the same videos; the original holdout result "
        "stays primary.")
ASSUMPTION = ("The title, description and tags fetched on 29 Dec 2026 are assumed to be those of the upload day. "
              "Edits and deletions after publication can carry later information into the features.")


class HoldoutRun5Error(Exception):
    """The holdout run 5 was refused before anything was written. The message holds no text and no channel id."""


def _log(text: str) -> None:
    print(f"[holdout run 5] {text}", flush=True)


# Gates ----------------------------------------------------------------------------------------

def check_plan(path: Path | None = None) -> None:
    path = path or PLAN
    if PLAN_SECTION not in (path.read_text(encoding="utf-8") if path.is_file() else ""):
        raise HoldoutRun5Error("the section \"Holdout run 5 (secondary)\" is missing from docs/component_1_run5_plan.md")


def check_out_dir(out_dir: Path, run4_dir: Path) -> None:
    out, four = Path(out_dir).resolve(), Path(run4_dir).resolve()
    if out == four or four in out.parents or out in four.parents:
        raise HoldoutRun5Error("the holdout run 5 must not write into run4_final/")
    if out.exists():
        raise HoldoutRun5Error(f"{RUN5}/{OUT_NAME}/ exists: the holdout run 5 is scored once")


def check_made_on(run_dir: Path, manifest: Mapping[str, Any], what: str) -> dict[str, Any]:
    path = Path(run_dir) / "run.json"
    if not path.is_file():
        raise HoldoutRun5Error(f"{what} has no run.json")
    info = json.loads(path.read_text(encoding="utf-8"))
    if info.get("content_sha256") != manifest["content_sha256"]:
        raise HoldoutRun5Error(f"{what} was made on another freeze")
    return info


def read_recorded(holdout_dir: Path, name: str):
    """One anonymized file of the original holdout test. The key (predictions.csv) is refused."""
    if name not in RECORDED:
        raise HoldoutRun5Error(f"{name} of the original holdout test is not read")
    path = Path(holdout_dir) / name
    if not path.is_file():
        raise HoldoutRun5Error(f"the original holdout test has no {name}")
    if name.endswith(".json"):
        return json.loads(path.read_text(encoding="utf-8"))
    return pd.read_csv(path)


def strategy_threshold(run_dir: Path, recorded: float, what: str) -> float:
    """The similarity_weighted threshold of a run, from its validation week; it must be the recorded one."""
    path = Path(run_dir) / "classification_metrics.csv"
    if not path.is_file():
        raise HoldoutRun5Error(f"{what} has no classification_metrics.csv")
    threshold = float(pd.read_csv(path).set_index("strategy").at[SIMILARITY, "threshold"])
    if not abs(threshold - recorded) <= 1e-6:
        raise HoldoutRun5Error(f"the {what} threshold is not the recorded {recorded:.6f}")
    return threshold


def run5_threshold(run5_dir: Path) -> float:
    threshold = strategy_threshold(run5_dir, RUN5_THRESHOLD, "run 5")
    settings = Path(run5_dir) / "settings.json"
    saved = json.loads(settings.read_text(encoding="utf-8")).get("thresholds", {}) if settings.is_file() else {}
    if SIMILARITY not in saved or not abs(float(saved[SIMILARITY]) - threshold) <= EXACT:
        raise HoldoutRun5Error("the run 5 threshold in settings.json differs from classification_metrics.csv")
    return threshold


# Inputs ---------------------------------------------------------------------------------------

def text_inputs(train: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """holdout.model_inputs with the run 5 columns: categories fixed by the Derana training rows, then the 20
    text features as floats (NaN stays NaN). Both frames must already hold the text features."""
    outcomes = [c for c in dataset.OUTCOME_COLUMNS]
    _, scored = strategies.design(train.drop(columns=outcomes), rows.drop(columns=outcomes), COLUMNS)
    return algorithms.one_column_per_category(scored).set_index(pd.Index(rows["video_id"], name="video_id"))


def check_saved_inputs(mine: pd.DataFrame, saved: pd.DataFrame, what: str) -> None:
    if list(mine.columns) != list(saved.columns):
        raise HoldoutRun5Error(f"the {what} inputs built here do not have the saved run 5 columns")
    if set(mine.index) != set(saved.index) or not np.allclose(
            mine.loc[saved.index].to_numpy(dtype="float64"), saved.to_numpy(dtype="float64"), equal_nan=True):
        raise HoldoutRun5Error(f"the {what} inputs built here differ from the saved run 5 inputs")


def check_run4_plus_text(columns: list[str], run4_columns: list[str]) -> None:
    """The run 5 columns are the run 4 columns, in their order, plus the 20 text columns (one column per category
    puts the category columns last, so the text columns come before them)."""
    if ([c for c in columns if c not in TEXT] != list(run4_columns) or sorted(c for c in columns if c in TEXT) != sorted(TEXT)
            or len(columns) != len(run4_columns) + len(TEXT)):
        raise HoldoutRun5Error("the saved run 5 inputs are not the run 4 inputs plus the 20 text columns")


def load_models(run_dir: Path) -> tuple[dict[str, Any], Any, pd.DataFrame]:
    """The saved similarity_weighted models by channel and the pooled model (holdout.model_files' rule)."""
    index = holdout.model_files(pd.read_csv(Path(run_dir) / "models/index.csv", dtype={"channel_id": str}))
    models = {e.channel_id: holdout._booster(Path(run_dir) / "models" / e.file)
              for e in index.itertuples() if e.strategy == SIMILARITY}
    pooled = holdout._booster(Path(run_dir) / "models" / index.loc[index["strategy"] == POOLED_STRATEGY, "file"].item())
    return models, pooled, index


def reproduce_scores(models: Mapping[str, Any], pooled, inputs: pd.DataFrame, predictions: pd.DataFrame) -> int:
    """Every saved XGBoost similarity_weighted and traditional_pooled test score that came from a model, from the
    saved model and the saved inputs."""
    saved = predictions[(predictions["algorithm"] == final.MAIN) & predictions["source"].astype(str).str.startswith("model")]
    checked = 0
    for strategy in (SIMILARITY, POOLED_STRATEGY):
        rows = saved[saved["strategy"] == strategy]
        if rows.empty:
            raise HoldoutRun5Error(f"the saved run 5 test scores have no {strategy} model score")
        if strategy == SIMILARITY:
            if not set(rows["channel_id"]) <= set(models):
                raise HoldoutRun5Error("a saved run 5 similarity_weighted test score has no saved model")
            computed = np.concatenate([holdout.predict(models[c], inputs.loc[r["video_id"]]) for c, r in
                                       rows.groupby("channel_id", sort=True)])
            expected = np.concatenate([r["score"].to_numpy() for _, r in rows.groupby("channel_id", sort=True)])
        else:
            computed, expected = holdout.predict(pooled, inputs.loc[rows["video_id"]]), rows["score"].to_numpy()
        if not np.allclose(computed, expected, rtol=0, atol=TOLERANCE):
            raise HoldoutRun5Error(f"the saved run 5 {strategy} models do not reproduce the saved run 5 test scores")
        checked += len(rows)
    return checked


def run5_derana_side(obs_d: pd.DataFrame, cutoff_d, run5_dir: Path, features_d: pd.DataFrame,
                     side4: Mapping[str, Any]) -> dict[str, Any]:
    """The saved run 5 models and the Derana training rows with text, after checking run 5 on Derana. Reads no
    holdout data."""
    run5_dir = Path(run5_dir)
    models, pooled, index = load_models(run5_dir)
    if sorted(models) != sorted(side4["models"]):
        raise HoldoutRun5Error("run 5 has other similarity_weighted channels than run 4, so the neighbours could differ")
    table_d = text_features.join_text_features(dataset.build_dataset(obs_d, cutoff_d)[0], features_d)
    train, held = holdout.derana_parts(table_d, cutoff_d)
    saved_train = pd.read_parquet(run5_dir / "models/inputs_base_train.parquet")
    saved_test = pd.read_parquet(run5_dir / "models/inputs_base_test.parquet")
    check_saved_inputs(text_inputs(train, train), saved_train, "Derana training")
    check_saved_inputs(text_inputs(train, held), saved_test, "Derana test")
    check_run4_plus_text(list(saved_test.columns), side4["columns"])
    predictions = pd.read_csv(run5_dir / "test_predictions.csv", dtype={"video_id": str, "channel_id": str})
    reproduced = reproduce_scores(models, pooled, saved_test, predictions)
    saved_similarity = pd.read_csv(run5_dir / "channel_similarity.csv", index_col=0)
    mine = holdout.similarity_to(side4["profiles"], side4["profiles"])
    if (not set(saved_similarity.index) <= set(mine.index) or not set(saved_similarity.columns) <= set(mine.columns)
            or not np.allclose(mine.loc[saved_similarity.index, saved_similarity.columns], saved_similarity.to_numpy(),
                               atol=TOLERANCE)):
        raise HoldoutRun5Error("the run 5 Derana similarity differs from run 4's")
    base_rate = float(train[LABEL].mean())
    if base_rate != side4["base_rate"]:
        raise HoldoutRun5Error("the run 5 training rows differ from run 4's")
    return {"models": models, "pooled": pooled, "index": index, "train": train, "columns": list(saved_test.columns),
            "base_rate": base_rate, "reproduced": reproduced, "test_videos": len(held)}


# Run 4 recomputed on the holdout --------------------------------------------------------------

def _same_table(mine: pd.DataFrame, saved: pd.DataFrame, what: str) -> None:
    mine = mine.reset_index(drop=True)
    if list(mine.columns) != list(saved.columns) or len(mine) != len(saved):
        raise HoldoutRun5Error(f"the recomputed run 4 holdout {what} has other rows or columns than the recorded one")
    for column in saved.columns:
        a, b = mine[column], saved[column]
        if pd.api.types.is_bool_dtype(b) or not pd.api.types.is_numeric_dtype(b):
            same = a.astype(str).tolist() == b.astype(str).tolist()
        else:
            same = np.allclose(pd.to_numeric(a, errors="coerce").to_numpy(dtype="float64"), b.to_numpy(dtype="float64"),
                               rtol=0, atol=EXACT, equal_nan=True)
        if not same:
            raise HoldoutRun5Error(f"the recomputed run 4 holdout {what} differs from the recorded one ({column})")


def _same_number(a, b) -> bool:
    a, b = float(a), float(b)
    return (np.isnan(a) and np.isnan(b)) or abs(a - b) <= EXACT


def check_run4_reproduced(result4: Mapping[str, Any], recorded: Mapping[str, Any], names: Mapping[str, str],
                          expected: float = RECORDED_PRIMARY) -> None:
    """The run 4 holdout result recomputed here must be the recorded one: the primary metric (0.555), both
    intervals, both rules, the metrics, the classes and the anonymized channel rows with their neighbours."""
    run = recorded["run.json"]
    estimate = result4["intervals"]["b"]["estimate"]
    if not np.isfinite(estimate) or round(float(estimate), 3) != expected:
        raise HoldoutRun5Error(f"the recomputed run 4 holdout primary metric is {float(estimate):.3f}, not {expected:.3f}")
    if round(float(run["intervals"]["b"]["estimate"]), 3) != expected:
        raise HoldoutRun5Error(f"the recorded holdout primary metric is not {expected:.3f}")
    for part in ("b", "b_minus_a"):
        if set(run["intervals"][part]) != set(result4["intervals"][part]) or not all(
                _same_number(result4["intervals"][part][k], v) for k, v in run["intervals"][part].items()):
            raise HoldoutRun5Error(f"the recomputed run 4 holdout interval ({part}) differs from the recorded one")
    if dict(result4["decisions"]) != dict(run["decisions"]):
        raise HoldoutRun5Error("the recomputed run 4 holdout rules differ from the recorded ones")
    if not _same_number(result4["threshold"], run["threshold"]):
        raise HoldoutRun5Error("the run 4 threshold differs from the one the holdout test used")
    _same_table(result4["overall"], recorded["metrics.csv"], "metrics")
    _same_table(result4["classification"], recorded["classification.csv"], "classes")
    per_channel = result4["per_channel"].assign(neighbour=result4["per_channel"]["neighbour"].map(lambda c: names.get(c, c)))
    _same_table(per_channel, recorded["channels.csv"], "channel rows (numbering or neighbours)")


def check_neighbours(neighbours5: pd.DataFrame, neighbours4: pd.DataFrame) -> None:
    """The run 5 neighbours must be those holdout.py used (and recorded): same channels, neighbours, similarity."""
    a, b = neighbours5.reset_index(drop=True), neighbours4.reset_index(drop=True)
    if (list(a["channel_id"]) != list(b["channel_id"]) or list(a["neighbour"]) != list(b["neighbour"])
            or list(a["profile_missing"]) != list(b["profile_missing"])
            or not np.allclose(a["similarity"].to_numpy(dtype="float64"), b["similarity"].to_numpy(dtype="float64"),
                               rtol=0, atol=EXACT)):
        raise HoldoutRun5Error("the run 5 neighbours differ from those recorded by holdout.py")


def holdout_rows(obs_h: pd.DataFrame, cutoff_h, scored4: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The holdout table and the pre-registered videos, which must be the videos run 4 scored, in the same order."""
    table_h, _ = dataset.build_dataset(obs_h, cutoff_h)
    videos = holdout.holdout_videos(table_h).reset_index(drop=True)
    if (list(videos["video_id"]) != list(scored4["video_id"])
            or not np.array_equal(videos[LABEL].to_numpy(), scored4[LABEL].to_numpy())
            or list(videos["channel_id"]) != list(scored4["channel_id"])):
        raise HoldoutRun5Error("the holdout videos differ from those the run 4 holdout scores were recomputed on")
    return table_h, videos


def run5_neighbours(obs_h: pd.DataFrame, table_h: pd.DataFrame, videos: pd.DataFrame, side4: Mapping[str, Any],
                    side5: Mapping[str, Any]) -> pd.DataFrame:
    """holdout.py's neighbour rule with the run 5 candidates (the channels with a saved run 5 model)."""
    profiles_h = holdout.holdout_profiles(obs_h, table_h, list(side4["profiles"].columns), videos["channel_id"].unique())
    return holdout.nearest(holdout.similarity_to(profiles_h, side4["profiles"]), list(side5["models"]))


def run5_holdout_inputs(videos: pd.DataFrame, features_h: pd.DataFrame, side4: Mapping[str, Any],
                        side5: Mapping[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The holdout videos with the text features, and the run 5 inputs. The run 4 columns must equal the inputs
    holdout.py builds; the rest are the 20 text columns."""
    videos_t = text_features.join_text_features(videos, features_h)
    X5 = text_inputs(side5["train"], videos_t)
    if list(X5.columns) != side5["columns"]:
        raise HoldoutRun5Error("the run 5 holdout inputs do not have the saved run 5 models' columns")
    X4 = holdout.model_inputs(side4["train"], videos)
    if list(X4.columns) != side4["columns"] or list(X4.index) != list(X5.index) or not np.allclose(
            X5[list(X4.columns)].to_numpy(dtype="float64"), X4.to_numpy(dtype="float64"), equal_nan=True):
        raise HoldoutRun5Error("the run 4 columns of the run 5 holdout inputs differ from holdout.py's inputs")
    return videos_t, X5


# Scores, metrics and rules --------------------------------------------------------------------

def score_run5(videos_t: pd.DataFrame, X5: pd.DataFrame, neighbours: pd.DataFrame, side5: Mapping[str, Any]) -> pd.DataFrame:
    scored = holdout.score_videos(videos_t, X5, neighbours, side5["models"], side5["pooled"], side5["base_rate"])
    scored["text_missing"] = videos_t.set_index("video_id").loc[scored["video_id"], "text_missing"].to_numpy()
    return scored


def _counted(scored: pd.DataFrame) -> int:
    return int(evaluate.channel_metrics(scored.assign(score=scored[SIMILARITY]), LABEL)["counted"].sum())


def text_difference(scored5: pd.DataFrame, scored4: pd.DataFrame) -> dict[str, float]:
    """B (run 5) minus B (run 4) on the same holdout videos, paired; undefined with no counted channel."""
    if not _counted(scored5):
        return {"difference": np.nan, "low": np.nan, "high": np.nan, "channels": 0}
    return evaluate.bootstrap_difference(scored5[LABEL].to_numpy(), scored5["channel_id"].to_numpy(),
                                         scored5[SIMILARITY].to_numpy(), scored4[SIMILARITY].to_numpy())


def decisions(spans: Mapping[str, Mapping[str, float]], text: Mapping[str, float]) -> dict[str, bool]:
    """The three pre-registered rules; an undefined interval meets none."""
    above = lambda value, bar: bool(np.isfinite(value) and value > bar)
    return {"b_generalizes_run5": above(spans["b"]["low"], 0.5),
            "similarity_helps_on_holdout_run5": above(spans["b_minus_a"]["low"], 0.0),
            "text_helps_on_holdout": above(text["low"], 0.0)}


def evaluate_run5(scored5: pd.DataFrame, result4: Mapping[str, Any], threshold: float) -> dict[str, Any]:
    """Metrics, classes, intervals and rules of the run 5 scores, beside the recomputed run 4 scores."""
    scored4 = result4["scored"]
    for column in ("video_id", "channel_id", LABEL, "neighbour"):
        if list(scored5[column]) != list(scored4[column]):
            raise HoldoutRun5Error(f"run 5 and run 4 differ in the {column} of the holdout videos")
    overall5, per5 = holdout.metric_tables(scored5)
    per4 = result4["per_channel"]
    for column in ("channel", "n", "positives", "counted", "neighbour"):
        if list(per5[column]) != list(per4[column]):
            raise HoldoutRun5Error(f"the run 5 channel rows differ from run 4's in {column}")
    run4_columns = [f"roc_auc_{SIMILARITY}", f"roc_auc_{POOLED_STRATEGY}"]
    per_channel = per5.join(per4.set_index("channel")[run4_columns].add_suffix("_run4"), on="channel")
    metrics = pd.concat([overall5.assign(run="run 5"), result4["overall"].assign(run="run 4 (recomputed)")],
                        ignore_index=True)
    metrics = metrics[["run", *[c for c in metrics.columns if c != "run"]]]
    spans = holdout.intervals(scored5)
    text = text_difference(scored5, scored4)
    missing = (scored5.groupby(["text_missing", LABEL]).size().rename("videos").reset_index()
               .rename(columns={LABEL: "above_baseline"}))
    return {"scored": scored5, "overall": overall5, "metrics": metrics, "per_channel": per_channel,
            "classification": holdout.classification(scored5, threshold), "intervals": {**spans, "text": text},
            "decisions": decisions(spans, text), "threshold": threshold, "text_missing": missing,
            "counted": _counted(scored5)}


# Output ---------------------------------------------------------------------------------------

def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def summary_markdown(result: Mapping[str, Any], result4: Mapping[str, Any], names: Mapping[str, str]) -> str:
    spans, rules, four = result["intervals"], result["decisions"], result4["intervals"]
    channels = result["per_channel"].assign(neighbour=result["per_channel"]["neighbour"].map(lambda c: names.get(c, c)))
    row = lambda measure, s, key="difference", plus=0.0: {
        "measure": measure, "estimate": s[key] + plus, "low": s["low"] + plus, "high": s["high"] + plus,
        "channels": s["channels"]}
    b5 = {"difference": spans["b"]["estimate"], "low": spans["b"]["low"], "high": spans["b"]["high"],
          "channels": spans["b"]["channels"]}
    b4 = {"difference": four["b"]["estimate"], "low": four["b"]["low"], "high": four["b"]["high"],
          "channels": four["b"]["channels"]}
    table = pd.DataFrame([row("B (run 5), mean per-channel ROC-AUC", b5),
                          row("B minus A (run 5)", spans["b_minus_a"]),
                          row("B (run 5) minus B (run 4)", spans["text"]),
                          row("B (run 4, recomputed), mean per-channel ROC-AUC", b4),
                          row("B minus A (run 4, recomputed)", four["b_minus_a"])])
    rule_lines = (
        f"- B generalizes (run 5) (lower end of B's interval above 0.5): **{_yes(rules['b_generalizes_run5'])}**\n"
        f"- Similarity helps on the holdout (run 5) (B minus A interval entirely above 0): "
        f"**{_yes(rules['similarity_helps_on_holdout_run5'])}**\n"
        f"- Text-style features help on the holdout (B (run 5) minus B (run 4) interval entirely above 0): "
        f"**{_yes(rules['text_helps_on_holdout'])}**")
    if not result["counted"]:
        rule_lines += "\n\nNo holdout channel qualifies: no interval is defined and no claim is made."
    return "\n\n".join([
        "# Holdout run 5: text-style features (secondary)",
        "Pre-registered in docs/component_1_run5_plan.md, \"Holdout run 5 (secondary)\". An added experiment: the "
        "original holdout result (run 4 models, 28 Dec 2026) stays the main holdout result.",
        f"**{SEEN}**", f"**{ASSUMPTION}**",
        f"Run 4 recomputed first: the saved run 4 models reproduce the recorded holdout result (B "
        f"{four['b']['estimate']:.3f}, {four['b']['channels']} counted channels). The run 5 neighbours equal those "
        "recorded by holdout.py; the videos, labels and counted channels are the same.",
        f"Videos published 30 Nov to 5 Dec 2026 (Asia/Colombo): {len(result['scored'])} scored, "
        f"{result['scored']['channel_id'].nunique()} holdout channels with scored videos, {result['counted']} with at "
        f"least {evaluate.MIN_CHANNEL_ROWS} scored videos and both classes. Inputs: the run 4 inputs plus the 20 "
        "text-style features. Nothing was trained or tuned on the holdout.",
        "## Metrics (run 5, with run 4 recomputed beside)", evaluate.markdown(result["metrics"]),
        f"B: {SIMILARITY} of the most similar Derana channel. A: {POOLED_STRATEGY}. {CHANNEL_ONLY}: a constant, 0.5 "
        "by construction.",
        f"## Intervals ({evaluate.REPLICATES:,} resamples of videos within counted channels, seed {evaluate.SEED}, paired)",
        evaluate.markdown(table),
        "## Pre-registered rules (run 5)", rule_lines,
        f"## Classes at the run 5 threshold {result['threshold']:.6f} (Derana validation week; not re-tuned)",
        evaluate.markdown(result["classification"]),
        "## Holdout videos without text, by class", evaluate.markdown(result["text_missing"]),
        "## Per channel (anonymized, numbering of the original holdout test)", evaluate.markdown(channels),
        "Neighbour: the Derana channel whose saved run 5 model scores the holdout channel; similarity is the cosine of "
        "profile v2, unchanged from the original holdout test. The intervals are not corrected for the number of "
        "comparisons.",
    ]) + "\n"


def output_files(result: Mapping[str, Any], result4: Mapping[str, Any], names: Mapping[str, str],
                 info: Mapping[str, Any]) -> dict[str, str]:
    """The files of run5_text/holdout/. All but predictions.csv (the key, git-ignored) are anonymized."""
    key = holdout.anonymous(result["scored"]["channel_id"])
    scored4 = result4["scored"]
    predictions = result["scored"].assign(
        channel=result["scored"]["channel_id"].map(key),
        **{f"{SIMILARITY}_run4": scored4[SIMILARITY].to_numpy(), f"{POOLED_STRATEGY}_run4": scored4[POOLED_STRATEGY].to_numpy()})
    channels = result["per_channel"].assign(neighbour=result["per_channel"]["neighbour"].map(lambda c: names.get(c, c)))
    run = {**info, "threshold_run5": result["threshold"], "threshold_run4": result4["threshold"],
           "channel_only_rate": result4["base_rate"], "period": [holdout.PERIOD_START.isoformat(), holdout.PERIOD_END.isoformat()],
           "profile_end": holdout.PROFILE_END.isoformat(), "seed": evaluate.SEED, "replicates": evaluate.REPLICATES,
           "videos": len(result["scored"]), "counted_channels": result["counted"],
           "intervals": result["intervals"], "decisions": result["decisions"],
           "run4_recomputed": {"intervals": result4["intervals"], "decisions": result4["decisions"],
                               "equals_recorded": True},
           "pre_registered": f"{PLAN.name}, {PLAN_SECTION.lstrip('# ')}", "holdout_seen_before": SEEN,
           "assumption": ASSUMPTION, "inputs": "run 4 inputs plus " + ", ".join(TEXT),
           "versions": {p: importlib.metadata.version(p) for p in ("xgboost", "pandas", "numpy", "scikit-learn")}}
    return {
        "summary.md": summary_markdown(result, result4, names),
        "metrics.csv": result["metrics"].to_csv(index=False),
        "classification.csv": result["classification"].to_csv(index=False),
        "channels.csv": channels.to_csv(index=False),
        "text_missing.csv": result["text_missing"].to_csv(index=False),
        KEY_FILE: predictions.to_csv(index=False),
        "run.json": json.dumps(run, indent=2, default=float) + "\n",
    }


def write_once(out_dir: Path, run4_dir: Path, files: Mapping[str, str]) -> None:
    """Every file to a temporary folder, renamed at the end: run5_text/holdout/ is written once, whole."""
    check_out_dir(out_dir, run4_dir)
    tmp = Path(out_dir).with_name(f".{Path(out_dir).name}.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    for name, text in files.items():
        with open(tmp / name, "w", encoding="utf-8", newline="") as handle:  # the text as given, line ends unchanged
            handle.write(text)
    tmp.rename(out_dir)


# Command line ---------------------------------------------------------------------------------

def main(argv: list[str] | None = None, log: Callable[[str], None] = _log) -> int:
    parser = argparse.ArgumentParser(description="Holdout run 5: the holdout test once with the saved run 5 models.")
    parser.add_argument("--dry-run", action="store_true",
                        help="every check, including run 4 recomputed on the holdout; the run 5 models do not score "
                             "the holdout and nothing is written")
    args = parser.parse_args(argv)
    errors = (HoldoutRun5Error, holdout.HoldoutError, evaluation.FreezeError, dataset.freeze.FreezeError,
              text_features.TextError, text_features.freeze.FreezeError)
    try:
        log("1/7 checking the plan, the folders, the recorded hashes and thresholds")
        check_plan()
        obs_d, manifest_d = dataset.freeze.load_frozen()
        folder = dataset.freeze.RESULTS / "modeling" / manifest_d["freeze_id"]
        run4_dir, run5_dir = folder / RUN4, folder / RUN5
        out_dir, original = run5_dir / OUT_NAME, run4_dir / holdout.OUT_NAME
        check_out_dir(out_dir, run4_dir)
        check_made_on(run4_dir, manifest_d, "run 4")
        run5_info = check_made_on(run5_dir, manifest_d, "run 5")
        recorded = {name: read_recorded(original, name) for name in RECORDED}
        export_dir = dataset.freeze.RESULTS / evaluation.EXPORT_NAME
        manifest_h = evaluation.freeze.read_manifest(export_dir)  # the manifest only; no holdout row is read yet
        if recorded["run.json"].get("training_content_sha256") != manifest_d["content_sha256"]:
            raise HoldoutRun5Error("the original holdout test was made on another training freeze")
        if recorded["run.json"].get("holdout_content_sha256") != manifest_h["content_sha256"]:
            raise HoldoutRun5Error("the original holdout test was made on another holdout export")
        index4 = holdout.model_files(pd.read_csv(run4_dir / "models/index.csv"))
        file_hash = dataset.freeze.file_sha256
        holdout.recorded_hashes(MODEL_DOC.read_text(encoding="utf-8"), {
            "training freeze parquet": manifest_d["files"]["parquet_sha256"],
            "training freeze content": manifest_d["content_sha256"],
            "holdout export parquet": manifest_h["files"]["parquet_sha256"],
            "holdout export content": manifest_h["content_sha256"],
            "models/index.csv": file_hash(run4_dir / "models/index.csv"),
            **{f"models/{e.file}": file_hash(run4_dir / "models" / e.file) for e in index4.itertuples()},
        })
        threshold4 = strategy_threshold(run4_dir, RUN4_THRESHOLD, "run 4")
        threshold5 = run5_threshold(run5_dir)
        cutoff_d = dataset.freeze.manifest_cutoff(manifest_d)

        log("2/7 checking run 4 on Derana as holdout.py does (inputs, saved models, similarity)")
        side4 = holdout.derana_side(obs_d, cutoff_d, run4_dir)
        log("3/7 checking the Derana text file and run 5 on Derana (inputs, saved models, similarity)")
        text_d, text_manifest_d, source_d = text_features.load_derana_text()
        if source_d["content_sha256"] != manifest_d["content_sha256"]:
            raise HoldoutRun5Error("the Derana text file was made for another freeze")
        if run5_info.get("text_file", {}).get("content_sha256") != text_manifest_d["content_sha256"]:
            raise HoldoutRun5Error("run 5 was made with another Derana text file")
        side5 = run5_derana_side(obs_d, cutoff_d, run5_dir, text_features.text_features(text_d), side4)
        log(f"run 5 reproduced on Derana: {side5['reproduced']} test scores")

        log("4/7 reading the verified holdout export and recomputing the run 4 holdout scores")
        obs_h, manifest_h = evaluation.load_evaluation(export_dir)
        cutoff_h = evaluation.manifest_cutoff(manifest_h)
        result4 = holdout.holdout_side(side4, obs_h, cutoff_h, threshold4)
        names = dataset.channel_names()
        check_run4_reproduced(result4, recorded, names)
        b4 = result4["intervals"]["b"]
        log(f"run 4 holdout reproduced: B {b4['estimate']:.3f} ({b4['low']:.3f} to {b4['high']:.3f}), "
            f"{b4['channels']} counted channels, {len(result4['scored'])} videos: equals the recorded result")

        log("5/7 checking the videos and the neighbours against the original holdout test")
        table_h, videos = holdout_rows(obs_h, cutoff_h, result4["scored"])
        neighbours5 = run5_neighbours(obs_h, table_h, videos, side4, side5)
        check_neighbours(neighbours5, result4["neighbours"])

        log("6/7 checking the holdout text file and building the run 5 holdout inputs")
        text_h, text_manifest_h, source_h = text_features.load_holdout_text()
        if source_h["content_sha256"] != manifest_h["content_sha256"]:
            raise HoldoutRun5Error("the holdout text file was made for another export")
        videos_t, X5 = run5_holdout_inputs(videos, text_features.text_features(text_h), side4, side5)
        if args.dry_run:
            print("dry run: all checks passed; the run 5 models did not score the holdout; nothing written")
            print(f"run 4 holdout recomputed: B {b4['estimate']:.3f} ({b4['low']:.3f} to {b4['high']:.3f}), "
                  f"{b4['channels']} counted channels, {len(result4['scored'])} videos, equal to the recorded result")
            print(f"neighbours: {len(neighbours5)} holdout channels, equal to those recorded by holdout.py")
            print(f"run 5 holdout inputs: {X5.shape[0]} videos x {X5.shape[1]} columns "
                  f"({len(side4['columns'])} run 4 columns equal to holdout.py's, plus {len(TEXT)} text columns)")
            print(f"run 5 threshold: {threshold5:.6f} (Derana validation week)")
            return 0

        log("7/7 scoring the holdout once with the run 5 models and writing the results")
        result = evaluate_run5(score_run5(videos_t, X5, neighbours5, side5), result4, threshold5)
        info = {"holdout_export": manifest_h["freeze_id"], "holdout_content_sha256": manifest_h["content_sha256"],
                "training_freeze": manifest_d["freeze_id"], "training_content_sha256": manifest_d["content_sha256"],
                "holdout_text": {"parquet_sha256": text_manifest_h["files"]["parquet_sha256"],
                                 "content_sha256": text_manifest_h["content_sha256"]},
                "derana_text_content_sha256": text_manifest_d["content_sha256"],
                "run5_models": {"index_sha256": file_hash(run5_dir / "models/index.csv"),
                                **{e.file: file_hash(run5_dir / "models" / e.file) for e in side5["index"].itertuples()}},
                "run5_scores_reproduced": side5["reproduced"], "git_commit": dataset.freeze.git_commit()}
        write_once(out_dir, run4_dir, output_files(result, result4, names, info))
    except errors as exc:
        print(f"holdout run 5 refused: {exc}", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    shown = out_dir.relative_to(ROOT).as_posix() if ROOT in out_dir.resolve().parents else out_dir.name
    print(f"written to {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
