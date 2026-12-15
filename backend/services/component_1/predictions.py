"""Component 1 predictions page: saved results of the final run and the "Plan a video" estimate.

Reads only the files in artifacts/, written by
research/component_1/modeling/export_dashboard.py and checked against the checksums
in manifest.json. It uses no database, no environment variable and no network.

The results and the opportunities need nothing but the standard library. "Plan a video" scores one
made-up video with the channel's saved XGBoost model; xgboost is optional, and
without it only that part is unavailable. SHAP values come from xgboost itself
(pred_contribs), so the shap package is not needed.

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
        hidden = ("model", "baselines", "n_prior", "size_band")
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
        probabilities, pushes = score(self._model(channel), plan["columns"], [[row[c] for c in plan["columns"]]])
        bands = data["predictions.json"]["track_record"]
        notes = warnings(channel, duration_seconds, publish_hour, gap)
        return {"channel_id": channel_id, "probability": round(probabilities[0], 4),
                "predicted_above": probabilities[0] >= data["predictions.json"]["classification"]["threshold"],
                "confidence": confidence(channel["training_videos"], not notes),
                "views_to_beat": views(channel["baselines"]["7"]), "days_since_previous_upload": gap,
                "reasons": reasons(row, pushes[0], TOP_PLAN),
                "track_record": next(b for b in reversed(bands) if probabilities[0] >= b["low"]),
                "warnings": notes}

    def _model(self, channel: Mapping[str, Any]):
        with self._lock:
            if channel["model"] not in self._models:
                self._models[channel["model"]] = load_model(self._folder / channel["model"])
            return self._models[channel["model"]]

    def _read(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            if self._data is None:
                try:
                    files = json.loads((self._folder / "manifest.json").read_bytes())["files"]
                    for name, expected in files.items():
                        if hashlib.sha256((self._folder / name).read_bytes()).hexdigest() != expected:
                            raise ValueError("a file does not match its checksum")
                    self._data = {name: json.loads((self._folder / name).read_bytes())
                                  for name in ("predictions.json", "plan.json", "opportunities.json")}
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
