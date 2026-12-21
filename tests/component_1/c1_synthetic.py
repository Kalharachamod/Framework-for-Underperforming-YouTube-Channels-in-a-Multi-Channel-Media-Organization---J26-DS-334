"""Synthetic c1.training_observations rows for label and feature tests.

TEST DATA (synthetic): invented channel and video ids, view counts and
subscriber counts. Columns and dtypes match freeze.load_frozen(). Not a test
module; tests load it by path.
"""
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

UTC = timezone.utc
COLUMNS = ("video_id", "channel_id", "organization_id", "observed_at", "run_id",
           "view_count", "like_count", "comment_count", "published_at", "duration_seconds", "category_id",
           "channel_observed_at", "subscriber_count", "channel_view_count", "channel_video_count")
FIRST_NIGHT = datetime(2026, 10, 20, 20, 30, tzinfo=UTC)  # 21 Oct 02:00 Asia/Colombo
CUTOFF = datetime(2026, 12, 13, 18, 30, tzinfo=UTC)       # 14 Dec 00:00 Asia/Colombo


def nights(start=FIRST_NIGHT, count=54):
    return [start + timedelta(days=i) for i in range(count)]


def frame(rows):
    df = pd.DataFrame(rows, columns=list(COLUMNS))
    for column in ("observed_at", "published_at", "channel_observed_at"):
        df[column] = pd.to_datetime(df[column], utc=True)
    for column in ("view_count", "like_count", "comment_count", "duration_seconds",
                   "subscriber_count", "channel_view_count", "channel_video_count"):
        if df[column].dtype == object:  # all-missing or partly missing: numeric with NaN, as from Parquet
            df[column] = df[column].astype("float64")
    return df


def video_rows(video_id, channel_id, published_at, times, views, *, duration=300, category="24",
               subscribers=100_000, organization="derana"):
    """views: a dict {time: count} or a callable(age_days) -> count. subscribers: a number or callable(time)."""
    rows = []
    for t in times:
        if published_at is not None and t < published_at:
            continue
        count = views[t] if isinstance(views, dict) else int(views((t - published_at) / timedelta(days=1)))
        subs = subscribers(t) if callable(subscribers) else subscribers
        rows.append((video_id, channel_id, organization, t, f"run-{t:%Y%m%d%H%M}", count, None, None,
                     published_at, duration, category, t, subs, None, None))
    return rows


def random_dataset(seed=7, channels=("UCsynA", "UCsynB", "UCsynC"), videos_per_channel=40, gap=0.15):
    """Nightly snapshots with random missing nights; uploads from 30 days before the first night."""
    rng = np.random.default_rng(seed)
    times = nights()
    start, span = FIRST_NIGHT - timedelta(days=30), (times[-1] - FIRST_NIGHT).days + 30
    rows = []
    for c, channel in enumerate(channels):
        size = [20_000, 200_000, 2_000_000][c % 3]
        subscribers = lambda t, size=size: int(size * (1 + 0.002 * (t - FIRST_NIGHT).days))
        for i in range(videos_per_channel):
            published = start + timedelta(minutes=int(rng.integers(0, span * 24 * 60)))
            base, speed = float(rng.lognormal(8, 1.2)), float(rng.uniform(2, 12))
            kept = [t for t in times if rng.random() >= gap]
            rows += video_rows(f"{channel}-v{i:03d}", channel, published, kept,
                               lambda age, b=base, s=speed: b * (1 - np.exp(-age / s)) + 1,
                               duration=int(rng.choice([20, 59, 60, 61, 300, 1800])),
                               category=str(rng.choice(["10", "24", "25"])), subscribers=subscribers)
    return frame(rows)
