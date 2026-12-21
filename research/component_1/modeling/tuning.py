"""Run 3: compare the learning strategies with four model families, on the validation period only.

Everything observed from the test start on is dropped before the dataset is built,
so no test video, label or view count exists anywhere in this run.

Tuning is that of run 2 (commit 9e2255b) for every algorithm in algorithms.py.
Rolling time-based folds (split.rolling_folds): two 5-day blocks before the
validation period, then the validation period itself. Each fold trains on videos
whose label window closed before it starts, and recomputes the channel profiles
and B* from that training period. Settings are compared by overall ROC-AUC averaged
over folds (ties: the first, simplest, setting). The similarity-weighted strategies
also try alpha and k, 8 times as many settings, so a score on rows used to choose
them would favour them. Therefore:
- the validation table uses settings chosen on the two earlier folds only;
- the settings for the final run are chosen on all three folds.

Strategies are compared by evaluate.PRIMARY, the mean per-channel ROC-AUC.

Cold start (leave one channel out): each channel with at least 10 validation videos
is scored as if it had no labelled history. Its training videos leave the training
set, its views are not used for any baseline or B*, and its own baseline features
are hidden. Its video metadata and channel snapshots still give its similarity
profile. The own-baseline columns are left out of these models altogether: no
training video lacks a baseline, so each library would fill the gap in its own way
(LightGBM reads it as 0). B* becomes the neighbour baseline.

Reads only the verified freeze (no database, no .env) and writes to
research/component_1/results/modeling/<freeze_id>/run3_algorithms/ (git-ignored).

Usage (packages: research/component_1/requirements-modeling.txt; about 30 minutes):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/tuning.py
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import itertools
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple

import numpy as np
import pandas as pd
from joblib import Parallel, delayed


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"c1_{name}", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dataset = _load("dataset")
split = _load("split")
strategies = _load("strategies")
algorithms = _load("algorithms")
evaluate = _load("evaluate")

RUN_NAME = "run3_algorithms"
JOBS = 4  # processes; results do not depend on it
LABEL = dataset.LABEL
PRIMARY = evaluate.PRIMARY
# A tie keeps the first setting: the weighting closest to traditional pooling.
WEIGHT_GRID = [{"alpha": alpha, "k": k} for alpha, k in itertools.product((0.75, 0.5, 0.25, 0.0), ("all", 3))]
BASE = tuple(dataset.FEATURE_COLUMNS)
COLUMNS = {
    "channel_only": BASE,
    "traditional_pooled": BASE,
    "similarity_weighted": BASE,
    "traditional_pooled_bstar": (*BASE, strategies.B_STAR),
    "similarity_weighted_bstar": (*BASE, strategies.B_STAR),
}
OWN_BASELINE = tuple(c for c in BASE if c.startswith("baseline_"))
OWN_COUNTS = tuple(c for c in BASE if c.startswith("n_prior_"))
COMPARISONS = (("similarity_weighted", "traditional_pooled"), ("similarity_weighted", "channel_only"))
BANDS = ("small", "medium", "large")
KEYS = ["algorithm", "strategy"]


def settings(grid: list[dict[str, Any]], strategy: str) -> list[dict[str, Any]]:
    weights = WEIGHT_GRID if strategy.startswith("similarity_weighted") else [{}]
    return [{**model, **weight} for weight in weights for model in grid]


class Prepared(NamedTuple):
    fold: Any
    train: pd.DataFrame
    held: pd.DataFrame
    profiles: pd.DataFrame
    similarity: pd.DataFrame
    neighbours: dict[Any, dict[str, dict[str, float]]]  # by k
    matrices: dict[str, tuple[pd.DataFrame, pd.DataFrame]]  # by strategy


def prepare(obs: pd.DataFrame, table: pd.DataFrame, ages: pd.DataFrame, fold, hidden: str | None = None) -> Prepared:
    """Everything a fold needs, from its own training period. With a hidden channel only that channel is
    scored, and nothing that depends on its views is used (cold start)."""
    rows = dataset.labelled(table)
    train = rows[rows["published_at"] < fold.train_end].copy()
    held = rows[(rows["published_at"] >= fold.start) & (rows["published_at"] < fold.end)].copy()
    if hidden is not None:
        train, held = train[train["channel_id"] != hidden].copy(), held[held["channel_id"] == hidden].copy()
        ages = ages[ages["channel_id"] != hidden]
        held[list(OWN_BASELINE)], held[list(OWN_COUNTS)] = np.nan, 0
    profiles = strategies.channel_profiles(obs, table, fold.train_end)
    similarity = strategies.similarity_matrix(profiles)
    candidates = sorted(train["channel_id"].unique())
    neighbours = {"all": strategies.nearest_channels(similarity, candidates, None),
                  3: strategies.nearest_channels(similarity, candidates, 3)}
    for part in (train, held):
        part[strategies.B_STAR] = strategies.shrinkage_baseline(
            part, ages, neighbours[3], dataset.labels.prior_baselines, dataset.HORIZON)
    outcomes = list(dataset.OUTCOME_COLUMNS)
    left_out = set() if hidden is None else {*OWN_BASELINE, *OWN_COUNTS}
    matrices = {columns: strategies.design(train.drop(columns=outcomes), held.drop(columns=outcomes),
                                           [c for c in columns if c not in left_out])
                for columns in set(COLUMNS.values())}
    return Prepared(fold, train, held, profiles, similarity, neighbours, {s: matrices[c] for s, c in COLUMNS.items()})


def score(strategy: str, setting: dict[str, Any], data: Prepared, fit_for: Callable[..., Any]) -> pd.DataFrame:
    """Scores of the fold's held rows, with the label and channel for the metrics."""
    X, S = data.matrices[strategy]
    y, channels, held_channels = data.train[LABEL], data.train["channel_id"], data.held["channel_id"]
    fit = fit_for(**{name: value for name, value in setting.items() if name not in ("alpha", "k")})
    if strategy == "channel_only":
        out = strategies.score_channel_only(X, y, channels, S, held_channels, fit)
    elif strategy.startswith("traditional_pooled"):
        out = strategies.score_pooled(X, y, S, fit)
    else:
        out = strategies.score_weighted(X, y, channels, S, held_channels, data.neighbours[setting["k"]],
                                        setting["alpha"], fit)
    return data.held[["video_id", "channel_id", "published_at", "size_band", LABEL]].join(out)


def setting_text(setting: dict[str, Any]) -> str:
    return ", ".join(f"{name}={value}" for name, value in setting.items())


def tune(prepared: list[Prepared], name: str, algorithm, jobs: int = 1) -> tuple[pd.DataFrame, dict[tuple[str, int], pd.DataFrame]]:
    """Every strategy, setting and fold of one algorithm: metrics per row, and the last fold's scores by
    (strategy, setting)."""
    tasks = [(strategy, i, setting, f) for strategy in COLUMNS
             for i, setting in enumerate(settings(algorithm.grid, strategy)) for f in range(len(prepared))]
    scored = Parallel(n_jobs=jobs)(delayed(score)(strategy, setting, prepared[f], algorithm.fit_for)
                                   for strategy, _, setting, f in tasks)
    grid = pd.DataFrame([{
        "algorithm": name, "strategy": strategy, "setting": i, "settings": setting_text(setting), "fold": f + 1,
        "train_rows": len(prepared[f].train),
        **evaluate.ranking_metrics(rows[LABEL].to_numpy(), rows["score"].to_numpy()),
        PRIMARY: evaluate.mean_channel_auc(rows, LABEL)} for (strategy, i, setting, f), rows in zip(tasks, scored)])
    return grid, {(strategy, i): rows for (strategy, i, _, f), rows in zip(tasks, scored) if f == len(prepared) - 1}


def choose(grid: pd.DataFrame, folds: list[int]) -> pd.DataFrame:
    """The setting with the highest mean overall ROC-AUC over the given folds, per algorithm and strategy."""
    mean = (grid[grid["fold"].isin(folds)].groupby([*KEYS, "setting", "settings"], sort=False)
            .agg(mean_roc_auc=("roc_auc", "mean")).reset_index().sort_values("setting", kind="stable"))
    best = mean.loc[mean.groupby(KEYS, sort=False)["mean_roc_auc"].idxmax()]
    return best.set_index(KEYS).loc[list(dict.fromkeys(zip(grid["algorithm"], grid["strategy"])))]


def cold_start(obs: pd.DataFrame, table: pd.DataFrame, ages: pd.DataFrame, fold, chosen: pd.DataFrame,
               models: Mapping[str, Any]) -> pd.DataFrame:
    """Scores of each channel with at least 10 held videos in the fold, with its labelled history hidden. The
    chosen settings are those of the main table, so they were tuned with all channels present."""
    rows = dataset.labelled(table)
    counts = rows.loc[(rows["published_at"] >= fold.start) & (rows["published_at"] < fold.end), "channel_id"].value_counts()
    out = []
    for channel in sorted(counts.index[counts >= evaluate.MIN_CHANNEL_ROWS]):
        data = prepare(obs, table, ages, fold, hidden=channel)
        for (name, strategy), i in chosen["setting"].items():
            setting = settings(models[name].grid, strategy)[i]
            out.append(score(strategy, setting, data, models[name].fit_for).assign(algorithm=name, strategy=strategy))
    return pd.concat(out, ignore_index=True)


def run(obs: pd.DataFrame, periods, models: Mapping[str, Any] = algorithms.ALGORITHMS, jobs: int = 1,
        log: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    known = obs[obs["observed_at"] < periods.test_start]
    table, _ = dataset.build_dataset(known, periods.test_start)
    ages = dataset.labels.views_at_age(known, periods.test_start)
    prepared = [prepare(known, table, ages, fold) for fold in split.rolling_folds(periods)]
    grids, last = [], {}
    for name, algorithm in models.items():
        started = time.monotonic()
        grid, scores = tune(prepared, name, algorithm, jobs)
        grids.append(grid)
        last.update({(name, *key): rows for key, rows in scores.items()})
        log(f"{name}: {len(grid)} settings x folds in {(time.monotonic() - started) / 60:.1f} min")
    grid = pd.concat(grids, ignore_index=True)
    folds = sorted(grid["fold"].unique())
    reported, final = choose(grid, folds[:-1]), choose(grid, folds)
    predictions = pd.concat([last[name, strategy, i].assign(algorithm=name, strategy=strategy)
                             for (name, strategy), i in reported["setting"].items()], ignore_index=True)
    cold = cold_start(known, table, ages, prepared[-1].fold, reported, models)
    log("cold start done")
    return {"prepared": prepared, "grid": grid, "reported": reported, "final": final, "predictions": predictions,
            "metrics": metric_table(predictions), "cold_predictions": cold, "cold_metrics": metric_table(cold),
            "intervals": pd.concat([intervals(predictions).assign(evaluation="validation"),
                                    intervals(cold).assign(evaluation="cold_start")], ignore_index=True)}


def metric_table(predictions: pd.DataFrame) -> pd.DataFrame:
    """Metrics per algorithm and strategy: overall, per size band and per channel."""
    ranking = lambda g: evaluate.ranking_metrics(g[LABEL].to_numpy(), g["score"].to_numpy())
    out = []
    for (name, strategy), rows in predictions.groupby(KEYS, sort=False):
        key = {"algorithm": name, "strategy": strategy}
        per_channel = evaluate.channel_metrics(rows, LABEL)
        out.append({**key, "scope": "overall", "group": "all", PRIMARY: evaluate.mean_channel_auc(rows, LABEL),
                    "channels": int(per_channel["counted"].sum()), **ranking(rows)})
        out += [{**key, "scope": "size_band", "group": b, **ranking(rows[rows["size_band"] == b])}
                for b in BANDS if (rows["size_band"] == b).any()]
        sources = rows.groupby("channel_id")["source"].first()
        out += [{**key, "scope": "channel", **m, "source": sources[m["group"]]} for m in per_channel.to_dict("records")]
    return pd.DataFrame(out)


def intervals(predictions: pd.DataFrame) -> pd.DataFrame:
    """Paired bootstrap intervals of the primary metric for COMPARISONS, per algorithm."""
    out = []
    for name, rows in predictions.groupby("algorithm", sort=False):
        scores = rows.pivot(index="video_id", columns="strategy", values="score")
        videos = rows.drop_duplicates("video_id").set_index("video_id").loc[scores.index]
        for first, second in COMPARISONS:
            out.append({"algorithm": name, "comparison": f"{first} - {second}", **evaluate.bootstrap_difference(
                videos[LABEL].to_numpy(), videos["channel_id"].to_numpy(), scores[first].to_numpy(), scores[second].to_numpy())})
    return pd.DataFrame(out)


# Output -----------------------------------------------------------------------------------------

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


def channel_table(metrics: pd.DataFrame, names: dict[str, str], counted_only: bool = False) -> pd.DataFrame:
    """ROC-AUC per channel (columns, most videos first) for each algorithm and strategy, after the mean."""
    rows = metrics[metrics["scope"] == "channel"]
    if counted_only:
        rows = rows[rows["counted"].astype(bool)]
    order = rows.drop_duplicates("group").sort_values("n", ascending=False, kind="stable")
    wide = rows.pivot(index=KEYS, columns="group", values="roc_auc")[list(order["group"])]
    wide.columns = [f"{names.get(c, c)} ({n})" for c, n in zip(order["group"], order["n"])]
    overall = metrics[metrics["scope"] == "overall"].set_index(KEYS)
    wide = wide.loc[overall.index]
    wide.insert(0, PRIMARY, overall[PRIMARY])
    return wide


def summary_markdown(result: dict[str, Any], freeze_id: str, names: dict[str, str]) -> str:
    metrics, reported, final = result["metrics"], result["reported"], result["final"]
    overall = metrics[metrics["scope"] == "overall"].set_index(KEYS)
    n, rate, channels = (overall[c].iloc[0] for c in ("n", "positive_rate", "channels"))
    main = overall[[PRIMARY, "roc_auc", "pr_auc"]].assign(settings=reported["settings"])
    bands = metrics[metrics["scope"] == "size_band"].copy()
    bands["group"] = bands["group"] + " (" + bands["n"].astype(str) + ")"
    bands = bands.pivot(index=KEYS, columns="group", values="roc_auc").loc[overall.index]
    cold = channel_table(result["cold_metrics"], names, counted_only=True)
    cold.insert(1, "mean with its labels", overall[PRIMARY])
    by_fold = result["grid"].pivot(index=[*KEYS, "setting"], columns="fold", values="roc_auc")
    tried = result["grid"].groupby(KEYS)["setting"].nunique()
    final_table = pd.DataFrame([{"algorithm": name, "strategy": strategy, "settings tried": int(tried[name, strategy]),
                                 "settings": text, "mean fold roc_auc": mean,
                                 **{f"fold {f}": float(v) for f, v in by_fold.loc[(name, strategy, i)].items()}}
                                for (name, strategy), i, text, mean in final.itertuples()])
    profiles = result["prepared"][-1].profiles.rename(index=lambda c: names.get(c, c)).rename_axis("channel")
    span = lambda kind: evaluate.markdown(result["intervals"].loc[
        result["intervals"]["evaluation"] == kind, ["algorithm", "comparison", "difference", "low", "high"]])
    table = lambda df: evaluate.markdown(df.reset_index())
    return "\n\n".join([
        f"# Run 3, validation only: {LABEL} ({freeze_id})",
        "No test video was read into this run. Settings chosen on folds 1 and 2; scores are for the validation period "
        f"(fold 3), trained on the training period: {n:.0f} videos, positive rate {rate:.3f}.",
        "## Validation", table(main),
        f"Primary metric: {PRIMARY}, the unweighted mean ROC-AUC over the {channels:.0f} channels with at least "
        f"{evaluate.MIN_CHANNEL_ROWS} validation videos and both classes. Overall roc_auc and pr_auc are secondary. "
        "Random scores give ROC-AUC 0.5 and PR-AUC = positive rate.",
        "## Paired bootstrap 95% intervals on the primary metric", span("validation"),
        "Videos resampled within channels; the channels and the trained models are fixed.",
        "## Cold start: ROC-AUC with the channel's labelled history hidden", table(cold),
        "channel_only has no own labels left and gives every video the same all-channel rate, so its ROC-AUC is 0.5 by "
        "construction. Own-baseline columns are left out of these models.",
        "### Cold-start intervals", span("cold_start"),
        "## Validation ROC-AUC per channel", table(channel_table(metrics, names)),
        "The mean uses the counted channels only.",
        "## Validation ROC-AUC per size band", table(bands),
        "## Most similar channels (profile v2, training period)", evaluate.markdown(neighbour_table(result["prepared"][-1], names)),
        "## Channel profiles", table(profiles),
        "## Settings for the final run", "Chosen on all three folds by mean overall ROC-AUC. Their fold scores are "
        "optimistic, more so for strategies that tried more settings.", evaluate.markdown(final_table),
        "## Rolling folds", evaluate.markdown(fold_table(result["prepared"])),
    ]) + "\n"


def write_results(result: dict[str, Any], manifest: dict[str, Any], out_dir: Path, names: dict[str, str],
                  models: Mapping[str, Any] = algorithms.ALGORITHMS) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, key in (("tuning_grid", "grid"), ("validation_metrics", "metrics"), ("validation_predictions", "predictions"),
                      ("cold_start_metrics", "cold_metrics"), ("cold_start_predictions", "cold_predictions"),
                      ("bootstrap_intervals", "intervals")):
        result[key].to_csv(out_dir / f"{name}.csv", index=False)
    result["prepared"][-1].similarity.to_csv(out_dir / "channel_similarity.csv")

    def chosen(best: pd.DataFrame) -> dict[str, Any]:
        out: dict[str, Any] = {name: {} for name in models}
        for (name, strategy), i, _, mean in best.itertuples():
            out[name][strategy] = {**settings(models[name].grid, strategy)[i], "mean_roc_auc": mean}
        return out
    (out_dir / "settings.json").write_text(json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"],
        "git_commit": dataset.freeze.git_commit(), "seed": algorithms.SEED, "test_period_used": False,
        "primary_metric": PRIMARY,
        "versions": {p: importlib.metadata.version(p) for p in (*algorithms.PACKAGES, "pandas", "numpy")},
        "folds": json.loads(fold_table(result["prepared"]).to_json(orient="records")),
        "validation_table_settings": chosen(result["reported"]), "final_run_settings": chosen(result["final"]),
    }, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(result, manifest["freeze_id"], names), encoding="utf-8")


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    result = run(obs, split.FREEZE_SPLIT, jobs=JOBS, log=lambda text: print(text, flush=True))
    out_dir = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / RUN_NAME
    write_results(result, manifest, out_dir, dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"written to {out_dir.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
