"""The three learning strategies compared in Component 1, with the same LightGBM settings.

channel_only: one model per channel on its own training videos. A channel with
  fewer than 20 training videos, or only one class, gets its training positive
  rate instead; a channel with no training videos gets the rate over all
  channels. Both are flagged in the source column.
traditional_pooled: one model on all channels, equal weights.
similarity_weighted_pooled: one model per target channel on all channels, with
  sample weight 1 for its own videos, the cosine similarity (clipped at 0) for its
  3 most similar channels and 0 for the rest. It also gets the shrinkage baseline
  B* = lambda * B(own) + (1 - lambda) * sum(w * B(neighbour)), lambda = n / (n + 10),
  as a feature, with the neighbour weights w normalised to sum to 1.

Similarity: cosine on standardized log10(1 + x) of subscribers, videos and views
per video, from each channel's latest snapshot before the training end date.
Neighbours are chosen among channels that have training videos.

run_strategies() receives labels for training rows only; the rows to score are
passed without any outcome column.
"""

from __future__ import annotations

from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

SEED = 42
MIN_CHANNEL_TRAIN = 20
TOP_K = 3
SHRINKAGE = 10
B_STAR = "b_star"
CATEGORICAL = ("duration_bucket", "category_id", "size_band")
STRATEGIES = ("channel_only", "traditional_pooled", "similarity_weighted_pooled")

# fit(X, y, weight) returns score(X) -> probability of the positive class.
Fit = Callable[[pd.DataFrame, np.ndarray, np.ndarray], Callable[[pd.DataFrame], np.ndarray]]


def fit_lightgbm(X: pd.DataFrame, y: np.ndarray, weight: np.ndarray) -> Callable[[pd.DataFrame], np.ndarray]:
    """LightGBM with default settings; seed, one thread and deterministic mode for repeatable results."""
    from lightgbm import LGBMClassifier
    model = LGBMClassifier(random_state=SEED, deterministic=True, force_row_wise=True, n_jobs=1, verbosity=-1)
    model.fit(X, y, sample_weight=weight)
    return lambda rows: model.predict_proba(rows)[:, 1]


# Channel similarity -----------------------------------------------------------------------------

def channel_profiles(obs: pd.DataFrame, train_end: pd.Timestamp) -> pd.DataFrame:
    """log subscribers, log videos and log views per video of each channel's latest snapshot before train_end."""
    columns = ["channel_id", "channel_observed_at", "subscriber_count", "channel_view_count", "channel_video_count"]
    snaps = obs.loc[obs["channel_observed_at"] < train_end, columns].dropna()
    last = snaps.sort_values("channel_observed_at").drop_duplicates("channel_id", keep="last").set_index("channel_id")
    per_video = last["channel_view_count"] / last["channel_video_count"].clip(lower=1)
    return pd.DataFrame({
        "log_subscribers": np.log10(1 + last["subscriber_count"].astype("float64")),
        "log_videos": np.log10(1 + last["channel_video_count"].astype("float64")),
        "log_views_per_video": np.log10(1 + per_video.astype("float64")),
    }).sort_index()


def similarity_matrix(profiles: pd.DataFrame) -> pd.DataFrame:
    """Cosine similarity of the standardized profiles."""
    values = profiles.to_numpy()
    spread = values.std(axis=0)
    z = (values - values.mean(axis=0)) / np.where(spread > 0, spread, 1)
    norm = np.linalg.norm(z, axis=1, keepdims=True)
    z = z / np.where(norm > 0, norm, 1)
    return pd.DataFrame(z @ z.T, index=profiles.index, columns=profiles.index)


def nearest_channels(similarity: pd.DataFrame, candidates: Sequence[str], top_k: int = TOP_K) -> dict[str, dict[str, float]]:
    """For every channel, its top_k most similar candidates and their similarity clipped at 0."""
    out = {}
    for channel in similarity.index:
        others = similarity.loc[channel, [c for c in sorted(candidates) if c != channel and c in similarity.columns]]
        top = others.sort_values(ascending=False, kind="stable").head(top_k)
        out[channel] = {c: max(0.0, float(s)) for c, s in top.items()}
    return out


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


def _train(X: pd.DataFrame, y: pd.Series, weight: np.ndarray, fit: Fit):
    """A fitted scorer and its source; None if the rows have fewer than two classes."""
    if y.nunique() < 2:
        return None, "one_class"
    score = fit(X, y.to_numpy(), weight)
    constant = np.ptp(score(X)) < 1e-12  # too few rows for any split: the model is a constant
    return score, "model_constant" if constant else "model"


def run_strategies(train: pd.DataFrame, label: str, score_rows: pd.DataFrame, feature_columns: Sequence[str],
                   neighbours: Mapping[str, Mapping[str, float]], fit: Fit = fit_lightgbm) -> pd.DataFrame:
    """One score per strategy and row of score_rows, with the source of the score:
    model, model_constant, fallback_few_videos, fallback_one_class or fallback_no_training_videos."""
    if label in score_rows.columns:
        raise ValueError("rows to score must not carry the label")
    if B_STAR not in train.columns or B_STAR not in score_rows.columns:
        raise ValueError(f"{B_STAR} is missing")
    y = train[label]
    categories = {c: sorted(train[c].dropna().unique()) for c in CATEGORICAL}
    base = list(feature_columns)
    X, S = design_matrix(train, base, categories), design_matrix(score_rows, base, categories)
    X_star, S_star = (design_matrix(rows, [*base, B_STAR], categories) for rows in (train, score_rows))
    overall_rate = float(y.mean())
    parts = []

    def add(strategy: str, index: pd.Index, score, source: str, rows: int) -> None:
        parts.append(pd.DataFrame({"video_id": score_rows.loc[index, "video_id"],
                                   "channel_id": score_rows.loc[index, "channel_id"],
                                   "strategy": strategy, "score": score, "source": source, "train_rows": rows}))

    score, source = _train(X, y, np.ones(len(X)), fit)
    if score is None:
        add("traditional_pooled", S.index, overall_rate, "fallback_one_class", len(X))
    else:
        add("traditional_pooled", S.index, score(S), source, len(X))

    for channel, rows in score_rows.groupby("channel_id", sort=True):
        own = train["channel_id"] == channel
        n = int(own.sum())
        rate = float(y[own].mean()) if n else overall_rate
        if n == 0:
            add("channel_only", rows.index, rate, "fallback_no_training_videos", n)
        elif n < MIN_CHANNEL_TRAIN:
            add("channel_only", rows.index, rate, "fallback_few_videos", n)
        else:
            score, source = _train(X[own], y[own], np.ones(n), fit)
            if score is None:
                add("channel_only", rows.index, rate, "fallback_one_class", n)
            else:
                add("channel_only", rows.index, score(S.loc[rows.index]), source, n)

        weight = train["channel_id"].map({**neighbours.get(channel, {}), channel: 1.0}).fillna(0.0)
        used = weight > 0  # zero-weight rows are dropped: LightGBM would still count them in leaf sizes
        if not used.any():
            add("similarity_weighted_pooled", rows.index, overall_rate, "fallback_no_training_videos", 0)
            continue
        score, source = _train(X_star[used], y[used], weight[used].to_numpy(), fit)
        if score is None:
            add("similarity_weighted_pooled", rows.index, float(y[used].mean()), "fallback_one_class", int(used.sum()))
        else:
            add("similarity_weighted_pooled", rows.index, score(S_star.loc[rows.index]), source, int(used.sum()))
    return pd.concat(parts, ignore_index=True)
