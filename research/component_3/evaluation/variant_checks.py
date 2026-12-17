"""Candidate variants of the bridge score on the hidden-link and bot-injection tests (tested, not adopted).

    python -m research.component_3.evaluation.variant_checks --snapshot rs-... [--targets 8 --bot-counts 5 20 100]

The variants are those of evaluation/forward_links.py and are scored from the same stored scenario tables, so the
two experiments must have run first with the same settings (their scenarios are read from the cache; missing ones
are computed). The size-corrected variant needs the shared commenters expected by chance in every scenario; they
come from the Curveball null model of evaluation/significance.py.

Reported:
  hidden links   MRR, Hit@1 and AUC of every variant on the reporting folds, with a paired bootstrap interval
                 of (variant minus bridge score 2.1)
  bot injection  rank of the fake bridge per attack, without and with the filter, for 2.1 and every variant
  top picks      how many top bridges of the full data pass the significance test
"""

from __future__ import annotations

import sys
from dataclasses import asdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import bot_injection as bi
from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import forward_links as fw
from research.component_3.evaluation import link_prediction as lp
from research.component_3.evaluation import scenario as sc
from research.component_3.evaluation import significance as sg
from research.component_3.model import metapath2vec as m2v
from research.component_3.preprocessing import graph_features as gf
from research.component_3.preprocessing import manipulation_filter as mf
from shared.utils import snapshots

KIND = "variant_checks"
VERSION = "1.0"
BRIDGE = fw.BRIDGE
NAMES = (BRIDGE, *fw.VARIANTS)


def _scores(table: pd.DataFrame, expected: dict) -> dict[str, pd.Series]:
    return {BRIDGE: table[BRIDGE], **fw.variants(table, expected)}


def hidden_links(base: sc.Base, channels: list[str], sig: sg.SignificanceConfig, config: lp.LinkConfig = lp.LinkConfig(),
                 progress=None) -> pd.DataFrame:
    comments = base.frames["comments"]
    hidden = lp.make_folds(comments, config)
    parts = [hidden[hidden["fold"] == f].reset_index(drop=True) for f in range(config.folds)]
    trains = [lp.hide(comments, p) for p in parts]
    tables = sc.score_many(base, trains, m2v_config=m2v.Config(), progress=progress)
    queries = []
    for f in range(config.tuning_folds, config.folds):
        scores = _scores(tables[f], fw.expected_pairs(trains[f], channels, sig))
        columns = {m: lp._matrix(tables[f], v) for m, v in scores.items()}
        queries.append(lp.evaluate_queries(trains[f], parts[f], columns, config.ks).assign(fold=f))
    q = pd.concat(queries, ignore_index=True)
    out = q.groupby("method")[["mrr", "hit@1", "hit@3", "auc"]].mean()
    wide = q.pivot(index=["fold", "query"], columns="method", values="mrr")
    draws = np.random.default_rng(config.seed).integers(len(wide), size=(config.bootstrap, len(wide)))
    for m in out.index:
        diff = (wide[m] - wide[BRIDGE]).to_numpy()
        lo, hi = np.percentile(diff[draws].mean(axis=1), [2.5, 97.5])
        out.loc[m, ["minus_bridge_mrr", "ci_low", "ci_high"]] = diff.mean(), lo, hi
    out.insert(0, "queries", q.groupby("method").size())
    return out.reset_index()


def attacks(base: sc.Base, channels: list[str], sig: sg.SignificanceConfig, config: bi.InjectionConfig,
            progress=None) -> pd.DataFrame:
    """The plan of bi.run, scored with every variant."""
    comments = base.frames["comments"]
    as_of = pd.Timestamp(gf._snapshot_time(snapshots.get_research_snapshot(base.snapshot_id)))
    counts = sorted({*config.bot_counts, *(max(1, round(s * comments["author_channel_id"].nunique()))
                                           for s in config.bot_shares)})
    reference_filtered, _ = mf.clean(comments)
    plan, variants = [], [comments, reference_filtered]
    for target in bi.choose_targets(comments, config):
        for attack, n in [("single_account", 1)] + [(a, n) for a in ("naive", "stealthy") for n in counts]:
            attacked, _ = bi.inject(comments, target, attack, n, as_of, config)
            cleaned, _ = mf.clean(attacked)
            for filtered, v in ((False, attacked), (True, cleaned)):
                plan.append((attack, n, target, filtered))
                variants.append(v)
    tables = sc.score_many(base, variants, progress=progress)
    expected = {}
    rows = []
    for i, ((attack, n, target, filtered), table) in enumerate(zip(plan, tables[2:]), 2):
        key = sc._key(base, variants[i], sc.LIGHT_M2V)
        if key not in expected:
            expected[key] = fw.expected_pairs(variants[i], channels, sig)
        s, d = (f"channel:{c}" for c in target)
        mine = table["source_channel_id"] == s
        for m, v in _scores(table, expected[key]).items():
            x = v[mine].set_axis(table.loc[mine, "destination_channel_id"])
            rows.append({"attack": attack, "bots": n, "target_source": target[0], "target_destination": target[1],
                         "filtered": filtered, "method": m, "rank_after": float(x.rank(ascending=False, method="average")[d]),
                         "score_after": float(x[d])})
    return pd.DataFrame(rows)


def top_picks(base: sc.Base, channels: list[str], sig: sg.SignificanceConfig) -> pd.DataFrame:
    comments = base.frames["comments"]
    table = sc.score_many(base, [comments])[0]
    test = sg.test_pairs(comments, channels, sig)
    significant = {frozenset((f"channel:{a}", f"channel:{b}")) for a, b, s in
                   zip(test["channel_a"], test["channel_b"], test["significant"]) if s}
    expected = fw.expected_pairs(comments, channels, sig)
    rows = []
    for m, v in _scores(table, expected).items():
        t = table.assign(v=v)
        t = t[t["v"] > 0].sort_values(["v", "destination_channel_id"], ascending=[False, True]).drop_duplicates("source_channel_id")
        picks = list(zip(t["source_channel_id"], t["destination_channel_id"]))
        rows.append({"method": m, "sources_with_a_bridge": len(picks),
                     "top_pick_significant": sum(frozenset(p) in significant for p in picks),
                     "most_common_top_pick_count": int(t["destination_channel_id"].value_counts().iloc[0]) if picks else 0})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="variant_checks", description="Bridge score variants on stored experiments.")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--targets", type=int, default=bi.InjectionConfig.targets)
    ap.add_argument("--bot-counts", type=int, nargs="+", default=list(bi.InjectionConfig.bot_counts))
    ap.add_argument("--bot-shares", type=float, nargs="*", default=list(bi.InjectionConfig.bot_shares))
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        base = sc.load_base(sid)
        channels = sorted(base.frames["channels"]["channel_id"])
        sig, inject = sg.SignificanceConfig(), bi.InjectionConfig(targets=args.targets, bot_counts=tuple(args.bot_counts),
                                                                  bot_shares=tuple(args.bot_shares))
        say = lambda i, n: print(f"  scored {i}/{n}", flush=True)  # noqa: E731
        tables = {"hidden_links": hidden_links(base, channels, sig, progress=say),
                  "attacks": attacks(base, channels, sig, inject, progress=say),
                  "top_picks": top_picks(base, channels, sig)}
        meta = {"version": VERSION, "variants": list(fw.VARIANTS), "injection": asdict(inject),
                "significance": asdict(sig), "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "note": "Candidate variants, tested and not adopted. Hidden links use the full metapath2vec settings; "
                        "attacks use the light ones (only method 2.0 depends on them)."}
        eid = store.experiment_id("var", {"snapshot": sid, "version": VERSION, "injection": asdict(inject),
                                          "significance": asdict(sig), "topic": base.topic.experiment_id})
        out = store.save(sid, KIND, eid, tables, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Variant checks {eid} on {sid} -> {out}")
    print(tables["hidden_links"].round(3).to_string(index=False))
    a = tables["attacks"]
    print(a[a["attack"] != "naive"].pivot_table(index=["method", "filtered"], columns=["attack", "bots"],
                                                 values="rank_after").round(1).to_string())
    print(tables["top_picks"].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
