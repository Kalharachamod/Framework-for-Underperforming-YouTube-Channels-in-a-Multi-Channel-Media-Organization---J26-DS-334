"""Forward-in-time test: do scores computed from earlier comments predict where commenters appear next?

    python -m research.component_3.evaluation.forward_links --snapshot rs-...

Pre-registered in docs/research/component3_preregistration.md. The comments are split at a cut-off T, the first
UTC midnight on or after the 70 % point of comment times. Every method is computed from the earlier part only:
comments before T, and videos published before T for topic similarity and topic clusters. One query per new link:
a commenter active before and after T who, after T, comments on a channel they had not used before. The channels
they had not used are ranked by the mean score from the channels they had used; the new channel is the correct
answer and their other new channels are removed from the candidates.

Baselines: popularity (commenters before T) and, from version 1.1, recent activity (comments before T weighted by
exp(-age / 14 days)). Recent activity was added after the 1.0 results, when development runs on earlier data showed
it is the strongest baseline; it is reported, not used in any pre-registered hypothesis.

Candidate variants of the bridge score (tested, not adopted) come from the same stored components:
  bridge_ppr_only        weights 1 / 0
  bridge_topic_quarter   weights 3/4 PPR, 1/4 topic
  bridge_k20             k = 20
  bridge_size_corrected  n replaced by max(0, n - expected); expected from the Curveball null model of
                         evaluation/significance.py, fitted on the same comments as the scores
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import link_prediction as lp
from research.component_3.evaluation import scenario as sc
from research.component_3.evaluation import significance as sg
from research.component_3.model import metapath2vec as m2v
from research.component_3.model import topic_similarity as ts
from shared.utils import snapshots

KIND = "forward_links"
VERSION = "1.1"                 # 1.1 adds the recent-activity baseline (added after the 1.0 results)
BRIDGE = "audience_bridge_score"
VARIANTS = ("bridge_ppr_only", "bridge_topic_quarter", "bridge_k20", "bridge_size_corrected")
LARGEST = 2                     # S1: the two channels with the most commenters before T are left out
TAU_DAYS = 14.0                 # recent activity: comments weighted by exp(-age / 14 days)


@dataclass(frozen=True)
class ForwardConfig:
    quantile: float = 0.7
    ks: tuple[int, ...] = (1, 3, 5)
    bootstrap: int = 2000
    seed: int = 42

    def __post_init__(self):
        if not 0 < self.quantile < 1:
            raise ValueError("quantile must be between 0 and 1")


def cutoff(comments: pd.DataFrame, quantile: float) -> pd.Timestamp:
    """The first UTC midnight on or after the quantile of comment times."""
    t = comments["published_at"].dropna().quantile(quantile)
    day = t.normalize()
    return day if day == t else day + pd.Timedelta(days=1)


def new_links(comments: pd.DataFrame, t: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(comments before t, one row per new (commenter, channel) link from t on)."""
    known = comments.dropna(subset=["author_channel_id"])
    before, after = known[known["published_at"] < t], known[known["published_at"] >= t]
    used = {a: set(g) for a, g in before.groupby("author_channel_id")["channel_id"]}
    later = after[after["author_channel_id"].isin(used)][["author_channel_id", "channel_id"]].drop_duplicates()
    later = later[np.array([c not in used[a] for a, c in zip(later["author_channel_id"], later["channel_id"])], dtype=bool)]
    return comments[comments["published_at"] < t].reset_index(drop=True), \
        later.sort_values(["author_channel_id", "channel_id"]).reset_index(drop=True)


def recent_activity(comments: pd.DataFrame, t: pd.Timestamp, channels: list[str], tau_days: float = TAU_DAYS) -> np.ndarray:
    """Recent activity per channel: sum over comments before t of exp(-age / tau), age measured at t."""
    before = comments[comments["published_at"] < t]
    age = (t - before["published_at"]).dt.total_seconds().to_numpy() / 86400
    out = np.zeros(len(channels))
    idx = pd.Index(channels).get_indexer(before["channel_id"])
    keep = idx >= 0
    np.add.at(out, idx[keep], np.exp(-age[keep] / tau_days))
    return out


def expected_pairs(comments: pd.DataFrame, channels: list[str], config: sg.SignificanceConfig) -> dict:
    """Unordered channel pair -> shared commenters expected from channel sizes alone."""
    t = sg.test_pairs(comments, channels, config)
    out = {}
    for a, b, e in zip(t["channel_a"], t["channel_b"], t["expected_shared"]):
        out[(f"channel:{a}", f"channel:{b}")] = out[(f"channel:{b}", f"channel:{a}")] = float(e)
    return out


def variants(table: pd.DataFrame, expected: dict | None = None) -> dict[str, pd.Series]:
    """Candidate variants of the bridge score from one scenario table (components of ``sc.current_score``)."""
    d, t, cov, n = (table[c] for c in ("normalized_diffusion", "normalized_topic_similarity",
                                       "topic_coverage_confidence", "shared_commenters"))
    out = {"bridge_ppr_only": d * n / (n + 3) * cov,
           "bridge_topic_quarter": (0.75 * d + 0.25 * t) * n / (n + 3) * cov,
           "bridge_k20": (0.5 * d + 0.5 * t) * n / (n + 20) * cov}
    if expected is not None:
        e = pd.Series([expected.get(p, 0.0) for p in zip(table["source_channel_id"], table["destination_channel_id"])],
                      index=table.index)
        excess = (n - e).clip(lower=0)
        out["bridge_size_corrected"] = (0.5 * d + 0.5 * t) * excess / (excess + 3) * cov
    return out


def queries(train: pd.DataFrame, links: pd.DataFrame, columns: dict[str, pd.DataFrame], ks: tuple[int, ...],
            exclude: set[str] = frozenset()) -> pd.DataFrame:
    """One row per (link, method). ``exclude``: channels removed from every candidate list (S1)."""
    channels = next(iter(columns.values())).index
    position = {c: i for i, c in enumerate(channels)}
    used = {a: set(g) for a, g in train.dropna(subset=["author_channel_id"]).groupby("author_channel_id")["channel_id"]}
    gained = {a: set(g) for a, g in links.groupby("author_channel_id")["channel_id"]}
    values = {m: x.loc[channels, channels].to_numpy(dtype=float) for m, x in columns.items()}
    rows = []
    for q, (who, new) in enumerate(zip(links["author_channel_id"], links["channel_id"])):
        if new in exclude:
            continue
        sources = [position[f"channel:{c}"] for c in used[who]]
        skip = (gained[who] - {new}) | used[who] | exclude
        candidates = [i for i, c in enumerate(channels) if c.removeprefix("channel:") not in skip]
        target = candidates.index(position[f"channel:{new}"])
        for m, x in values.items():
            rows.append({"query": q, "method": m, **lp.query_metrics(x[np.ix_(sources, candidates)].mean(axis=0),
                                                                    target, ks)})
    return pd.DataFrame(rows)


def summarise(q: pd.DataFrame, config: ForwardConfig) -> pd.DataFrame:
    metrics = [c for c in q.columns if c not in ("query", "method")]
    summary = q.groupby("method")[metrics].mean()
    summary.insert(0, "queries", q.groupby("method").size())
    wide = q.pivot(index="query", columns="method", values="mrr")
    draws = np.random.default_rng(config.seed).integers(len(wide), size=(config.bootstrap, len(wide)))
    for m in summary.index:             # paired bootstrap over queries: bridge score 2.1 minus this method
        diff = (wide[BRIDGE] - wide[m]).to_numpy()
        lo, hi = np.percentile(diff[draws].mean(axis=1), [2.5, 97.5])
        summary.loc[m, ["bridge_minus_method_mrr", "ci_low", "ci_high"]] = diff.mean(), lo, hi
    return summary.sort_values("mrr", ascending=False).reset_index()


def prepare(base: sc.Base, t: pd.Timestamp) -> sc.Base:
    """The base restricted to what was known before t: earlier videos, and topic profiles and clusters rebuilt
    from their stored E5 vectors. The run keeps the snapshot's as_of, which the bridge score requires."""
    frames = dict(base.frames)
    frames["videos"] = frames["videos"][frames["videos"]["published_at"] < t].reset_index(drop=True)
    full = base.topic
    videos = full.videos[full.videos["published_at"] < t].reset_index(drop=True)
    usable = videos.loc[videos["text_status"] == "ok", "embedding"]
    dim = len(usable.iloc[0]) if len(usable) else 0
    cfg = ts.TopicConfig(**{k: v for k, v in (full.metadata.get("config") or {}).items() if k in ts.TopicConfig.__dataclass_fields__})
    profiles, mats = ts._profiles(videos, full.profiles["channel_id"].tolist(), dim, cfg)
    eid = f"{full.experiment_id}-before-{t.strftime('%Y%m%d')}"
    common = {"snapshot_id": full.snapshot_id, "experiment_id": eid}
    topic = ts.TopicResult(full.snapshot_id, eid, full.as_of, videos.assign(**common), profiles.assign(**common),
                           ts._similarity(profiles, mats).assign(**common))
    topics = video_topics = None
    if base.topics is not None:
        topics, video_topics, _ = ts._cluster(videos, replace(cfg, n_topics=len(base.topics)))
    return sc.Base(base.snapshot_id, frames, topic, topics, video_topics)


def run(base: sc.Base, config: ForwardConfig = ForwardConfig(), *, m2v_config=None, significance=None,
        progress=None) -> tuple[dict[str, pd.DataFrame], dict]:
    comments = base.frames["comments"]
    t = cutoff(comments, config.quantile)
    train, links = new_links(comments, t)
    if links.empty:
        raise ValueError("no commenter gains a new channel after the cut-off")
    early = prepare(base, t)
    train = train[train["video_id"].isin(set(early.frames["videos"]["video_id"]))].reset_index(drop=True)
    table = sc.score_many(early, [train], m2v_config=m2v_config or m2v.Config(), progress=progress)[0]
    channel_ids = sorted(early.frames["channels"]["channel_id"])
    expected = expected_pairs(train, channel_ids, significance or sg.SignificanceConfig())
    columns = {m: lp._matrix(table, table[m]) for m in sc.METHODS}
    columns.update({m: lp._matrix(table, v) for m, v in variants(table, expected).items()})
    size = train.dropna(subset=["author_channel_id"]).groupby("channel_id")["author_channel_id"].nunique()
    columns["popularity"] = lp._matrix(table, table["destination_channel_id"].str.removeprefix("channel:")
                                       .map(size).fillna(0).astype(float))
    recent = pd.Series(recent_activity(train, t, channel_ids), index=channel_ids)
    columns["recent_activity"] = lp._matrix(table, table["destination_channel_id"].str.removeprefix("channel:")
                                            .map(recent).fillna(0).astype(float))
    largest = set(size.sort_values(ascending=False, kind="stable").index[:LARGEST])
    main = queries(train, links, columns, config.ks)
    s1 = queries(train, links, columns, config.ks, exclude=largest)
    meta = {"version": VERSION, "config": asdict(config), "cutoff": t.isoformat(),
            "metapath2vec": (m2v_config or m2v.Config()).to_dict(), "topic_experiment": early.topic.experiment_id,
            "train_comments": int(len(train)), "new_links": int(len(links)),
            "commenters": int(links["author_channel_id"].nunique()),
            "new_links_by_channel": {str(k): int(v) for k, v in links["channel_id"].value_counts().items()},
            "s1_excluded_channels": sorted(largest), "s1_queries": int(s1["query"].nunique()) if len(s1) else 0,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "Pre-registered in docs/research/component3_preregistration.md. Predicts new public co-commenting, "
                    "not audience migration or growth."}
    return {"forward_summary": summarise(main, config), "forward_summary_s1": summarise(s1, config)}, meta


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="forward_links", description="Forward-in-time link test (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        config = ForwardConfig()
        base = sc.load_base(sid)
        tables, meta = run(base, config)
        eid = store.experiment_id("fwd", {"snapshot": sid, "version": VERSION, "config": asdict(config),
                                          "m2v": meta["metapath2vec"], "topic": meta["topic_experiment"]})
        out = store.save(sid, KIND, eid, tables, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Forward-in-time test {eid} on {sid} -> {out}")
    print(f"  cut-off {meta['cutoff']} | new links {meta['new_links']} from {meta['commenters']} commenters")
    cols = ["method", "queries", "mrr", "hit@1", "hit@3", "auc", "bridge_minus_method_mrr", "ci_low", "ci_high"]
    for name, t in tables.items():
        print(f"  {name}"); print(t[cols].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
