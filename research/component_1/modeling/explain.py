"""SHAP figures for the final XGBoost models, from the files saved in run4_final/models/.

Nothing is trained or scored again. Each test video is explained by the model that
scored it: the one pooled model, or its channel's own model for similarity_weighted.
The columns of one categorical feature are added up, so each publish-time feature
appears once (SHAP values are additive). Values are in log-odds of "above the channel
baseline after 7 days". The script stops if the SHAP values of a video do not add up
to its saved score.

The three example videos follow a fixed rule (examples()), on the similarity_weighted
scores with a cut of 0.5.

Writes PNG figures (300 dpi), shap_values CSV files and shap_summary.md to
research/component_1/results/modeling/<freeze_id>/run4_final/shap/ (git-ignored).

Usage (packages: research/component_1/requirements-modeling.txt; under a minute):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/explain.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pandas as pd

_spec = importlib.util.spec_from_file_location("c1_final", Path(__file__).with_name("final.py"))
final = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(final)
tuning, dataset = final.tuning, final.dataset

STRATEGIES = ("similarity_weighted", "traditional_pooled")
FEATURES = tuning.BASE
CATEGORICAL = tuning.strategies.CATEGORICAL
BANDS = tuning.BANDS
LABEL = dataset.LABEL
CUT = 0.5
KINDS = {"correct_small_channel": "Correct above-baseline prediction, small channel",
         "correct_large_channel": "Correct above-baseline prediction, large channel", "wrong_prediction": "Wrong prediction"}
NAMES = {
    "duration_seconds": "Video length", "duration_bucket": "Short or long video", "category_id": "Category",
    "publish_hour": "Publish hour", "publish_weekday": "Publish weekday",
    "days_since_previous_upload": "Time since previous upload", "is_first_in_data": "First video in the data",
    "size_band": "Channel size band", "size_band_backfilled": "Size band backfilled",
    "baseline_7": "Own baseline, 7 days", "n_prior_7": "Earlier videos, 7 days",
    "baseline_14": "Own baseline, 14 days", "n_prior_14": "Earlier videos, 14 days",
    "baseline_30": "Own baseline, 30 days", "n_prior_30": "Earlier videos, 30 days",
}
CATEGORIES = {"17": "Sports", "19": "Travel & Events", "22": "People & Blogs", "24": "Entertainment",
              "25": "News & Politics", "27": "Education"}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
BLUE, RED, GRAY, INK, MUTED, GRID = "#257de0", "#dc3c3d", "#c2c2c2", "#191919", "#666666", "#e7e7e7"


class Explained(NamedTuple):
    values: pd.DataFrame  # SHAP value per video and feature
    base: pd.Series  # expected log-odds of the model that scored the video
    data: pd.DataFrame  # the feature values
    rows: pd.DataFrame  # saved test predictions of the strategy; all four share the video_id index


def source_feature(column: str) -> str:
    """The publish-time feature an input column belongs to."""
    if column in FEATURES:
        return column
    return next(c for c in CATEGORICAL if column.startswith(f"{c}_"))


def group_columns(inputs: pd.DataFrame, values: np.ndarray) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Feature values and SHAP values with the columns of each categorical feature joined again."""
    owner = [source_feature(c) for c in inputs.columns]
    shap_values = pd.DataFrame(values, index=inputs.index, columns=inputs.columns).T.groupby(owner).sum().T
    data = {}
    for feature in FEATURES:
        if feature in CATEGORICAL:
            flags = inputs[[c for c, o in zip(inputs.columns, owner) if o == feature]]
            name = flags.idxmax(axis=1).str[len(feature) + 1:]
            data[feature] = name.where(flags.sum(axis=1) > 0)  # a category unseen in training has no column
        else:
            data[feature] = inputs[feature]
    return pd.DataFrame(data), shap_values[list(FEATURES)]


def explain(run_dir: Path, strategy: str) -> Explained:
    import shap
    from xgboost import XGBClassifier

    models = pd.read_csv(run_dir / "models/index.csv").query("strategy == @strategy")
    inputs = pd.read_parquet(run_dir / f"models/inputs_{models['inputs'].iloc[0]}_test.parquet")
    rows = pd.read_csv(run_dir / "test_predictions.csv").query("algorithm == @final.MAIN and strategy == @strategy")
    rows = rows.set_index("video_id").loc[inputs.index]
    parts, base = [], pd.Series(np.nan, index=inputs.index)
    for entry in models.itertuples():
        own = inputs if entry.channel_id == final.POOLED else inputs[rows["channel_id"] == entry.channel_id]
        model = XGBClassifier()
        model.load_model(run_dir / "models" / entry.file)
        result = shap.TreeExplainer(model)(own)
        parts.append(pd.DataFrame(result.values, index=own.index, columns=own.columns))
        base[own.index] = result.base_values
    raw = pd.concat(parts).loc[inputs.index]
    data, values = group_columns(inputs, raw.to_numpy())
    total = 1 / (1 + np.exp(-(values.sum(axis=1) + base)))
    if not np.allclose(total, rows["score"], atol=1e-5):
        raise ValueError(f"{strategy}: the SHAP values do not add up to the saved scores")
    return Explained(values, base, data, rows)


def examples(rows: pd.DataFrame) -> dict[str, str]:
    """video_id of the surest correct above-baseline prediction of a small and of a large channel, and of the
    surest wrong prediction of any channel. Sure = score furthest from the cut; ties take the first video_id."""
    rows = rows.sort_index()
    predicted, actual = rows["score"] >= CUT, rows[LABEL] == 1
    sure = (rows["score"] - CUT).abs()
    hit = predicted & actual
    return {"correct_small_channel": sure[hit & (rows["size_band"] == "small")].idxmax(),
            "correct_large_channel": sure[hit & (rows["size_band"] == "large")].idxmax(),
            "wrong_prediction": sure[predicted != actual].idxmax()}


def importance(values: pd.DataFrame, bands: pd.Series | None = None) -> pd.DataFrame:
    """Mean |SHAP| per feature: overall, or one column per size band."""
    size = values.abs()
    out = size.mean().to_frame("all") if bands is None else size.groupby(bands).mean().T[[b for b in BANDS if (bands == b).any()]]
    return out.rename_axis("feature")


def direction(values: pd.Series, data: pd.Series) -> float:
    """Spearman correlation of a numeric feature with its SHAP values: > 0 if higher values raise the prediction."""
    data = data.astype("float64")
    return float(data.corr(values, method="spearman")) if data.nunique() > 1 and values.nunique() > 1 else np.nan


# Text -------------------------------------------------------------------------------------------

def value_text(feature: str, value: Any) -> str:
    if pd.isna(value):
        return "not known"
    if feature == "category_id":
        return CATEGORIES.get(str(value), f"category {value}")
    if feature == "duration_seconds":
        minutes, seconds = divmod(int(value), 60)
        if minutes >= 60:
            return f"{minutes // 60} h {minutes % 60} min"
        return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
    if feature == "publish_weekday":
        return DAYS[int(value)]
    if feature == "publish_hour":
        return f"{int(value):02d}:00-{int(value):02d}:59"
    if feature == "days_since_previous_upload":
        return f"{value:.1f} days" if value >= 1 else f"{value * 24:.1f} hours"
    if feature.startswith("baseline_"):
        return f"{10 ** value - 1:,.0f} views"
    if feature in ("is_first_in_data", "size_band_backfilled"):
        return "yes" if value else "no"
    return f"{value:,.0f}" if feature.startswith("n_prior_") else str(value)


def top_text(column: pd.Series, n: int = 4) -> str:
    return ", ".join(f"{NAMES[f]} ({v:.2f})" for f, v in column.sort_values(ascending=False).head(n).items())


def summary_markdown(explained: dict[str, Explained], chosen: dict[str, str], names: dict[str, str], figures: list[str]) -> str:
    table = lambda df: tuning.evaluate.markdown(df)
    lines = ["# What the final XGBoost models look at (SHAP)", f"{final.SEEN} This file explains the saved run 4 models; "
             "nothing was trained or scored again.",
             "A SHAP value says how much one feature moved one prediction up or down, in log-odds. The tables show the "
             "average size of that push (mean |SHAP|), so a bigger number means the model relies on the feature more. "
             "SHAP describes the model, not cause and effect.",
             "\"Own baseline\" is the median views of the channel's earlier videos at that age. \"Earlier videos\" is how many "
             "of them were known when the video was published."]
    for strategy, e in explained.items():
        overall, bands = importance(e.values)["all"], importance(e.values, e.rows["size_band"])
        counts = e.rows["size_band"].value_counts()
        order = overall.sort_values(ascending=False).index
        shown = pd.DataFrame({"feature": [NAMES[f] for f in order], f"all ({len(e.rows)})": overall[order].to_numpy(),
                              **{f"{b} ({counts[b]})": bands.loc[order, b].to_numpy() for b in bands},
                              "higher value": ["n/a" if f in CATEGORICAL or np.isnan(r := direction(e.values[f], e.data[f]))
                                               else "raises" if r > 0.3 else "lowers" if r < -0.3 else "mixed" for f in order]})
        lines += [f"## {strategy}", f"- All test videos: {top_text(overall)}.",
                  *[f"- {b.capitalize()} channels: {top_text(bands[b])}." for b in bands], table(shown)]
    lines += ["\"Higher value\" says whether larger values of the feature mostly raise or lower the prediction (rank "
              "correlation above 0.3 or below -0.3; otherwise mixed).", "## Three example videos (similarity_weighted)",
              f"Chosen by a fixed rule: the surest prediction of each kind, with a cut of {CUT}."]
    e, rows = explained["similarity_weighted"], []
    for kind, video in chosen.items():
        row, push = e.rows.loc[video], e.values.loc[video]
        strongest = push.reindex(push.abs().sort_values(ascending=False).index).head(3)
        rows.append({"example": KINDS[kind], "video_id": video, "channel": names.get(row["channel_id"], row["channel_id"]),
                     "score": float(row["score"]), "really above baseline": "yes" if row[LABEL] == 1 else "no",
                     "strongest pushes": "; ".join(f"{NAMES[f]} = {value_text(f, e.data.at[video, f])} ({v:+.2f})"
                                                   for f, v in strongest.items())})
    share = e.rows["channel_id"].value_counts()
    lines += [table(pd.DataFrame(rows)), "## Read with care",
              f"- The overall column is dominated by the largest channel: {share.iloc[0]} of {len(e.rows)} test videos.",
              "- The three own-baseline features and the three earlier-video counts are strongly related, so the model can "
              "share their effect between them. Read each group together.",
              "- similarity_weighted has one model per channel, so its values come from different models; "
              "traditional_pooled has one.",
              "## Figures", "\n".join(f"- `{f}`" for f in figures)]
    return "\n\n".join(lines) + "\n"


# Figures ----------------------------------------------------------------------------------------

def _style() -> None:
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams.update({
        "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
        "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRAY, "axes.spines.top": False,
        "axes.spines.right": False, "figure.facecolor": "white", "savefig.facecolor": "white"})


def _save(fig, path: Path) -> str:
    import matplotlib.pyplot as plt
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path.name


def _bars(ax, column: pd.Series, limit: float) -> None:
    """Horizontal bars in the order given, first on top, with the value at the tip."""
    at = np.arange(len(column))[::-1]
    ax.barh(at, column, height=0.6, color=BLUE, zorder=2)
    for y, v in zip(at, column):
        ax.text(v + limit * 0.015, y, f"{v:.2f}", va="center", fontsize=8, color=MUTED,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8}, zorder=3)
    ax.set_yticks(at, [NAMES[f] for f in column.index])
    ax.set_xlim(0, limit * 1.14)
    ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
    ax.tick_params(length=0)
    ax.spines["bottom"].set_visible(False)


def bar_figure(e: Explained, strategy: str, path: Path) -> str:
    import matplotlib.pyplot as plt
    column = importance(e.values)["all"].sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(7, 5))
    _bars(ax, column, column.max())
    ax.set_xlabel("Mean |SHAP| (log-odds)")
    ax.set_title(f"What moves the predictions most: {strategy}\n{len(e.rows)} test videos", loc="left", fontsize=11)
    return _save(fig, path)


def band_figure(e: Explained, strategy: str, path: Path) -> str:
    import matplotlib.pyplot as plt
    bands = importance(e.values, e.rows["size_band"])
    bands = bands.loc[importance(e.values)["all"].sort_values(ascending=False).index]
    counts = e.rows["size_band"].value_counts()
    fig, axes = plt.subplots(1, len(bands.columns), figsize=(11, 5), sharey=True, squeeze=False)
    for ax, band in zip(axes[0], bands):
        _bars(ax, bands[band], bands.to_numpy().max())
        ax.set_title(f"{band.capitalize()} channels ({counts[band]} videos)", loc="left", fontsize=10)
        ax.set_xlabel("Mean |SHAP| (log-odds)")
    fig.suptitle(f"What moves the predictions, by channel size: {strategy}", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def beeswarm_figure(e: Explained, strategy: str, path: Path) -> str:
    import matplotlib.pyplot as plt
    import shap
    from matplotlib.colors import LinearSegmentedColormap
    numeric = e.data.astype({c: "object" for c in CATEGORICAL}).copy()
    numeric[list(CATEGORICAL)] = np.nan  # categories have no low or high: grey
    explanation = shap.Explanation(e.values.to_numpy(), e.base.to_numpy(), numeric.astype("float64").to_numpy(),
                                   feature_names=[NAMES[f] for f in FEATURES])
    plt.figure()
    shap.plots.beeswarm(explanation, max_display=len(FEATURES), show=False, plot_size=(8, 6.5), s=12, group_remaining_features=False,
                        color=LinearSegmentedColormap.from_list("low_high", [BLUE, "#d9d9d9", RED]))
    fig, ax = plt.gcf(), plt.gcf().axes[0]
    ax.set_xlabel("SHAP value (log-odds): right raises the prediction, left lowers it")
    ax.set_title(f"Each dot is one test video: {strategy}\nGrey rows are categories, which have no low or high",
                 loc="left", fontsize=11)
    return _save(fig, path)


def waterfall_steps(push: pd.Series, base: float, n: int = 9) -> pd.DataFrame:
    """The n strongest pushes (strongest first) and the rest together, each from start to start + push. The last
    row starts at the base value and the first one ends at the prediction."""
    order = push.reindex(push.abs().sort_values(ascending=False, kind="stable").index)
    steps = pd.concat([order.head(n), pd.Series({"rest": order.iloc[n:].sum()})]).to_frame("push")
    steps["start"] = base + steps["push"][::-1].cumsum()[::-1] - steps["push"]
    return steps


def waterfall_figure(e: Explained, video: str, title: str, path: Path) -> str:
    """Drawn here, not by shap.plots.waterfall: in shap 0.51 bars shorter than its arrow head point the wrong way."""
    import matplotlib.pyplot as plt
    steps = waterfall_steps(e.values.loc[video], float(e.base[video]))
    at = np.arange(len(steps))[::-1]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(at, steps["push"], left=steps["start"], height=0.6, color=np.where(steps["push"] >= 0, RED, BLUE), zorder=2)
    ends = steps["start"] + steps["push"]
    for y, x in zip(at[1:], ends.iloc[1:]):  # each step ends where the one above it starts
        ax.plot([x, x], [y - 0.3, y + 1.3], color=GRAY, linewidth=0.8, zorder=1)
    low, high = min(ends.min(), steps["start"].min()), max(ends.max(), steps["start"].max())
    span = high - low
    ax.set_xlim(low - 0.05 * span, high + 0.12 * span)
    for y, start, push in zip(at, steps["start"], steps["push"]):
        ax.text(max(start, start + push) + span * 0.012, y, f"{push:+.2f}", va="center", fontsize=9, color=INK,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8}, zorder=3)
    left_out = len(FEATURES) - len(steps) + 1
    ax.set_yticks(at, [f"{left_out} other features" if f == "rest" else f"{NAMES[f]} = {value_text(f, e.data.at[video, f])}"
                       for f in steps.index])
    ax.tick_params(length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel(f"Log-odds. Read from the bottom: the model starts at {e.base[video]:.2f} and ends at {ends.iloc[0]:.2f}.\n"
                  "Red raises the prediction, blue lowers it.")
    ax.set_title(title, loc="left", fontsize=11)
    return _save(fig, path)


def write_figures(run_dir: Path, out_dir: Path, names: dict[str, str]) -> list[str]:
    _style()
    explained = {s: explain(run_dir, s) for s in STRATEGIES}
    chosen = examples(explained["similarity_weighted"].rows)
    out_dir.mkdir(exist_ok=True)
    figures = []
    for strategy, e in explained.items():
        figures += [bar_figure(e, strategy, out_dir / f"bar_{strategy}.png"),
                    beeswarm_figure(e, strategy, out_dir / f"beeswarm_{strategy}.png"),
                    band_figure(e, strategy, out_dir / f"size_bands_{strategy}.png")]
        e.values.assign(base_value=e.base, channel_id=e.rows["channel_id"], size_band=e.rows["size_band"],
                        score=e.rows["score"]).to_csv(out_dir / f"shap_values_{strategy}.csv")
    e = explained["similarity_weighted"]
    for kind, video in chosen.items():
        row = e.rows.loc[video]
        title = (f"{KINDS[kind]}: {names.get(row['channel_id'], row['channel_id'])}, video {video}\n"
                 f"predicted probability {row['score']:.2f}, really {'above' if row[LABEL] == 1 else 'not above'} the channel baseline")
        figures.append(waterfall_figure(e, video, title, out_dir / f"waterfall_{kind}.png"))
    (out_dir / "shap_summary.md").write_text(summary_markdown(explained, chosen, names, figures), encoding="utf-8")
    return figures


def main() -> int:
    run_dir = dataset.freeze.RESULTS / "modeling" / dataset.freeze.FREEZE_NAME / final.RUN_NAME
    write_figures(run_dir, run_dir / "shap", dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((run_dir / "shap/shap_summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
