"""Run 2: tune and compare the learning strategies on the validation period only.

Everything observed from the test start on is dropped before the dataset is built,
so no test video, label or view count exists anywhere in this run.

Rolling time-based folds (split.rolling_folds): two 5-day blocks before the
validation period, then the validation period itself. Each fold trains on videos
whose label window closed before it starts, and recomputes the channel profiles
and B* from that training period. Every strategy tries the same LightGBM grid;
the similarity-weighted ones also try alpha and k.

Settings are compared by overall ROC-AUC averaged over folds (ties: the first,
simplest, setting). The similarity-weighted strategies try 8 times as many
settings, so a score on rows used to choose them would favour them. Therefore:
- the validation table uses settings chosen on the two earlier folds only;
- the settings for the final run are chosen on all three folds.

Reads only the verified freeze (no database, no .env) and writes to
research/component_1/results/modeling/<freeze_id>/run2_validation/ (git-ignored).

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/tuning.py
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import itertools
import json
import sys
from pathlib import Path
from typing import Any, Callable, NamedTuple

import pandas as pd


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"c1_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dataset = _load("dataset")
split = _load("split")
strategies = _load("strategies")
evaluate = _load("evaluate")

RUN_NAME = "run2_validation"
LABEL = dataset.LABEL
# Simplest first: a tie keeps the smaller model and the weighting closest to traditional pooling.
MODEL_GRID = [{"num_leaves": leaves, "min_child_samples": rows}
              for leaves, rows in itertools.product((7, 15, 31), (20, 10, 5))]
WEIGHT_GRID = [{"alpha": alpha, "k": k} for alpha, k in itertools.product((0.75, 0.5, 0.25, 0.0), ("all", 3))]
BASE = tuple(dataset.FEATURE_COLUMNS)
COLUMNS = {
    "channel_only": BASE,
    "traditional_pooled": BASE,
    "similarity_weighted": BASE,
    "traditional_pooled_bstar": (*BASE, strategies.B_STAR),
    "similarity_weighted_bstar": (*BASE, strategies.B_STAR),
}
BANDS = ("small", "medium", "large")


def settings(strategy: str) -> list[dict[str, Any]]:
    weights = WEIGHT_GRID if strategy.startswith("similarity_weighted") else [{}]
    return [{**model, **weight} for weight in weights for model in MODEL_GRID]


class Prepared(NamedTuple):
    fold: Any
    train: pd.DataFrame
    held: pd.DataFrame
    profiles: pd.DataFrame
    similarity: pd.DataFrame
    neighbours: dict[Any, dict[str, dict[str, float]]]  # by k
    matrices: dict[tuple[str, ...], tuple[pd.DataFrame, pd.DataFrame]]  # by feature columns


def prepare(obs: pd.DataFrame, table: pd.DataFrame, ages: pd.DataFrame, fold) -> Prepared:
    """Everything a fold needs, from its own training period."""
    rows = dataset.labelled(table)
    train = rows[rows["published_at"] < fold.train_end].copy()
    held = rows[(rows["published_at"] >= fold.start) & (rows["published_at"] < fold.end)].copy()
    profiles = strategies.channel_profiles(obs, table, fold.train_end)
    similarity = strategies.similarity_matrix(profiles)
    candidates = sorted(train["channel_id"].unique())
    neighbours = {"all": strategies.nearest_channels(similarity, candidates, None),
                  3: strategies.nearest_channels(similarity, candidates, 3)}
    for part in (train, held):
        part[strategies.B_STAR] = strategies.shrinkage_baseline(
            part, ages, neighbours[3], dataset.labels.prior_baselines, dataset.HORIZON)
    outcomes = list(dataset.OUTCOME_COLUMNS)
    matrices = {columns: strategies.design(train.drop(columns=outcomes), held.drop(columns=outcomes), columns)
                for columns in set(COLUMNS.values())}
    return Prepared(fold, train, held, profiles, similarity, neighbours, matrices)


def score(strategy: str, setting: dict[str, Any], data: Prepared, fit_for: Callable[..., Any]) -> pd.DataFrame:
    """Scores of the fold's held rows, with the label and channel for the metrics."""
    X, S = data.matrices[COLUMNS[strategy]]
    y, channels, held_channels = data.train[LABEL], data.train["channel_id"], data.held["channel_id"]
    fit = fit_for(min_child_samples=setting["min_child_samples"], num_leaves=setting["num_leaves"])
    if strategy == "channel_only":
        out = strategies.score_channel_only(X, y, channels, S, held_channels, fit)
    elif strategy.startswith("traditional_pooled"):
        out = strategies.score_pooled(X, y, S, fit)
    else:
        out = strategies.score_weighted(X, y, channels, S, held_channels, data.neighbours[setting["k"]],
                                        setting["alpha"], fit)
    return data.held[["video_id", "channel_id", "published_at", "size_band", LABEL]].join(out)


def tune(prepared: list[Prepared], fit_for: Callable[..., Any]) -> tuple[pd.DataFrame, dict[tuple[str, int], pd.DataFrame]]:
    """Every strategy, setting and fold: metrics per row, and the last fold's scores by (strategy, setting)."""
    out, last = [], {}
    for strategy in COLUMNS:
        for i, setting in enumerate(settings(strategy)):
            for f, data in enumerate(prepared, start=1):
                rows = score(strategy, setting, data, fit_for)
                metrics = evaluate.ranking_metrics(rows[LABEL].to_numpy(), rows["score"].to_numpy())
                out.append({"strategy": strategy, "setting": i, **{"alpha": None, "k": None, **setting}, "fold": f,
                            "train_rows": len(data.train), **metrics,
                            "mean_channel_roc_auc": evaluate.mean_channel_auc(rows, LABEL)})
                if f == len(prepared):
                    last[strategy, i] = rows
    return pd.DataFrame(out), last


def choose(grid: pd.DataFrame, folds: list[int]) -> pd.DataFrame:
    """The setting with the highest mean overall ROC-AUC over the given folds, per strategy."""
    mean = (grid[grid["fold"].isin(folds)].groupby(["strategy", "setting"], sort=False)
            .agg(mean_roc_auc=("roc_auc", "mean")).reset_index().sort_values("setting", kind="stable"))
    best = mean.loc[mean.groupby("strategy", sort=False)["mean_roc_auc"].idxmax()]
    return best.set_index("strategy").loc[list(COLUMNS)]


def run(obs: pd.DataFrame, periods, fit_for: Callable[..., Any] = strategies.lightgbm_fit) -> dict[str, Any]:
    known = obs[obs["observed_at"] < periods.test_start]
    table, _ = dataset.build_dataset(known, periods.test_start)
    ages = dataset.labels.views_at_age(known, periods.test_start)
    prepared = [prepare(known, table, ages, fold) for fold in split.rolling_folds(periods)]
    grid, last = tune(prepared, fit_for)
    folds = sorted(grid["fold"].unique())
    reported, final = choose(grid, folds[:-1]), choose(grid, folds)
    predictions = pd.concat([last[s, reported.at[s, "setting"]].assign(strategy=s) for s in COLUMNS], ignore_index=True)
    return {"prepared": prepared, "grid": grid, "reported": reported, "final": final, "predictions": predictions,
            "metrics": validation_metrics(predictions)}


def validation_metrics(predictions: pd.DataFrame) -> pd.DataFrame:
    out = []
    for strategy in COLUMNS:
        rows = predictions[predictions["strategy"] == strategy]
        per_channel = evaluate.channel_metrics(rows, LABEL)
        ranking = lambda g: evaluate.ranking_metrics(g[LABEL].to_numpy(), g["score"].to_numpy())
        out.append({"strategy": strategy, "scope": "overall", "group": "all", **ranking(rows),
                    "mean_channel_roc_auc": evaluate.mean_channel_auc(rows, LABEL),
                    "channels": int(per_channel["counted"].sum())})
        out += [{"strategy": strategy, "scope": "size_band", "group": b, **ranking(rows[rows["size_band"] == b])}
                for b in BANDS if (rows["size_band"] == b).any()]
        sources = rows.groupby("channel_id")["source"].first()
        out += [{"strategy": strategy, "scope": "channel", **m, "source": sources[m["group"]]}
                for m in per_channel.to_dict("records")]
    return pd.DataFrame(out)


# Output -----------------------------------------------------------------------------------------

def setting_text(strategy: str, index: int) -> str:
    return ", ".join(f"{k}={v}" for k, v in settings(strategy)[index].items())


def neighbour_table(data: Prepared, names: dict[str, str]) -> pd.DataFrame:
    """Each channel's 3 most similar channels among those with training videos."""
    trained = data.train["channel_id"].value_counts()
    rows = []
    for channel in data.similarity.index:
        near = data.similarity.loc[channel, [c for c in trained.index if c != channel]]
        near = near.sort_values(ascending=False, kind="stable").head(strategies.TOP_K)
        rows.append({"channel": names.get(channel, channel), "training videos": int(trained.get(channel, 0)),
                     **{f"neighbour {i}": f"{names.get(c, c)} ({s:.2f})" for i, (c, s) in enumerate(near.items(), 1)}})
    return pd.DataFrame(rows).sort_values("training videos", ascending=False, kind="stable")


def fold_table(prepared: list[Prepared]) -> pd.DataFrame:
    local = lambda t: t.tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    return pd.DataFrame([{"fold": i, "train_before": local(d.fold.train_end), "validate_from": local(d.fold.start),
                          "validate_before": local(d.fold.end), "train_videos": len(d.train),
                          "train_channels": d.train["channel_id"].nunique(), "validation_videos": len(d.held),
                          "positive_rate": float(d.held[LABEL].mean())} for i, d in enumerate(prepared, start=1)])


def summary_markdown(result: dict[str, Any], freeze_id: str, names: dict[str, str]) -> str:
    metrics, grid = result["metrics"], result["grid"]
    overall = metrics[metrics["scope"] == "overall"]
    main = overall[["strategy", "n", "positive_rate", "roc_auc", "pr_auc", "mean_channel_roc_auc"]].assign(
        channels=overall["channels"].astype(int),
        settings=[setting_text(s, result["reported"].at[s, "setting"]) for s in overall["strategy"]])
    by_fold = grid.pivot(index=["strategy", "setting"], columns="fold", values="roc_auc")
    final = pd.DataFrame([{"strategy": s, "settings tried": len(settings(s)), "settings": setting_text(s, i),
                           "mean fold roc_auc": mean, **{f"fold {f}": float(v) for f, v in by_fold.loc[(s, i)].items()}}
                          for s, i, mean in result["final"].itertuples()])
    bands = metrics[metrics["scope"] == "size_band"].pivot(index="group", columns="strategy", values="roc_auc")
    counts = metrics[(metrics["scope"] == "size_band")].drop_duplicates("group").set_index("group")["n"]
    bands = bands.loc[[b for b in BANDS if b in bands.index], list(COLUMNS)]
    bands.insert(0, "n", counts)
    channels = metrics[metrics["scope"] == "channel"].pivot(index="group", columns="strategy", values="roc_auc")[list(COLUMNS)]
    info = metrics[metrics["scope"] == "channel"].drop_duplicates("group").set_index("group")
    channels.insert(0, "n", info["n"])
    channels.insert(1, "counted", info["counted"].map({True: "yes", False: "no"}))
    channels.index = [names.get(c, c) for c in channels.index]
    last = result["prepared"][-1]
    profiles = last.profiles.rename(index=lambda c: names.get(c, c))
    table = lambda df, name: evaluate.markdown(df.rename_axis(name).reset_index())
    return "\n\n".join([
        f"# Run 2, validation only: {LABEL} ({freeze_id})",
        "No test video was read into this run. Settings chosen on folds 1 and 2; scores are for the validation period "
        "(fold 3), trained on the training period.",
        "## Validation", evaluate.markdown(main),
        "Random scores give ROC-AUC 0.5 and PR-AUC = positive_rate. mean_channel_roc_auc is the unweighted mean over "
        f"the {int(overall['channels'].iloc[0])} channels with at least {evaluate.MIN_CHANNEL_ROWS} validation videos and both classes.",
        "## Validation ROC-AUC per size band", table(bands, "size_band"),
        "## Validation ROC-AUC per channel",
        table(channels.sort_values("n", ascending=False), "channel"),
        "## Most similar channels (profile v2, training period)", evaluate.markdown(neighbour_table(last, names)),
        "## Channel profiles", table(profiles, "channel"),
        "## Settings for the final run", "Chosen on all three folds. Their fold scores are optimistic, more so for "
        "strategies that tried more settings.", evaluate.markdown(final),
        "## Rolling folds", evaluate.markdown(fold_table(result["prepared"])),
    ]) + "\n"


def write_results(result: dict[str, Any], manifest: dict[str, Any], out_dir: Path, names: dict[str, str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result["grid"].to_csv(out_dir / "tuning_grid.csv", index=False)
    result["metrics"].to_csv(out_dir / "validation_metrics.csv", index=False)
    result["predictions"].to_csv(out_dir / "validation_predictions.csv", index=False)
    result["prepared"][-1].similarity.to_csv(out_dir / "channel_similarity.csv")
    chosen = lambda best: {s: {**settings(s)[i], "mean_roc_auc": mean} for s, i, mean in best.itertuples()}
    (out_dir / "settings.json").write_text(json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"],
        "git_commit": dataset.freeze.git_commit(), "seed": strategies.SEED, "test_period_used": False,
        "versions": {p: importlib.metadata.version(p) for p in ("lightgbm", "scikit-learn", "pandas", "numpy")},
        "folds": json.loads(fold_table(result["prepared"]).to_json(orient="records")),
        "validation_table_settings": chosen(result["reported"]), "final_run_settings": chosen(result["final"]),
    }, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(result, manifest["freeze_id"], names), encoding="utf-8")


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    result = run(obs, split.FREEZE_SPLIT)
    out_dir = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / RUN_NAME
    write_results(result, manifest, out_dir, dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"written to {out_dir.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
