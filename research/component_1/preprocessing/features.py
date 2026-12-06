"""Component 1 features known at publish time, one row per video.

Rules (Data Analysis Report, Section 3; docs/component_1_model_data.md):
- duration_seconds, and duration_bucket: short if <= 60 s, long above, unknown if missing.
- category_id.
- publish_hour and publish_weekday (0 = Monday) in Asia/Colombo.
- days_since_previous_upload: gap to the channel's previous upload in the data;
  NaN with is_first_in_data for the channel's first video.
- size_band from the channel's latest subscriber snapshot at or before
  published_at: small < 50,000; medium 50,000-500,000; large > 500,000.
  Documented exception: a video published before the channel's first snapshot
  uses that earliest snapshot and has size_band_backfilled = true.
- baseline_a and n_prior_a for a = 7, 14, 30: labels.prior_baselines() at
  published_at, the same rule the labels use.

No view, like or comment count of the video itself is used. duration_seconds
and category_id are the current values in c1.videos.
"""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

_spec = importlib.util.spec_from_file_location("c1_labels", Path(__file__).with_name("labels.py"))
labels = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(labels)

# Asia/Colombo has no daylight saving time; a fixed offset avoids a tzdata dependency on Windows.
COLOMBO = timezone(timedelta(hours=5, minutes=30))
SHORT_MAX_SECONDS = 60
SMALL_BELOW, LARGE_ABOVE = 50_000, 500_000

ID_COLUMNS = ("video_id", "channel_id", "published_at")
FEATURE_COLUMNS = (
    "duration_seconds", "duration_bucket", "category_id", "publish_hour", "publish_weekday",
    "days_since_previous_upload", "is_first_in_data", "size_band", "size_band_backfilled",
    *(f"{name}_{a}" for a in labels.HORIZONS for name in ("baseline", "n_prior")),
)


def catalogue(obs: pd.DataFrame) -> pd.DataFrame:
    """One row per video with its publish-time facts."""
    first = obs.sort_values(["video_id", "observed_at"]).drop_duplicates("video_id")
    out = first[["video_id", "channel_id", "published_at", "duration_seconds", "category_id"]].reset_index(drop=True)
    out["published_at"] = pd.to_datetime(out["published_at"], utc=True)
    return out


def duration_bucket(seconds: pd.Series) -> pd.Series:
    return pd.Series(np.select([seconds.isna(), seconds <= SHORT_MAX_SECONDS], ["unknown", "short"], "long"),
                     index=seconds.index)


def size_band(subscribers: pd.Series) -> pd.Series:
    return pd.Series(np.select([subscribers.isna(), subscribers < SMALL_BELOW, subscribers <= LARGE_ABOVE],
                               ["unknown", "small", "medium"], "large"), index=subscribers.index)


def channel_snapshots(obs: pd.DataFrame) -> pd.DataFrame:
    snaps = obs[["channel_id", "channel_observed_at", "subscriber_count"]].dropna()
    snaps = snaps.drop_duplicates(["channel_id", "channel_observed_at"]).copy()
    snaps["channel_observed_at"] = pd.to_datetime(snaps["channel_observed_at"], utc=True)
    return snaps.sort_values("channel_observed_at").reset_index(drop=True)


def subscribers_at_publish(videos: pd.DataFrame, snaps: pd.DataFrame) -> pd.DataFrame:
    """Latest snapshot at or before published_at; otherwise the channel's earliest snapshot, flagged."""
    known = videos.loc[videos["published_at"].notna(), ["video_id", "channel_id", "published_at"]]
    known = known.astype({"published_at": "datetime64[ns, UTC]"}).sort_values("published_at")
    snaps = snaps.astype({"channel_observed_at": "datetime64[ns, UTC]"})  # merge_asof needs one time unit
    asof = pd.merge_asof(known, snaps,
                         left_on="published_at", right_on="channel_observed_at", by="channel_id",
                         direction="backward", allow_exact_matches=True)
    earliest = snaps.drop_duplicates("channel_id").set_index("channel_id")["subscriber_count"]
    out = videos[["video_id", "channel_id"]].merge(asof[["video_id", "subscriber_count"]], on="video_id", how="left")
    backfilled = out["subscriber_count"].isna() & out["channel_id"].isin(earliest.index)
    out.loc[backfilled, "subscriber_count"] = out.loc[backfilled, "channel_id"].map(earliest)
    out["size_band_backfilled"] = backfilled
    return out.set_index("video_id")


def build_features(obs: pd.DataFrame, cutoff: datetime) -> pd.DataFrame:
    """Features for every video; cutoff is the freeze manifest's cutoff (used for the baselines)."""
    out = catalogue(obs)
    out["duration_bucket"] = duration_bucket(out["duration_seconds"])
    local = out["published_at"].dt.tz_convert(COLOMBO)
    out["publish_hour"] = local.dt.hour.astype("Int64")
    out["publish_weekday"] = local.dt.weekday.astype("Int64")

    order = out.sort_values(["channel_id", "published_at", "video_id"])
    gap = order.groupby("channel_id")["published_at"].diff() / pd.Timedelta(days=1)
    out["days_since_previous_upload"] = gap.reindex(out.index)
    out["is_first_in_data"] = out["days_since_previous_upload"].isna() & out["published_at"].notna()

    subs = subscribers_at_publish(out, channel_snapshots(obs)).reindex(out["video_id"])
    out["size_band"] = size_band(subs["subscriber_count"]).to_numpy()
    out["size_band_backfilled"] = subs["size_band_backfilled"].to_numpy(dtype=bool)

    ages = labels.views_at_age(obs, cutoff)
    queries = pd.DataFrame({
        "channel_id": np.repeat(out["channel_id"].to_numpy(), len(labels.HORIZONS)),
        "horizon": np.tile(labels.HORIZONS, len(out)),
        "as_of": np.repeat(out["published_at"].to_numpy(), len(labels.HORIZONS)),
    })
    prior = labels.prior_baselines(ages, queries)
    for i, a in enumerate(labels.HORIZONS):
        rows = prior.iloc[i::len(labels.HORIZONS)]
        out[f"baseline_{a}"] = rows["baseline"].to_numpy()
        out[f"n_prior_{a}"] = rows["n_prior"].to_numpy()
    return out[list(ID_COLUMNS) + list(FEATURE_COLUMNS)]
