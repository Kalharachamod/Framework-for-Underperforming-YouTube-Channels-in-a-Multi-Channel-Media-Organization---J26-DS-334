"""Compare the Audience Bridge Score with the hybrid formula of the first methodology draft.

    python -m research.component_3.evaluation.hybrid_formula --snapshot rs-...

    hybrid(s, d) = w(s) * PPR_norm(s, d) + (1 - w(s)) * topic_similarity(s, d),   w(s) = N(s) / (N(s) + k)

N(s) is the number of commenters of the source channel. PPR_norm is the per-source min-max value the bridge
score uses, so only the way of combining the parts differs. Both formulas go through the hidden-link test
(reporting folds) and the bot injection without the filter. The scenarios come from the cache of those two
experiments; a scenario that is not cached is computed, which takes hours. Prints the result, stores nothing.

Exploratory: the comparison was made after the formula of the bridge score had been fixed.
"""

from __future__ import annotations

import sys

import pandas as pd

from research.component_3.evaluation import bot_injection as bi
from research.component_3.evaluation import link_prediction as lp
from research.component_3.evaluation import scenario as sc
from research.component_3.model import metapath2vec as m2v
from research.component_3.preprocessing import graph_features as gf
from shared.utils import snapshots

BRIDGE, HYBRID = "audience_bridge_score", "hybrid"      # sc.PREVIOUS is method 2.0


def channel_sizes(comments: pd.DataFrame) -> pd.Series:
    return comments.dropna(subset=["author_channel_id"]).groupby("channel_id")["author_channel_id"].nunique()


def hybrid(table: pd.DataFrame, sizes: pd.Series, k: float = 3.0) -> pd.Series:
    n = table["source_channel_id"].str.removeprefix("channel:").map(sizes).fillna(0).astype(float)
    w = n / (n + k)
    return w * table["normalized_diffusion"] + (1 - w) * table["topic_similarity"]


def hidden_links(base: sc.Base, k: float, config: lp.LinkConfig = lp.LinkConfig()) -> pd.DataFrame:
    comments = base.frames["comments"]
    hidden = lp.make_folds(comments, config)
    parts = [hidden[hidden["fold"] == f].reset_index(drop=True) for f in range(config.folds)]
    trains = [lp.hide(comments, p) for p in parts]
    tables = sc.score_many(base, trains, m2v_config=m2v.Config())
    queries = []
    for f in range(config.tuning_folds, config.folds):
        t = tables[f]
        columns = {m: lp._matrix(t, t[m]) for m in (BRIDGE, sc.PREVIOUS, "ppr_diffusion")}
        columns[HYBRID] = lp._matrix(t, hybrid(t, channel_sizes(trains[f]), k))
        queries.append(lp.evaluate_queries(trains[f], parts[f], columns, (1, 3)))
    return pd.concat(queries).groupby("method")[["mrr", "auc", "hit@1", "hit@3"]].mean()


def fake_accounts(base: sc.Base, k: float, config: bi.InjectionConfig = bi.InjectionConfig()) -> pd.DataFrame:
    """Mean rank of the attacked pairs, without the manipulation filter."""
    comments = base.frames["comments"]
    as_of = pd.Timestamp(gf._snapshot_time(snapshots.get_research_snapshot(base.snapshot_id)))
    counts = sorted({*config.bot_counts, *(max(1, round(s * comments["author_channel_id"].nunique()))
                                           for s in config.bot_shares)})
    plan, variants = [], []
    for target in bi.choose_targets(comments, config):
        for attack, n in [("single_account", 1)] + [(a, n) for a in ("naive", "stealthy") for n in counts]:
            variants.append(bi.inject(comments, target, attack, n, as_of, config)[0])
            plan.append((attack, n, target))
    rows = []
    for (attack, n, target), table, attacked in zip(plan, sc.score_many(base, variants), variants):
        s, d = (f"channel:{c}" for c in target)
        t = table[table["source_channel_id"] == s].set_index("destination_channel_id", drop=False)
        for name, values in ((BRIDGE, t[BRIDGE]), (sc.PREVIOUS, t[sc.PREVIOUS]), (HYBRID, hybrid(t, channel_sizes(attacked), k))):
            rows.append({"attack": attack, "accounts": n, "formula": name, "rank": values.rank(ascending=False)[d]})
    return pd.DataFrame(rows).pivot_table(index=["attack", "accounts"], columns="formula", values="rank")


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="hybrid_formula", description="Bridge score against the hybrid formula (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--k", type=float, default=3.0)
    args = ap.parse_args(argv)
    try:
        base = sc.load_base(args.snapshot or snapshots.latest_research_snapshot().snapshot_id)
        print(f"{base.snapshot_id}, k = {args.k:g}\n\nHidden links\n{hidden_links(base, args.k).round(3).to_string()}")
        print(f"\nRank of the fake bridge (1 = attack succeeded)\n{fake_accounts(base, args.k).round(2).to_string()}")
    except (ValueError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
