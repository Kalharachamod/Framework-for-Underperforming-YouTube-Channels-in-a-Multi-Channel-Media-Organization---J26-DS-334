"""Filter for suspicious view counts (manipulation resilience). Rule: docs/component_1_model_data.md.

A video is flagged if, between two consecutive nightly snapshots,
- its log view growth, log10(1 + v) now minus the night before, is above
  Q3 + 3 * IQR of its channel's nightly log growth in the training period, or
- its view count goes down.
Consecutive nightly snapshots are two snapshots of the same video, one after the
other, at most 36 hours apart. Older videos are refreshed weekly; those gaps are not
nightly and are not used.

The training period for the limits: videos published before train_end, snapshots
observed before known_before. A channel with fewer than MIN_PAIRS such pairs takes the
limit over all channels. Input is the DataFrame from freeze.load_frozen().
"""

from __future__ import annotations

from typing import Collection

import numpy as np
import pandas as pd

NIGHT = pd.Timedelta(hours=36)
IQR_FACTOR = 3
MIN_PAIRS = 20


def nightly_growth(obs: pd.DataFrame) -> pd.DataFrame:
    """One row per pair of consecutive nightly snapshots, at the time of the later one."""
    rows = obs.loc[obs["view_count"].notna(), ["video_id", "channel_id", "published_at", "observed_at", "view_count"]]
    rows = rows.sort_values(["video_id", "observed_at"], kind="stable")
    before = rows.groupby("video_id")[["observed_at", "view_count"]].shift()
    views, previous = rows["view_count"].astype("float64"), before["view_count"].astype("float64")
    rows["growth"] = np.log10(1 + views) - np.log10(1 + previous)
    rows["drop"] = views < previous
    return rows[(rows["observed_at"] - before["observed_at"]) <= NIGHT].drop(columns="view_count")


def growth_limits(pairs: pd.DataFrame, train_end: pd.Timestamp, known_before: pd.Timestamp) -> tuple[pd.Series, float]:
    """Q3 + 3 * IQR per channel with enough training-period pairs, and over all channels."""
    def limit(growth: pd.Series) -> float:
        q1, q3 = np.percentile(growth, [25, 75])
        return float(q3 + IQR_FACTOR * (q3 - q1))
    train = pairs[(pairs["published_at"] < train_end) & (pairs["observed_at"] < known_before)]
    by_channel = train.groupby("channel_id")["growth"]
    enough = by_channel.size()[lambda n: n >= MIN_PAIRS].index
    return by_channel.apply(limit).reindex(enough), limit(train["growth"])


def flag_videos(obs: pd.DataFrame, train_end: pd.Timestamp, known_before: pd.Timestamp) -> pd.DataFrame:
    """One row per video with a nightly pair: pairs, spike, drop, flagged, and the age in days at its first flag."""
    pairs = nightly_growth(obs)
    limits, overall = growth_limits(pairs, train_end, known_before)
    pairs["limit"] = pairs["channel_id"].map(limits).fillna(overall)
    pairs["spike"] = pairs["growth"] > pairs["limit"]
    age = (pairs["observed_at"] - pairs["published_at"]) / pd.Timedelta(days=1)
    pairs["flag_age"] = age.where(pairs["spike"] | pairs["drop"])
    out = pairs.groupby("video_id").agg(channel_id=("channel_id", "first"), published_at=("published_at", "first"),
                                        pairs=("growth", "size"), limit=("limit", "first"), spike=("spike", "any"),
                                        drop=("drop", "any"), first_flag_age=("flag_age", "min"))
    return out.assign(flagged=out["spike"] | out["drop"])


def without_views(obs: pd.DataFrame, videos: Collection[str]) -> pd.DataFrame:
    """The observations with the view counts of these videos missing: they get no label and enter no baseline,
    but stay in the catalogue (upload times, duration, category)."""
    out = obs.copy()
    out["view_count"] = out["view_count"].astype("float64").mask(out["video_id"].isin(videos))
    return out
