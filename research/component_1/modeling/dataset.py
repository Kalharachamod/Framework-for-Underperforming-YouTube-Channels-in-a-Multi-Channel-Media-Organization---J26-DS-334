"""Component 1 modeling table: one row per video with publish-time features and labels.

freeze.load_frozen() -> features.build_features() + labels.label_table(). The main
label is above_baseline at 7 days; top_quartile and the 14 and 30 day labels are
extra columns. Videos without a 7-day label stay in the table with their status
(label_status_7) and are never used for training or testing.

Columns named in OUTCOME_COLUMNS are known only after publication and must never
be model inputs; FEATURE_COLUMNS are the only inputs.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

_PREPROCESSING = Path(__file__).resolve().parents[1] / "preprocessing"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"c1_{name}", _PREPROCESSING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


freeze = _load("freeze")
features = _load("features")
labels = features.labels

HORIZON = 7
LABEL = f"above_baseline_{HORIZON}"
STATUS = f"label_status_{HORIZON}"
FEATURE_COLUMNS = features.FEATURE_COLUMNS
OUTCOME_COLUMNS = tuple(f"{name}_{a}" for a in labels.HORIZONS
                        for name in ("label_status", "log_views", "above_baseline", "top_quartile"))
COHORT = freeze.ROOT / "config/cohorts/component_1_derana_vs_cm_v0.3.0.proposed.json"


def build_dataset(obs: pd.DataFrame, cutoff: datetime) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The per-video table sorted by published_at, and the label exclusion report per age."""
    table = features.build_features(obs, cutoff)
    by_age = labels.label_table(obs, cutoff)
    for a in labels.HORIZONS:
        rows = by_age[by_age["horizon"] == a].set_index("video_id")
        rows = rows[["status", "log_views", "above_baseline", "top_quartile"]]
        rows.columns = [f"label_status_{a}", f"log_views_{a}", f"above_baseline_{a}", f"top_quartile_{a}"]
        table = table.join(rows, on="video_id")
    table = table.sort_values(["published_at", "video_id"]).reset_index(drop=True)
    return table, labels.exclusion_report(by_age)


def labelled(table: pd.DataFrame) -> pd.DataFrame:
    """Videos with a 7-day label; the label as 0/1 integers."""
    out = table[table[STATUS] == "ok"].copy()
    out[LABEL] = out[LABEL].astype("int64")
    return out


def channel_names() -> dict[str, str]:
    """Display names of the owned (non-holdout) channels from the cohort manifest."""
    cohort = json.loads(COHORT.read_text(encoding="utf-8"))
    return {c["channel_id"]: c["channel_name"] for c in cohort["channels"]
            if c["organization_id"] in freeze.ORGANIZATIONS}


def summarize(table: pd.DataFrame, report: pd.DataFrame) -> dict[str, Any]:
    """Rows per channel, label balance and the exclusion report."""
    def balance(rows: pd.DataFrame) -> dict[str, Any]:
        used = rows[rows[STATUS] == "ok"]
        return {
            "videos": int(len(rows)), "labelled": int(len(used)),
            "above_baseline": int(used[LABEL].sum()),
            "above_baseline_rate": float(used[LABEL].mean()) if len(used) else None,
            "top_quartile_rate": float(used[f"top_quartile_{HORIZON}"].mean()) if len(used) else None,
        }
    extra = {}
    for a in labels.HORIZONS:
        used = table[table[f"label_status_{a}"] == "ok"]
        extra[str(a)] = {"labelled": int(len(used)),
                         "above_baseline_rate": float(used[f"above_baseline_{a}"].mean()) if len(used) else None,
                         "top_quartile_rate": float(used[f"top_quartile_{a}"].mean()) if len(used) else None}
    return {
        "main_label": LABEL, "total": balance(table), "ages": extra,
        "per_channel": {channel: balance(rows) for channel, rows in table.groupby("channel_id", sort=True)},
        "exclusion_report": {str(a): {s: int(n) for s, n in row.items()} for a, row in report.iterrows()},
    }
