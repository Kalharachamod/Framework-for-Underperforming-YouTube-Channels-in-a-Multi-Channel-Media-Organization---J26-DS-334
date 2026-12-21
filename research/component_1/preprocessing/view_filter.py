"""Filters for suspicious view counts (manipulation resilience). Rules: docs/component_1_model_data.md.

Both compare two consecutive nightly snapshots of a video. Log view growth is
log10(1 + v) now minus the night before.

Version 1 (flag_videos) failed: it flags 99.8% of the real training videos, because
its one limit per channel ignores that views normally grow fast in the first nights.
A video is flagged if
- its growth is above Q3 + 3 * IQR of its channel's nightly growth in the training
  period, or
- its view count goes down.

Version 2 (flag_videos_v2), the second attempt, compares videos of the same age. A
video is flagged if
- at an age of 1 to 30 nights its growth is above Q3 + 3 * IQR of the growth of its
  channel's training videos at the same age, or of all channels' training videos at
  that age if the channel has fewer than 20, or
- its view count falls by more than 1%, at any age.
The age in nights is that of the later snapshot: night n is the one between n - 1 and
n days after publication.

Consecutive nightly snapshots are two snapshots of the same video, one after the
other, at most 36 hours apart. Older videos are refreshed weekly; those gaps are not
nightly and are not used.

The training period for the limits: videos published before train_end, snapshots
observed before known_before. In version 1 a channel with fewer than MIN_PAIRS such
pairs takes the limit over all channels. Input is the DataFrame from freeze.load_frozen().
"""

from __future__ import annotations

from typing import Collection

import numpy as np
import pandas as pd

NIGHT = pd.Timedelta(hours=36)
IQR_FACTOR = 3
MIN_PAIRS = 20
MIN_VIDEOS = 20  # version 2: per channel and age
MAX_NIGHT = 30
MAX_FALL_PERCENT = 1


def nightly_growth(obs: pd.DataFrame) -> pd.DataFrame:
    """One row per pair of consecutive nightly snapshots, at the time of the later one."""
    rows = obs.loc[obs["view_count"].notna(), ["video_id", "channel_id", "published_at", "observed_at", "view_count"]]
    rows = rows.sort_values(["video_id", "observed_at"], kind="stable")
    before = rows.groupby("video_id")[["observed_at", "view_count"]].shift()
    views, previous = rows["view_count"].astype("float64"), before["view_count"].astype("float64")
    rows["growth"] = np.log10(1 + views) - np.log10(1 + previous)
    rows["drop"] = views < previous
    rows["fall"] = views * 100 < previous * (100 - MAX_FALL_PERCENT)  # whole numbers, so exactly 1% is not a fall
    rows["night"] = np.ceil((rows["observed_at"] - rows["published_at"]) / pd.Timedelta(days=1))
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
    """Version 1. One row per video with a nightly pair: pairs, limit, spike, drop, flagged, and the age in days at
    its first flag."""
    pairs = nightly_growth(obs)
    limits, overall = growth_limits(pairs, train_end, known_before)
    pairs["limit"] = pairs["channel_id"].map(limits).fillna(overall)
    pairs["spike"] = pairs["growth"] > pairs["limit"]
    return _per_video(pairs, limit=("limit", "first"))


def age_limits(pairs: pd.DataFrame, train_end: pd.Timestamp, known_before: pd.Timestamp) -> tuple[pd.Series, pd.Series]:
    """Q3 + 3 * IQR by channel and night, where the channel has enough training videos, and by night over all channels."""
    train = pairs[(pairs["published_at"] < train_end) & (pairs["observed_at"] < known_before)
                  & pairs["night"].between(1, MAX_NIGHT)]

    def limits(keys: list[str]) -> pd.Series:
        quartiles = train.groupby(keys)["growth"].quantile([0.25, 0.75]).unstack()
        return quartiles[0.75] + IQR_FACTOR * (quartiles[0.75] - quartiles[0.25])
    own = limits(["channel_id", "night"])
    videos = train.groupby(["channel_id", "night"])["video_id"].nunique()
    return own[videos.reindex(own.index) >= MIN_VIDEOS], limits(["night"])


def flag_videos_v2(obs: pd.DataFrame, train_end: pd.Timestamp, known_before: pd.Timestamp) -> pd.DataFrame:
    """Version 2. One row per video with a nightly pair: pairs, spike, drop, flagged, and the age at its first flag."""
    pairs = nightly_growth(obs)
    own, overall = age_limits(pairs, train_end, known_before)
    limit = pd.Series(own.reindex(pd.MultiIndex.from_frame(pairs[["channel_id", "night"]])).to_numpy(), index=pairs.index)
    pairs["spike"] = pairs["growth"] > limit.fillna(pairs["night"].map(overall))  # no limit after night 30: no spike
    return _per_video(pairs.assign(drop=pairs["fall"]))


def _per_video(pairs: pd.DataFrame, **extra: tuple[str, str]) -> pd.DataFrame:
    age = (pairs["observed_at"] - pairs["published_at"]) / pd.Timedelta(days=1)
    pairs = pairs.assign(flag_age=age.where(pairs["spike"] | pairs["drop"]))
    out = pairs.groupby("video_id").agg(channel_id=("channel_id", "first"), published_at=("published_at", "first"),
                                        pairs=("growth", "size"), **extra, spike=("spike", "any"),
                                        drop=("drop", "any"), first_flag_age=("flag_age", "min"))
    return out.assign(flagged=out["spike"] | out["drop"])


RULES = {"v1": flag_videos, "v2": flag_videos_v2}


def without_views(obs: pd.DataFrame, videos: Collection[str]) -> pd.DataFrame:
    """The observations with the view counts of these videos missing: they get no label and enter no baseline,
    but stay in the catalogue (upload times, duration, category)."""
    out = obs.copy()
    out["view_count"] = out["view_count"].astype("float64").mask(out["video_id"].isin(videos))
    return out
