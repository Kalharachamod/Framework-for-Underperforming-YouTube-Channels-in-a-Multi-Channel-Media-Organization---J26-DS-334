"""Component 1 labels: views at age 7/14/30 days against a leak-free channel baseline.

Rules (Data Analysis Report, Section 3; docs/component_1_model_data.md):
- Views at age a: the snapshot nearest published_at + a days, at most 1 day away
  (both ends included; a tie takes the earlier snapshot). Snapshots without a
  view count are not used. Videos with no snapshot in the window are excluded,
  not imputed.
- A window closes at published_at + a days + 1 day. It is censored, and the
  video excluded at that age, unless it closed before the data cutoff.
- log v = log10(1 + views).
- Prediction date = published_at. The channel baseline B(c, a) is the median of
  log v over channel c's videos whose age-a window closed before the prediction
  date; q75 is the 75th percentile of the same values (numpy linear
  interpolation). Fewer than MIN_PRIOR such videos: no baseline, no label.
- above_baseline: log v > B(c, a). top_quartile: log v > q75(c, a).

Input is the DataFrame from freeze.load_frozen() and the cutoff from its manifest.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

HORIZONS = (7, 14, 30)
TOLERANCE = pd.Timedelta(days=1)
MIN_PRIOR = 5
TOP_QUANTILE = 0.75
STATUSES = ("ok", "no_published_at", "censored", "no_snapshot", "insufficient_history")


def log_views(views) -> np.ndarray:
    return np.log10(1 + np.asarray(views, dtype="float64"))


def _utc(values) -> pd.Series:
    return pd.to_datetime(values, utc=True)


def _naive_ns(values: pd.Series) -> np.ndarray:
    """UTC instants as datetime64[ns] for searchsorted and comparisons."""
    return _utc(values).dt.tz_localize(None).to_numpy(dtype="datetime64[ns]")


def videos(obs: pd.DataFrame) -> pd.DataFrame:
    """One row per video: video_id, channel_id, published_at (the view repeats them on every row)."""
    first = obs.sort_values(["video_id", "observed_at"]).drop_duplicates("video_id")
    out = first[["video_id", "channel_id", "published_at"]].reset_index(drop=True)
    out["published_at"] = _utc(out["published_at"])
    return out


def views_at_age(obs: pd.DataFrame, cutoff: datetime, horizons=HORIZONS) -> pd.DataFrame:
    """One row per video and horizon with the chosen snapshot and a status (ok, no_published_at, censored, no_snapshot)."""
    cutoff = pd.Timestamp(cutoff).tz_convert("UTC")
    targets = videos(obs).merge(pd.DataFrame({"horizon": list(horizons)}), how="cross")
    targets["target_at"] = targets["published_at"] + pd.to_timedelta(targets["horizon"], unit="D")
    targets["window_closes_at"] = targets["target_at"] + TOLERANCE

    snaps = obs.loc[obs["view_count"].notna(), ["video_id", "observed_at", "view_count"]].copy()
    snaps["observed_at"] = _utc(snaps["observed_at"])
    cand = targets[["video_id", "horizon", "target_at"]].merge(snaps, on="video_id")
    cand["offset"] = cand["observed_at"] - cand["target_at"]
    cand = cand[cand["offset"].abs() <= TOLERANCE].assign(abs_offset=lambda d: d["offset"].abs())
    nearest = (cand.sort_values(["video_id", "horizon", "abs_offset", "observed_at"])
               .drop_duplicates(["video_id", "horizon"])[["video_id", "horizon", "observed_at", "view_count", "offset"]])

    out = targets.merge(nearest, on=["video_id", "horizon"], how="left")
    out["offset_hours"] = out.pop("offset").dt.total_seconds() / 3600
    out["view_count"] = out["view_count"].astype("float64")  # exact below 2**53; NaN where excluded
    out["status"] = np.select(
        [out["published_at"].isna(), out["window_closes_at"] >= cutoff, out["observed_at"].isna()],
        ["no_published_at", "censored", "no_snapshot"], default="ok")
    no_value = out["status"] != "ok"
    out.loc[no_value, "observed_at"] = pd.NaT
    out.loc[no_value, ["view_count", "offset_hours"]] = np.nan
    out["log_views"] = log_views(out["view_count"])
    return out.sort_values(["video_id", "horizon"]).reset_index(drop=True)


def prior_baselines(ages: pd.DataFrame, queries: pd.DataFrame, min_prior: int = MIN_PRIOR) -> pd.DataFrame:
    """For each query (channel_id, horizon, as_of): n_prior, baseline and q75 from the channel's
    ok videos at that horizon whose window closed strictly before as_of. Index follows queries."""
    ok = ages[ages["status"] == "ok"]
    history = {}
    for (channel, horizon), g in ok.groupby(["channel_id", "horizon"]):
        g = g.sort_values("window_closes_at", kind="stable")
        history[(channel, horizon)] = (_naive_ns(g["window_closes_at"]), g["log_views"].to_numpy())
    as_of = _naive_ns(queries["as_of"])
    n_prior = np.zeros(len(queries), dtype="int64")
    baseline = np.full(len(queries), np.nan)
    q75 = np.full(len(queries), np.nan)
    for i, (channel, horizon) in enumerate(zip(queries["channel_id"], queries["horizon"])):
        closes, values = history.get((channel, horizon), (None, None))
        if closes is None or pd.isna(as_of[i]):
            continue
        k = int(np.searchsorted(closes, as_of[i], side="left"))  # closes < as_of
        n_prior[i] = k
        if k >= min_prior:
            baseline[i] = np.median(values[:k])
            q75[i] = np.quantile(values[:k], TOP_QUANTILE)
    return pd.DataFrame({"n_prior": n_prior, "baseline": baseline, "q75": q75}, index=queries.index)


def label_table(obs: pd.DataFrame, cutoff: datetime, horizons=HORIZONS, min_prior: int = MIN_PRIOR) -> pd.DataFrame:
    """Every video and horizon with its status; labels are set only where status is ok."""
    ages = views_at_age(obs, cutoff, horizons)
    queries = ages[["channel_id", "horizon"]].assign(as_of=ages["published_at"])
    out = ages.join(prior_baselines(ages, queries, min_prior))
    short = (out["status"] == "ok") & (out["n_prior"] < min_prior)
    out.loc[short, "status"] = "insufficient_history"
    labelled = out["status"] == "ok"
    out["above_baseline"] = pd.array(np.where(labelled, out["log_views"] > out["baseline"], pd.NA), dtype="boolean")
    out["top_quartile"] = pd.array(np.where(labelled, out["log_views"] > out["q75"], pd.NA), dtype="boolean")
    return out


def make_labels(obs: pd.DataFrame, cutoff: datetime, horizons=HORIZONS, min_prior: int = MIN_PRIOR) -> pd.DataFrame:
    """Labelled rows only: video_id, channel_id, published_at, horizon, log_views, baseline, q75, n_prior, labels."""
    table = label_table(obs, cutoff, horizons, min_prior)
    columns = ["video_id", "channel_id", "published_at", "horizon", "observed_at", "view_count", "offset_hours",
               "log_views", "n_prior", "baseline", "q75", "above_baseline", "top_quartile"]
    out = table.loc[table["status"] == "ok", columns].reset_index(drop=True)
    out["above_baseline"] = out["above_baseline"].astype(bool)
    out["top_quartile"] = out["top_quartile"].astype(bool)
    return out


def exclusion_report(table: pd.DataFrame) -> pd.DataFrame:
    """Rows per horizon and status from label_table(), every status shown."""
    counts = table.groupby(["horizon", "status"]).size().unstack(fill_value=0)
    return counts.reindex(columns=list(STATUSES), fill_value=0)
