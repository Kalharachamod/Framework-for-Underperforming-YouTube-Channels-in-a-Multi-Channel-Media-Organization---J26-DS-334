"""Hidden-link prediction: can a method recover a commenter's channel that was hidden from it?

    python -m research.component_3.evaluation.link_prediction                        # full embeddings (hours)
    python -m research.component_3.evaluation.link_prediction --embeddings light     # quick check only

The commenters active on two or more channels are split into five folds. In each fold, every one of its
commenters (20 % of them) has all comments on one randomly chosen channel removed. All methods are then
recomputed on the remaining data, so nothing about the hidden links leaks into them. One query per hidden link:
rank the channels the commenter is not known to use by the mean score from the channels they still use. The
hidden channel is the single correct answer.

Metrics per query: reciprocal rank, Precision@K, Hit@K, NDCG@K and AUC-ROC. Tied channels get the expected
position among the ties (rank = channels above + (ties + 1) / 2), so a method gains nothing from ordering ties.

``popularity`` (number of commenters of the candidate channel) is the baseline a useful method has to beat.

The weights and k are tuned on the first two folds only and reported on the other three, next to the frozen
defaults. This measures recovery of held-out public co-commenting, not audience migration or growth.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import scenario as sc
from research.component_3.model import metapath2vec as m2v
from shared.utils import snapshots

KIND = "link_prediction"
VERSION = "1.1"   # 1.1: bridge score 2.1; method 2.0 is kept as a comparison
DEFAULT, TUNED = "audience_bridge_score", "audience_bridge_score_tuned"


@dataclass(frozen=True)
class LinkConfig:
    folds: int = 5
    tuning_folds: int = 2
    ks: tuple[int, ...] = (1, 3, 5)
    grid_k: tuple[float, ...] = (1.0, 3.0, 10.0, 30.0, 100.0)
    grid_step: float = 0.25             # weight grid: multiples of this that sum to 1
    bootstrap: int = 2000
    seed: int = 42

    def __post_init__(self):
        if self.folds < 2 or not 0 < self.tuning_folds < self.folds:
            raise ValueError("need folds >= 2 and 0 < tuning_folds < folds")


def make_folds(comments: pd.DataFrame, config: LinkConfig) -> pd.DataFrame:
    """One hidden (commenter, channel) link for every commenter with two or more channels."""
    links = comments[["author_channel_id", "channel_id"]].dropna().drop_duplicates()
    links = links[links.groupby("author_channel_id")["channel_id"].transform("size") > 1]
    links = links.sort_values(["author_channel_id", "channel_id"])
    if links["author_channel_id"].nunique() < config.folds:
        raise ValueError("too few commenters with two or more channels for the requested folds")
    rng = np.random.default_rng(config.seed)
    hidden = links.iloc[rng.permutation(len(links))].drop_duplicates("author_channel_id")
    hidden = hidden.sort_values("author_channel_id").reset_index(drop=True)
    hidden["fold"] = rng.permutation(np.arange(len(hidden)) % config.folds)
    return hidden


def hide(comments: pd.DataFrame, hidden: pd.DataFrame) -> pd.DataFrame:
    """Comments without the hidden links. A kept reply to a hidden comment becomes a top-level comment."""
    keys = set(zip(hidden["author_channel_id"], hidden["channel_id"]))
    drop = [k in keys for k in zip(comments["author_channel_id"], comments["channel_id"])]
    kept = comments[~np.array(drop)].reset_index(drop=True)
    orphan = kept["parent_comment_id"].notna() & ~kept["parent_comment_id"].isin(set(kept["comment_id"]))
    kept["parent_comment_id"] = kept["parent_comment_id"].mask(orphan)
    return kept


def bridge_matrix(table: pd.DataFrame, weights: tuple[float, float, float], k: float) -> pd.Series:
    """The frozen formula with other weights / k, from the stored components."""
    n = table["shared_commenters"]
    base = (weights[0] * table["normalized_diffusion"] + weights[1] * table["normalized_embedding_similarity"]
            + weights[2] * table["normalized_topic_similarity"])
    return base * n / (n + k) * table["topic_coverage_confidence"]


def query_metrics(scores: np.ndarray, target: int, ks: tuple[int, ...]) -> dict[str, float]:
    """``scores`` of the candidates; ``target`` is the index of the hidden channel. NaN scores rank last."""
    s = np.where(np.isnan(scores), -np.inf, scores)
    above = int((s > s[target]).sum())
    ties = int((s == s[target]).sum())          # including the target
    positions = np.arange(above + 1, above + ties + 1)      # equally likely positions of the target
    out = {"mrr": float(np.mean(1 / positions)),
           "auc": float(1 - (above + (ties - 1) / 2) / (len(s) - 1)) if len(s) > 1 else np.nan}
    for k in ks:
        hit = positions <= k
        out[f"hit@{k}"] = float(hit.mean())
        out[f"precision@{k}"] = float(hit.mean() / k)
        out[f"ndcg@{k}"] = float(np.mean(np.where(hit, 1 / np.log2(positions + 1), 0.0)))
    return out


def evaluate_queries(train: pd.DataFrame, hidden: pd.DataFrame, columns: dict[str, pd.DataFrame],
                     ks: tuple[int, ...]) -> pd.DataFrame:
    """``columns``: method -> source x destination score matrix over the same channels."""
    channels = next(iter(columns.values())).index
    position = {c: i for i, c in enumerate(channels)}
    known = train[["author_channel_id", "channel_id"]].dropna().drop_duplicates()
    known = known[known["author_channel_id"].isin(hidden["author_channel_id"])]
    uses = {a: [position[f"channel:{c}"] for c in g] for a, g in known.groupby("author_channel_id")["channel_id"]}
    values = {m: x.loc[channels, channels].to_numpy(dtype=float) for m, x in columns.items()}
    rows = []
    for q, (who, channel) in enumerate(zip(hidden["author_channel_id"], hidden["channel_id"])):
        sources = uses[who]
        candidates = [i for i in range(len(channels)) if i not in sources]
        target = candidates.index(position[f"channel:{channel}"])
        for m, x in values.items():
            rows.append({"query": q, "method": m, **query_metrics(x[np.ix_(sources, candidates)].mean(axis=0), target, ks)})
    return pd.DataFrame(rows)


def _matrix(table: pd.DataFrame, values: pd.Series) -> pd.DataFrame:
    return table.assign(_v=values).pivot(index="source_channel_id", columns="destination_channel_id", values="_v") \
        .pipe(lambda m: m.reindex(index=sorted(set(m.index) | set(m.columns)), columns=sorted(set(m.index) | set(m.columns))))


def _grid(config: LinkConfig):
    n = round(1 / config.grid_step)
    for i in range(n + 1):
        for j in range(n + 1 - i):
            for k in config.grid_k:
                yield (i / n, j / n, (n - i - j) / n), k


def run(base: sc.Base, config: LinkConfig = LinkConfig(), *, m2v_config=sc.LIGHT_M2V, jobs: int = 1,
        progress=None) -> tuple[dict[str, pd.DataFrame], dict]:
    comments = base.frames["comments"]
    hidden = make_folds(comments, config)
    parts = [hidden[hidden["fold"] == f].reset_index(drop=True) for f in range(config.folds)]
    trains = [hide(comments, p) for p in parts]
    tables = sc.score_many(base, trains, m2v_config=m2v_config, jobs=jobs, progress=progress)

    grid = []
    for weights, k in _grid(config):
        mrr = [evaluate_queries(trains[f], parts[f], {"x": _matrix(tables[f], bridge_matrix(tables[f], weights, k))},
                                ())["mrr"] for f in range(config.tuning_folds)]
        grid.append({"w_diffusion": weights[0], "w_embedding": weights[1], "w_topic": weights[2], "k": k,
                     "tuning_mrr": float(pd.concat(mrr).mean())})
    grid = pd.DataFrame(grid).sort_values(["tuning_mrr", "k", "w_diffusion", "w_embedding"],
                                          ascending=[False, True, False, False], kind="stable").reset_index(drop=True)
    best = grid.iloc[0]

    queries = []
    for f in range(config.tuning_folds, config.folds):
        t = tables[f]
        columns = {m: _matrix(t, t[m]) for m in sc.METHODS}
        columns[TUNED] = _matrix(t, bridge_matrix(t, (best.w_diffusion, best.w_embedding, best.w_topic), best.k))
        size = trains[f].dropna(subset=["author_channel_id"]).groupby("channel_id")["author_channel_id"].nunique()
        pop = t["destination_channel_id"].str.removeprefix("channel:").map(size).fillna(0).astype(float)
        columns["popularity"] = _matrix(t, pop)
        queries.append(evaluate_queries(trains[f], parts[f], columns, config.ks).assign(fold=f))
    q = pd.concat(queries, ignore_index=True)

    metrics = [c for c in q.columns if c not in ("query", "method", "fold")]
    summary = q.groupby("method")[metrics].mean()
    summary.insert(0, "queries", q.groupby("method").size())
    wide = q.pivot(index=["fold", "query"], columns="method", values="mrr")
    draws = np.random.default_rng(config.seed).integers(len(wide), size=(config.bootstrap, len(wide)))
    for m in summary.index:             # paired bootstrap over queries: default bridge score minus this method
        diff = (wide[DEFAULT] - wide[m]).to_numpy()
        lo, hi = np.percentile(diff[draws].mean(axis=1), [2.5, 97.5])
        summary.loc[m, ["bridge_minus_method_mrr", "ci_low", "ci_high"]] = diff.mean(), lo, hi
    summary = summary.sort_values("mrr", ascending=False).reset_index()
    meta = {"version": VERSION, "config": asdict(config), "metapath2vec": m2v_config.to_dict(),
            "hidden_links": int(len(hidden)), "queries_per_fold": [len(p) for p in parts],
            "tuned": {c: float(best[c]) for c in best.index},
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "Recovery of held-out public co-commenting; one relevant channel per query, so Precision@K = Hit@K / K."}
    return {"link_prediction_summary": summary, "tuning_grid": grid}, meta


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="link_prediction", description="Hidden-link prediction (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--jobs", type=int, default=1, help="parallel processes")
    ap.add_argument("--embeddings", choices=["full", "light"], default="full",
                    help="full = the metapath2vec settings of the bridge score; light = quick check, whose "
                         "embeddings agree only weakly with the full ones")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        config = LinkConfig()
        m2v_config = sc.LIGHT_M2V if args.embeddings == "light" else m2v.Config()
        base = sc.load_base(sid)
        tables, meta = run(base, config, m2v_config=m2v_config, jobs=args.jobs,
                           progress=lambda i, n: print(f"  scored {i}/{n}", flush=True))
        eid = store.experiment_id("links", {"snapshot": sid, "topic": base.topic.experiment_id, "version": VERSION,
                                            "config": asdict(config), "m2v": m2v_config.to_dict()})
        out = store.save(sid, KIND, eid, tables, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Link prediction {eid} on {sid} -> {out}")
    print(f"  hidden links {meta['hidden_links']} | tuned on {config.tuning_folds} folds: {meta['tuned']}")
    print(tables["link_prediction_summary"].round(4).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
