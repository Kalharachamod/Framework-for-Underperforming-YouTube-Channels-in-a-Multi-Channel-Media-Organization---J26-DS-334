"""Refinement 3: the holdout test, scored once with the saved run 4 XGBoost models.

Every rule is fixed in docs/component_1_refinement_plan.md, "Holdout test: pre-registered",
before any holdout data was read. Nothing is trained, tuned or chosen here:

- B (primary): each holdout channel is scored by the saved similarity_weighted model of its
  most similar Derana channel, among the 10 with a saved model. Similarity is profile v2 on
  the final training period (videos and snapshots before 22 Nov 2026), standardized with
  the Derana channels' means and spreads, so each holdout channel is placed on its own.
- A: the saved traditional_pooled model. channel_only: the all-channel training positive
  rate, a constant, so its ROC-AUC is 0.5 by construction.
- Videos published 30 Nov to 5 Dec 2026 (Asia/Colombo) with a 7-day above_baseline label
  against their own channel's baseline, from observations before 14 Dec 2026 00:00 Colombo.
- Primary: mean per-channel ROC-AUC over channels with at least 10 scored videos and both
  classes, with a 95% bootstrap interval; B minus A with a paired interval (5,000 resamples
  within channels, seed 42). "B generalizes" if the lower end for B is above 0.5;
  "similarity helps on the holdout" if the B minus A interval is entirely above 0.

Before reading the holdout data it refuses unless: the training freeze, the holdout export,
models/index.csv and the 11 model files have their SHA-256 written in
docs/component_1_model_data.md; the pre-registered section exists; the class threshold is
0.432139; the model inputs it builds for the Derana test videos equal the saved run 4 inputs;
the saved models reproduce the saved run 4 test scores; and its Derana similarity equals
run 4's. It reads only the verified freezes and the run4_final files (no database, .env or
network) and writes run4_final/holdout/ (git-ignored) once, writing nothing if it stops.
Per-channel results are anonymized (channel 1..n, in channel id byte order); the key to the
numbers stays in the git-ignored predictions file.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/holdout.py
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


final = _load("c1_final_for_holdout", Path(__file__).with_name("final.py"))
tuning, dataset, split, algorithms, evaluate = final.tuning, final.dataset, final.split, final.algorithms, final.evaluate
strategies = tuning.strategies
evaluation = _load("c1_evaluation_freeze_for_holdout",
                   Path(__file__).resolve().parents[1] / "preprocessing" / "evaluation_freeze.py")

RUN_NAME, OUT_NAME, LABEL = final.RUN_NAME, "holdout", dataset.LABEL
SIMILARITY, POOLED_STRATEGY, CHANNEL_ONLY, POOLED = "similarity_weighted", "traditional_pooled", "channel_only", final.POOLED
STRATEGIES = (SIMILARITY, POOLED_STRATEGY, CHANNEL_ONLY)  # B, A and the 0.5 reference
BASE = tuning.BASE
THRESHOLD = 0.432139
PROFILE_END = split.FREEZE_SPLIT.test_start - split.FREEZE_SPLIT.window  # 22 Nov 2026 00:00 Colombo, final_fold's train_end
PERIOD_START = split.FREEZE_SPLIT.test_start  # 30 Nov 2026 00:00 Colombo
PERIOD_END = pd.Timestamp("2026-12-05T18:30Z")  # 6 Dec 2026 00:00 Colombo, exclusive
DERANA_TEST_PRIMARY = 0.702  # run 4, similarity_weighted, described only
TOLERANCE = 1e-6
ROOT = dataset.freeze.ROOT
MODEL_DOC, PLAN_DOC = ROOT / "docs/component_1_model_data.md", ROOT / "docs/component_1_refinement_plan.md"
PREREGISTERED = "### Holdout test: pre-registered"
BASIC_CONTENT = ("short_share", "median_log_duration", "log_uploads_per_week")
NOT_CAUSAL = ("The holdout channels were never used for training, tuning or any choice; the models, settings and "
              "threshold were fixed on Derana data.")


class HoldoutError(Exception):
    """The holdout test was refused before anything was written."""


# Gates ----------------------------------------------------------------------------------------

def recorded_hashes(documented: str, hashes: Mapping[str, str]) -> None:
    """Every hash must be written in the model data doc before the holdout is scored."""
    missing = [name for name, value in hashes.items() if value not in documented]
    if missing:
        raise HoldoutError("not recorded in docs/component_1_model_data.md: " + ", ".join(missing))


def model_files(index: pd.DataFrame) -> pd.DataFrame:
    """The 11 models the holdout may use: the pooled model and the 10 similarity_weighted ones."""
    used = index[index["strategy"].isin([SIMILARITY, POOLED_STRATEGY])]
    if (used["strategy"] == POOLED_STRATEGY).sum() != 1 or used.loc[used["strategy"] == POOLED_STRATEGY, "channel_id"].item() != POOLED:
        raise HoldoutError("models/index.csv has no single pooled model")
    return used.reset_index(drop=True)


# Inputs ---------------------------------------------------------------------------------------

def derana_parts(table: pd.DataFrame, cutoff) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The final run's training rows and test rows (final.final_fold), labelled only."""
    fold = final.final_fold(split.FREEZE_SPLIT, cutoff)
    rows = dataset.labelled(table)
    train = rows[rows["published_at"] < fold.train_end].copy()
    held = rows[(rows["published_at"] >= fold.start) & (rows["published_at"] < fold.end)].copy()
    return train, held


def model_inputs(train: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """The inputs of the saved XGBoost models: categories fixed by the Derana training rows, one column per
    category. A category the training rows never had gets zeros in every category column."""
    outcomes = list(dataset.OUTCOME_COLUMNS)
    _, scored = strategies.design(train.drop(columns=outcomes), rows.drop(columns=outcomes), BASE)
    return algorithms.one_column_per_category(scored).set_index(pd.Index(rows["video_id"], name="video_id"))


def holdout_videos(table: pd.DataFrame) -> pd.DataFrame:
    """Labelled videos published 30 Nov to 5 Dec 2026 (Asia/Colombo). The label rule already needs the 7-day
    window to have closed before the cutoff."""
    rows = dataset.labelled(table)
    return rows[(rows["published_at"] >= PERIOD_START) & (rows["published_at"] < PERIOD_END)].copy()


def holdout_profiles(obs: pd.DataFrame, table: pd.DataFrame, columns: Sequence[str], channels: Sequence[str]) -> pd.DataFrame:
    """Profile v2 of each holdout channel on its own data before PROFILE_END, in the Derana profile's columns.
    Category shares are those of the Derana top categories (0 if the channel has none of them); a channel with
    no snapshot or no video before PROFILE_END has missing values there."""
    size = strategies.size_profile(obs, PROFILE_END)
    content = strategies.content_profile(table, PROFILE_END)[list(BASIC_CONTENT)]
    known = table[table["published_at"] < PROFILE_END]
    shares = (pd.crosstab(known["channel_id"], known["category_id"], normalize="index") if len(known)
              else pd.DataFrame(index=pd.Index([], name="channel_id")))
    out = size.join(content, how="outer")
    for column in columns:
        if column.startswith("category_") and column.endswith("_share"):
            category = column[len("category_"):-len("_share")]
            out[column] = (shares[category] if category in shares.columns else pd.Series(0.0, index=shares.index))
    return out.reindex(index=sorted(channels), columns=list(columns))


def standardized(profiles: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """strategies.similarity_matrix's scaling, with the mean and spread of the reference (Derana) profiles."""
    spread = reference.std(ddof=0)
    z = ((profiles - reference.mean()) / spread.where(spread > 0, 1)).fillna(0)
    norm = np.linalg.norm(z.to_numpy(), axis=1, keepdims=True)
    return z / np.where(norm > 0, norm, 1)


def similarity_to(holdout: pd.DataFrame, derana: pd.DataFrame) -> pd.DataFrame:
    """Cosine similarity of every holdout channel to every Derana channel; each holdout channel on its own."""
    z_h, z_d = standardized(holdout, derana), standardized(derana, derana)
    return pd.DataFrame(z_h.to_numpy() @ z_d.to_numpy().T, index=holdout.index, columns=derana.index)


def nearest(similarity: pd.DataFrame, candidates: Sequence[str]) -> pd.DataFrame:
    """The most similar candidate of each holdout channel; a tie takes the first in channel id byte order."""
    rows = []
    for channel in similarity.index:
        near = similarity.loc[channel, sorted(candidates)].sort_values(ascending=False, kind="stable")
        rows.append({"channel_id": channel, "neighbour": near.index[0], "similarity": float(near.iloc[0]),
                     "profile_missing": bool(np.allclose(similarity.loc[channel].to_numpy(), 0.0))})
    return pd.DataFrame(rows)


# Scores and metrics ---------------------------------------------------------------------------

def predict(model, X: pd.DataFrame) -> np.ndarray:
    """Probabilities of a saved Booster; the feature names must be those it was trained with."""
    import xgboost
    matrix = xgboost.DMatrix(X.to_numpy(dtype="float64"), feature_names=list(X.columns), nthread=1)
    return np.asarray(model.predict(matrix), dtype="float64")


def score_videos(videos: pd.DataFrame, X: pd.DataFrame, neighbours: pd.DataFrame, models: Mapping[str, Any],
                 pooled, base_rate: float) -> pd.DataFrame:
    """One row per holdout video with its label and the scores of B, A and channel_only."""
    out = videos[["video_id", "channel_id", "published_at", "size_band", LABEL]].reset_index(drop=True)
    out = out.merge(neighbours[["channel_id", "neighbour", "similarity"]], on="channel_id", how="left")
    X = X.loc[out["video_id"]]
    out[SIMILARITY] = np.nan
    for neighbour, rows in out.groupby("neighbour", sort=True):
        out.loc[rows.index, SIMILARITY] = predict(models[neighbour], X.iloc[rows.index])
    out[POOLED_STRATEGY] = predict(pooled, X)
    out[CHANNEL_ONLY] = base_rate
    return out


def anonymous(channels: Sequence[str]) -> dict[str, str]:
    return {c: f"channel {i}" for i, c in enumerate(sorted(set(channels)), start=1)}


def metric_tables(scored: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Overall metrics per strategy, and ROC-AUC per channel (anonymized)."""
    names = anonymous(scored["channel_id"])
    overall, per_channel = [], None
    for strategy in STRATEGIES:
        rows = scored.assign(score=scored[strategy])
        channel = evaluate.channel_metrics(rows, LABEL)
        overall.append({"strategy": strategy, evaluate.PRIMARY: evaluate.mean_channel_auc(rows, LABEL),
                        "channels": int(channel["counted"].sum()),
                        **evaluate.ranking_metrics(rows[LABEL].to_numpy(), rows[strategy].to_numpy())})
        part = channel.rename(columns={"roc_auc": f"roc_auc_{strategy}"})
        per_channel = part if per_channel is None else per_channel.merge(part[["group", f"roc_auc_{strategy}"]], on="group")
    neighbour = scored.drop_duplicates("channel_id").set_index("channel_id")[["neighbour", "similarity"]]
    per_channel = per_channel.join(neighbour, on="group")
    per_channel.insert(0, "channel", per_channel["group"].map(names))
    return pd.DataFrame(overall), per_channel.drop(columns=["group"])


def classification(scored: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """B's classes at the existing threshold, and the majority class baseline (always "not above baseline")."""
    y = scored[LABEL].to_numpy()
    return pd.DataFrame([
        {"model": SIMILARITY, "threshold": threshold, **evaluate.compute_metrics(y, scored[SIMILARITY].to_numpy(), threshold)},
        {"model": "majority class", "threshold": np.nan, **evaluate.compute_metrics(y, np.zeros(len(y)), 1.0)},
    ])


def intervals(scored: pd.DataFrame) -> dict[str, dict[str, float]]:
    """B's primary metric with its 95% interval (B against a constant 0.5, plus 0.5: the same resamples), and
    B minus A, paired. With no counted channel nothing is defined."""
    y, channels = scored[LABEL].to_numpy(), scored["channel_id"].to_numpy()
    counted = evaluate.channel_metrics(scored.assign(score=scored[SIMILARITY]), LABEL)["counted"].sum()
    if not counted:
        empty = {"difference": np.nan, "low": np.nan, "high": np.nan, "channels": 0}
        return {"b": {"estimate": np.nan, "low": np.nan, "high": np.nan, "channels": 0}, "b_minus_a": empty}
    b = evaluate.bootstrap_difference(y, channels, scored[SIMILARITY].to_numpy(), np.full(len(y), 0.5))
    return {"b": {"estimate": b["difference"] + 0.5, "low": b["low"] + 0.5, "high": b["high"] + 0.5, "channels": b["channels"]},
            "b_minus_a": evaluate.bootstrap_difference(y, channels, scored[SIMILARITY].to_numpy(),
                                                       scored[POOLED_STRATEGY].to_numpy())}


def decisions(spans: Mapping[str, Mapping[str, float]]) -> dict[str, bool]:
    """The pre-registered rules; an undefined interval meets neither."""
    low_b, low_diff = spans["b"]["low"], spans["b_minus_a"]["low"]
    return {"b_generalizes": bool(np.isfinite(low_b) and low_b > 0.5),
            "similarity_helps_on_holdout": bool(np.isfinite(low_diff) and low_diff > 0)}


# Output ---------------------------------------------------------------------------------------

def summary_markdown(result: Mapping[str, Any], names: Mapping[str, str]) -> str:
    overall, per_channel, spans, rules = result["overall"], result["per_channel"], result["intervals"], result["decisions"]
    channels = per_channel.assign(neighbour=per_channel["neighbour"].map(lambda c: names.get(c, c)))
    qualifying = int(per_channel["counted"].sum())
    b, d = spans["b"], spans["b_minus_a"]
    yes = lambda flag: "yes" if flag else "no"
    return "\n\n".join([
        "# Refinement 3: holdout test", NOT_CAUSAL,
        "Rules fixed in docs/component_1_refinement_plan.md, \"Holdout test: pre-registered\", before any holdout "
        f"data was read. Videos published 30 Nov to 5 Dec 2026 (Asia/Colombo): {len(result['scored'])} scored, "
        f"{result['channels_with_videos']} holdout channels with scored videos, {qualifying} with at least "
        f"{evaluate.MIN_CHANNEL_ROWS} scored videos and both classes. Holdout channels in the export: "
        f"{result['channels_in_export']}.",
        "## Primary and secondary metrics", evaluate.markdown(overall),
        f"B: {SIMILARITY} of the most similar Derana channel. A: {POOLED_STRATEGY}. {CHANNEL_ONLY}: a constant, 0.5 "
        "by construction.",
        "## Intervals (5,000 resamples of videos within channels, seed 42)",
        evaluate.markdown(pd.DataFrame([
            {"measure": "B, mean per-channel ROC-AUC", "estimate": b["estimate"], "low": b["low"], "high": b["high"],
             "channels": b["channels"]},
            {"measure": "B minus A", "estimate": d["difference"], "low": d["low"], "high": d["high"], "channels": d["channels"]}])),
        "## Pre-registered rules",
        f"- B generalizes (lower end of its interval above 0.5): **{yes(rules['b_generalizes'])}**\n"
        f"- Similarity helps on the holdout (B minus A interval entirely above 0): "
        f"**{yes(rules['similarity_helps_on_holdout'])}**",
        f"Described, not tested: the Derana test week gave {DERANA_TEST_PRIMARY:.3f} for {SIMILARITY} (6 channels; the "
        "test period was seen once before, in run 1).",
        f"## Classes at the existing threshold {result['threshold']:.6f} (not re-tuned)", evaluate.markdown(result["classification"]),
        "## Per channel (anonymized)", evaluate.markdown(channels),
        "Neighbour: the Derana channel whose saved model scores the holdout channel; similarity is the cosine of "
        "profile v2. A channel without a profile has similarity 0 with every Derana channel and takes the first in "
        "channel id order (profile_missing).",
    ]) + "\n"


def write(out_dir: Path, files: Mapping[str, str]) -> None:
    out_dir.mkdir()  # fails if it exists: the holdout is scored once
    for name, text in files.items():
        (out_dir / name).write_text(text, encoding="utf-8")


def derana_side(obs_d: pd.DataFrame, cutoff_d, run_dir: Path) -> dict[str, Any]:
    """The saved models, the training rows, the Derana profiles and the channel_only rate, after checking that
    the inputs built here and the saved models reproduce run 4. Reads no holdout data."""
    index = model_files(pd.read_csv(run_dir / "models/index.csv"))
    models = {e.channel_id: _booster(run_dir / "models" / e.file) for e in index.itertuples() if e.strategy == SIMILARITY}
    pooled = _booster(run_dir / "models" / index.loc[index["strategy"] == POOLED_STRATEGY, "file"].item())
    table_d, _ = dataset.build_dataset(obs_d, cutoff_d)
    train, held = derana_parts(table_d, cutoff_d)
    saved_train = pd.read_parquet(run_dir / "models/inputs_base_train.parquet")
    saved_test = pd.read_parquet(run_dir / "models/inputs_base_test.parquet")
    mine = model_inputs(train, held)
    if list(mine.columns) != list(saved_test.columns) or not np.allclose(
            mine.loc[saved_test.index].to_numpy(dtype="float64"), saved_test.to_numpy(dtype="float64"), equal_nan=True):
        raise HoldoutError("the model inputs built here differ from the saved run 4 inputs")
    if list(saved_train.columns) != list(mine.columns):
        raise HoldoutError("the saved training and test inputs have different columns")
    saved = pd.read_csv(run_dir / "test_predictions.csv").query("algorithm == 'xgboost'").set_index("video_id")
    for strategy in (SIMILARITY, POOLED_STRATEGY):
        rows = saved[saved["strategy"] == strategy]
        if strategy == SIMILARITY:
            computed = pd.concat([pd.Series(predict(models[c], saved_test.loc[r.index]), index=r.index)
                                  for c, r in rows.groupby("channel_id")])
        else:
            computed = pd.Series(predict(pooled, saved_test.loc[rows.index]), index=rows.index)
        if not np.allclose(computed.loc[rows.index].to_numpy(), rows["score"].to_numpy(), rtol=0, atol=TOLERANCE):
            raise HoldoutError(f"the saved {strategy} models do not reproduce the saved run 4 test scores")
    profiles_d = strategies.channel_profiles(obs_d, table_d, PROFILE_END)
    saved_similarity = pd.read_csv(run_dir / "channel_similarity.csv", index_col=0)
    if not np.allclose(similarity_to(profiles_d, profiles_d).loc[saved_similarity.index, saved_similarity.columns],
                       saved_similarity.to_numpy(), atol=TOLERANCE):
        raise HoldoutError("the Derana similarity differs from run 4's")
    return {"models": models, "pooled": pooled, "train": train, "profiles": profiles_d, "columns": list(saved_test.columns),
            "base_rate": float(train[LABEL].mean()), "test_videos": len(held)}


def holdout_side(side: Mapping[str, Any], obs_h: pd.DataFrame, cutoff_h, threshold: float) -> dict[str, Any]:
    """Scores and metrics of the holdout week, with the models and inputs of derana_side()."""
    table_h, _ = dataset.build_dataset(obs_h, cutoff_h)
    videos = holdout_videos(table_h)
    if videos.empty:
        raise HoldoutError("no labelled holdout video in the pre-registered week")
    profiles_h = holdout_profiles(obs_h, table_h, list(side["profiles"].columns), videos["channel_id"].unique())
    neighbours = nearest(similarity_to(profiles_h, side["profiles"]), list(side["models"]))
    X = model_inputs(side["train"], videos)
    if list(X.columns) != side["columns"]:
        raise HoldoutError("the holdout inputs do not have the saved models' columns")
    base_rate = side["base_rate"]
    scored = score_videos(videos, X, neighbours, side["models"], side["pooled"], base_rate)
    overall, per_channel = metric_tables(scored)
    spans = intervals(scored)
    return {"scored": scored, "neighbours": neighbours, "overall": overall, "per_channel": per_channel,
            "classification": classification(scored, threshold), "intervals": spans, "decisions": decisions(spans),
            "threshold": threshold, "base_rate": base_rate, "channels_with_videos": int(videos["channel_id"].nunique()),
            "channels_in_export": int(obs_h["channel_id"].nunique())}


def _booster(path: Path):
    import xgboost
    model = xgboost.Booster()
    model.load_model(path)
    return model


def main() -> int:
    try:
        obs_d, manifest_d = dataset.freeze.load_frozen()
        run_dir = dataset.freeze.RESULTS / "modeling" / manifest_d["freeze_id"] / RUN_NAME
        out_dir = run_dir / OUT_NAME
        if out_dir.exists():
            raise HoldoutError(f"{OUT_NAME}/ exists: the holdout is scored once")
        if PREREGISTERED not in PLAN_DOC.read_text(encoding="utf-8"):
            raise HoldoutError("the pre-registered section is missing from docs/component_1_refinement_plan.md")
        run_info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        if run_info["content_sha256"] != manifest_d["content_sha256"]:
            raise HoldoutError("the final run was made on another freeze")
        index = model_files(pd.read_csv(run_dir / "models/index.csv"))
        file_hash = dataset.freeze.file_sha256
        export_dir = dataset.freeze.RESULTS / evaluation.EXPORT_NAME
        manifest_h = evaluation.freeze.read_manifest(export_dir)  # the manifest only; no holdout row is read yet
        recorded_hashes(MODEL_DOC.read_text(encoding="utf-8"), {
            "training freeze parquet": manifest_d["files"]["parquet_sha256"],
            "training freeze content": manifest_d["content_sha256"],
            "holdout export parquet": manifest_h["files"]["parquet_sha256"],
            "holdout export content": manifest_h["content_sha256"],
            "models/index.csv": file_hash(run_dir / "models/index.csv"),
            **{f"models/{e.file}": file_hash(run_dir / "models" / e.file) for e in index.itertuples()},
        })
        threshold = float(pd.read_csv(run_dir / "classification_metrics.csv").set_index("strategy").at[SIMILARITY, "threshold"])
        if abs(threshold - THRESHOLD) > 1e-6:
            raise HoldoutError("the class threshold is not the pre-registered 0.432139")
        side = derana_side(obs_d, dataset.freeze.manifest_cutoff(manifest_d), run_dir)  # before any holdout row
        obs_h, manifest_h = evaluation.load_evaluation(export_dir)
        result = holdout_side(side, obs_h, evaluation.manifest_cutoff(manifest_h), threshold)
    except (HoldoutError, evaluation.FreezeError) as exc:
        print(f"holdout test refused: {exc}", file=sys.stderr)
        return 2
    names = dataset.channel_names()
    key = anonymous(result["scored"]["channel_id"])
    write(out_dir, {
        "summary.md": summary_markdown(result, names),
        "metrics.csv": result["overall"].to_csv(index=False),
        "classification.csv": result["classification"].to_csv(index=False),
        "channels.csv": result["per_channel"].assign(neighbour=result["per_channel"]["neighbour"].map(
            lambda c: names.get(c, c))).to_csv(index=False),
        "predictions.csv": result["scored"].assign(channel=result["scored"]["channel_id"].map(key)).to_csv(index=False),
        "run.json": json.dumps({
            "holdout_export": manifest_h["freeze_id"], "holdout_content_sha256": manifest_h["content_sha256"],
            "training_freeze": manifest_d["freeze_id"], "training_content_sha256": manifest_d["content_sha256"],
            "git_commit": dataset.freeze.git_commit(), "threshold": result["threshold"],
            "channel_only_rate": result["base_rate"], "period": [PERIOD_START.isoformat(), PERIOD_END.isoformat()],
            "profile_end": PROFILE_END.isoformat(), "seed": evaluate.SEED, "replicates": evaluate.REPLICATES,
            "intervals": result["intervals"], "decisions": result["decisions"], "pre_registered": PLAN_DOC.name,
            "versions": {p: importlib.metadata.version(p) for p in ("xgboost", "pandas", "numpy", "scikit-learn")},
        }, indent=2, default=float) + "\n",
    })
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"written to {out_dir.relative_to(ROOT) if ROOT in out_dir.parents else out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
