"""The learning strategies compared in Component 1. All use the same features and LightGBM settings grid.

channel_only: one model per channel on its own training videos. A channel with
  fewer than 20 training videos, or only one class, gets its training positive
  rate instead; a channel with no training videos gets the rate over all
  channels. Both are flagged in the source column.
traditional_pooled: one model on all channels, equal weights.
similarity_weighted: one model per target channel on all channels. Its own
  videos have weight 1, every other channel alpha + (1 - alpha) * s, where s is
  its similarity to the target clipped to [0, 1]. With k = 3 only the 3 most
  similar channels keep their s, the others have s = 0. alpha = 1 is traditional
  pooling.
The _bstar variants add the shrinkage baseline B* as one more feature:
  B* = lambda * B(own) + (1 - lambda) * sum(w * B(neighbour)), lambda = n / (n + 10),
  over the 3 most similar channels, weights w = s normalised to sum to 1.

Similarity (profile v2): cosine on standardized size features (log subscribers,
log videos, log views per video, from the latest snapshot before the training
end) and content features of the videos published before the training end (share
of short-form videos, median log duration, log uploads per week, share of each
top category). All logs are log10(1 + x). Neighbours are chosen among channels
that have training videos.

The functions that score rows take labels for training rows only.
"""

from __future__ import annotations

from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

SEED = 42
MIN_CHANNEL_TRAIN = 20
TOP_K = 3
SHRINKAGE = 10
MIN_CATEGORY_SHARE = 0.10
SHORT_MAX_SECONDS = 60
B_STAR = "b_star"
CATEGORICAL = ("duration_bucket", "category_id", "size_band")

# fit(X, y, weight) returns score(X) -> probability of the positive class.
Fit = Callable[[pd.DataFrame, np.ndarray, np.ndarray], Callable[[pd.DataFrame], np.ndarray]]


def lightgbm_fit(min_child_samples: int, num_leaves: int) -> Fit:
    """LightGBM with the two tuned settings, defaults otherwise; one thread and deterministic mode."""
    from lightgbm import LGBMClassifier

    def fit(X, y, weight):
        model = LGBMClassifier(min_child_samples=min_child_samples, num_leaves=num_leaves, random_state=SEED,
                               deterministic=True, force_row_wise=True, n_jobs=1, verbosity=-1)
        model.fit(X, y, sample_weight=weight)
        return lambda rows: model.predict_proba(rows)[:, 1]
    return fit


# Channel similarity -----------------------------------------------------------------------------

def size_profile(obs: pd.DataFrame, train_end: pd.Timestamp) -> pd.DataFrame:
    """log subscribers, log videos and log views per video of each channel's latest snapshot before train_end."""
    columns = ["channel_id", "channel_observed_at", "subscriber_count", "channel_view_count", "channel_video_count"]
    snaps = obs.loc[obs["channel_observed_at"] < train_end, columns].dropna()
    last = snaps.sort_values("channel_observed_at").drop_duplicates("channel_id", keep="last").set_index("channel_id")
    per_video = last["channel_view_count"] / last["channel_video_count"].clip(lower=1)
    return pd.DataFrame({
        "log_subscribers": np.log10(1 + last["subscriber_count"].astype("float64")),
        "log_videos": np.log10(1 + last["channel_video_count"].astype("float64")),
        "log_views_per_video": np.log10(1 + per_video.astype("float64")),
    })


def content_profile(videos: pd.DataFrame, train_end: pd.Timestamp) -> pd.DataFrame:
    """Content features of each channel's videos published before train_end. Uploads per week run from the
    channel's first collected video (at least one week). Top categories hold at least 10% of the mean share
    over channels, so a category used by one channel only does not count."""
    known = videos[videos["published_at"] < train_end]
    by_channel = known.groupby("channel_id")
    weeks = ((train_end - by_channel["published_at"].min()) / pd.Timedelta(days=7)).clip(lower=1)
    out = pd.DataFrame({
        "short_share": by_channel["duration_seconds"].agg(lambda s: float((s <= SHORT_MAX_SECONDS).mean())),
        "median_log_duration": by_channel["duration_seconds"].agg(lambda s: float(np.log10(1 + s).median())),
        "log_uploads_per_week": np.log10(1 + by_channel.size() / weeks),
    })
    shares = pd.crosstab(known["channel_id"], known["category_id"], normalize="index")
    for category in shares.columns[shares.mean() >= MIN_CATEGORY_SHARE]:
        out[f"category_{category}_share"] = shares[category]
    return out


def channel_profiles(obs: pd.DataFrame, videos: pd.DataFrame, train_end: pd.Timestamp) -> pd.DataFrame:
    """Size and content features per channel; missing where a channel has no snapshot or video yet."""
    return size_profile(obs, train_end).join(content_profile(videos, train_end), how="outer").sort_index()


def similarity_matrix(profiles: pd.DataFrame) -> pd.DataFrame:
    """Cosine similarity of the standardized profiles; a missing feature counts as the mean of the channels."""
    spread = profiles.std(ddof=0)
    z = ((profiles - profiles.mean()) / spread.where(spread > 0, 1)).fillna(0).to_numpy()
    norm = np.linalg.norm(z, axis=1, keepdims=True)
    z = z / np.where(norm > 0, norm, 1)
    return pd.DataFrame(z @ z.T, index=profiles.index, columns=profiles.index)


def nearest_channels(similarity: pd.DataFrame, candidates: Sequence[str], k: int | None = TOP_K) -> dict[str, dict[str, float]]:
    """For every channel, its k most similar candidates (all if k is None) and their similarity clipped to [0, 1]."""
    out = {}
    for channel in similarity.index:
        others = similarity.loc[channel, [c for c in sorted(candidates) if c != channel and c in similarity.columns]]
        top = others.sort_values(ascending=False, kind="stable").head(len(others) if k is None else k)
        out[channel] = {c: float(np.clip(s, 0, 1)) for c, s in top.items()}
    return out


def sample_weights(channels: pd.Series, target: str, neighbours: Mapping[str, float], alpha: float) -> np.ndarray:
    """1 for the target's own videos, alpha + (1 - alpha) * s for every other channel (s = 0 if not a neighbour)."""
    s = channels.map(dict(neighbours)).fillna(0.0).to_numpy(dtype="float64")
    return np.where(channels == target, 1.0, alpha + (1 - alpha) * s)


def shrinkage_baseline(table: pd.DataFrame, ages: pd.DataFrame, neighbours: Mapping[str, Mapping[str, float]],
                       prior_baselines: Callable[..., pd.DataFrame], horizon: int) -> pd.Series:
    """B* at each video's published_at. ages is labels.views_at_age(); prior_baselines is the label rule, so
    neighbour baselines also use only windows closed before that date. Neighbours without a baseline are
    left out; with no neighbour baseline B* = B(own), and with no own baseline it is the neighbour mean."""
    total, weight = np.zeros(len(table)), np.zeros(len(table))
    for rank in range(TOP_K):
        ranked = {c: list(n.items())[rank] for c, n in neighbours.items() if len(n) > rank}
        pairs = [ranked.get(c, (None, 0.0)) for c in table["channel_id"]]
        query = pd.DataFrame({"channel_id": [p[0] for p in pairs], "horizon": horizon,
                              "as_of": table["published_at"].to_numpy()})
        baseline = prior_baselines(ages, query)["baseline"].to_numpy()
        w = np.where(np.isnan(baseline), 0.0, [p[1] for p in pairs])
        total += w * np.nan_to_num(baseline)
        weight += w
    neighbour = np.where(weight > 0, total / np.where(weight > 0, weight, 1), np.nan)
    own = table[f"baseline_{horizon}"].to_numpy(dtype="float64")
    n = table[f"n_prior_{horizon}"].to_numpy(dtype="float64")
    lam = n / (n + SHRINKAGE)
    mixed = lam * own + (1 - lam) * neighbour
    return pd.Series(np.where(np.isnan(neighbour), own, np.where(np.isnan(own), neighbour, mixed)), index=table.index)


# Training and scoring ---------------------------------------------------------------------------

def design_matrix(rows: pd.DataFrame, columns: Sequence[str], categories: Mapping[str, Sequence[str]]) -> pd.DataFrame:
    """Model inputs: categories fixed from the training rows (others become missing), the rest as floats."""
    return pd.DataFrame({c: pd.Categorical(rows[c], categories=categories[c]) if c in categories
                         else rows[c].astype("float64") for c in columns}, index=rows.index)


def design(train: pd.DataFrame, score_rows: pd.DataFrame, columns: Sequence[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    categories = {c: sorted(train[c].dropna().unique()) for c in CATEGORICAL if c in columns}
    return design_matrix(train, columns, categories), design_matrix(score_rows, columns, categories)


def _scores(X: pd.DataFrame, y: pd.Series, weight: np.ndarray, S: pd.DataFrame, fit: Fit) -> pd.DataFrame:
    """Scores of S from one model; the positive rate of y if it has one class."""
    if y.nunique() < 2:
        score, source = float(y.mean()), "fallback_one_class"
    else:
        model = fit(X, y.to_numpy(), weight)
        constant = np.ptp(model(X)) < 1e-12  # too few rows for any split: the model is a constant
        score, source = model(S), "model_constant" if constant else "model"
    return pd.DataFrame({"score": score, "source": source, "train_rows": len(X)}, index=S.index)


def score_pooled(X: pd.DataFrame, y: pd.Series, S: pd.DataFrame, fit: Fit) -> pd.DataFrame:
    return _scores(X, y, np.ones(len(X)), S, fit)


def score_channel_only(X: pd.DataFrame, y: pd.Series, channels: pd.Series, S: pd.DataFrame,
                       score_channels: pd.Series, fit: Fit) -> pd.DataFrame:
    parts = []
    for channel, rows in S.groupby(score_channels, sort=True):
        own = channels == channel
        n = int(own.sum())
        if n < MIN_CHANNEL_TRAIN:
            score, source = (float(y[own].mean()), "fallback_few_videos") if n else \
                (float(y.mean()), "fallback_no_training_videos")
            parts.append(pd.DataFrame({"score": score, "source": source, "train_rows": n}, index=rows.index))
        else:
            parts.append(_scores(X[own], y[own], np.ones(n), rows, fit))
    return pd.concat(parts).loc[S.index]


def score_weighted(X: pd.DataFrame, y: pd.Series, channels: pd.Series, S: pd.DataFrame, score_channels: pd.Series,
                   neighbours: Mapping[str, Mapping[str, float]], alpha: float, fit: Fit) -> pd.DataFrame:
    parts = []
    for channel, rows in S.groupby(score_channels, sort=True):
        weight = sample_weights(channels, channel, neighbours.get(channel, {}), alpha)
        used = weight > 0  # zero-weight rows are dropped: LightGBM would still count them in leaf sizes
        if used.any():
            parts.append(_scores(X[used], y[used], weight[used], rows, fit))
        else:
            parts.append(pd.DataFrame({"score": float(y.mean()), "source": "fallback_no_training_videos",
                                       "train_rows": 0}, index=rows.index))
    return pd.concat(parts).loc[S.index]
