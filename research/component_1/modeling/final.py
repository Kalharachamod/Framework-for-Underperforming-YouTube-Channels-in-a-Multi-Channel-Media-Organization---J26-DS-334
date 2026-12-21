"""Run 4, the final run: score the test period once with the settings fixed in run 3.

Nothing is chosen here. The settings are final_run_settings of
run3_algorithms/settings.json, for every algorithm and strategy. Each model trains on
every labelled video whose 7-day label window closes before the test start (training,
validation and the gap between them); the similarity profiles and B* come from that
same period (tuning.prepare). The cold start is that of run 3, on the test period.

The test period was already scored once, in run 1 (commit ba60cae, exploratory),
before the strategies were redesigned. Runs 2 and 3 did not read it.

The main algorithm is MAIN; its models are saved with their inputs for SHAP. The
script refuses to run if the output folder exists. It reads only the verified freeze
and writes to research/component_1/results/modeling/<freeze_id>/run4_final/
(git-ignored).

Usage (packages: research/component_1/requirements-modeling.txt; about 5 minutes):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/final.py
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd

_spec = importlib.util.spec_from_file_location("c1_tuning", Path(__file__).with_name("tuning.py"))
tuning = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tuning)
dataset, split, algorithms, evaluate = tuning.dataset, tuning.split, tuning.algorithms, tuning.evaluate

RUN_NAME = "run4_final"
MAIN = "xgboost"  # fixed on 14 Dec 2026, before the test period was scored: best validation average
MODELS = {MAIN: algorithms.ALGORITHMS[MAIN], **algorithms.ALGORITHMS}  # the main algorithm first
LABEL, PRIMARY, KEYS = tuning.LABEL, tuning.PRIMARY, tuning.KEYS
SEEN = ("The test period was seen once before: run 1 (exploratory) scored it before the strategies were redesigned. "
        "Runs 2 and 3 did not read it.")
POOLED = "all_channels"


def load_settings(path: Path, manifest: Mapping[str, Any], models: Mapping[str, Any] = MODELS) -> pd.DataFrame:
    """final_run_settings as tuning.choose() returns them: the position of each setting in its grid."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    for key in ("freeze_id", "content_sha256"):
        if saved[key] != manifest[key]:
            raise ValueError(f"the settings were chosen on another freeze ({key})")
    rows = []
    for name, algorithm in models.items():
        for strategy in tuning.COLUMNS:
            setting = {k: v for k, v in saved["final_run_settings"][name][strategy].items() if k != "mean_roc_auc"}
            rows.append({"algorithm": name, "strategy": strategy, "settings": tuning.setting_text(setting),
                         "setting": tuning.settings(algorithm.grid, strategy).index(setting)})
    return pd.DataFrame(rows).set_index(KEYS)


def final_fold(periods, cutoff) -> Any:
    """Train before test start - 8 days, so every label window closed before the test start; test until the cutoff."""
    return split.Fold(periods.test_start - periods.window, periods.test_start, pd.Timestamp(cutoff))


def keep_models(fit_for: Callable[..., Any], kept: list) -> Callable[..., Any]:
    """The same fit_for, adding every fitted model to kept."""
    def with_setting(**setting):
        fit = fit_for(**setting)

        def fit_and_keep(X, y, weight):
            score = fit(X, y, weight)
            kept.append(score.model)
            return score
        return fit_and_keep
    return with_setting


def run(obs: pd.DataFrame, cutoff, fold, chosen: pd.DataFrame, models: Mapping[str, Any] = MODELS,
        main: str = MAIN, log: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    table, _ = dataset.build_dataset(obs, cutoff)
    ages = dataset.labels.views_at_age(obs, cutoff)
    data = tuning.prepare(obs, table, ages, fold)
    parts, fitted = [], []
    for (name, strategy), i in chosen["setting"].items():
        kept: list = []
        fit_for = keep_models(models[name].fit_for, kept) if name == main else models[name].fit_for
        rows = tuning.score(strategy, tuning.settings(models[name].grid, strategy)[i], data, fit_for)
        parts.append(rows.assign(algorithm=name, strategy=strategy))
        if name == main:  # one model for all channels, or one per channel in channel order (fallbacks have none)
            scored = rows[rows["source"].str.startswith("model")]
            targets = [POOLED] if strategy.startswith("traditional_pooled") else sorted(scored["channel_id"].unique())
            size = scored.groupby("channel_id")["train_rows"].first()
            fitted += [{"strategy": strategy, "channel_id": c, "model": m,
                        "train_rows": len(data.train) if c == POOLED else int(size[c])}
                       for c, m in zip(targets, kept, strict=True)]
    log("strategies scored")
    predictions = pd.concat(parts, ignore_index=True)
    cold = tuning.cold_start(obs, table, ages, fold, chosen, models)
    log("cold start scored")
    return {"data": data, "chosen": chosen, "predictions": predictions, "metrics": tuning.metric_table(predictions),
            "cold_predictions": cold, "cold_metrics": tuning.metric_table(cold), "models": fitted,
            "intervals": pd.concat([tuning.intervals(predictions).assign(evaluation="test"),
                                    tuning.intervals(cold).assign(evaluation="cold_start")], ignore_index=True)}


# Output -----------------------------------------------------------------------------------------

def summary_markdown(result: dict[str, Any], freeze_id: str, names: dict[str, str]) -> str:
    metrics, data = result["metrics"], result["data"]
    overall = metrics[metrics["scope"] == "overall"].set_index(KEYS)
    n, rate, channels = (overall[c].iloc[0] for c in ("n", "positive_rate", "channels"))
    main = overall[[PRIMARY, "roc_auc", "pr_auc"]].assign(settings=result["chosen"]["settings"])
    bands = metrics[metrics["scope"] == "size_band"]
    sizes = bands.drop_duplicates("group").set_index("group")["n"]
    bands = bands.pivot(index=KEYS, columns="group", values="roc_auc").loc[overall.index, [b for b in tuning.BANDS if b in sizes]]
    bands.columns = [f"{b} ({sizes[b]})" for b in bands.columns]
    cold = tuning.channel_table(result["cold_metrics"], names, counted_only=True)
    cold.insert(1, "mean with its labels", overall[PRIMARY])
    span = lambda kind: evaluate.markdown(result["intervals"].loc[
        result["intervals"]["evaluation"] == kind, ["algorithm", "comparison", "difference", "low", "high"]])
    table = lambda df: evaluate.markdown(df.reset_index())
    day = lambda t: t.tz_convert(split.COLOMBO).strftime("%Y-%m-%d")
    return "\n\n".join([
        f"# Run 4, final test run: {LABEL} ({freeze_id})",
        f"{SEEN} Settings, primary metric and main algorithm ({MAIN}) were fixed before this run.",
        f"Trained on {len(data.train)} labelled videos published before {day(data.fold.train_end)}; tested on {n:.0f} "
        f"labelled videos published from {day(data.fold.start)}, positive rate {rate:.3f}.",
        "## Test", table(main),
        f"Primary metric: {PRIMARY}, the unweighted mean ROC-AUC over the {channels:.0f} channels with at least "
        f"{evaluate.MIN_CHANNEL_ROWS} test videos and both classes. Overall roc_auc and pr_auc are secondary. Random "
        "scores give ROC-AUC 0.5 and PR-AUC = positive rate.",
        "## Paired bootstrap 95% intervals on the primary metric", span("test"),
        "Videos resampled within channels; the channels and the trained models are fixed.",
        "## Cold start: ROC-AUC with the channel's labelled history hidden", table(cold),
        "channel_only has no own labels left and gives every video the same all-channel rate, so its ROC-AUC is 0.5 by "
        "construction. Own-baseline columns are left out of these models.",
        "### Cold-start intervals", span("cold_start"),
        "## Test ROC-AUC per size band", table(bands),
        "## Test ROC-AUC per channel", table(tuning.channel_table(metrics, names)), "The mean uses the counted channels only.",
        "## Most similar channels (profile v2, final training period)", evaluate.markdown(tuning.neighbour_table(data, names)),
    ]) + "\n"


def write_models(result: dict[str, Any], folder: Path) -> None:
    """The main algorithm's models (XGBoost JSON), and the exact inputs they were trained on and scored."""
    folder.mkdir()
    data, index = result["data"], []
    inputs = {"base": "traditional_pooled", "bstar": "traditional_pooled_bstar"}
    for kind, strategy in inputs.items():
        for part, X, rows in zip(("train", "test"), data.matrices[strategy], (data.train, data.held)):
            algorithms.one_column_per_category(X).set_index(pd.Index(rows["video_id"], name="video_id")).to_parquet(
                folder / f"inputs_{kind}_{part}.parquet")
    for entry in result["models"]:
        strategy, channel, model = entry["strategy"], entry["channel_id"], entry["model"]
        file = f"{strategy}__{channel}.json"
        model.save_model(folder / file)
        index.append({"strategy": strategy, "channel_id": channel, "file": file, "train_rows": entry["train_rows"],
                      "inputs": "bstar" if strategy.endswith("_bstar") else "base",
                      "settings": result["chosen"].at[(MAIN, strategy), "settings"]})
    pd.DataFrame(index).to_csv(folder / "index.csv", index=False)


def write_results(result: dict[str, Any], manifest: Mapping[str, Any], out_dir: Path, names: dict[str, str]) -> None:
    out_dir.mkdir(parents=True)  # fails if it exists: one final run
    for name, key in (("test_predictions", "predictions"), ("test_metrics", "metrics"),
                      ("cold_start_predictions", "cold_predictions"), ("cold_start_metrics", "cold_metrics"),
                      ("bootstrap_intervals", "intervals")):
        result[key].to_csv(out_dir / f"{name}.csv", index=False)
    data = result["data"]
    data.similarity.to_csv(out_dir / "channel_similarity.csv")
    (out_dir / "run.json").write_text(json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"],
        "git_commit": dataset.freeze.git_commit(), "seed": algorithms.SEED, "primary_metric": PRIMARY,
        "main_algorithm": MAIN, "test_period_used": True, "test_period_seen_before": SEEN,
        "versions": {p: importlib.metadata.version(p) for p in (*algorithms.PACKAGES, "pandas", "numpy")},
        "train_before": data.fold.train_end.isoformat(), "test_start": data.fold.start.isoformat(),
        "cutoff": data.fold.end.isoformat(), "train_videos": len(data.train), "test_videos": len(data.held),
        "settings": {f"{name}/{strategy}": text for (name, strategy), text in result["chosen"]["settings"].items()},
    }, indent=2) + "\n", encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(result, manifest["freeze_id"], names), encoding="utf-8")
    write_models(result, out_dir / "models")


def main() -> int:
    obs, manifest = dataset.freeze.load_frozen()
    folder = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"]
    out_dir = folder / RUN_NAME
    if out_dir.exists():
        raise SystemExit(f"{out_dir} exists: the test period has already been scored by the final run")
    chosen = load_settings(folder / tuning.RUN_NAME / "settings.json", manifest)
    cutoff = dataset.freeze.manifest_cutoff(manifest)
    result = run(obs, cutoff, final_fold(split.FREEZE_SPLIT, cutoff), chosen, log=lambda text: print(text, flush=True))
    write_results(result, manifest, out_dir, dataset.channel_names())
    sys.stdout.reconfigure(encoding="utf-8")
    print((out_dir / "summary.md").read_text(encoding="utf-8"))
    print(f"written to {out_dir.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
