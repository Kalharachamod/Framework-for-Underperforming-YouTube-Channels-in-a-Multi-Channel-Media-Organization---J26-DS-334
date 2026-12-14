"""Manipulation resilience: fake view spikes in the training data, with and without the view filter.

The filter rules are in preprocessing/view_filter.py. Version 1 (tested with x10
spikes, results in robustness/) failed; version 2 is the second attempt, tested with
x10 and x3 spikes, results in robustness_v2/. Injection: the views of a random 5% of
the final training videos are multiplied in every snapshot from 2 days after
publication on; a seed picks the same videos for every spike size. Labels and baselines are rebuilt from the changed data, the final
XGBoost settings are retrained, and the test period is scored.

Conditions: clean, clean with filter (what the filter itself costs), and for each
spike size injected and injected with filter, once per seed. The filter sees the same
changed data as the model, only snapshots from before the test start, and recomputes
its limits from them. Flagged videos lose their views: no training row, no part in
any baseline. Test videos are never changed or removed, and every condition is scored
against the labels of the clean data, so all conditions answer the same question.

This measures robustness only. The final result stays run 4; nothing is chosen here.
The clean condition must reproduce the saved run 4 scores, or the script stops.

Writes to research/component_1/results/modeling/<freeze_id>/run4_final/robustness_v2/
(robustness/ for version 1).

Usage (packages: research/component_1/requirements-modeling.txt; about 5 minutes):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/robustness.py [--filter v1]
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any, Collection

import numpy as np
import pandas as pd


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(f"c1_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_HERE = Path(__file__).resolve().parent
final = _load(_HERE / "final.py")
view_filter = _load(_HERE.parent / "preprocessing/view_filter.py")
tuning, dataset, evaluate, split = final.tuning, final.dataset, final.evaluate, final.split

LABEL, PRIMARY = tuning.LABEL, tuning.PRIMARY
SHARE, FROM_DAY = 0.05, pd.Timedelta(days=2)
VERSIONS = {"v1": ((10,), "robustness"), "v2": ((10, 3), "robustness_v2")}  # spike sizes and output folder
SEEDS = (1, 2, 3, 4, 5)
FILTER = ", filter"
MAIN_STRATEGIES = ("channel_only", "traditional_pooled", "similarity_weighted")


def choose_videos(train_videos: Collection[str], seed: int) -> list[str]:
    """A random 5% of the training videos."""
    videos = sorted(train_videos)
    return list(np.random.default_rng(seed).choice(videos, size=round(SHARE * len(videos)), replace=False))


def inject(obs: pd.DataFrame, videos: Collection[str], factor: int) -> pd.DataFrame:
    """The fake spike: `factor` times the views in every snapshot from 2 days after publication on."""
    hit = obs["video_id"].isin(videos) & (obs["observed_at"] >= obs["published_at"] + FROM_DAY)
    return obs.assign(view_count=obs["view_count"].where(~hit, obs["view_count"] * factor))


def apply_filter(obs: pd.DataFrame, fold, rule: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Flags from snapshots before the test start, for videos published before it; and the data without their views."""
    known = obs[(obs["observed_at"] < fold.start) & (obs["published_at"] < fold.start)]
    flags = view_filter.RULES[rule](known, fold.train_end, fold.start)
    return view_filter.without_views(obs, flags.index[flags["flagged"]]), flags


def prepare(obs: pd.DataFrame, cutoff, fold, clean: pd.DataFrame | None = None):
    """tuning.prepare on these observations; the test videos keep their labels from the clean table."""
    table, _ = dataset.build_dataset(obs, cutoff)
    if clean is not None:
        if not table["video_id"].equals(clean["video_id"]):
            raise ValueError("the tables list different videos")
        test = table["published_at"] >= fold.start
        table = table.assign(**{c: table[c].where(~test, clean[c]) for c in dataset.OUTCOME_COLUMNS})
    return table, tuning.prepare(obs, table, dataset.labels.views_at_age(obs, cutoff), fold)


def scores(data, chosen: pd.DataFrame, algorithm) -> pd.DataFrame:
    parts = [tuning.score(strategy, tuning.settings(algorithm.grid, strategy)[i], data, algorithm.fit_for)
             .assign(algorithm=name, strategy=strategy) for (name, strategy), i in chosen["setting"].items()]
    return pd.concat(parts, ignore_index=True)


def run(obs: pd.DataFrame, cutoff, fold, chosen: pd.DataFrame, algorithm, rule: str = "v2", seeds=SEEDS,
        log=lambda text: None) -> dict[str, Any]:
    clean, data = prepare(obs, cutoff, fold)
    train_labels = data.train.set_index("video_id")[LABEL]
    metrics, filters, predictions = [], [], {}

    def add(condition: str, seed: int | None, changed: pd.DataFrame, injected: Collection[str]) -> None:
        flags = None
        if condition.endswith(FILTER):
            changed, flags = apply_filter(changed, fold, rule)
        _, part = prepare(changed, cutoff, fold, clean)
        rows = scores(part, chosen, algorithm)
        predictions[condition, seed] = rows
        own = part.train.set_index("video_id")[LABEL]
        both = own.index.intersection(train_labels.index)
        info = {"condition": condition, "seed": seed, "train_videos": len(own), "injected_left": int(own.index.isin(injected).sum()),
                "labels_changed": int((own[both] != train_labels[both]).sum())}
        if flags is not None:
            flagged = flags.index[flags["flagged"]]
            real = train_labels.index.difference(injected)
            filters.append({"condition": condition, "seed": seed, "injected": len(injected),
                            "injected_flagged": int(pd.Index(injected).isin(flagged).sum()),
                            "real_training_videos": len(real), "real_flagged": int(real.isin(flagged).sum())})
        overall = tuning.metric_table(rows).query("scope == 'overall'")
        metrics.extend({**info, "strategy": m.strategy, PRIMARY: getattr(m, PRIMARY), "roc_auc": m.roc_auc, "pr_auc": m.pr_auc}
                       for m in overall.itertuples())
        log(f"{condition}{'' if seed is None else f', seed {seed}'} done")

    for suffix in ("", FILTER):
        add(f"clean{suffix}", None, obs, [])
    for factor in VERSIONS[rule][0]:
        for seed in seeds:
            injected = choose_videos(train_labels.index, seed)
            for suffix in ("", FILTER):
                add(f"injected x{factor}{suffix}", seed, inject(obs, injected, factor), injected)
    return {"metrics": pd.DataFrame(metrics), "filter": pd.DataFrame(filters), "predictions": predictions, "data": data, "rule": rule,
            "flags": view_filter.RULES[rule](obs, fold.train_end, fold.start), "train_flags": apply_filter(obs, fold, rule)[1]}


# Output -----------------------------------------------------------------------------------------

def flag_table(flags: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    """Real videos flagged per channel, most videos first, with a total row."""
    def row(name: str, g: pd.DataFrame) -> dict[str, Any]:
        return {"channel": name, "videos": len(g), "spike": int(g["spike"].sum()), "views went down": int(g["drop"].sum()),
                "flagged": int(g["flagged"].sum()), "flagged %": f"{100 * g['flagged'].mean():.1f}"}
    groups = sorted(flags.groupby("channel_id"), key=lambda item: -len(item[1]))
    rows = [row(names.get(c, c), g) for c, g in groups]
    return pd.DataFrame([*rows, row("All channels", flags)])


def spread_table(metrics: pd.DataFrame, column: str) -> pd.DataFrame:
    """Mean (lowest to highest) over the seeds, per strategy and condition; clean data has one value."""
    def cell(values: pd.Series) -> str:
        return f"{values.mean():.3f}" + (f" ({values.min():.3f} to {values.max():.3f})" if len(values) > 1 else "")
    out = metrics.groupby(["strategy", "condition"])[column].agg(cell).unstack("condition")
    return out.loc[[s for s in tuning.COLUMNS if s in out.index], list(metrics["condition"].unique())].reset_index()


def summary_markdown(result: dict[str, Any], names: dict[str, str]) -> str:
    metrics, flags, train_flags = result["metrics"], result["flags"], result["train_flags"]
    table = evaluate.markdown
    train_ids = result["data"].train["video_id"]
    rows = metrics.drop_duplicates(["condition", "seed"])
    whole = lambda g, c: f"{g[c].mean():.0f}" + (f" ({g[c].min()} to {g[c].max()})" if len(g) > 1 else "")
    training = pd.DataFrame([{"condition": c, "training videos": whole(g, "train_videos"),
                              "injected videos left": whole(g, "injected_left"),
                              "training labels that differ from clean": whole(g, "labels_changed")}
                             for c in rows["condition"].unique() for g in [rows[rows["condition"] == c]]])
    caught = pd.DataFrame([{
        "condition": c, "injected videos": int(g["injected"].iloc[0]), "caught": whole(g, "injected_flagged"),
        "caught %": "n/a" if not g["injected"].any() else f"{100 * g['injected_flagged'].sum() / g['injected'].sum():.1f}",
        "real training videos": int(g["real_training_videos"].iloc[0]), "real flagged": whole(g, "real_flagged"),
        "real flagged %": f"{100 * g['real_flagged'].sum() / g['real_training_videos'].sum():.1f}"}
        for c, g in result["filter"].groupby("condition", sort=False)])
    filtered = rows.loc[rows["condition"].str.endswith(FILTER), "train_videos"]
    spikes = flags.loc[flags["flagged"], "first_flag_age"]
    alone = result["filter"].iloc[0]  # clean data with the filter
    real_flagged = alone["real_flagged"] / alone["real_training_videos"]
    return "\n\n".join([
        f"# Manipulation resilience, filter {result['rule']} (XGBoost, final settings)",
        *(["This is the second attempt. Version 1 of the filter failed: it flagged 99.8% of the real training videos."]
          if result["rule"] == "v2" else []),
        "Robustness only: the final result stays run 4. " + final.SEEN,
        f"Primary metric: {PRIMARY}. All conditions are scored on the same {len(result['data'].held)} test videos with their "
        f"clean labels. Injection: {SHARE:.0%} of the training videos, views multiplied from day {FROM_DAY.days} on, "
        f"{metrics['seed'].nunique()} seeds. Cells show the mean (lowest to highest) over the seeds.",
        f"**The filter flagged {real_flagged:.1%} of the real training videos in the clean data**, so the filtered conditions "
        f"train on {filtered.min()} to {filtered.max()} of {rows['train_videos'].max()} videos.",
        "## Primary metric", table(spread_table(metrics, PRIMARY)),
        "## Overall ROC-AUC", table(spread_table(metrics, "roc_auc")),
        "## What each condition trains on", table(training),
        "## What the filter catches in the training data", table(caught),
        "## Real videos flagged, whole freeze", "Clean data, all snapshots, videos with at least one nightly pair.",
        table(flag_table(flags, names)),
        f"Age at the first flag: median {spikes.median():.1f} days; {100 * (spikes <= 3).mean():.0f}% within 3 days of publication.",
        "## Real training videos flagged, as used in the test", "Clean data, snapshots before the test start.",
        table(flag_table(train_flags[train_flags.index.isin(train_ids)], names)),
    ]) + "\n"


def figure(metrics: pd.DataFrame, path: Path) -> None:
    """One panel per main strategy: every seed as a dot, the mean as a line."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10})
    conditions = list(metrics["condition"].unique())[::-1]
    fig, axes = plt.subplots(1, len(MAIN_STRATEGIES), figsize=(11, 0.9 + 0.58 * len(conditions)), sharex=True, sharey=True)
    for ax, strategy in zip(axes, MAIN_STRATEGIES):
        for y, condition in enumerate(conditions):
            values = metrics.loc[(metrics["strategy"] == strategy) & (metrics["condition"] == condition), PRIMARY]
            ax.scatter(values, [y] * len(values), s=45, color="#257de0", alpha=0.6, linewidth=0, zorder=3)
            ax.plot([values.mean()] * 2, [y - 0.28, y + 0.28], color="#191919", linewidth=2, zorder=4)
            ax.text(values.mean(), y + 0.34, f"{values.mean():.3f}", ha="center", va="bottom", fontsize=9, color="#191919")
        ax.set_yticks(range(len(conditions)), conditions)
        ax.set_ylim(-0.5, len(conditions) - 0.2)
        ax.set_title(strategy, loc="left", fontsize=10)
        ax.set_xlabel("Mean per-channel ROC-AUC", color="#666666")
        ax.grid(axis="x", color="#e7e7e7", linewidth=0.8, zorder=0)
        ax.tick_params(length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#c2c2c2")
    fig.suptitle("Fake view spikes in 5% of the training videos: dots are seeds, black lines are means", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def write_results(result: dict[str, Any], out_dir: Path, names: dict[str, str]) -> None:
    out_dir.mkdir(exist_ok=True)
    result["metrics"].to_csv(out_dir / "metrics.csv", index=False)
    result["filter"].to_csv(out_dir / "filter_on_training_data.csv", index=False)
    result["flags"].to_csv(out_dir / "real_videos_flags.csv")
    pd.concat([rows.assign(condition=c, seed=s) for (c, s), rows in result["predictions"].items()]).to_csv(
        out_dir / "predictions.csv", index=False)
    figure(result["metrics"], out_dir / "robustness.png")
    (out_dir / "summary.md").write_text(summary_markdown(result, names), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fake view spikes with and without the view filter")
    parser.add_argument("--filter", choices=sorted(VERSIONS), default="v2")
    rule = parser.parse_args(argv).filter
    obs, manifest = dataset.freeze.load_frozen()
    folder = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"]
    models = {final.MAIN: final.MODELS[final.MAIN]}
    chosen = final.load_settings(folder / tuning.RUN_NAME / "settings.json", manifest, models)
    cutoff = dataset.freeze.manifest_cutoff(manifest)
    result = run(obs, cutoff, final.final_fold(split.FREEZE_SPLIT, cutoff), chosen, models[final.MAIN], rule,
                 log=lambda text: print(text, flush=True))
    keys = ["strategy", "video_id"]
    saved = pd.read_csv(folder / final.RUN_NAME / "test_predictions.csv").query("algorithm == @final.MAIN").set_index(keys)
    again = result["predictions"]["clean", None].set_index(keys)
    if len(saved) != len(again) or not np.allclose(again["score"], saved.loc[again.index, "score"], atol=1e-9):
        raise SystemExit("the clean condition does not reproduce the run 4 scores")
    print("the clean condition reproduces the run 4 scores")
    out_dir = folder / final.RUN_NAME / VERSIONS[rule][1]
    write_results(result, out_dir, dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
