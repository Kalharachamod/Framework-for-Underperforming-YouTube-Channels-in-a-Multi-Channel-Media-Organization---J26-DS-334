"""Pair-growth test: does the shared audience of two channels predict how many new shared commenters they gain?

    python -m research.component_3.evaluation.pair_growth --snapshot rs-...

Pre-registered in docs/research/component3_preregistration_pair_growth.md. Same cut-off T and the same
earlier-data base as the forward-in-time test (evaluation/forward_links.py). The unit is an unordered channel pair
whose two channels both had a commenter before T. The outcome is the number of commenters who had not commented on
both channels before T and have by the end of the snapshot. Every predictor comes from comments before T.

Metrics: Spearman correlation with the outcome, NDCG@10, and the explained variance a predictor adds (delta R2) to
a least-squares model of log(1 + outcome) on log(activity). Paired bootstrap over pairs.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import forward_links as fl
from research.component_3.evaluation import link_prediction as lp
from research.component_3.evaluation import scenario as sc
from research.component_3.model import metapath2vec as m2v
from shared.utils import snapshots

KIND = "pair_growth"
VERSION = "1.0"
PREDICTORS = ("activity", "size_product", "shared", "bridge", "bridge_k20", "ppr", "topic",
              "shared_x_activity", "bridge_x_activity")
# (name, predictor, reference, kind): kind "spearman" compares rank correlations, "r2" adds the predictor to a model
HYPOTHESES = (("H1", "shared", None, "r2"),
              ("H2", "shared_x_activity", "activity", "spearman"),
              ("H3", "bridge", "shared", "spearman"),
              ("H4", "bridge_x_activity", "shared_x_activity", "spearman"),
              ("H5", "bridge", "shared", "r2"))


@dataclass(frozen=True)
class PairConfig:
    quantile: float = 0.7
    tau_days: float = 14.0
    top: int = 10
    bootstrap: int = 2000
    seed: int = 42

    def __post_init__(self):
        if not 0 < self.quantile < 1 or self.tau_days <= 0 or self.top < 1:
            raise ValueError("invalid pair-growth settings")


def _membership(comments: pd.DataFrame, channels: list[str]) -> tuple[np.ndarray, pd.Index]:
    known = comments.dropna(subset=["author_channel_id"])
    known = known[known["channel_id"].isin(channels)]
    users = pd.Index(known["author_channel_id"].unique())
    m = np.zeros((len(users), len(channels)), dtype=bool)
    m[users.get_indexer(known["author_channel_id"]), pd.Index(channels).get_indexer(known["channel_id"])] = True
    return m, users


def outcome(comments: pd.DataFrame, t: pd.Timestamp, channels: list[str]) -> np.ndarray:
    """Channel x channel: commenters shared by the end of the data who were not shared before t."""
    end, users = _membership(comments, channels)
    before, early = _membership(comments[comments["published_at"] < t], channels)
    old = np.zeros_like(end)
    old[users.get_indexer(early)] = before
    e, o = end.astype(float), old.astype(float)
    both_end, both_before = e.T @ e, o.T @ o
    return both_end - both_before


def _symmetric(table: pd.DataFrame, values: pd.Series, channels: list[str]) -> np.ndarray:
    names = [f"channel:{c}" for c in channels]
    m = lp._matrix(table, values).reindex(index=names, columns=names).fillna(0.0).to_numpy(dtype=float)
    return (m + m.T) / 2


def pairs_frame(train: pd.DataFrame, comments: pd.DataFrame, t: pd.Timestamp, table: pd.DataFrame,
                config: PairConfig) -> pd.DataFrame:
    """One row per unordered pair of channels that both had a commenter before t: outcome and predictors."""
    channels = sorted(train.dropna(subset=["author_channel_id"])["channel_id"].unique())
    member, _ = _membership(train, channels)
    size = member.sum(axis=0).astype(float)
    shared = member.T.astype(float) @ member
    act = fl.recent_activity(train, t, channels, config.tau_days)
    y = outcome(comments, t, channels)
    k20 = fl.variants(table)["bridge_k20"]
    grid = {"activity": np.outer(act, act), "size_product": np.outer(size, size), "shared": shared,
            "bridge": _symmetric(table, table["audience_bridge_score"], channels),
            "bridge_k20": _symmetric(table, k20, channels),
            "ppr": _symmetric(table, table["ppr_diffusion"], channels),
            "topic": _symmetric(table, table["topic_similarity"], channels)}
    grid["shared_x_activity"] = grid["shared"] * np.sqrt(grid["activity"])
    grid["bridge_x_activity"] = grid["bridge"] * np.sqrt(grid["activity"])
    a, b = np.triu_indices(len(channels), 1)
    return pd.DataFrame({"channel_a": np.array(channels)[a], "channel_b": np.array(channels)[b],
                         "new_shared": y[a, b], **{p: grid[p][a, b] for p in PREDICTORS}})


def _spearman(x: np.ndarray, y: np.ndarray) -> float:
    rx, ry = rankdata(x), rankdata(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def _ndcg(score: np.ndarray, y: np.ndarray, k: int) -> float:
    k = min(k, len(y))
    disc = 1 / np.log2(np.arange(2, k + 2))
    ideal = (np.sort(y)[::-1][:k] * disc).sum()
    return float((y[np.argsort(-score, kind="stable")[:k]] * disc).sum() / ideal) if ideal > 0 else float("nan")


def _r2(columns: list[np.ndarray], y: np.ndarray) -> float:
    x = np.column_stack([np.ones(len(y)), *columns])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    tss = ((y - y.mean()) ** 2).sum()
    return float(1 - (resid ** 2).sum() / tss) if tss > 0 else float("nan")


def _pct(x: np.ndarray) -> np.ndarray:
    return rankdata(x) / len(x)


def _delta_r2(frame: pd.DataFrame, predictor: str, also: str | None) -> float:
    y = np.log1p(frame["new_shared"].to_numpy(dtype=float))
    base = [np.log(frame["activity"].to_numpy(dtype=float) + 1e-9)]
    if also:
        base.append(_pct(frame[also].to_numpy(dtype=float)))
    return _r2(base + [_pct(frame[predictor].to_numpy(dtype=float))], y) - _r2(base, y)


def _statistic(frame: pd.DataFrame, predictor: str, reference: str | None, kind: str) -> float:
    if kind == "r2":
        return _delta_r2(frame, predictor, reference)
    y = frame["new_shared"].to_numpy(dtype=float)
    return _spearman(frame[predictor].to_numpy(), y) - _spearman(frame[reference].to_numpy(), y)


def evaluate(frame: pd.DataFrame, config: PairConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(one row per predictor, one row per hypothesis), with bootstrap intervals over pairs."""
    rng = np.random.default_rng(config.seed)
    draws = rng.integers(len(frame), size=(config.bootstrap, len(frame)))
    samples = [frame.iloc[d].reset_index(drop=True) for d in draws]
    y = frame["new_shared"].to_numpy(dtype=float)

    def interval(fn) -> tuple[float, float]:
        v = np.array([fn(s) for s in samples], dtype=float)
        v = v[~np.isnan(v)]
        return tuple(np.percentile(v, [2.5, 97.5])) if len(v) else (float("nan"), float("nan"))

    rows = []
    for p in PREDICTORS:
        x = frame[p].to_numpy(dtype=float)
        lo, hi = interval(lambda s, p=p: _spearman(s[p].to_numpy(), s["new_shared"].to_numpy()))
        rows.append({"predictor": p, "spearman": _spearman(x, y), "spearman_low": lo, "spearman_high": hi,
                     f"ndcg@{config.top}": _ndcg(x, y, config.top),
                     "delta_r2_over_activity": _delta_r2(frame, p, None) if p != "activity" else 0.0})
    predictors = pd.DataFrame(rows).sort_values("spearman", ascending=False).reset_index(drop=True)
    tests = []
    for name, p, ref, kind in HYPOTHESES:
        value = _statistic(frame, p, ref, kind)
        lo, hi = interval(lambda s, p=p, ref=ref, kind=kind: _statistic(s, p, ref, kind))
        tests.append({"hypothesis": name, "predictor": p, "reference": ref or "activity", "measure": kind,
                      "value": value, "ci_low": lo, "ci_high": hi, "supported": bool(lo > 0)})
    return predictors, pd.DataFrame(tests)


def run(base: sc.Base, config: PairConfig = PairConfig(), *, m2v_config=None, progress=None) \
        -> tuple[dict[str, pd.DataFrame], dict]:
    comments = base.frames["comments"]
    t = fl.cutoff(comments, config.quantile)
    early = fl.prepare(base, t)
    train = comments[comments["published_at"] < t]
    train = train[train["video_id"].isin(set(early.frames["videos"]["video_id"]))].reset_index(drop=True)
    table = sc.score_many(early, [train], m2v_config=m2v_config or m2v.Config(), progress=progress)[0]
    frame = pairs_frame(train, comments, t, table, config)
    predictors, tests = evaluate(frame, config)
    meta = {"version": VERSION, "config": asdict(config), "cutoff": t.isoformat(),
            "metapath2vec": (m2v_config or m2v.Config()).to_dict(), "topic_experiment": early.topic.experiment_id,
            "train_comments": int(len(train)), "pairs": int(len(frame)),
            "pairs_with_growth": int((frame["new_shared"] > 0).sum()),
            "new_shared_total": int(frame["new_shared"].sum()),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "Pre-registered in docs/research/component3_preregistration_pair_growth.md. New shared commenters "
                    "are public co-commenting, not audience migration or growth."}
    return {"pairs": frame, "predictors": predictors, "hypotheses": tests}, meta


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="pair_growth", description="Pre-registered pair-growth test (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        config = PairConfig()
        tables, meta = run(sc.load_base(sid), config)
        eid = store.experiment_id("pair", {"snapshot": sid, "version": VERSION, "config": asdict(config),
                                           "m2v": meta["metapath2vec"], "topic": meta["topic_experiment"]})
        out = store.save(sid, KIND, eid, tables, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Pair-growth test {eid} on {sid} -> {out}")
    print(f"  cut-off {meta['cutoff']} | pairs {meta['pairs']} | with growth {meta['pairs_with_growth']} "
          f"| new shared commenters {meta['new_shared_total']}")
    print(tables["predictors"].round(3).to_string(index=False))
    print(tables["hypotheses"].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
