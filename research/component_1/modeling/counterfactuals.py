"""Refinement 1: actionable recommendations (counterfactual plans) from the saved final models.

For a video that its channel's saved similarity_weighted XGBoost model puts below the class
threshold, an exhaustive grid search over its length, publish hour, weekday and upload gap
finds the smallest changes, inside the channel's usual range, that bring the estimate to the
threshold. Baselines: the same grid without the usual-range limit, and one feature at a time.
Every setting is fixed in docs/component_1_refinement_plan.md (written 25 Dec 2026, revised
27 Dec 2026, before any result).

The suggestions are the model's what-if, not proof of cause and effect.

Primary: the test week, out-of-sample for the final models (the test period was seen once
before, in run 1). Secondary: the validation week, in-sample for the final models, which were
trained on it. The backtest on the test week is exploratory and observational.

Nothing is trained, tuned or chosen. Reads the verified freeze, the saved models and inputs of
run4_final and its class threshold; no database, environment variable or network. Writes
run4_final/counterfactuals/ (git-ignored) once: it refuses to run if that folder exists, and
writes nothing if it stops early.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/counterfactuals.py [--dice]
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import itertools
import json
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple, Sequence

import numpy as np
import pandas as pd


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


trust = _load("c1_confidence_for_counterfactuals", Path(__file__).with_name("confidence.py"))
page, dataset, split, evaluate = trust.page, trust.dataset, trust.split, trust.evaluate

STRATEGY, RUN_NAME, OUT_NAME, LABEL = trust.STRATEGY, trust.RUN_NAME, "counterfactuals", dataset.LABEL
FEATURES = ("length", "hour", "weekday", "gap")
COLUMNS = {"length": "duration_seconds", "hour": "publish_hour", "weekday": "publish_weekday",
           "gap": "days_since_previous_upload"}
LENGTH, HOUR, WEEKDAY, GAP = range(len(FEATURES))
TOP = 3
LENGTH_QUANTILES = tuple(q / 100 for q in range(5, 100, 5))  # 5th to 95th: 19 values
GAP_QUANTILES = (*(q / 100 for q in range(0, 100, 10)), 0.95)  # 0th to 90th and 95th: 11 values
FREE_LENGTH_QUANTILES = (0.01, *LENGTH_QUANTILES, 0.99)  # 21 values, all channels
FREE_GAP_QUANTILES = (*GAP_QUANTILES, 0.99)  # 12 values, all channels
GAP_DECIMALS = 6  # as usual_range(), so the 95th percentile is exactly the limit
HOURS, WEEKDAYS = np.arange(24.0), np.arange(7.0)
METHODS = ("usual_range", "unconstrained", "one_at_a_time")
SUGGESTION, NO_MODEL, NO_PLAN, NOT_REACHED = ("suggestion", "no saved model", "no feasible plan",
                                              "nothing feasible reaches the threshold")
CLOSE, SENSITIVITY, MIN_BOTH = 0.10, (0.05, 0.20), 10
TOLERANCE = 1e-6
WEEKS = {"test": "primary, out-of-sample for the final models",
         "validation": "secondary, in-sample for the final models"}
SEEN = ("The test period was seen once before: run 1 (exploratory) scored it before the strategies were redesigned. "
        "Runs 2 and 3 did not read it.")
NOT_CAUSAL = "The suggestions are the model's what-if, not proof of cause and effect."
PLAN_DOC = "docs/component_1_refinement_plan.md"
SUGGESTION_COLUMNS = ["week", "video_id", "channel_id", "method", "rank", "start_probability", "probability", "gain",
                      "changed", "n_changed", "proximity", *COLUMNS.values(), "inside_usual_range", "confidence"]
Predict = Callable[[np.ndarray], np.ndarray]


# Channels and grids -----------------------------------------------------------------------------

class Grid(NamedTuple):
    """The values tried for each actionable feature; the starting value is always added."""
    length: np.ndarray
    hour: np.ndarray
    weekday: np.ndarray
    gap: np.ndarray

    def values(self) -> tuple[np.ndarray, ...]:
        return self.length, self.hour, self.weekday, self.gap


class Channel(NamedTuple):
    channel_id: str
    training_videos: int
    usual: Mapping[str, Any]  # usual_range(): usual_length, videos_per_hour, longest_usual_gap_days
    grid: Grid
    length_span: float  # log10(1 + p95) - log10(1 + p5) of its training lengths
    gap_scale: float  # log10(1 + p95 gap in hours)


def _quantiles(values: pd.Series, quantiles: Sequence[float], decimals: int = 0) -> np.ndarray:
    known = values.dropna().astype("float64")
    return np.unique(np.round(known.quantile(list(quantiles)).to_numpy(), decimals)) if len(known) else np.empty(0)


def channel_range(channel_id: str, own: pd.DataFrame) -> Channel:
    """The usual range and the grid of one channel, from its own training rows of the final model."""
    usual = trust.usual_range(own)
    low, high = usual["usual_length"]
    grid = Grid(_quantiles(own["duration_seconds"], LENGTH_QUANTILES), HOURS, WEEKDAYS,
                _quantiles(own["days_since_previous_upload"], GAP_QUANTILES, GAP_DECIMALS))
    return Channel(channel_id, len(own), usual, grid, float(np.log10(1 + high) - np.log10(1 + low)),
                   float(np.log10(1 + 24 * usual["longest_usual_gap_days"])))


def free_grid(train: pd.DataFrame) -> Grid:
    """The unconstrained baseline: percentiles over all channels' training rows, every hour and weekday."""
    return Grid(_quantiles(train["duration_seconds"], FREE_LENGTH_QUANTILES), HOURS, WEEKDAYS,
                _quantiles(train["days_since_previous_upload"], FREE_GAP_QUANTILES, GAP_DECIMALS))


def has_usual_range(channel: Channel) -> bool:
    """Below 20 training videos no plan is inside the usual range (confidence.levels(), MIN_MEDIUM)."""
    return channel.training_videos >= page.MIN_MEDIUM


# Plans ------------------------------------------------------------------------------------------

def start_plan(columns: Sequence[str], row: np.ndarray) -> np.ndarray:
    at = {c: i for i, c in enumerate(columns)}
    return np.array([row[at[COLUMNS[f]]] for f in FEATURES], dtype="float64")


def plans(start: np.ndarray, grid: Grid) -> np.ndarray:
    """Every combination of the grid values, each with the starting value added. A missing gap (the channel's
    first video in the data) stays missing."""
    values = [np.array([np.nan]) if i == GAP and np.isnan(start[GAP]) else np.unique(np.append(tried, start[i]))
              for i, tried in enumerate(grid.values())]
    return np.stack(np.meshgrid(*values, indexing="ij"), axis=-1).reshape(-1, len(FEATURES))


def model_rows(columns: Sequence[str], row: np.ndarray, planned: np.ndarray) -> np.ndarray:
    """The model inputs of each plan: the video's own row with the actionable inputs replaced. The length bucket
    follows the length (short if <= 60 s); an unknown length is in neither bucket."""
    out = np.repeat(np.asarray(row, dtype="float64")[None, :], len(planned), axis=0)
    at = {c: i for i, c in enumerate(columns)}
    for i, feature in enumerate(FEATURES):
        out[:, at[COLUMNS[feature]]] = planned[:, i]
    length = planned[:, LENGTH]
    for name, bucket in (("duration_bucket_short", length <= 60), ("duration_bucket_long", length > 60)):
        if name in at:
            out[:, at[name]] = bucket
    return out


def changed(planned: np.ndarray, start: np.ndarray) -> np.ndarray:
    """Per plan and feature: different from the start (two missing values are the same)."""
    return ~((planned == start) | (np.isnan(planned) & np.isnan(start)))


def _log_distance(a: np.ndarray, b: float, scale: float) -> np.ndarray:
    if not scale > 0:
        return np.ones_like(a)  # a zero range counts 1 if changed
    with np.errstate(invalid="ignore"):
        return np.abs(np.log10(1 + a) - np.log10(1 + b)) / scale


def proximity(planned: np.ndarray, start: np.ndarray, channel: Channel) -> np.ndarray:
    """Mean over the four features of a distance in [0, 1]: lengths and gaps (in hours) on a log scale over the
    channel's usual range, hour and weekday on the circle. Unchanged counts 0; a change from or to a missing value 1."""
    hour, weekday = np.abs(planned[:, HOUR] - start[HOUR]), np.abs(planned[:, WEEKDAY] - start[WEEKDAY])
    parts = np.column_stack([_log_distance(planned[:, LENGTH], start[LENGTH], channel.length_span),
                             np.minimum(hour, 24 - hour) / 12, np.minimum(weekday, 7 - weekday) / 3,
                             _log_distance(24 * planned[:, GAP], 24 * start[GAP], channel.gap_scale)])
    parts = np.where(np.isnan(parts), 1.0, np.minimum(parts, 1.0))
    return np.where(changed(planned, start), parts, 0.0).mean(axis=1)


def feature_rules(planned: np.ndarray, channel: Channel) -> np.ndarray:
    """Per plan and feature: inside the channel's usual range for that feature, as in outside_usual()."""
    low, high = channel.usual["usual_length"]
    per_hour = np.asarray(channel.usual["videos_per_hour"])
    length, gap = planned[:, LENGTH], planned[:, GAP]
    with np.errstate(invalid="ignore"):
        return np.column_stack([(low <= length) & (length <= high),  # an unknown length is outside
                                per_hour[planned[:, HOUR].astype(int)] >= page.MIN_VIDEOS_AT_HOUR,
                                np.ones(len(planned), dtype=bool),  # weekday is not checked
                                ~(gap > channel.usual["longest_usual_gap_days"])])  # an unknown gap is not counted


def inside(planned: np.ndarray, channel: Channel) -> np.ndarray:
    """The whole plan is inside the channel's usual range."""
    return feature_rules(planned, channel).all(axis=1) & has_usual_range(channel)


# The search -------------------------------------------------------------------------------------

def _by_value(planned: np.ndarray) -> tuple[np.ndarray, ...]:
    """Sort keys that put the smaller length, hour, weekday, gap first (a missing value last); for np.lexsort."""
    v = np.nan_to_num(planned, nan=np.inf)
    return v[:, GAP], v[:, WEEKDAY], v[:, HOUR], v[:, LENGTH]


def ranked(planned: np.ndarray, p: np.ndarray, moved: np.ndarray, near: np.ndarray, allowed: np.ndarray,
           threshold: float) -> list[int]:
    """Up to 3 plans that reach the threshold: fewest changes, then largest gain, then smallest proximity, then the
    smaller values. A plan is skipped if a chosen one changes exactly the same set of features."""
    n = moved.sum(axis=1)
    pick = np.flatnonzero(allowed & (n > 0) & (p >= threshold))
    if not len(pick):
        return []
    order = pick[np.lexsort((*_by_value(planned[pick]), near[pick], -p[pick], n[pick]))]
    sets = moved[order] @ (1 << np.arange(len(FEATURES)))
    _, first = np.unique(sets, return_index=True)
    return order[np.sort(first)[:TOP]].tolist()


def one_at_a_time(planned: np.ndarray, p: np.ndarray, moved: np.ndarray, near: np.ndarray, rules: np.ndarray,
                  threshold: float) -> list[int]:
    """The best value of each feature changed on its own, inside that feature's rule; those that reach the
    threshold, by largest gain (ties: feature order), up to 3."""
    n, best = moved.sum(axis=1), []
    for i in range(len(FEATURES)):
        rows = np.flatnonzero((n == 1) & moved[:, i] & rules[:, i])
        if len(rows):
            top = rows[np.lexsort((np.nan_to_num(planned[rows, i], nan=np.inf), near[rows], -p[rows]))[0]]
            if p[top] >= threshold:
                best.append((i, top))
    return [row for _, row in sorted(best, key=lambda b: (-p[b[1]], b[0]))[:TOP]]


def describe(plan: np.ndarray, probability: float, start_probability: float, moved: np.ndarray, near: float,
             channel: Channel, rank: int) -> dict[str, Any]:
    inside_range = bool(inside(plan[None, :], channel)[0])
    return {"rank": rank, "start_probability": start_probability, "probability": float(probability),
            "gain": float(probability - start_probability),
            "changed": "+".join(f for f, m in zip(FEATURES, moved) if m), "n_changed": int(moved.sum()),
            "proximity": float(near), **{COLUMNS[f]: float(plan[i]) for i, f in enumerate(FEATURES)},
            "inside_usual_range": inside_range, "confidence": page.confidence(channel.training_videos, inside_range)}


def evaluate_video(predict: Predict, columns: Sequence[str], row: np.ndarray, channel: Channel, free: Grid,
                   threshold: float) -> dict[str, Any]:
    """The starting probability, the backtest target, and for a plan below the threshold each method's status,
    best reachable probability and suggestions. Needs no label."""
    row = np.asarray(row, dtype="float64")
    start = start_plan(columns, row)
    if not np.array_equal(model_rows(columns, row, start[None, :])[0], row, equal_nan=True):
        raise ValueError("a starting plan does not rebuild its own model inputs")
    start_p = float(predict(row[None, :])[0])
    out: dict[str, Any] = {"probability": start_p, "target": None, "methods": {}}
    grid = plans(start, channel.grid)
    p = np.asarray(predict(model_rows(columns, row, grid)), dtype="float64")
    moved, near, rules = changed(grid, start), proximity(grid, start, channel), feature_rules(grid, channel)
    n, ok = moved.sum(axis=1), rules.all(axis=1) & has_usual_range(channel)
    if ok.any():  # backtest target: the feasible plan with the highest probability, the start included
        k = np.flatnonzero(ok)
        t = k[np.lexsort((*_by_value(grid[k]), near[k], n[k], -p[k]))[0]]
        out["target"] = {"probability": float(p[t]), "proximity": float(near[t]), "n_changed": int(n[t])}
    if start_p >= threshold:
        return out
    single = (n == 1) & (moved & rules).any(axis=1) & has_usual_range(channel)
    loose = plans(start, free)
    lp = np.asarray(predict(model_rows(columns, row, loose)), dtype="float64")
    lmoved, lnear = changed(loose, start), proximity(loose, start, channel)
    allowed_all = np.ones(len(loose), dtype=bool)
    searched = {"usual_range": (grid, p, moved, near, ok, ranked(grid, p, moved, near, ok, threshold)),
                "unconstrained": (loose, lp, lmoved, lnear, allowed_all,
                                  ranked(loose, lp, lmoved, lnear, allowed_all, threshold)),
                "one_at_a_time": (grid, p, moved, near, single, one_at_a_time(grid, p, moved, near, rules, threshold))}
    for method, (planned, prob, mv, nr, allowed, picked) in searched.items():
        feasible = allowed & (mv.sum(axis=1) > 0)
        status = SUGGESTION if picked else NOT_REACHED if feasible.any() else NO_PLAN
        out["methods"][method] = {
            "status": status, "best_probability": float(prob[feasible].max()) if feasible.any() else np.nan,
            "suggestions": [describe(planned[i], prob[i], start_p, mv[i], nr[i], channel, rank)
                            for rank, i in enumerate(picked, start=1)]}
    return out


def evaluate_week(week: str, videos: pd.DataFrame, inputs: pd.DataFrame, channels: Mapping[str, Channel],
                  predictors: Mapping[str, Predict], free: Grid, threshold: float,
                  log: Callable[[str], None] = lambda text: None) -> dict[str, pd.DataFrame]:
    """Every video of one week (video_id, channel_id) from its real model inputs. Three tables: per video
    (start and backtest target), per video and method (status), and the suggestions."""
    columns, per_video, status, found = list(inputs.columns), [], [], []
    for i, v in enumerate(videos.itertuples(index=False), start=1):
        base = {"week": week, "video_id": v.video_id, "channel_id": v.channel_id}
        if v.channel_id not in predictors:
            per_video.append({**base, "has_model": False, "start_probability": np.nan, "target_probability": np.nan,
                              "target_proximity": np.nan, "target_n_changed": np.nan})
            status += [{**base, "method": m, "has_model": False, "start_probability": np.nan, "below": False,
                        "status": NO_MODEL, "best_probability": np.nan, "suggestions": 0} for m in METHODS]
            continue
        got = evaluate_video(predictors[v.channel_id], columns, inputs.loc[v.video_id].to_numpy(),
                             channels[v.channel_id], free, threshold)
        target = got["target"] or {}
        per_video.append({**base, "has_model": True, "start_probability": got["probability"],
                          "target_probability": target.get("probability", np.nan),
                          "target_proximity": target.get("proximity", np.nan),
                          "target_n_changed": target.get("n_changed", np.nan)})
        below = got["probability"] < threshold
        for method in METHODS:
            result = got["methods"].get(method, {"status": None, "best_probability": np.nan, "suggestions": []})
            status.append({**base, "method": method, "has_model": True, "start_probability": got["probability"],
                           "below": below, "status": result["status"], "best_probability": result["best_probability"],
                           "suggestions": len(result["suggestions"])})
            found += [{**base, "method": method, **s} for s in result["suggestions"]]
        if i % 100 == 0:
            log(f"{week}: {i} of {len(videos)} videos")
    return {"videos": pd.DataFrame(per_video), "status": pd.DataFrame(status),
            "suggestions": pd.DataFrame(found, columns=SUGGESTION_COLUMNS)}


def check_reproduces(computed: pd.Series, saved: pd.Series) -> None:
    """The saved models must give the saved run 4 test scores."""
    if not np.allclose(computed.loc[saved.index].to_numpy(), saved.to_numpy(), rtol=0, atol=TOLERANCE):
        raise SystemExit("the saved models do not reproduce the saved test scores")


# Metrics ----------------------------------------------------------------------------------------

def _mean(values: pd.Series) -> float:
    return float(values.astype("float64").mean()) if len(values) else float("nan")


def _differing(group: pd.DataFrame) -> float:
    """Mean over pairs of one video's suggestions of the number of features whose values differ."""
    values = group[list(COLUMNS.values())].to_numpy(dtype="float64")
    pairs = [changed(a[None, :], b)[0].sum() for a, b in itertools.combinations(values, 2)]
    return float(np.mean(pairs))


def summarize(status: pd.DataFrame, found: pd.DataFrame) -> dict[str, Any]:
    """The metrics of one method on one set of videos. Validity, gain and sparsity count only plans below the
    threshold of channels with a saved model; plausibility, confidence and diversity count every suggestion."""
    asked = status[status["below"].astype(bool)]
    found = found[found["video_id"].isin(asked["video_id"])]
    first, count = found[found["rank"] == 1], found.groupby("video_id").size()
    several = found[found["video_id"].isin(count[count >= 2].index)]
    with_one = int((asked["status"] == SUGGESTION).sum())
    return {
        "videos": len(status), "no_saved_model": int((status["status"] == NO_MODEL).sum()),
        "below_threshold": len(asked), "with_suggestion": with_one,
        "validity": with_one / len(asked) if len(asked) else float("nan"),
        "no_feasible_plan": int((asked["status"] == NO_PLAN).sum()),
        "nothing_reaches": int((asked["status"] == NOT_REACHED).sum()),
        "other_status": int((~asked["status"].isin([SUGGESTION, NO_PLAN, NOT_REACHED])).sum()),
        "mean_gain_points_first": 100 * _mean(first["gain"]), "mean_gain_points_all": 100 * _mean(found["gain"]),
        "sparsity_first": _mean(first["n_changed"]), "share_one_change": _mean(first["n_changed"] == 1),
        "proximity_first": _mean(first["proximity"]), "plausibility": _mean(found["inside_usual_range"]),
        **{f"confidence_{level.lower()}": _mean(found["confidence"] == level) for level in trust.LEVELS},
        "diversity": _mean(pd.Series([_differing(g) for _, g in several.groupby("video_id", sort=True)])),
        "share_two_or_more": int((count >= 2).sum()) / with_one if with_one else float("nan"),
        "mean_best_probability": _mean(asked["best_probability"].dropna()),
    }


def metrics(status: pd.DataFrame, found: pd.DataFrame, channels: Mapping[str, Channel]) -> pd.DataFrame:
    """Per week and method: all channels, the channels with a usual range (at least 20 training videos), and
    each channel."""
    thin = {c for c, channel in channels.items() if not has_usual_range(channel)}
    rows = []
    for (week, method), own in status.groupby(["week", "method"], sort=False):
        theirs = found[(found["week"] == week) & (found["method"] == method)]
        scopes = [("all channels", None, own),
                  ("channels with at least 20 training videos", None, own[~own["channel_id"].isin(thin)])]
        scopes += [("channel", c, part) for c, part in own.groupby("channel_id", sort=True)]
        rows += [{"week": week, "method": method, "scope": scope, "channel_id": c,
                  **summarize(part, theirs[theirs["video_id"].isin(part["video_id"])])} for scope, c, part in scopes]
    return pd.DataFrame(rows)


# Exploratory backtest ---------------------------------------------------------------------------

def rate_difference(close: np.ndarray, label: np.ndarray, channels: np.ndarray,
                    replicates: int = evaluate.REPLICATES, seed: int = evaluate.SEED) -> tuple[float, float, float]:
    """Above-baseline rate of the close videos minus that of the others, with a 95% percentile interval from
    resampling videos within channels. NaN where a group is empty."""
    close, label, channels = np.asarray(close, dtype=bool), np.asarray(label, dtype="float64"), np.asarray(channels)

    def difference(c: np.ndarray, y: np.ndarray) -> np.ndarray:
        with np.errstate(invalid="ignore", divide="ignore"):
            return (c * y).sum(axis=-1) / c.sum(axis=-1) - (~c * y).sum(axis=-1) / (~c).sum(axis=-1)

    if not len(close):
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    rows = np.hstack([pos[rng.integers(0, len(pos), (replicates, len(pos)))]
                      for pos in (np.flatnonzero(channels == c) for c in np.unique(channels))])
    spread = difference(close[rows], label[rows])
    low, high = np.nanpercentile(spread, [2.5, 97.5]) if np.isfinite(spread).any() else (np.nan, np.nan)
    return float(difference(close, label)), float(low), float(high)


def backtest(videos: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Observational, not causal. videos: channel_id, the real label, start_probability and target_proximity (the
    distance of the real settings to the highest-probability feasible plan; NaN without a feasible plan)."""
    known = videos[videos["target_proximity"].notna()]
    strata = {"all": np.ones(len(known), dtype=bool), "below threshold": known["start_probability"].to_numpy() < threshold,
              "at or above threshold": known["start_probability"].to_numpy() >= threshold}
    rows = []
    for cut in (CLOSE, *SENSITIVITY):
        for stratum, mask in strata.items():
            part = known[mask]
            close, label = (part["target_proximity"] <= cut).to_numpy(), part[LABEL].to_numpy()
            difference, low, high = rate_difference(close, label, part["channel_id"].to_numpy())
            per_channel = []
            for _, g in part.assign(close=close).groupby("channel_id", sort=True):
                near, y = g["close"].to_numpy(), g[LABEL].to_numpy(dtype="float64")
                if near.sum() >= MIN_BOTH and (~near).sum() >= MIN_BOTH:
                    per_channel.append(y[near].mean() - y[~near].mean())
            rows.append({"cut": cut, "primary": cut == CLOSE, "stratum": stratum, "videos": len(part),
                         "close": int(close.sum()), "others": int((~close).sum()),
                         "rate_close": _mean(pd.Series(label[close])), "rate_others": _mean(pd.Series(label[~close])),
                         "difference": difference, "low": low, "high": high,
                         "mean_channel_difference": float(np.mean(per_channel)) if per_channel else float("nan"),
                         "channels_in_mean": len(per_channel)})
    return pd.DataFrame(rows)


# Optional comparison with DiCE ------------------------------------------------------------------

class _ProbaModel:
    """The shape dice_ml's sklearn backend expects."""

    def __init__(self, proba: Callable[[pd.DataFrame], np.ndarray]) -> None:
        self.predict_proba = proba

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return self.predict_proba(frame).argmax(axis=1)


def dice_week(week: str, videos: pd.DataFrame, inputs: pd.DataFrame, channels: Mapping[str, Channel],
              predictors: Mapping[str, Predict], train_plans: Mapping[str, np.ndarray], start: pd.Series,
              threshold: float) -> dict[str, pd.DataFrame]:
    """DiCE (method random) on the below-threshold plans, with the usual range as its permitted range. Its
    counterfactuals are scored again with the saved model; only those that reach the threshold are kept."""
    import dice_ml  # only with --dice: never in the shared requirements

    columns, status, found = list(inputs.columns), [], []
    for v in videos.itertuples(index=False):
        if v.channel_id not in predictors or not start[v.video_id] < threshold:
            continue
        base = {"week": week, "video_id": v.video_id, "channel_id": v.channel_id, "method": "dice", "has_model": True,
                "start_probability": start[v.video_id], "below": True, "best_probability": np.nan}
        channel, predict = channels[v.channel_id], predictors[v.channel_id]
        row = inputs.loc[v.video_id].to_numpy(dtype="float64")
        first = start_plan(columns, row)
        if not has_usual_range(channel):
            status.append({**base, "status": NO_PLAN, "suggestions": 0})
            continue
        if np.isnan(first).any():
            status.append({**base, "status": "skipped: missing length or gap", "suggestions": 0})
            continue
        known = np.vstack([train_plans[v.channel_id], first])  # the start too, so its hour is a known category
        frame = pd.DataFrame(known, columns=FEATURES).astype({"hour": int, "weekday": int})
        frame["above"] = (predict(model_rows(columns, row, known)) >= threshold).astype(int)

        def proba(df: pd.DataFrame, row: np.ndarray = row, predict: Predict = predict) -> np.ndarray:
            p = predict(model_rows(columns, row, df[list(FEATURES)].astype("float64").to_numpy()))
            return np.column_stack([1 - p, p])

        explainer = dice_ml.Dice(dice_ml.Data(dataframe=frame, continuous_features=["length", "gap"], outcome_name="above"),
                                 dice_ml.Model(model=_ProbaModel(proba), backend="sklearn"), method="random")
        low, high = channel.usual["usual_length"]
        hours = [str(h) for h in range(24) if channel.usual["videos_per_hour"][h] >= page.MIN_VIDEOS_AT_HOUR]
        query = frame.iloc[[-1]].drop(columns="above")
        result = explainer.generate_counterfactuals(
            query, total_CFs=TOP, desired_class=1, features_to_vary=list(FEATURES),
            permitted_range={"length": [low, high], "hour": hours,
                             "gap": [float(train_plans[v.channel_id][:, GAP].min()), channel.usual["longest_usual_gap_days"]]},
            stopping_threshold=threshold, random_seed=evaluate.SEED)
        cfs = result.cf_examples_list[0].final_cfs_df
        planned = cfs[list(FEATURES)].astype("float64").to_numpy() if cfs is not None and len(cfs) else np.empty((0, 4))
        p = predict(model_rows(columns, row, planned)) if len(planned) else np.empty(0)
        moved, near = changed(planned, first), proximity(planned, first, channel)
        keep = [i for i in range(len(planned)) if p[i] >= threshold and moved[i].any()]
        status.append({**base, "status": SUGGESTION if keep else NOT_REACHED, "suggestions": len(keep),
                       "best_probability": float(p.max()) if len(p) else np.nan})
        found += [{**{k: base[k] for k in ("week", "video_id", "channel_id", "method")},
                   **describe(planned[i], p[i], base["start_probability"], moved[i], near[i], channel, rank)}
                  for rank, i in enumerate(keep, start=1)]
    return {"status": pd.DataFrame(status), "suggestions": pd.DataFrame(found, columns=SUGGESTION_COLUMNS)}


# Output -----------------------------------------------------------------------------------------

def predictor(model, columns: Sequence[str]) -> Predict:
    """Probabilities from a saved model, with the DMatrix of predictions.score() (without the SHAP values)."""
    import xgboost
    names = list(columns)
    return lambda rows: model.predict(xgboost.DMatrix(np.asarray(rows, dtype="float64"), feature_names=names, nthread=1))


def summary_markdown(table: pd.DataFrame, tested: pd.DataFrame, names: Mapping[str, str], threshold: float,
                     dice_note: str, freeze_id: str) -> str:
    shown = ["method", "below_threshold", "with_suggestion", "validity", "mean_gain_points_first", "sparsity_first",
             "share_one_change", "proximity_first", "plausibility", "diversity", "share_two_or_more"]
    coverage = ["channel", "below_threshold", "with_suggestion", "validity", "no_feasible_plan", "nothing_reaches",
                "no_saved_model"]

    def week(name: str) -> list[str]:
        own = table[table["week"] == name]
        out = [f"## {name.capitalize()} week ({WEEKS[name]})"]
        if name == "test":
            out.append(SEEN)
        for scope in ("all channels", "channels with at least 20 training videos"):
            out += [f"### {scope.capitalize()}", evaluate.markdown(own.loc[own["scope"] == scope, shown])]
        per = own[(own["scope"] == "channel") & (own["method"] == "usual_range")]
        out += ["### Coverage per channel, usual range", evaluate.markdown(per.assign(channel=per["channel_id"].map(
            lambda c: names.get(c, c)))[coverage])]
        return out

    return "\n\n".join([
        f"# Refinement 1: actionable recommendations ({freeze_id})", NOT_CAUSAL,
        f"Settings fixed in {PLAN_DOC} before any result. Class threshold {threshold:.6f}. Gains in percentage points.",
        *week("test"), *week("validation"),
        "## Exploratory backtest, test week (observational, not causal)",
        f"Close: proximity of the real settings to the highest-probability feasible plan at most {CLOSE} (primary); "
        f"{SENSITIVITY[0]} and {SENSITIVITY[1]} as sensitivity. 95% intervals from 5,000 resamples of videos within "
        "channels. A close video is one the model already rates highly, so a difference partly repeats the model's "
        "ranking. " + SEEN, evaluate.markdown(tested),
        f"## DiCE\n\n{dice_note}",
    ]) + "\n"


def write(out_dir: Path, files: Mapping[str, str]) -> None:
    out_dir.mkdir()  # fails if it exists: one run
    for name, text in files.items():
        (out_dir / name).write_text(text, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser =argparse.ArgumentParser(description="Refinement 1: actionable recommendations from the saved final models.")
    parser.add_argument("--dice", action="store_true", help="also run the optional DiCE comparison on the test week")
    args = parser.parse_args(argv)
    obs, manifest = dataset.freeze.load_frozen()
    run_dir = dataset.freeze.RESULTS / "modeling" / manifest["freeze_id"] / RUN_NAME
    out_dir = run_dir / OUT_NAME
    if out_dir.exists():
        raise SystemExit(f"{OUT_NAME}/ exists: the counterfactual experiment runs once")
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run["content_sha256"] != manifest["content_sha256"]:
        raise SystemExit("the final run was made on another freeze")
    log = lambda text: print(text, flush=True)
    threshold = float(pd.read_csv(run_dir / "classification_metrics.csv").set_index("strategy").at[STRATEGY, "threshold"])
    table, _ = dataset.build_dataset(obs, dataset.freeze.manifest_cutoff(manifest))
    facts = table.set_index("video_id")
    index = pd.read_csv(run_dir / "models/index.csv").query("strategy == @STRATEGY")
    train = pd.read_parquet(run_dir / "models/inputs_base_train.parquet")
    test = pd.read_parquet(run_dir / "models/inputs_base_test.parquet")
    columns, owner = list(train.columns), facts.loc[train.index, "channel_id"].to_numpy()
    channels = {c: channel_range(c, train[owner == c]) for c in index["channel_id"]}
    predictors = {e.channel_id: predictor(page.load_model(run_dir / "models" / e.file), columns) for e in index.itertuples()}
    saved = pd.read_csv(run_dir / "test_predictions.csv").query("algorithm == 'xgboost' and strategy == @STRATEGY")
    saved = saved.set_index("video_id")
    computed = pd.Series({v: float(predictors[c](test.loc[[v]].to_numpy())[0]) for v, c in saved["channel_id"].items()})
    check_reproduces(computed, saved["score"])
    log("the saved models reproduce the saved test scores")
    published, periods = facts.loc[train.index, "published_at"].to_numpy(), split.FREEZE_SPLIT
    in_week = (published >= periods.validation_start) & (published < periods.validation_end)
    weeks = {"test": (pd.DataFrame({"video_id": saved.index, "channel_id": saved["channel_id"].to_numpy()}), test),
             "validation": (pd.DataFrame({"video_id": train.index[in_week], "channel_id": owner[in_week]}), train)}
    free = free_grid(train)
    done = {w: evaluate_week(w, videos, inputs, channels, predictors, free, threshold, log)
            for w, (videos, inputs) in weeks.items()}
    status = pd.concat([d["status"] for d in done.values()], ignore_index=True)
    found = pd.concat([d["suggestions"] for d in done.values()], ignore_index=True)
    dice_note, versions = "not run: --dice was not given", {p: importlib.metadata.version(p) for p in ("xgboost", "pandas", "numpy")}
    dice = None
    if args.dice:
        if importlib.util.find_spec("dice_ml") is None:
            dice_note = "not run: dice-ml is not installed in this environment"
        else:
            train_plans = {c: train.loc[owner == c, list(COLUMNS.values())].dropna().to_numpy(dtype="float64") for c in channels}
            start = done["test"]["videos"].set_index("video_id")["start_probability"]
            dice = dice_week("test", weeks["test"][0], test, channels, predictors, train_plans, start, threshold)
            status = pd.concat([status, dice["status"]], ignore_index=True)
            found = pd.concat([found, dice["suggestions"]], ignore_index=True)
            versions["dice-ml"] = importlib.metadata.version("dice-ml")
            dice_note = f"run on the test week with dice-ml {versions['dice-ml']}, method random; see metrics_overall.csv"
    table_out = metrics(status, found, channels)
    labelled = done["test"]["videos"].merge(saved[[LABEL]], left_on="video_id", right_index=True, validate="one_to_one")
    tested = backtest(labelled, threshold)
    names = dataset.channel_names()
    files = {"summary.md": summary_markdown(table_out, tested, names, threshold, dice_note, manifest["freeze_id"]),
             "metrics_overall.csv": table_out[table_out["scope"] != "channel"].to_csv(index=False),
             "metrics_channel.csv": table_out[table_out["scope"] == "channel"].to_csv(index=False),
             "backtest_test.csv": tested.to_csv(index=False),
             **{f"suggestions_{w}.csv": found[(found["week"] == w) & (found["method"] != "dice")].to_csv(index=False)
                for w in WEEKS},
             "videos.csv": pd.concat([d["videos"] for d in done.values()], ignore_index=True).to_csv(index=False),
             "status.csv": status.to_csv(index=False)}
    if dice is not None:
        files["dice_test.csv"] = dice["suggestions"].to_csv(index=False)
    files["run.json"] = json.dumps({
        "freeze_id": manifest["freeze_id"], "content_sha256": manifest["content_sha256"], "plan": PLAN_DOC,
        "git_commit": dataset.freeze.git_commit(), "run_git_commit": run["git_commit"], "strategy": STRATEGY,
        "threshold": threshold, "weeks": WEEKS, "test_period_seen_before": SEEN, "not_causal": NOT_CAUSAL,
        "length_quantiles": LENGTH_QUANTILES, "gap_quantiles": GAP_QUANTILES,
        "free_grid": {f: v.tolist() for f, v in zip(FEATURES, free.values())}, "close": CLOSE,
        "sensitivity": SENSITIVITY, "replicates": evaluate.REPLICATES, "seed": evaluate.SEED, "dice": dice_note,
        "channels": {c: {"training_videos": ch.training_videos, "has_usual_range": has_usual_range(ch),
                         "lengths": ch.grid.length.tolist(), "gaps": ch.grid.gap.tolist()} for c, ch in channels.items()},
        "versions": versions}, indent=2) + "\n"
    write(out_dir, files)
    sys.stdout.reconfigure(encoding="utf-8")
    print(files["summary.md"])
    print(f"written to {out_dir.relative_to(dataset.freeze.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
