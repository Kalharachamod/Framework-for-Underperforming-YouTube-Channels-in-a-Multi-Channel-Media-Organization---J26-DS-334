"""Component 1 predictions page: saved results of the final run and the "Plan a video" estimate.

Reads only the files in artifacts/, written by
research/component_1/modeling/export_dashboard.py and checked against the checksums
in manifest.json. It uses no database, no environment variable and no network.

holdout.json, if exported, holds the holdout test of Refinement 3 for the "Holdout validation" page:
aggregate results and anonymized channel rows (channel 1..n), never a channel id, video or observation. It may hold
"run5", the same test repeated with the run 5 models (a secondary look), with channel numbers and no neighbour names.
run5.json, if exported, holds run 5 (text-style features), an added experiment shown beside the run 4 results:
aggregate results and its two warnings only. Every other answer here stays run 4, except plan_run5(): the run 5
estimate of a planned video with its title, description and number of tags, from the run 5 models, columns and
threshold in plan.json. That text is used for the 20 features (text_style.py) and dropped: it is never logged,
stored, cached or returned, and no message quotes it.
peers.json, if exported, holds the peer comparison for the "Peer comparison" page: Derana channels by name, peer
channels as "Peer channel A, B, ..." only, never a channel id.

The results, the opportunities and the holdout test need nothing but the standard library. "Plan a video" scores one
made-up video with the channel's saved XGBoost model, and its "How to improve this plan" box searches
for changes with the same model; xgboost (with numpy) is optional, and without it only that part is
unavailable. SHAP values come from xgboost itself (pred_contribs), so the shap package is not needed.

The export script loads this file too, so the test videos and the planned videos
are scored, grouped and worded by the same code.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import math
import threading
from pathlib import Path
from typing import Any, Mapping, Sequence

logger = logging.getLogger(__name__)


def _sibling(name: str):
    """A module next to this file, loaded by path: the export loads this file by path too, outside the package."""
    spec = importlib.util.spec_from_file_location(f"c1_{name}_for_predictions", Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


text_style = _sibling("text_style")

ARTIFACTS = Path(__file__).with_name("artifacts")
PLAN_UNAVAILABLE = "Plan a video is unavailable: install research/component_1/requirements-modeling.txt on the server."
TOP_RESULT, TOP_PLAN = 3, 5
MIN_VIDEOS_AT_HOUR = 5
MIN_MEDIUM, MIN_HIGH = 20, 100  # training videos of the channel, see confidence()

CATEGORIES = {"17": "Sports", "19": "Travel & Events", "22": "People & Blogs", "24": "Entertainment",
              "25": "News & Politics", "27": "Education"}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# Model inputs that mean the same thing to a reader are one reason; SHAP values are additive.
# reason: (label, "choice" of the planner or channel "history", prefixes of its model inputs)
REASONS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "length": ("Video length", "choice", ("duration_",)),
    "hour": ("Publish hour", "choice", ("publish_hour",)),
    "weekday": ("Publish weekday", "choice", ("publish_weekday",)),
    "category": ("Category", "choice", ("category_id_",)),
    "gap": ("Time since previous upload", "choice", ("days_since_previous_upload", "is_first_in_data")),
    "usual_views": ("Channel's usual views", "history", ("baseline_",)),
    "earlier_videos": ("Number of earlier videos", "history", ("n_prior_",)),
    "size": ("Channel size", "history", ("size_band",)),
}


class PredictionsUnavailable(Exception):
    """The exported files are missing or damaged. The message holds no path."""


class PlanUnavailable(Exception):
    """xgboost is not installed or cannot be loaded."""


class UnknownChannel(Exception):
    pass


class NotExported(Exception):
    """The export has no holdout test, run 5 or peer comparison results. The message is shown to the user."""


class InvalidPlan(Exception):
    """A plan the channel's model cannot answer. The message is shown to the user."""


# Scoring ----------------------------------------------------------------------------------------

def load_model(path: Path):
    """The saved model; PlanUnavailable without a working xgboost."""
    try:
        import xgboost
    except Exception as exc:  # not installed, or its native library does not load
        logger.warning("xgboost is not available: %s", type(exc).__name__)
        raise PlanUnavailable(PLAN_UNAVAILABLE) from None
    model = xgboost.Booster()
    model.load_model(path)
    return model


def score(model, columns: Sequence[str], rows: Sequence[Sequence[float]]) -> tuple[list[float], list[dict[str, float]]]:
    """Per row: the probability, and the push of each reason in log-odds."""
    import numpy as np
    import xgboost

    data = xgboost.DMatrix(np.asarray(rows, dtype="float64"), feature_names=list(columns), nthread=1)
    owners = [reason_of(c) for c in columns]
    pushes = []
    for values in model.predict(data, pred_contribs=True):  # the last value is the model's average
        row = dict.fromkeys(REASONS, 0.0)
        for owner, value in zip(owners, values[:-1], strict=True):
            row[owner] += float(value)
        pushes.append(row)
    return [float(p) for p in model.predict(data)], pushes


def contributions(model, columns: Sequence[str], rows: Sequence[Sequence[float]]) -> tuple[list[float], list[dict[str, float]]]:
    """Per row: the probability, and the push of each model input in log-odds (not grouped)."""
    import numpy as np
    import xgboost

    data = xgboost.DMatrix(np.asarray(rows, dtype="float64"), feature_names=list(columns), nthread=1)
    pushes = [dict(zip(columns, (float(v) for v in values[:-1]), strict=True))  # the last value is the average
              for values in model.predict(data, pred_contribs=True)]
    return [float(p) for p in model.predict(data)], pushes


def reason_of(column: str) -> str:
    return next(name for name, (_, _, prefixes) in REASONS.items() if column.startswith(prefixes))


# Words ------------------------------------------------------------------------------------------

def length_text(seconds: float) -> str:
    minutes, rest = divmod(int(seconds), 60)
    if minutes >= 60:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"


def gap_text(days: float) -> str:
    if days * 24 < 1:
        return f"{days * 24 * 60:.0f} min"
    return f"{days * 24:.1f} hours" if days < 2 else f"{days:.1f} days"


def views(log_views: float) -> int:
    """log10(1 + views) back to views."""
    return round(10 ** log_views - 1)


def _known(value: Any) -> bool:
    return value is not None and not math.isnan(value)


def _chosen(row: Mapping[str, float], prefix: str) -> str | None:
    """The category whose column is 1."""
    return next((c[len(prefix):] for c, v in row.items()
                 if c.startswith(prefix) and v == 1 and c != "size_band_backfilled"), None)


def subject(reason: str, row: Mapping[str, float]) -> str:
    """What the reason was for this video, in words."""
    if reason == "length":
        return f"A length of {length_text(row['duration_seconds'])}" if _known(row["duration_seconds"]) else "An unknown length"
    if reason == "hour":
        return f"Publishing between {int(row['publish_hour']):02d}:00 and {int(row['publish_hour']):02d}:59"
    if reason == "weekday":
        return f"Publishing on a {DAYS[int(row['publish_weekday'])]}"
    if reason == "category":
        category = _chosen(row, "category_id_")
        return f"The category {CATEGORIES.get(category, category)}" if category else "An unknown category"
    if reason == "gap":
        gap = row["days_since_previous_upload"]
        return f"Publishing {gap_text(gap)} after the previous upload" if _known(gap) else "Being the channel's first video in the data"
    if reason == "usual_views":
        usual = row["baseline_7"]
        return f"The channel's usual views (about {views(usual):,} after 7 days)" if _known(usual) else "The channel's unknown usual views"
    if reason == "earlier_videos":
        return "The channel's number of earlier videos"  # no number: it is capped in a planned video
    return f"The channel's size ({_chosen(row, 'size_band_') or 'unknown'})"


def reasons(row: Mapping[str, float], pushes: Mapping[str, float], top: int) -> list[dict[str, Any]]:
    """The strongest pushes of one estimate, strongest first."""
    order = sorted((r for r in pushes if pushes[r]), key=lambda r: -abs(pushes[r]))[:top]
    return [{"reason": r, "kind": REASONS[r][1], "push": round(pushes[r], 3),
             "text": f"{subject(r, row)} {'raised' if pushes[r] > 0 else 'lowered'} the estimate."} for r in order]


# The page ---------------------------------------------------------------------------------------

class PredictionStore:
    """The exported files, read and checked once at first use."""

    def __init__(self, folder: Path = ARTIFACTS) -> None:
        self._folder = folder
        self._data: dict[str, dict[str, Any]] | None = None
        self._models: dict[str, Any] = {}
        self._lock = threading.Lock()

    def overview(self) -> dict[str, Any]:
        """Everything except the test videos, with the options of "Plan a video"."""
        results, plan = self._read()["predictions.json"], self._read()["plan.json"]
        available = importlib.util.find_spec("xgboost") is not None
        hidden = ("model", "baselines", "n_prior", "size_band", "suggestion_grid")
        return {**{k: v for k, v in results.items() if k != "videos"},
                "plan": {"available": available, "message": None if available else PLAN_UNAVAILABLE,
                         "channels": [{k: v for k, v in c.items() if k not in hidden}
                                      | {"views_to_beat": views(c["baselines"]["7"])} for c in plan["channels"]],
                         "not_enough_history": plan["not_enough_history"]}}

    def videos(self, channel_id: str) -> dict[str, Any]:
        """The channel's test videos, newest first."""
        results = self._read()["predictions.json"]
        if channel_id not in {c["channel_id"] for c in results["channels"]}:
            raise UnknownChannel("this channel has no test videos")
        return {"channel_id": channel_id, "videos": [{k: v for k, v in row.items() if k != "channel_id"}
                                                     for row in results["videos"] if row["channel_id"] == channel_id]}

    def opportunities(self, channel_id: str) -> dict[str, Any]:
        """The channel's best planned videos, scored in the export: inside and outside its usual range."""
        channel = next((c for c in self._read()["opportunities.json"]["channels"] if c["channel_id"] == channel_id), None)
        if channel is None:
            raise UnknownChannel("no opportunities are offered for this channel")
        return channel

    def holdout(self) -> dict[str, Any]:
        """The holdout test (Refinement 3) as exported: aggregate results and anonymized channel rows only."""
        data = self._read()
        if "holdout.json" not in data:
            raise NotExported("the holdout test results are not in the exported files")
        return data["holdout.json"]

    def run5(self) -> dict[str, Any]:
        """Run 5 (text-style features), an added experiment, as exported: aggregate results and its two warnings."""
        data = self._read()
        if "run5.json" not in data:
            raise NotExported("the run 5 results are not in the exported files")
        return data["run5.json"]

    def peers(self) -> dict[str, Any]:
        """The peer comparison as exported: Derana channels by name, peer channels as "Peer channel A, B, ..." only."""
        data = self._read()
        if "peers.json" not in data:
            raise NotExported("the peer comparison results are not in the exported files")
        return data["peers.json"]

    def plan(self, channel_id: str, duration_seconds: int, category_id: str, publish_weekday: int, publish_hour: int,
             days_since_previous_upload: float | None = None) -> dict[str, Any]:
        """The estimate for a planned video. Without a gap, the channel's typical one is used."""
        data = self._read()
        plan = data["plan.json"]
        channel = next((c for c in plan["channels"] if c["channel_id"] == channel_id), None)
        if channel is None:
            raise UnknownChannel("no estimate is offered for this channel")
        if category_id not in {c["category_id"] for c in channel["categories"]}:
            raise InvalidPlan("this channel has not used this category in the training data")
        gap = channel["typical_gap_days"] if days_since_previous_upload is None else days_since_previous_upload
        row = plan_row(plan["columns"], channel, duration_seconds, category_id, publish_weekday, publish_hour, gap)
        model = self._model(channel)
        probabilities, pushes = score(model, plan["columns"], [[row[c] for c in plan["columns"]]])
        bands = data["predictions.json"]["track_record"]
        threshold = data["predictions.json"]["classification"]["threshold"]
        notes = warnings(channel, duration_seconds, publish_hour, gap)
        return {"channel_id": channel_id, "probability": round(probabilities[0], 4),
                "predicted_above": probabilities[0] >= threshold,
                "confidence": confidence(channel["training_videos"], not notes),
                "views_to_beat": views(channel["baselines"]["7"]), "days_since_previous_upload": gap,
                "reasons": reasons(row, pushes[0], TOP_PLAN),
                "track_record": next(b for b in reversed(bands) if probabilities[0] >= b["low"]),
                "warnings": notes,
                "improvement": improvement(model, plan["columns"], channel, row, probabilities[0], threshold)}

    def plan_run5(self, channel_id: str, duration_seconds: int, category_id: str, publish_weekday: int, publish_hour: int,
                  days_since_previous_upload: float | None, title: str, description: str,
                  tag_count: int | None) -> dict[str, Any]:
        """The run 5 estimate of a planned video: the plan() inputs plus its title, description and number of tags,
        scored by the channel's run 5 model and classed at the run 5 threshold. A blank title or description (white
        space only) or a missing tag count takes the channel's typical values, like the gap. Reasons are the three
        text groups, in counts only; the track record is that of run 5 on the reused test week. The text is turned
        into the 20 features here and never kept: the answer has no field for it."""
        data = self._read()
        plan = data["plan.json"]
        if "run5" not in plan:
            raise NotExported("the run 5 models are not in the exported files")
        run5 = plan["run5"]
        channel = next((c for c in plan["channels"] if c["channel_id"] == channel_id), None)
        if channel is None or channel_id not in run5["models"]:
            raise UnknownChannel("no estimate is offered for this channel")
        if category_id not in {c["category_id"] for c in channel["categories"]}:
            raise InvalidPlan("this channel has not used this category in the training data")
        gap = channel["typical_gap_days"] if days_since_previous_upload is None else days_since_previous_upload
        filled = {"title": None if text_style.blank(title) else title,
                  "description": None if text_style.blank(description) else description, "tags": tag_count}
        typical = frozenset(group for group, value in filled.items() if value is None)
        values = text_style.features(filled["title"], filled["description"], filled["tags"], run5["typical"][channel_id])
        row = plan_row(run5["columns"], channel, duration_seconds, category_id, publish_weekday, publish_hour, gap)
        row.update(values)
        model = self._cached(run5["models"][channel_id])
        probabilities, pushes = contributions(model, run5["columns"], [[row[c] for c in run5["columns"]]])
        p = probabilities[0]
        return {"channel_id": channel_id, "probability": round(p, 4), "predicted_above": p >= run5["threshold"],
                "threshold": run5["threshold"], "days_since_previous_upload": gap,
                "reasons": text_style.reasons(values, pushes[0], typical),
                "track_record": next(b for b in reversed(run5["track_record"]) if p >= b["low"]),
                "track_record_note": run5["track_record_note"]}

    def _model(self, channel: Mapping[str, Any]):
        return self._cached(channel["model"])

    def _cached(self, name: str):
        """A saved model of the export, loaded once. Models only: no estimate or input is kept."""
        with self._lock:
            if name not in self._models:
                self._models[name] = load_model(self._folder / name)
            return self._models[name]

    def _read(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            if self._data is None:
                try:
                    files = json.loads((self._folder / "manifest.json").read_bytes())["files"]
                    for name, expected in files.items():
                        if hashlib.sha256((self._folder / name).read_bytes()).hexdigest() != expected:
                            raise ValueError("a file does not match its checksum")
                    optional = [name for name in ("holdout.json", "run5.json", "peers.json") if name in files]  # if exported
                    self._data = {name: json.loads((self._folder / name).read_bytes())
                                  for name in ("predictions.json", "plan.json", "opportunities.json", *optional)}
                except (OSError, ValueError, KeyError) as exc:
                    logger.warning("Component 1 predictions could not be read: %s", type(exc).__name__)
                    raise PredictionsUnavailable("the exported predictions could not be read") from None
            return self._data


def plan_row(columns: Sequence[str], channel: Mapping[str, Any], duration_seconds: int, category_id: str,
             publish_weekday: int, publish_hour: int, gap: float) -> dict[str, float]:
    """The model inputs of a planned video: the user's choices plus the channel's state at the data freeze."""
    row = dict.fromkeys(columns, 0.0)
    row.update({"duration_seconds": duration_seconds, "publish_hour": publish_hour, "publish_weekday": publish_weekday,
                "days_since_previous_upload": gap,
                **{f"baseline_{a}": v for a, v in channel["baselines"].items()},
                **{f"n_prior_{a}": v for a, v in channel["n_prior"].items()}})
    for column in (f"duration_bucket_{'short' if duration_seconds <= 60 else 'long'}", f"category_id_{category_id}",
                   f"size_band_{channel['size_band']}"):
        if column in row:  # the model has no column for a value that was not in its training data
            row[column] = 1.0
    return row


def outside_usual(channel: Mapping[str, Any], duration_seconds: float, publish_hour: int, gap: float) -> list[str]:
    """The choices outside what the channel's training videos usually look like; empty means inside its usual range.
    An unknown length is outside. An unknown gap (the channel's first video) is not counted."""
    low, high = channel["usual_length"]
    checks = {"length": not low <= duration_seconds <= high,
              "hour": channel["videos_per_hour"][int(publish_hour)] < MIN_VIDEOS_AT_HOUR,
              "gap": gap > channel["longest_usual_gap_days"]}
    return [name for name, outside in checks.items() if outside]


def confidence(training_videos: int, inside: bool) -> str:
    """How much evidence is behind an estimate, not how likely it is to be right. Rule and its check on the
    validation period: docs/component_1_model_data.md, "Confidence level"."""
    if training_videos < MIN_MEDIUM or not inside:
        return "Low"
    return "High" if training_videos >= MIN_HIGH else "Medium"


def warnings(channel: Mapping[str, Any], duration_seconds: int, publish_hour: int, gap: float) -> list[str]:
    """Where the plan differs from most of the channel's training videos, in words."""
    out, outside = [], outside_usual(channel, duration_seconds, publish_hour, gap)
    low, high = channel["usual_length"]
    if "length" in outside:
        out.append(f"Most of this channel's past videos are {length_text(low)} to {length_text(high)} long. "
                   "The estimate is less reliable outside that range.")
    n = channel["videos_per_hour"][publish_hour]
    if "hour" in outside:
        out.append(f"Only {n} of this channel's {channel['training_videos']:,} past videos {'was' if n == 1 else 'were'} published at this hour."
                   if n else "This channel has no past videos published at this hour.")
    if "gap" in outside:
        out.append(f"This channel rarely waits longer than {gap_text(channel['longest_usual_gap_days'])} between uploads.")
    return out


# How to improve this plan -----------------------------------------------------------------------
# The rules of Refinement 1, method usual_range: research/component_1/modeling/counterfactuals.py, settings in
# docs/component_1_refinement_plan.md. The backend cannot load the research code, so this is a port of it;
# tests/component_1/test_c1_plan_improvement.py checks that both give the same suggestions.

ACTIONABLE = {"length": "duration_seconds", "hour": "publish_hour", "weekday": "publish_weekday",
              "gap": "days_since_previous_upload"}
ACTION_LABELS = {"length": "Length", "hour": "Publish hour", "weekday": "Weekday", "gap": "Time since previous upload"}
TOP_SUGGESTIONS = 3
IMPROVE_MESSAGES = {
    "suggestions": "Changes inside this channel's usual range that bring the estimate to its usual level: "
                   "fewest changes first, then the largest gain.",
    "already_above": "This plan is already above the channel's usual level.",
    "not_enough_history": "Not enough history to suggest changes.",
    "none_reach": "No change inside this channel's usual range brings the estimate to its usual level.",
    # Dashboard addition, not part of the evaluated Refinement 1: a plan above the threshold but outside the usual range
    "outside_suggestions": "The estimate is above the usual level, but this plan is outside the channel's usual range, "
                           "so the estimate is less reliable. Plans inside the usual range that also reach the usual level:",
    "outside_none_reach": "The estimate is above the usual level, but this plan is outside the channel's usual range, "
                          "so the estimate is less reliable. No plan inside the usual range reaches the usual level.",
}


def value_text(feature: str, value: float) -> str:
    if feature == "length":
        return length_text(value)
    if feature == "hour":
        return f"{int(value):02d}:00–{int(value):02d}:59"
    return DAYS[int(value)] if feature == "weekday" else gap_text(value)


def _probabilities(model, columns: Sequence[str], rows):
    """The model's probabilities, from the DMatrix of score(), without the SHAP values."""
    import numpy as np
    import xgboost

    data = xgboost.DMatrix(np.asarray(rows, dtype="float64"), feature_names=list(columns), nthread=1)
    return np.asarray(model.predict(data), dtype="float64")


def _proximity(planned, start, moved, channel: Mapping[str, Any]):
    """Mean over the four features of a distance in [0, 1], as in Refinement 1: length and gap (in hours) on a log
    scale over the channel's usual range, hour and weekday on the circle; unchanged 0, a change to or from a
    missing value 1."""
    import numpy as np

    low, high = channel["usual_length"]
    span, scale = float(np.log10(1 + high) - np.log10(1 + low)), float(np.log10(1 + 24 * channel["longest_usual_gap_days"]))

    def far(a, b, s):
        if not s > 0:
            return np.ones_like(a)
        with np.errstate(invalid="ignore"):
            return np.abs(np.log10(1 + a) - np.log10(1 + b)) / s

    hour, day = np.abs(planned[:, 1] - start[1]), np.abs(planned[:, 2] - start[2])
    parts = np.column_stack([far(planned[:, 0], start[0], span), np.minimum(hour, 24 - hour) / 12,
                             np.minimum(day, 7 - day) / 3, far(24 * planned[:, 3], 24 * start[3], scale)])
    parts = np.where(np.isnan(parts), 1.0, np.minimum(parts, 1.0))
    return np.where(moved, parts, 0.0).mean(axis=1)


def improvement(model, columns: Sequence[str], channel: Mapping[str, Any], row: Mapping[str, float],
                probability: float, threshold: float) -> dict[str, Any]:
    """Up to 3 changes of length, hour, weekday and gap that bring a plan below the threshold to it. Every
    combination of the channel's grid values (each with the plan's own value added) is scored; the whole plan must
    be inside the channel's usual range. Order: fewest changes, largest gain, smallest proximity, smaller values;
    a plan is skipped if a chosen one changes the same set of features. The model's what-if, not a guarantee.

    A plan already at or above the threshold gets no search if it is inside the usual range. If it is outside, the
    same search runs (a dashboard addition, not part of the evaluated Refinement 1): its values outside the range
    have to change, and those changes count; the gain may then be negative."""
    def answer(status: str, best: float | None = None, found: Sequence[dict[str, Any]] = ()) -> dict[str, Any]:
        return {"status": status, "message": IMPROVE_MESSAGES[status], "threshold": threshold,
                "best_probability": best, "suggestions": list(found)}

    if channel["training_videos"] < MIN_MEDIUM:  # confidence.levels(): no plan is inside the usual range
        return answer("not_enough_history")
    reached, missed = "suggestions", "none_reach"
    if probability >= threshold:
        if not outside_usual(channel, row["duration_seconds"], int(row["publish_hour"]), row["days_since_previous_upload"]):
            return answer("already_above")
        reached, missed = "outside_suggestions", "outside_none_reach"
    import numpy as np

    names, grid = list(ACTIONABLE.values()), channel["suggestion_grid"]
    start = np.array([row[n] for n in names], dtype="float64")
    tried = (grid["lengths"], range(24), range(7), grid["gaps"])
    values = [np.array([np.nan]) if i == 3 and np.isnan(s) else np.unique(np.append(np.asarray(list(t), dtype="float64"), s))
              for i, (t, s) in enumerate(zip(tried, start))]
    planned = np.stack(np.meshgrid(*values, indexing="ij"), axis=-1).reshape(-1, len(names))
    at = {c: i for i, c in enumerate(columns)}
    rows = np.repeat(np.array([[row[c] for c in columns]], dtype="float64"), len(planned), axis=0)
    for i, name in enumerate(names):
        rows[:, at[name]] = planned[:, i]
    for name, bucket in (("duration_bucket_short", planned[:, 0] <= 60), ("duration_bucket_long", planned[:, 0] > 60)):
        if name in at:
            rows[:, at[name]] = bucket
    p = _probabilities(model, columns, rows)
    moved = ~((planned == start) | (np.isnan(planned) & np.isnan(start)))
    n = moved.sum(axis=1)
    low, high = channel["usual_length"]
    per_hour = np.asarray(channel["videos_per_hour"])
    with np.errstate(invalid="ignore"):  # as outside_usual(): an unknown length is outside, an unknown gap is not counted
        inside = ((low <= planned[:, 0]) & (planned[:, 0] <= high)
                  & (per_hour[planned[:, 1].astype(int)] >= MIN_VIDEOS_AT_HOUR)
                  & ~(planned[:, 3] > channel["longest_usual_gap_days"]))
    feasible = inside & (n > 0)
    if not feasible.any():
        return answer(missed)
    best = round(float(p[feasible].max()), 4)
    pick = np.flatnonzero(feasible & (p >= threshold))
    if not len(pick):
        return answer(missed, best)
    near, v = _proximity(planned[pick], start, moved[pick], channel), np.nan_to_num(planned[pick], nan=np.inf)
    order = pick[np.lexsort((v[:, 3], v[:, 2], v[:, 1], v[:, 0], near, -p[pick], n[pick]))]
    _, first = np.unique(moved[order] @ (1 << np.arange(len(names))), return_index=True)
    found = [{"changes": [{"feature": f, "label": ACTION_LABELS[f], "old": value_text(f, start[k]),
                           "new": value_text(f, planned[i, k])} for k, f in enumerate(ACTIONABLE) if moved[i, k]],
              "probability": round(float(p[i]), 4), "gain": round(float(p[i] - probability), 4),
              "confidence": confidence(channel["training_videos"], True),  # inside by construction
              "duration_seconds": int(planned[i, 0]), "publish_hour": int(planned[i, 1]),
              "publish_weekday": int(planned[i, 2]), "days_since_previous_upload": float(planned[i, 3])}
             for i in order[np.sort(first)[:TOP_SUGGESTIONS]]]
    return answer(reached, best, found)
