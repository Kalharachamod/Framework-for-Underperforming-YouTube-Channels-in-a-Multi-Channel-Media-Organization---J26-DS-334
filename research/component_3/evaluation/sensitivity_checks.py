"""Sensitivity of the results to settings that were chosen, not tuned.

    python -m research.component_3.evaluation.sensitivity_checks --snapshot rs-...

1. Manipulation filter. Each threshold is moved down and up, one at a time, from its documented default. Reported:
   comments and commenters removed, the significant pairs (evaluation/significance.py) and their overlap with the
   pairs found with the default filter.
2. Bridge score. The PPR damping alpha (0.85) and the confidence k (3) are varied on the snapshot itself. Reported per
   setting: the per-source Spearman correlation with the default ranking, how often the top pick is the same, and how
   many top picks are significant.

The stored snapshot and its results are not changed: everything is computed in memory and saved as one experiment.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import robustness as rb
from research.component_3.evaluation import significance as sg
from research.component_3.model import audience_bridge as ab
from research.component_3.model import baselines as bl
from research.component_3.model import ppr_diffusion as ppr
from research.component_3.preprocessing import manipulation_filter as mf
from shared.utils import snapshots

KIND = "sensitivity_checks"
VERSION = "1.0"
# (label, FilterConfig changes): one threshold moved at a time; the default comes first
FILTER_SETTINGS = (
    ("default", {}),
    ("similarity 0.85", {"similarity": 0.85}), ("similarity 0.95", {"similarity": 0.95}),
    ("min accounts 2", {"similar_min_accounts": 2, "sync_min_accounts": 2, "video_min_accounts": 2}),
    ("min accounts 5", {"similar_min_accounts": 5, "sync_min_accounts": 5, "video_min_accounts": 5}),
    ("burst 5 s", {"burst_seconds": 5.0}), ("burst 30 s", {"burst_seconds": 30.0}),
    ("repeat 5 letters", {"repeat_min_letters": 5}), ("repeat 20 letters", {"repeat_min_letters": 20}),
    ("window 6 h", {"similar_window_hours": 6.0}), ("window 72 h", {"similar_window_hours": 72.0}),
    ("sync 30 s", {"sync_seconds": 30.0}), ("sync 120 s", {"sync_seconds": 120.0}),
    ("same videos 0.80", {"video_similarity": 0.80}), ("same videos 0.95", {"video_similarity": 0.95}),
)
ALPHAS = (0.5, 0.75, 0.85, 0.95)
KS = (1.0, 3.0, 10.0, 20.0)


@dataclass(frozen=True)
class SensitivityConfig:
    significance_samples: int = 999
    seed: int = 42


def _pairs(table: pd.DataFrame) -> set[tuple[str, str]]:
    t = table[table["significant"]]
    return set(zip(t["channel_a"], t["channel_b"]))


def filter_sensitivity(comments: pd.DataFrame, channels: list[str], sig: sg.SignificanceConfig,
                       settings=FILTER_SETTINGS, progress=None) -> pd.DataFrame:
    rows, reference = [], None
    known = comments["author_channel_id"].dropna().nunique()
    for i, (label, change) in enumerate(settings):
        cleaned, report = mf.clean(comments, replace(mf.FilterConfig(), **change))
        found = _pairs(sg.test_pairs(cleaned, channels, sig))
        reference = found if reference is None else reference
        union = found | reference
        rows.append({"setting": label, "comments_removed": int(len(comments) - len(cleaned)),
                     "share_removed": (len(comments) - len(cleaned)) / len(comments),
                     "commenters_removed": int(known - cleaned["author_channel_id"].dropna().nunique()),
                     "significant_pairs": len(found), "same_as_default": found == reference,
                     "jaccard_with_default": len(found & reference) / len(union) if union else 1.0})
        if progress:
            progress(i + 1, len(settings))
    return pd.DataFrame(rows)


def _per_source(scores: pd.DataFrame) -> dict[str, pd.Series]:
    return {s: g.set_index("destination_channel_id")["audience_bridge_score"].astype(float)
            for s, g in scores.groupby("source_channel_id")}


def _compare(reference: dict[str, pd.Series], other: dict[str, pd.Series], significant: set) -> dict:
    rhos, same_top, top_sig, sources = [], 0, 0, 0
    for s, ref in reference.items():
        if s not in other or not ref.max() > 0:          # no bridge evidence for this source
            continue
        o = other[s].reindex(ref.index)
        sources += 1
        if ref.nunique() > 1 and o.nunique() > 1:
            rhos.append(ref.rank().corr(o.rank()))
        if not o.max() > 0:
            continue
        top = o.idxmax()
        same_top += int(top == ref.idxmax())
        a, b = sorted((s.removeprefix("channel:"), top.removeprefix("channel:")))
        top_sig += int((a, b) in significant)
    return {"sources": sources, "mean_spearman_with_default": float(np.mean(rhos)) if rhos else np.nan,
            "same_top_pick": same_top, "top_pick_significant": top_sig}


def score_sensitivity(snapshot_id: str, significant: set, alphas=ALPHAS, ks=KS, progress=None) -> pd.DataFrame:
    inp = bl.load_input(snapshot_id)
    topic = ab.saved_or_new_topic_run(inp)
    runs = {}
    settings = [("alpha", a) for a in alphas] + [("k", k) for k in ks]
    for i, (name, value) in enumerate(settings):
        pcfg = ppr.PPRConfig(alpha=value) if name == "alpha" else ppr.PPRConfig()
        bcfg = ab.BridgeConfig(confidence_k=value) if name == "k" else ab.BridgeConfig()
        runs[(name, value)] = _per_source(ab.run(snapshot_id, bcfg, ppr_config=pcfg, inp=inp, topic=topic).scores)
        if progress:
            progress(i + 1, len(settings))
    reference = runs[("alpha", ppr.PPRConfig().alpha)]
    rows = [{"parameter": n, "value": v, "default": v == (ppr.PPRConfig().alpha if n == "alpha"
                                                             else ab.BridgeConfig().confidence_k),
             **_compare(reference, r, significant)} for (n, v), r in runs.items()]
    return pd.DataFrame(rows)


def run(snapshot_id: str, config: SensitivityConfig = SensitivityConfig(), progress=None) \
        -> tuple[dict[str, pd.DataFrame], dict]:
    comments = rb.read_frames(snapshot_id)["comments"]
    channels = sorted(comments["channel_id"].unique())
    sig = sg.SignificanceConfig(samples=config.significance_samples, seed=config.seed)
    filters = filter_sensitivity(comments, channels, sig, progress=progress)
    significant = _pairs(sg.test_pairs(comments, channels, sig))
    scores = score_sensitivity(snapshot_id, significant, progress=progress)
    meta = {"version": VERSION, "config": asdict(config), "filter_settings": [list(s) for s in FILTER_SETTINGS],
            "alphas": list(ALPHAS), "ks": list(KS), "significant_pairs_unfiltered": len(significant),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return {"filter_sensitivity": filters, "score_sensitivity": scores}, meta


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="sensitivity_checks", description="Sensitivity checks (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        config = SensitivityConfig()
        tables, meta = run(sid, config, progress=lambda i, n: print(f"  {i}/{n}", flush=True))
        eid = store.experiment_id("sens", {"snapshot": sid, "version": VERSION, "config": asdict(config)})
        out = store.save(sid, KIND, eid, tables, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Sensitivity checks {eid} on {sid} -> {out}")
    for name, t in tables.items():
        print(f"  {name}"); print(t.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
