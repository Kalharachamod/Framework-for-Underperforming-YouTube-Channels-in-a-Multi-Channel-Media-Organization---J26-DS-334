"""Fresh-week test: the frozen run 4 and run 5 models scored once on Derana videos published after the freeze.

Every rule is fixed in docs/component_1_fresh_week_plan.md, written and committed before any fresh-week data was
exported. Nothing is trained, retrained, tuned or chosen here:

- Videos published 14 Dec 2026 00:00 to 21 Dec 2026 00:00 Asia/Colombo on the 10 Derana channels with a saved
  similarity_weighted model, with a 7-day above_baseline label (label_status_7 ok) by the unchanged label rule,
  from the verified fresh export (cutoff 29 Dec 2026 00:00 Colombo).
- B: each video scored by the saved similarity_weighted model of its own channel. A: the saved traditional_pooled
  model. Run 4 inputs: holdout.model_inputs; run 5 inputs: holdout_run5.text_inputs with the fresh text file.
- Rules (reported whatever the result; not corrected for multiple comparisons; R1 primary):
  R1 the lower end of run 4 B's 95% interval is above 0.5; R2 the same for run 5 B; R3 the paired interval of
  run 5 B minus run 4 B is entirely above 0; R4 the paired interval of run 4 B minus run 4 A is entirely above 0.
  Mean per-channel ROC-AUC over channels with at least 10 scored videos and both classes; 5,000 resamples of
  videos within channels, seed 42, the same resamples for all four (evaluate.bootstrap_difference). With no
  counted channel no interval is defined, no rule is met and no claim is made.
- Described only: channel_only (saved models; the own-channel training rate for channels without one), the bstar
  models (left out, with the reason, if the B* inputs rebuilt for the saved test week differ from the saved ones),
  overall ROC-AUC and PR-AUC, classes at the fixed thresholds, per-channel ROC-AUC, the sensitivity check without
  |offset| > 12 h, the day-7 offsets of the gap videos (missed night of 25 Dec) and the others, first observations,
  two heuristics (length rule, hour rule) and the consistency checks.

Before any fresh-week file is read it refuses unless, in this order:
1. the plan exists with its "Pre-registered rules" section;
2. models/index.csv and every model file of run 4 and run 5 have the SHA-256 listed under "Frozen models";
3. the similarity_weighted thresholds in classification_metrics.csv are 0.432139 and 0.372174 (within 1e-6);
4. freeze_2026-12-13 verifies and both runs' run.json name its content hash;
5. run 4 is reproduced on Derana (holdout.derana_side: inputs, saved scores, similarity);
6. run 5 is reproduced on Derana with the Derana text (holdout_run5.run5_derana_side);
7. the fresh export's and the fresh text file's hashes are written in docs/component_1_model_data.md, and both
   files verify.
The output folder must not exist (the fresh week is scored once); that is checked first. --dry-run runs 1 to 6
only, reads no fresh-week file and writes nothing.

If any (video_id, observed_at) row of freeze_2026-12-13 is missing from the fresh export, labels, baselines and
features are built from the union (freeze rows before 14 Dec 2026 00:00 Colombo, fresh rows from then on); the
union is kept in memory only. Reads only local verified files: no database, .env or network. Writes
results/modeling/freeze_2026-12-13/fresh_week/ (git-ignored) once, through a temporary folder renamed at the end,
and nothing if it stops. No title, description or tag is printed or written: only the 20 numeric text features
enter the run 5 models. Video ids appear only in the git-ignored predictions.csv.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/fresh_week.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/modeling/fresh_week.py
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np
import pandas as pd
import pyarrow as pa


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
holdout_run5 = _load("c1_holdout_run5_for_fresh_week", HERE / "holdout_run5.py")
holdout = holdout_run5.holdout
final, dataset, evaluate, strategies, algorithms = (holdout.final, holdout.dataset, holdout.evaluate,
                                                    holdout.strategies, holdout.algorithms)
labels = dataset.labels
text_features = holdout_run5.text_features
text_backfill = text_features.text_backfill
fresh_week_freeze = text_backfill.fresh_week_freeze

RUN4, RUN5, OUT_NAME = holdout.RUN_NAME, holdout_run5.RUN5, "fresh_week"
FREEZE_NAME = dataset.freeze.FREEZE_NAME  # freeze_2026-12-13
LABEL, POOLED = dataset.LABEL, final.POOLED
SIMILARITY, POOLED_STRATEGY, CHANNEL_ONLY = holdout.SIMILARITY, holdout.POOLED_STRATEGY, holdout.CHANNEL_ONLY
TP_BSTAR, SW_BSTAR = "traditional_pooled_bstar", "similarity_weighted_bstar"
STRATEGIES = (SIMILARITY, POOLED_STRATEGY, CHANNEL_ONLY, TP_BSTAR, SW_BSTAR)
POOLED_STRATEGIES = (POOLED_STRATEGY, TP_BSTAR)
BASE = tuple(holdout.BASE)
BSTAR4 = (*BASE, strategies.B_STAR)
BSTAR5 = (*BASE, strategies.B_STAR, *holdout_run5.TEXT)
RUN4_THRESHOLD = holdout.THRESHOLD  # 0.432139, run 4 similarity_weighted, Derana validation week
RUN5_THRESHOLD = holdout_run5.RUN5_THRESHOLD  # 0.372174, run 5 similarity_weighted, Derana validation week
PERIOD_START = pd.Timestamp(text_backfill.FRESH_WEEK_START).tz_convert("UTC")  # 14 Dec 2026 00:00 Colombo
PERIOD_END = pd.Timestamp(text_backfill.FRESH_WEEK_END).tz_convert("UTC")  # 21 Dec 2026 00:00 Colombo, exclusive
CHANNELS = tuple(sorted(text_backfill.FRESH_WEEK_CHANNELS))  # the 10 channels with a saved similarity_weighted model
SPLIT_AT = pd.Timestamp("2026-12-13T18:30Z")  # 14 Dec 2026 00:00 Colombo: the union boundary and the training slice
GAP_AT = pd.Timestamp("2026-12-24T18:30Z")  # 25 Dec 2026 00:00 Colombo: the missed night's date starts
OFFSET_LIMIT = 12.0  # hours, sensitivity check
OFFSET_BANDS = ((0.0, 6.0), (6.0, 12.0), (12.0, 18.0), (18.0, 24.0))  # the last band includes 24 h
HOUR_MIN_VIDEOS = 5  # hour rule: fewer training videos at that hour take the channel's overall rate
LENGTH_MISSING = -1.0  # length rule: a missing duration gets the lowest score
TOLERANCE = 1e-6
KEY = ["video_id", "observed_at"]
ROOT = dataset.freeze.ROOT
PLAN = ROOT / "docs/component_1_fresh_week_plan.md"
PLAN_SECTION = "## Pre-registered rules"
FROZEN_SECTION = "## Frozen models"
MODEL_DOC = holdout.MODEL_DOC
FRESH_DIR = text_backfill.FRESH_DIR  # results/fresh_week_2026-12-28
TEXT_DIR = text_features.TEXT_DIR
KEY_FILE = "predictions.csv"  # video ids and scores only; git-ignored like the whole results folder
PLAN_ROW = re.compile(r"^\| `(models/[^`]+)` \|.*\| `([0-9a-f]{64})` \|\s*$", re.MULTILINE)
RULES = {
    "R1": ("Run 4 holds on a fresh week (primary)", "run 4 similarity_weighted, mean per-channel ROC-AUC"),
    "R2": ("Run 5 holds on a fresh week", "run 5 similarity_weighted, mean per-channel ROC-AUC"),
    "R3": ("Text-style features help on a fresh week", "run 5 minus run 4 similarity_weighted"),
    "R4": ("Similarity helps on a fresh week", "run 4 similarity_weighted minus run 4 traditional_pooled"),
}
ASSUMPTION = ("The title, description and tags were fetched 2 to 3 weeks after upload and are assumed to be those of "
              "the upload day; the training text was fetched at a different video age.")


class FreshWeekError(Exception):
    """The fresh-week test was refused before anything was written. The message holds no text and no video id."""


def _log(text: str) -> None:
    print(f"[fresh week] {text}", flush=True)


def column(strategy: str, run: str) -> str:
    return f"{run}_{strategy}"


B4, A4, B5, A5 = column(SIMILARITY, "run4"), column(POOLED_STRATEGY, "run4"), column(SIMILARITY, "run5"), column(POOLED_STRATEGY, "run5")
HEURISTICS = ("length_rule", "hour_rule")


# Refusals 1 to 4 --------------------------------------------------------------------------------

def check_plan(path: Path | None = None) -> str:
    """Refusal 1. Returns the plan's text."""
    path = Path(path or PLAN)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if PLAN_SECTION not in text:
        raise FreshWeekError("the section \"Pre-registered rules\" is missing from docs/component_1_fresh_week_plan.md")
    return text


def plan_hashes(text: str) -> dict[str, dict[str, str]]:
    """The SHA-256 of every file in the plan's "Frozen models" tables, by run: {"models/<file>": hash}."""
    if text.count(FROZEN_SECTION) != 1:
        raise FreshWeekError("the plan has no single \"Frozen models\" section")
    start = text.index(FROZEN_SECTION) + len(FROZEN_SECTION)
    end = text.find("\n## ", start)
    section = text[start: end if end >= 0 else len(text)]
    for run in (RUN4, RUN5):
        if section.count(f"**{run}**") != 1:
            raise FreshWeekError(f"the plan has no single {run} table under \"Frozen models\"")
    out = {}
    for run, following in ((RUN4, f"**{RUN5}**"), (RUN5, None)):
        head = f"**{run}**"
        begin = section.index(head) + len(head)
        stop = section.find(following, begin) if following else -1
        hashes: dict[str, str] = {}
        for name, value in PLAN_ROW.findall(section[begin: stop if stop >= 0 else len(section)]):
            if name in hashes:
                raise FreshWeekError(f"the plan lists {run} {name} twice")
            hashes[name] = value
        if "models/index.csv" not in hashes:
            raise FreshWeekError(f"the plan's {run} table has no models/index.csv")
        out[run] = hashes
    return out


def check_model_hashes(run_dir: Path, recorded: Mapping[str, str], what: str) -> int:
    """Refusal 2 for one run: index.csv first, then every file it names; the files must be exactly those listed."""
    file_hash = dataset.freeze.file_sha256
    models = Path(run_dir) / "models"
    index_path = models / "index.csv"
    if not index_path.is_file() or file_hash(index_path) != recorded.get("models/index.csv"):
        raise FreshWeekError(f"{what} models/index.csv does not have the SHA-256 listed in the plan")
    index = pd.read_csv(index_path, dtype={"channel_id": str})
    listed = {"models/index.csv", *(f"models/{name}" for name in index["file"])}
    if listed != set(recorded):
        raise FreshWeekError(f"{what}: the files named in models/index.csv are not those listed in the plan")
    for name in sorted(listed - {"models/index.csv"}):
        path = Path(run_dir) / name
        if not path.is_file() or file_hash(path) != recorded[name]:
            raise FreshWeekError(f"{what} {name} does not have the SHA-256 listed in the plan")
    return len(listed)


def check_thresholds(run4_dir: Path, run5_dir: Path) -> tuple[float, float]:
    """Refusal 3: the similarity_weighted thresholds in classification_metrics.csv, within 1e-6."""
    return (holdout_run5.strategy_threshold(run4_dir, RUN4_THRESHOLD, "run 4"),
            holdout_run5.strategy_threshold(run5_dir, RUN5_THRESHOLD, "run 5"))


def check_freeze(manifest_d: Mapping[str, Any], run4_dir: Path, run5_dir: Path) -> dict[str, Any]:
    """Refusal 4, after dataset.freeze.load_frozen() verified the freeze: its name, and both runs made on it."""
    if manifest_d.get("freeze_id") != FREEZE_NAME:
        raise FreshWeekError(f"the training freeze is not {FREEZE_NAME}")
    holdout_run5.check_made_on(run4_dir, manifest_d, "run 4")
    return holdout_run5.check_made_on(run5_dir, manifest_d, "run 5")


def check_out_dir(out_dir: Path, protected: Sequence[Path]) -> None:
    out = Path(out_dir).resolve()
    for folder in protected:
        folder = Path(folder).resolve()
        if out == folder or folder in out.parents or out in folder.parents:
            raise FreshWeekError("the fresh-week test must not write into the saved runs")
    if out.exists():
        raise FreshWeekError(f"{OUT_NAME}/ exists: the fresh week is scored once")


# Refusal 7 --------------------------------------------------------------------------------------

def read_text_manifest(text_dir: Path) -> dict[str, Any]:
    """The fresh text file's manifest only (no text row), for its hashes."""
    path = Path(text_dir) / text_backfill.FRESH_MANIFEST_NAME
    if not path.is_file():
        raise FreshWeekError(f"there is no {text_backfill.FRESH_MANIFEST_NAME}")
    return json.loads(path.read_text(encoding="utf-8"))


def check_fresh_recorded(documented: str, export_manifest: Mapping[str, Any], text_manifest: Mapping[str, Any]) -> None:
    """The four hashes must be written in docs/component_1_model_data.md before any fresh-week row is read."""
    try:
        holdout.recorded_hashes(documented, {
            "fresh export parquet": export_manifest["files"]["parquet_sha256"],
            "fresh export content": export_manifest["content_sha256"],
            "fresh text parquet": text_manifest["files"]["parquet_sha256"],
            "fresh text content": text_manifest["content_sha256"],
        })
    except (KeyError, TypeError):
        raise FreshWeekError("the fresh export or fresh text manifest has no hashes") from None


# Rows -------------------------------------------------------------------------------------------

def _at(values) -> pd.Series:
    return pd.to_datetime(values, utc=True)


def _index(obs: pd.DataFrame) -> pd.MultiIndex:
    return pd.MultiIndex.from_arrays([obs["video_id"].to_numpy(), _at(obs["observed_at"]).to_numpy()])


def missing_rows(obs_d: pd.DataFrame, obs_f: pd.DataFrame) -> pd.DataFrame:
    """The (video_id, observed_at) rows of the training freeze that the fresh export does not have."""
    return obs_d[~_index(obs_d).isin(_index(obs_f))]


def observations(obs_d: pd.DataFrame, obs_f: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The pre-registered union rule: the fresh export alone if no freeze row is missing from it; otherwise freeze
    rows observed before 14 Dec 2026 00:00 Colombo and fresh rows from then on, (video_id, observed_at) unique.
    In memory only."""
    missing = missing_rows(obs_d, obs_f)
    info = {"missing_rows": int(len(missing)), "missing_videos": int(missing["video_id"].nunique()),
            "source": "fresh export", "rows": int(len(obs_f))}
    if missing.empty:
        return obs_f, info
    before = obs_d[_at(obs_d["observed_at"]) < SPLIT_AT]
    after = obs_f[_at(obs_f["observed_at"]) >= SPLIT_AT]
    union = pd.concat([before, after], ignore_index=True)
    union = union[~_index(union).duplicated()].sort_values(KEY, kind="stable").reset_index(drop=True)
    info.update(source="union", rows=int(len(union)), freeze_rows=int(len(before)), fresh_rows=int(len(after)))
    return union, info


def week_rows(table: pd.DataFrame) -> pd.DataFrame:
    """Every video published in the fresh week, on any channel, whatever its label status."""
    return table[(table["published_at"] >= PERIOD_START) & (table["published_at"] < PERIOD_END)].copy()


def scored_rows(week: pd.DataFrame) -> pd.DataFrame:
    """Labelled fresh-week videos on the 10 model channels, in published_at and video_id order."""
    rows = dataset.labelled(week[week["channel_id"].isin(CHANNELS)])
    return rows.sort_values(["published_at", "video_id"], kind="stable").reset_index(drop=True)


def status_counts(week: pd.DataFrame) -> pd.DataFrame:
    """Videos per model channel and 7-day label status (scored = ok)."""
    rows = week[week["channel_id"].isin(CHANNELS)]
    counts = pd.crosstab(rows["channel_id"], rows[dataset.STATUS]).reindex(index=list(CHANNELS), fill_value=0)
    counts = counts.reindex(columns=list(labels.STATUSES), fill_value=0).astype(int)
    counts.columns.name = None
    return counts.rename_axis("channel_id").reset_index()


def excluded_channels(week: pd.DataFrame) -> dict[str, int]:
    """Channels with fresh-week videos but no saved model, with their video counts."""
    rows = week[~week["channel_id"].isin(CHANNELS)]
    return {str(c): int(n) for c, n in rows.groupby("channel_id").size().sort_index().items()}


# Inputs and models ------------------------------------------------------------------------------

def model_inputs(train: pd.DataFrame, rows: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """holdout.model_inputs with the given columns: categories fixed by the Derana training rows."""
    outcomes = [c for c in dataset.OUTCOME_COLUMNS if c in train.columns]
    _, scored = strategies.design(train.drop(columns=outcomes), rows.drop(columns=[c for c in outcomes if c in rows]), columns)
    return algorithms.one_column_per_category(scored).set_index(pd.Index(rows["video_id"], name="video_id"))


def same_inputs(mine: pd.DataFrame, saved: pd.DataFrame) -> str | None:
    """None if equal; otherwise why not (counts and column names only)."""
    if list(mine.columns) != list(saved.columns):
        return "the columns differ"
    if set(mine.index) != set(saved.index):
        return "the videos differ"
    a = mine.loc[saved.index].to_numpy(dtype="float64")
    b = saved.to_numpy(dtype="float64")
    close = np.isclose(a, b, rtol=0, atol=TOLERANCE, equal_nan=True)
    if close.all():
        return None
    return (f"{int((~close).any(axis=1).sum())} videos differ in "
            f"{int((~close).any(axis=0).sum())} columns")


def load_run_models(run_dir: Path) -> dict[str, Any]:
    """Every saved model of a run by strategy: {channel: model}, or one model for the pooled strategies."""
    index = pd.read_csv(Path(run_dir) / "models/index.csv", dtype={"channel_id": str})
    out: dict[str, Any] = {s: {} for s in STRATEGIES}
    for entry in index.itertuples():
        if entry.strategy not in out:
            raise FreshWeekError(f"models/index.csv has an unknown strategy {entry.strategy}")
        out[entry.strategy][entry.channel_id] = holdout._booster(Path(run_dir) / "models" / entry.file)
    for strategy in POOLED_STRATEGIES:
        if set(out[strategy]) != {POOLED}:
            raise FreshWeekError(f"models/index.csv has no single {strategy} model")
        out[strategy] = out[strategy][POOLED]
    return out


def by_own_channel(models: Mapping[str, Any], X: pd.DataFrame, channels: pd.Series) -> np.ndarray:
    """Each row scored by the model of its own channel; every channel must have one."""
    missing = sorted(set(channels) - set(models))
    if missing:
        raise FreshWeekError(f"{len(missing)} scored channels have no saved model")
    out = np.full(len(X), np.nan)
    for channel, rows in pd.Series(np.arange(len(X))).groupby(channels.to_numpy(), sort=True):
        out[rows.to_numpy()] = holdout.predict(models[channel], X.iloc[rows.to_numpy()])
    return out


def channel_only(models: Mapping[str, Any], X: pd.DataFrame, channels: pd.Series, train: pd.DataFrame
                 ) -> tuple[np.ndarray, dict[str, str]]:
    """The saved channel_only model of the video's channel; a channel without one gets the positive rate of its
    own training videos (the run 4 fallback), or the all-channel rate if it has none."""
    out, sources = np.full(len(X), np.nan), {}
    for channel, rows in pd.Series(np.arange(len(X))).groupby(channels.to_numpy(), sort=True):
        if channel in models:
            out[rows.to_numpy()], sources[channel] = holdout.predict(models[channel], X.iloc[rows.to_numpy()]), "model"
        else:
            own = train.loc[train["channel_id"] == channel, LABEL]
            if len(own):
                out[rows.to_numpy()], sources[channel] = float(own.mean()), "fallback_few_videos"
            else:
                out[rows.to_numpy()], sources[channel] = float(train[LABEL].mean()), "fallback_no_training_videos"
    return out, sources


def score_run(run: str, models: Mapping[str, Any], X: pd.DataFrame, X_bstar: pd.DataFrame | None,
              rows: pd.DataFrame, train: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """The scores of one run's saved models on the scored videos (rows, in order)."""
    channels = rows["channel_id"].reset_index(drop=True)
    X = X.loc[rows["video_id"]]
    out = pd.DataFrame(index=range(len(rows)))
    out[column(SIMILARITY, run)] = by_own_channel(models[SIMILARITY], X, channels)
    out[column(POOLED_STRATEGY, run)] = holdout.predict(models[POOLED_STRATEGY], X)
    out[column(CHANNEL_ONLY, run)], sources = channel_only(models[CHANNEL_ONLY], X, channels, train)
    if X_bstar is not None:
        Xb = X_bstar.loc[rows["video_id"]]
        out[column(TP_BSTAR, run)] = holdout.predict(models[TP_BSTAR], Xb)
        out[column(SW_BSTAR, run)] = by_own_channel(models[SW_BSTAR], Xb, channels)
    return out, sources


# B* -----------------------------------------------------------------------------------------------

def neighbours3(side4: Mapping[str, Any]) -> dict[str, dict[str, float]]:
    """The top-3 neighbours of the final fold's similarity (profile at 22 Nov 2026), as tuning.prepare."""
    similarity = strategies.similarity_matrix(side4["profiles"])
    return strategies.nearest_channels(similarity, sorted(side4["train"]["channel_id"].unique()), strategies.TOP_K)


def with_bstar(rows: pd.DataFrame, ages: pd.DataFrame, near: Mapping[str, Mapping[str, float]]) -> pd.DataFrame:
    """B* at each video's published_at (strategies.shrinkage_baseline): neighbour windows closed before then."""
    return rows.assign(**{strategies.B_STAR: strategies.shrinkage_baseline(
        rows, ages, near, labels.prior_baselines, dataset.HORIZON).to_numpy()})


def check_bstar(obs_d: pd.DataFrame, cutoff_d, features_d: pd.DataFrame, near: Mapping[str, Mapping[str, float]],
                run_dirs: Mapping[str, Path]) -> tuple[dict[str, str | None], dict[str, pd.DataFrame]]:
    """The B* inputs rebuilt here for the saved Derana training rows and test week, against the saved ones of each
    run. Returns why a run's bstar rows are left out (None if they are not) and the training rows with B*."""
    table_d, _ = dataset.build_dataset(obs_d, cutoff_d)
    ages_d = labels.views_at_age(obs_d, cutoff_d)
    reasons, trains = {}, {}
    for run, columns, table in (("run4", BSTAR4, table_d),
                                ("run5", BSTAR5, text_features.join_text_features(table_d, features_d))):
        train, held = holdout.derana_parts(table, cutoff_d)
        train, held = with_bstar(train, ages_d, near), with_bstar(held, ages_d, near)
        models = Path(run_dirs[run]) / "models"
        reason = None
        for part, rows in (("training", train), ("test", held)):
            saved = pd.read_parquet(models / f"inputs_bstar_{'train' if part == 'training' else 'test'}.parquet")
            why = same_inputs(model_inputs(train, rows, columns), saved)
            if why and reason is None:
                reason = f"the B* inputs rebuilt for the saved {part} rows differ from the saved ones: {why}"
        reasons[run], trains[run] = reason, train
    return reasons, trains


# Heuristics -------------------------------------------------------------------------------------

def length_rule(rows: pd.DataFrame) -> np.ndarray:
    """(a) score = duration_seconds; a missing duration gets the lowest score."""
    return pd.to_numeric(rows["duration_seconds"], errors="coerce").astype("float64").fillna(LENGTH_MISSING).to_numpy()


def hour_rule(train: pd.DataFrame, rows: pd.DataFrame) -> np.ndarray:
    """(b) the channel's above_baseline rate at that publish hour (Asia/Colombo) in the frozen training rows; the
    channel's overall training rate if it has fewer than 5 training videos at that hour (the all-channel rate for
    a channel without training videos)."""
    at_hour = train.groupby(["channel_id", "publish_hour"])[LABEL].agg(["mean", "size"])
    overall = train.groupby("channel_id")[LABEL].mean()
    everyone = float(train[LABEL].mean())
    out = []
    for channel, hour in zip(rows["channel_id"], rows["publish_hour"]):
        key = (channel, hour)
        if key in at_hour.index and at_hour.at[key, "size"] >= HOUR_MIN_VIDEOS:
            out.append(float(at_hour.at[key, "mean"]))
        else:
            out.append(float(overall.get(channel, everyone)))
    return np.asarray(out, dtype="float64")


# Rules and described measures ------------------------------------------------------------------

def counted_channels(scored: pd.DataFrame) -> list[str]:
    """Channels with at least 10 scored videos and both classes; the same for every model."""
    per = evaluate.channel_metrics(scored.assign(score=0.0), LABEL)
    return sorted(per.loc[per["counted"], "group"]) if len(per) else []


def _undefined(rule: str) -> dict[str, Any]:
    return {"rule": rule, "measure": RULES[rule][1], "estimate": np.nan, "low": np.nan, "high": np.nan, "channels": 0}


def rule_intervals(scored: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """R1 to R4 with the same 5,000 resamples: B against a constant 0.5 (plus 0.5) as in holdout.intervals, and the
    paired differences. bootstrap_difference draws its resamples from seed 42 on every call, over the same rows."""
    if not counted_channels(scored):
        return {rule: _undefined(rule) for rule in RULES}
    y, channels = scored[LABEL].to_numpy(), scored["channel_id"].to_numpy()
    half = np.full(len(y), 0.5)
    out = {}
    for rule, first, second in (("R1", B4, None), ("R2", B5, None), ("R3", B5, B4), ("R4", B4, A4)):
        b = evaluate.bootstrap_difference(y, channels, scored[first].to_numpy(),
                                          half if second is None else scored[second].to_numpy())
        shift = 0.5 if second is None else 0.0
        out[rule] = {"rule": rule, "measure": RULES[rule][1], "estimate": b["difference"] + shift,
                     "low": b["low"] + shift, "high": b["high"] + shift, "channels": b["channels"]}
    return out


def decisions(spans: Mapping[str, Mapping[str, Any]]) -> dict[str, bool]:
    """The pre-registered rules; an undefined interval meets none."""
    def above(rule, level):
        low = spans[rule]["low"]
        return bool(np.isfinite(low) and low > level)
    return {"R1": above("R1", 0.5), "R2": above("R2", 0.5), "R3": above("R3", 0.0), "R4": above("R4", 0.0)}


def metric_table(scored: pd.DataFrame, columns: Sequence[str], sample: str) -> pd.DataFrame:
    rows = []
    for name in columns:
        part = scored.assign(score=scored[name])
        per = evaluate.channel_metrics(part, LABEL) if len(part) else pd.DataFrame({"counted": []})
        rows.append({"sample": sample, "model": name,
                     evaluate.PRIMARY: evaluate.mean_channel_auc(part, LABEL) if per["counted"].any() else np.nan,
                     "channels": int(per["counted"].sum()),
                     **(evaluate.ranking_metrics(part[LABEL].to_numpy(), part[name].to_numpy()) if len(part) else {})})
    return pd.DataFrame(rows)


def classification(scored: pd.DataFrame, thresholds: Mapping[str, float]) -> pd.DataFrame:
    """similarity_weighted classes at the fixed thresholds, and the majority class (never "above baseline")."""
    y = scored[LABEL].to_numpy()
    return pd.DataFrame([
        {"model": B4, "threshold": thresholds["run4"], **evaluate.compute_metrics(y, scored[B4].to_numpy(), thresholds["run4"])},
        {"model": B5, "threshold": thresholds["run5"], **evaluate.compute_metrics(y, scored[B5].to_numpy(), thresholds["run5"])},
        {"model": "majority class", "threshold": np.nan, **evaluate.compute_metrics(y, np.zeros(len(y)), 1.0)},
    ])


def channel_table(scored: pd.DataFrame, columns: Sequence[str], names: Mapping[str, str]) -> pd.DataFrame:
    """ROC-AUC per channel and model, with the Derana channel names."""
    out = None
    for name in columns:
        part = evaluate.channel_metrics(scored.assign(score=scored[name]), LABEL)
        part = part.rename(columns={"roc_auc": f"roc_auc_{name}"})
        keep = ["group", "n", "positives", "counted", f"roc_auc_{name}"] if out is None else ["group", f"roc_auc_{name}"]
        out = part[keep] if out is None else out.merge(part[keep], on="group")
    out = out.rename(columns={"group": "channel_id"})
    out.insert(0, "channel", out["channel_id"].map(lambda c: names.get(c, c)))
    return out


def evaluate_scores(scored: pd.DataFrame, columns: Sequence[str], thresholds: Mapping[str, float],
                    names: Mapping[str, str]) -> dict[str, Any]:
    """The rules, the sensitivity check and the described metrics, on the scored rows as given."""
    spans = rule_intervals(scored)
    near = scored[scored["offset_hours"].abs() <= OFFSET_LIMIT].reset_index(drop=True)
    near_spans = rule_intervals(near)
    return {
        "rules": spans, "decisions": decisions(spans), "counted": counted_channels(scored),
        "sensitivity": {"rules": near_spans, "decisions": decisions(near_spans), "videos": int(len(near)),
                        "left_out": int(len(scored) - len(near)), "counted": counted_channels(near)},
        "metrics": pd.concat([metric_table(scored, columns, "all"),
                              metric_table(near, columns, f"offset within {OFFSET_LIMIT:g} h")], ignore_index=True),
        "classification": classification(scored, thresholds),
        "channels": channel_table(scored, columns, names),
    }


# Checks (reported, not refusals) ----------------------------------------------------------------

def gap_times(obs: pd.DataFrame) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """The last observation before 25 Dec 2026 00:00 Colombo and the first from then on."""
    at = _at(obs["observed_at"])
    before, after = at[at < GAP_AT], at[at >= GAP_AT]
    return (before.max() if len(before) else None), (after.min() if len(after) else None)


def in_gap(published_at: pd.Series, before, after) -> np.ndarray:
    """Videos whose day-7 target falls strictly between the two observations around the missed night."""
    if before is None or after is None:
        return np.zeros(len(published_at), dtype=bool)
    target = _at(published_at) + pd.Timedelta(days=dataset.HORIZON)
    return ((target > before) & (target < after)).to_numpy()


def _band(hours: float) -> str | None:
    for low, high in OFFSET_BANDS:
        if low <= hours < high or (high == OFFSET_BANDS[-1][1] and hours == high):
            return f"{low:g}-{high:g} h"
    return None


def offset_table(scored: pd.DataFrame, week: pd.DataFrame, before, after) -> dict[str, Any]:
    """|offset| of the day-7 snapshot in bands, for the gap videos and all others (scored videos), and the fresh-week
    videos on the model channels left without a snapshot in the gap."""
    bands = [f"{low:g}-{high:g} h" for low, high in OFFSET_BANDS]
    table = {band: {"gap": 0, "other": 0} for band in bands}
    for hours, gap in zip(scored["offset_hours"].abs(), scored["gap"]):
        band = _band(float(hours))
        if band is not None:
            table[band]["gap" if gap else "other"] += 1
    model = week[week["channel_id"].isin(CHANNELS)]
    model_gap = in_gap(model["published_at"], before, after)
    return {"last_observation_before": before.isoformat() if before is not None else None,
            "first_observation_after": after.isoformat() if after is not None else None,
            "gap_videos_scored": int(scored["gap"].sum()), "other_videos_scored": int((~scored["gap"]).sum()),
            "gap_videos_no_snapshot": int(((model[dataset.STATUS] == "no_snapshot").to_numpy() & model_gap).sum()),
            "bands": [{"band": band, **table[band]} for band in bands]}


def first_observations(obs: pd.DataFrame, week: pd.DataFrame) -> dict[str, Any]:
    """Hours from publish to the first observation of each fresh-week video on the model channels."""
    model = week[week["channel_id"].isin(CHANNELS)][["video_id", "published_at"]]
    first = obs[obs["video_id"].isin(model["video_id"])].groupby("video_id")["observed_at"].min()
    hours = ((_at(first) - _at(model.set_index("video_id").loc[first.index, "published_at"])).dt.total_seconds() / 3600)
    if hours.empty:
        return {"videos": 0}
    q = hours.quantile([0, 0.25, 0.5, 0.75, 0.9, 1.0])
    return {"videos": int(len(hours)), "hours_min": float(q[0]), "hours_p25": float(q[0.25]),
            "hours_median": float(q[0.5]), "hours_p75": float(q[0.75]), "hours_p90": float(q[0.9]),
            "hours_max": float(q[1.0]), "after_day_1": int((hours > 24).sum()), "after_day_7": int((hours > 168).sum())}


def _differs(a: pd.Series, b: pd.Series) -> pd.Series:
    both_missing = a.isna().to_numpy() & b.isna().to_numpy()
    return pd.Series((a.to_numpy() != b.to_numpy()) & ~both_missing)


def training_slice(obs_d: pd.DataFrame, table_f: pa.Table, manifest_d: Mapping[str, Any]) -> dict[str, Any]:
    """The fresh export's rows observed before 14 Dec 2026 00:00 Colombo against the training freeze."""
    at = _at(table_f.column("observed_at").to_pandas())
    piece = table_f.filter(pa.array((at < SPLIT_AT).to_numpy()))
    fresh = piece.to_pandas()
    content = dataset.freeze.content_sha256(piece)
    both = obs_d.assign(_at=_at(obs_d["observed_at"])).merge(
        fresh.assign(_at=_at(fresh["observed_at"])), on=["video_id", "_at"], suffixes=("_freeze", "_fresh"))
    differing = {}
    for name in obs_d.columns:
        if name in KEY:
            continue
        count = int(_differs(both[f"{name}_freeze"], both[f"{name}_fresh"]).sum())
        if count:
            differing[name] = count
    return {"freeze_rows": int(len(obs_d)), "fresh_rows_before_14_dec": int(len(fresh)),
            "rows_in_both": int(len(both)), "content_sha256": content,
            "content_equal_to_freeze": content == manifest_d["content_sha256"], "rows_differing_by_column": differing}


def test_week_inputs(table: pd.DataFrame, train: pd.DataFrame, saved: pd.DataFrame) -> dict[str, Any]:
    """The run 4 inputs of the saved Derana test-week videos rebuilt from the fresh rows, against the saved ones."""
    rows = table[table["video_id"].isin(saved.index)]
    mine = model_inputs(train, rows, BASE)
    present = [v for v in saved.index if v in mine.index]
    out = {"saved_videos": int(len(saved)), "videos_missing": int(len(saved) - len(present))}
    if list(mine.columns) != list(saved.columns):
        return {**out, "columns_equal": False}
    a = mine.loc[present].to_numpy(dtype="float64")
    b = saved.loc[present].to_numpy(dtype="float64")
    close = np.isclose(a, b, rtol=0, atol=TOLERANCE, equal_nan=True)
    return {**out, "columns_equal": True, "videos_differing": int((~close).any(axis=1).sum()),
            "columns_differing": {c: int(n) for c, n in zip(saved.columns, (~close).sum(axis=0)) if n}}


# The scoring -------------------------------------------------------------------------------------

def analyse(obs_d: pd.DataFrame, manifest_d: Mapping[str, Any], table_f: pa.Table, manifest_f: Mapping[str, Any],
            text_f, side4: Mapping[str, Any], side5: Mapping[str, Any], features_d: pd.DataFrame,
            run_dirs: Mapping[str, Path], thresholds: Mapping[str, float], names: Mapping[str, str],
            log: Callable[[str], None] = _log) -> dict[str, Any]:
    """Everything after refusal 7: rows, inputs, scores, rules, described measures and checks. Writes nothing."""
    obs_f = table_f.to_pandas()
    obs, union = observations(obs_d, obs_f)
    log(f"rows: {union['source']}, {union['missing_rows']} freeze rows missing from the fresh export")
    cutoff_f = fresh_week_freeze.manifest_cutoff(manifest_f)
    table, _ = dataset.build_dataset(obs, cutoff_f)
    ages = labels.views_at_age(obs, cutoff_f)
    week = week_rows(table)
    scored = scored_rows(week)
    if scored.empty:
        raise FreshWeekError("no scored video in the fresh week")
    log(f"videos: {len(week)} published in the fresh week, {len(scored)} scored on the model channels")

    scored_t = text_features.join_text_features(scored, text_features.text_features(text_f))
    X4 = model_inputs(side4["train"], scored, BASE)
    X5 = holdout_run5.text_inputs(side5["train"], scored_t)
    if list(X4.columns) != list(side4["columns"]) or list(X5.columns) != list(side5["columns"]):
        raise FreshWeekError("the fresh-week inputs do not have the saved models' columns")

    near = neighbours3(side4)
    bstar, trains_b = check_bstar(obs_d, dataset.freeze.manifest_cutoff(manifest_d), features_d, near, run_dirs)
    fresh_b = with_bstar(scored_t, ages, near)
    X_bstar = {}
    for run, columns in (("run4", BSTAR4), ("run5", BSTAR5)):
        X_bstar[run] = None if bstar[run] else model_inputs(trains_b[run], fresh_b, columns)
        if X_bstar[run] is not None and list(X_bstar[run].columns) != pq_columns(
                Path(run_dirs[run]) / "models/inputs_bstar_test.parquet"):
            bstar[run], X_bstar[run] = "the fresh-week B* inputs do not have the saved bstar columns", None

    train = side4["train"]
    parts, sources = [], {}
    for run, X in (("run4", X4), ("run5", X5)):
        models = load_run_models(run_dirs[run])
        if sorted(models[SIMILARITY]) != sorted(side4["models"]):
            raise FreshWeekError(f"{run} has other similarity_weighted channels than the reproduced run 4")
        scores, sources[run] = score_run(run, models, X, X_bstar[run], scored, train)
        parts.append(scores)
    heuristics = pd.DataFrame({"length_rule": length_rule(scored), "hour_rule": hour_rule(train, scored)})
    day7 = ages[ages["horizon"] == dataset.HORIZON].set_index("video_id")
    before, after = gap_times(obs)
    out = scored[["video_id", "channel_id", "published_at", LABEL]].copy()
    out["offset_hours"] = day7.loc[scored["video_id"], "offset_hours"].to_numpy()
    out["gap"] = in_gap(scored["published_at"], before, after)
    out = pd.concat([out, *parts, heuristics], axis=1)
    columns = [c for c in out.columns if c.startswith(("run4_", "run5_"))] + list(HEURISTICS)
    log("scored once; computing the rules and the described measures")

    result = {"scored": out, "columns": columns, "evaluation": evaluate_scores(out, columns, thresholds, names),
              "statuses": status_counts(week), "excluded": excluded_channels(week), "bstar": bstar,
              "channel_only": sources, "union": union, "week_videos": int(len(week))}
    result["checks"] = {
        "nights": manifest_f.get("observations_per_night"), "missed_night": manifest_f.get("missed_night"),
        "offsets": offset_table(out, week, before, after), "first_observations": first_observations(obs, week),
        "consistency": {
            "missing_rows": union, "training_slice": training_slice(obs_d, table_f, manifest_d),
            "test_week_inputs": {"rebuilt_from": union["source"], **test_week_inputs(
                table, train, pd.read_parquet(Path(run_dirs["run4"]) / "models/inputs_base_test.parquet"))}},
        "bstar": bstar, "channel_only": sources, "excluded_channels": result["excluded"],
        "statuses": result["statuses"].to_dict(orient="records"),
    }
    return result


def pq_columns(path: Path) -> list[str]:
    """The saved inputs' column names, without reading their rows."""
    import pyarrow.parquet as pq
    return [c for c in pq.read_schema(path).names if c != "video_id"]


# Output -------------------------------------------------------------------------------------------

def _num(value) -> str:
    return "n/a" if value is None or (isinstance(value, float) and not np.isfinite(value)) else f"{value:.3f}"


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def rules_frame(spans: Mapping[str, Mapping[str, Any]], met: Mapping[str, bool]) -> pd.DataFrame:
    return pd.DataFrame([{"rule": rule, "name": RULES[rule][0], "measure": spans[rule]["measure"],
                          "estimate": spans[rule]["estimate"], "low": spans[rule]["low"], "high": spans[rule]["high"],
                          "channels": spans[rule]["channels"], "met": _yes(met[rule])} for rule in RULES])


def summary_markdown(result: Mapping[str, Any], names: Mapping[str, str]) -> str:
    ev, checks = result["evaluation"], result["checks"]
    scored, union = result["scored"], result["union"]
    sens = ev["sensitivity"]
    offsets, first = checks["offsets"], checks["first_observations"]
    statuses = result["statuses"].copy()
    statuses.insert(0, "channel", statuses["channel_id"].map(lambda c: names.get(c, c)))
    excluded = pd.DataFrame([{"channel": names.get(c, c), "videos": n} for c, n in result["excluded"].items()]
                            or [{"channel": "none", "videos": 0}])
    source = ("the fresh export alone (no row of the training freeze is missing from it)" if union["source"] == "fresh export"
              else f"the union of the training freeze and the fresh export ({union['missing_rows']} freeze rows of "
                   f"{union['missing_videos']} videos were missing from the fresh export)")
    bstar = "; ".join(f"{run}: {'included' if why is None else 'left out, ' + why}" for run, why in result["bstar"].items())
    fallback = "; ".join(f"{run}: " + (", ".join(names.get(c, c) for c, s in src.items() if s != "model") or "none")
                         for run, src in result["channel_only"].items())
    consistency = checks["consistency"]
    sliced, inputs = consistency["training_slice"], consistency["test_week_inputs"]
    metrics_all = ev["metrics"][ev["metrics"]["sample"] == "all"].drop(columns=["sample"])
    channels = ev["channels"].drop(columns=["channel_id"])
    missed = checks.get("missed_night") or {}
    return "\n\n".join([
        "# Component 1 fresh-week test",
        "The frozen run 4 and run 5 models, scored once on Derana videos published from 14 Dec 2026 00:00 to "
        "21 Dec 2026 00:00 Asia/Colombo. Every rule was fixed in docs/component_1_fresh_week_plan.md before any "
        "fresh-week data was exported. Nothing was trained, tuned or chosen.",
        f"Videos published in the fresh week: {result['week_videos']}. Scored (7-day label, model channels): "
        f"{len(scored)}. Counted channels (at least {evaluate.MIN_CHANNEL_ROWS} scored videos and both classes): "
        f"{len(ev['counted'])}. Labels, baselines and features were built from {source}.",
        "## Pre-registered rules", evaluate.markdown(rules_frame(ev["rules"], ev["decisions"])),
        "Intervals: 95%, 5,000 resamples of videos within each counted channel, seed 42, the same resamples for all "
        "four rules. R1 is primary. The four rules are not corrected for multiple comparisons. With no counted "
        "channel no interval is defined and no rule is met.",
        "## Metrics (all scored videos)", evaluate.markdown(metrics_all),
        "length_rule: score = duration in seconds. hour_rule: the channel's training rate at that publish hour "
        f"(its overall rate below {HOUR_MIN_VIDEOS} training videos at that hour). channel_only fallback (own "
        f"training rate): {fallback}. bstar: {bstar}.",
        "## Classes at the fixed thresholds (not re-tuned)", evaluate.markdown(ev["classification"]),
        "## Per channel", evaluate.markdown(channels),
        f"## Sensitivity check (day-7 snapshot within {OFFSET_LIMIT:g} h of the target)",
        f"{sens['left_out']} scored videos left out, {sens['videos']} kept, {len(sens['counted'])} counted channels. "
        "Described only; it changes no rule.",
        evaluate.markdown(rules_frame(sens["rules"], sens["decisions"])),
        "## Day-7 snapshot offsets (missed night of 25 Dec 2026)",
        f"Missed night confirmed by the export: {_yes(bool(missed.get('confirmed')))}. Gap videos (day-7 target "
        "between the last observation before 25 Dec and the first from then on): "
        f"{offsets['gap_videos_scored']} scored, {offsets['gap_videos_no_snapshot']} without a snapshot.",
        evaluate.markdown(pd.DataFrame(offsets["bands"])),
        "## First observation after publish",
        (f"{first['videos']} videos: median {_num(first.get('hours_median'))} h, 90th percentile "
         f"{_num(first.get('hours_p90'))} h, maximum {_num(first.get('hours_max'))} h. First observed after day 1: "
         f"{first.get('after_day_1', 0)}; after day 7: {first.get('after_day_7', 0)}." if first["videos"] else "No video."),
        "## Excluded videos", evaluate.markdown(statuses.drop(columns=["channel_id"])),
        "Channels without a saved model (excluded):", evaluate.markdown(excluded),
        "## Consistency checks (reported, not refusals)",
        f"- Freeze rows missing from the fresh export: {union['missing_rows']} ({union['missing_videos']} videos).\n"
        f"- Fresh rows observed before 14 Dec 2026: {sliced['fresh_rows_before_14_dec']} (freeze: "
        f"{sliced['freeze_rows']}); content equal to the freeze: {_yes(sliced['content_equal_to_freeze'])}; rows "
        f"differing by column: {sliced['rows_differing_by_column'] or 'none'}.\n"
        f"- Run 4 inputs of the {inputs['saved_videos']} saved test-week videos rebuilt from the {inputs['rebuilt_from']}: "
        f"{inputs['videos_missing']} missing, {inputs.get('videos_differing', 'n/a')} differing; columns differing: "
        f"{inputs.get('columns_differing') or 'none'}.",
        "## Limitations",
        "One week and few channels: the intervals do not cover other weeks, channels or training data. The week "
        "before Christmas may not be typical. duration_seconds, category_id and published_at are the view's current "
        f"values. {ASSUMPTION}",
    ]) + "\n"


def _json_ready(value):
    if isinstance(value, dict):
        return {str(k): _json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def output_files(result: Mapping[str, Any], names: Mapping[str, str], info: Mapping[str, Any]) -> dict[str, str]:
    ev = result["evaluation"]
    predictions = result["scored"].copy()
    predictions["published_at"] = _at(predictions["published_at"]).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    run = {**info, "rules": ev["decisions"], "intervals": ev["rules"],
           "sensitivity": {k: ev["sensitivity"][k] for k in ("rules", "decisions", "videos", "left_out", "counted")},
           "scored_videos": int(len(result["scored"])), "week_videos": result["week_videos"],
           "counted_channels": ev["counted"], "models": result["columns"], "bstar": result["bstar"],
           "replicates": evaluate.REPLICATES, "seed": evaluate.SEED, "min_channel_rows": evaluate.MIN_CHANNEL_ROWS,
           "primary_rule": "R1", "multiple_comparison_correction": None}
    return {
        "summary.md": summary_markdown(result, names),
        "metrics.csv": ev["metrics"].to_csv(index=False, lineterminator="\n"),
        "classification.csv": ev["classification"].to_csv(index=False, lineterminator="\n"),
        "channels.csv": ev["channels"].to_csv(index=False, lineterminator="\n"),
        "checks.json": json.dumps(_json_ready(result["checks"]), indent=2) + "\n",
        KEY_FILE: predictions.to_csv(index=False, lineterminator="\n"),
        "run.json": json.dumps(_json_ready(run), indent=2) + "\n",
    }


def write_once(out_dir: Path, protected: Sequence[Path], files: Mapping[str, str]) -> None:
    """Every file to a temporary folder, renamed at the end: fresh_week/ is written once, whole."""
    check_out_dir(out_dir, protected)
    tmp = Path(out_dir).with_name(f".{Path(out_dir).name}.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for name, text in files.items():
        with open(tmp / name, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    tmp.rename(out_dir)


# Command line -------------------------------------------------------------------------------------

def main(argv: list[str] | None = None, log: Callable[[str], None] = _log) -> int:
    parser = argparse.ArgumentParser(description="Fresh-week test: the frozen models scored once on the fresh week.")
    parser.add_argument("--dry-run", action="store_true",
                        help="refusals 1 to 6 only: no fresh-week file is read and nothing is written")
    args = parser.parse_args(argv)
    errors = (FreshWeekError, holdout_run5.HoldoutRun5Error, holdout.HoldoutError, dataset.freeze.FreezeError,
              text_features.TextError, text_features.freeze.FreezeError, text_backfill.freeze.FreezeError,
              text_backfill.BackfillError, fresh_week_freeze.FreezeError)
    file_hash = dataset.freeze.file_sha256
    try:
        folder = dataset.freeze.RESULTS / "modeling" / FREEZE_NAME
        run4_dir, run5_dir, out_dir = folder / RUN4, folder / RUN5, folder / OUT_NAME
        run_dirs = {"run4": run4_dir, "run5": run5_dir}
        if not args.dry_run:
            check_out_dir(out_dir, (run4_dir, run5_dir))

        log("1/7 the plan and its pre-registered rules")
        plan_text = check_plan(PLAN)
        log("2/7 the SHA-256 of every model file and index.csv of both runs against the plan")
        recorded = plan_hashes(plan_text)
        files4 = check_model_hashes(run4_dir, recorded[RUN4], "run 4")
        files5 = check_model_hashes(run5_dir, recorded[RUN5], "run 5")
        log("3/7 the fixed thresholds")
        threshold4, threshold5 = check_thresholds(run4_dir, run5_dir)
        log("4/7 the training freeze, and both runs made on it")
        obs_d, manifest_d = dataset.freeze.load_frozen()
        run5_info = check_freeze(manifest_d, run4_dir, run5_dir)
        cutoff_d = dataset.freeze.manifest_cutoff(manifest_d)
        log("5/7 run 4 reproduced on Derana (inputs, saved test scores, similarity)")
        side4 = holdout.derana_side(obs_d, cutoff_d, run4_dir)
        log("6/7 run 5 reproduced on Derana with the Derana text")
        text_d, text_manifest_d, source_d = text_features.load_derana_text()
        if source_d["content_sha256"] != manifest_d["content_sha256"]:
            raise FreshWeekError("the Derana text file was made for another freeze")
        if run5_info.get("text_file", {}).get("content_sha256") != text_manifest_d["content_sha256"]:
            raise FreshWeekError("run 5 was made with another Derana text file")
        features_d = text_features.text_features(text_d)
        side5 = holdout_run5.run5_derana_side(obs_d, cutoff_d, run5_dir, features_d, side4)

        if args.dry_run:
            print("dry run: refusals 1 to 6 passed; no fresh-week file was read; nothing was written")
            print(f"1 plan: docs/component_1_fresh_week_plan.md has \"{PLAN_SECTION[3:]}\"")
            print(f"2 model hashes: run 4 {files4} files and run 5 {files5} files equal to the plan")
            print(f"3 thresholds: run 4 {threshold4:.6f}, run 5 {threshold5:.6f}")
            print(f"4 training freeze: {manifest_d['freeze_id']} verified ({manifest_d['rows']} rows, content "
                  f"{manifest_d['content_sha256'][:12]}...); run 4 and run 5 were made on it")
            print(f"5 run 4 reproduced on Derana: {side4['test_videos']} test videos, {len(side4['columns'])} input "
                  f"columns, {len(side4['models'])} similarity_weighted models, similarity equal")
            print(f"6 run 5 reproduced on Derana: {side5['reproduced']} saved test scores, {len(side5['columns'])} "
                  "input columns, similarity and training rows equal to run 4's")
            print(f"output folder {OUT_NAME}/: " + ("exists, so the real run would refuse" if out_dir.exists()
                                                  else "not written yet"))
            print("refusal 7 (not run): the fresh export's and fresh text file's hashes must be in "
                  "docs/component_1_model_data.md and both files must verify")
            return 0

        log("7/7 the fresh export's and fresh text file's hashes recorded, and both files verified")
        manifest_f = fresh_week_freeze.freeze.read_manifest(FRESH_DIR)  # the manifest only, no row
        text_manifest = read_text_manifest(TEXT_DIR)  # the manifest only, no row
        check_fresh_recorded(MODEL_DOC.read_text(encoding="utf-8"), manifest_f, text_manifest)
        manifest_f, table_f = fresh_week_freeze.verify_export(FRESH_DIR)
        text_f, text_manifest_f, source_f = text_features.load_fresh_week_text(TEXT_DIR, FRESH_DIR)
        if (source_f["content_sha256"] != manifest_f["content_sha256"]
                or text_manifest_f["content_sha256"] != text_manifest["content_sha256"]):
            raise FreshWeekError("the fresh text file was made for another export")

        log("scoring the fresh week once")
        names = dataset.channel_names()
        thresholds = {"run4": threshold4, "run5": threshold5}
        result = analyse(obs_d, manifest_d, table_f, manifest_f, text_f, side4, side5, features_d, run_dirs,
                         thresholds, names, log)
        info = {"plan": "docs/component_1_fresh_week_plan.md", "plan_sha256": file_hash(Path(PLAN)),
                "training_freeze": manifest_d["freeze_id"], "training_content_sha256": manifest_d["content_sha256"],
                "fresh_export": manifest_f["freeze_id"], "fresh_export_parquet_sha256": manifest_f["files"]["parquet_sha256"],
                "fresh_export_content_sha256": manifest_f["content_sha256"], "fresh_cutoff": manifest_f["cutoff"],
                "fresh_text": {"file": text_manifest_f["files"]["parquet"],
                               "parquet_sha256": text_manifest_f["files"]["parquet_sha256"],
                               "content_sha256": text_manifest_f["content_sha256"]},
                "derana_text_content_sha256": text_manifest_d["content_sha256"],
                "thresholds": thresholds, "model_files_checked": {"run4": files4, "run5": files5},
                "rows": result["union"], "git_commit": dataset.freeze.git_commit(),
                "versions": {p: importlib.metadata.version(p) for p in ("xgboost", "pandas", "numpy")}}
        write_once(out_dir, (run4_dir, run5_dir), output_files(result, names, info))
    except errors as exc:
        print(f"fresh-week test refused: {exc}", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    shown = out_dir.relative_to(ROOT).as_posix() if ROOT in out_dir.resolve().parents else out_dir.name
    print(f"written to {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
