"""Rebuild every Component 3 paper table from the stored experiment runs, so no number is copied by hand.

    python -m research.component_3.reproduce                       # tables for the paper's snapshot
    python -m research.component_3.reproduce --commands            # the commands that recreate each run
    python -m research.component_3.reproduce --figures             # tables plus the paper figures (PNG, PDF)

Every run listed in PAPER_RUNS is loaded from data/processed/component_3/<snapshot>/<kind>/<id>/, its table
checksums are verified against run.json, and the tables are written as Markdown and CSV to
research/component_3/results/<snapshot>/ (git-ignored: generated files). ``tables.md`` holds all of them with
each run's id and provenance, ready to copy into the thesis or the paper.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.preprocessing import hetero_graph as hg

SNAPSHOT = "rs-20261210T171708Z"
# kind -> (experiment id, command that recreates it). Change an id here when a run is redone.
PAPER_RUNS = {
    "significance": ("sig-af14b18ed6df", "evaluation.significance"),
    "significance_filtered": ("sig-39b6a82f888c", "evaluation.significance --filtered"),
    "link_prediction": ("links-f821b64c5404", "evaluation.link_prediction"),
    "bot_injection": ("bots-e5968de8b783", "evaluation.bot_injection --targets 8 --bot-counts 5 20 100 --bot-shares"),
    "forward_links": ("fwd-45d426f91fc0", "evaluation.forward_links"),
    "variant_checks": ("var-41ca0bd02811", "evaluation.variant_checks --targets 8 --bot-counts 5 20 100 --bot-shares"),
    "pair_growth": ("pair-fd136e7b19cf", "evaluation.pair_growth"),
    "sensitivity_checks": ("sens-9e475b9c5eaf", "evaluation.sensitivity_checks"),
}
# The main evaluation stores its tables differently (evaluation_run_metadata.json, no checksums).
EVALUATION = ("eval-1ee779e6cae7", "evaluation.evaluate --skip-temporal --methods audience_bridge_score "
                                   "ppr_diffusion topic_similarity shared_commenters louvain")
FOLDER = {"significance_filtered": "significance"}
NAMES = {"audience_bridge_score": "Bridge score 2.1", "audience_bridge_score_2_0": "Bridge score 2.0",
         "audience_bridge_score_tuned": "Bridge score 2.1, tuned", "ppr_diffusion": "PPR",
         "ppr_unweighted": "PPR, unweighted", "metapath2vec_similarity": "metapath2vec",
         "topic_similarity": "Topic similarity", "louvain": "Louvain", "shared_commenters": "Shared commenters",
         "jaccard": "Jaccard", "popularity": "Popularity (channel size)", "recent_activity": "Recent activity",
         "bridge_k20": "Bridge, k = 20", "bridge_ppr_only": "Bridge, PPR only",
         "bridge_topic_quarter": "Bridge, 3/4 PPR + 1/4 topic", "bridge_size_corrected": "Bridge, size-corrected"}


class ReproduceError(RuntimeError):
    pass


def load_run(snapshot: str, kind: str, eid: str) -> tuple[dict[str, pd.DataFrame], dict]:
    directory = store.experiment_dir(snapshot, FOLDER.get(kind, kind), eid)
    if not (directory / store.RUN_FILE).is_file():
        raise ReproduceError(f"{kind}: run {eid} not found at {directory}")
    tables, meta = store.load(directory)
    for name, df in tables.items():
        if store.digest(df) != meta["table_sha256"][name]:
            raise ReproduceError(f"{kind}/{eid}: table {name} does not match its checksum in run.json")
    return tables, meta


def channel_names(snapshot: str) -> dict[str, str]:
    path = hg.graph_dir(snapshot).parent / "channel_dataset.parquet"
    if not path.is_file():
        return {}
    d = pd.read_parquet(path, columns=["channel_id", "channel_name"])
    return dict(zip(d["channel_id"], d["channel_name"]))


def _methods(df: pd.DataFrame, column: str = "method") -> pd.DataFrame:
    return df.assign(**{column: df[column].map(lambda m: NAMES.get(m, m))})


def _ranking(summary: pd.DataFrame, diff: str = "bridge_minus_method_mrr") -> pd.DataFrame:
    cols = [c for c in ("method", "queries", "mrr", "hit@1", "hit@3", "auc", diff, "ci_low", "ci_high")
            if c in summary.columns]
    return _methods(summary[cols].sort_values("mrr", ascending=False))


def build(snapshot: str = SNAPSHOT, runs: dict = PAPER_RUNS) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    """Paper table name -> table, and kind -> run.json of the run it came from."""
    loaded = {kind: load_run(snapshot, kind, eid) for kind, (eid, _) in runs.items()}
    names = channel_names(snapshot)
    label = lambda s: s.map(lambda c: names.get(c, c))
    out = {}

    if "significance" in loaded:
        sig = loaded["significance"][0]["pair_significance"]
        top = sig[sig["significant"]].sort_values("z_score", ascending=False)
        out["significant_pairs"] = top.assign(pair=label(top["channel_a"]) + " – " + label(top["channel_b"]))[
            ["pair", "shared_commenters", "expected_shared", "z_score", "q_value"]]
        largest = sig.sort_values("shared_commenters", ascending=False).head(1)
        out["largest_overlap"] = largest.assign(pair=label(largest["channel_a"]) + " – " + label(largest["channel_b"]))[
            ["pair", "shared_commenters", "expected_shared", "z_score", "q_value", "significant"]]
    if "significance_filtered" in loaded and "significance" in loaded:
        a = loaded["significance"][0]["pair_significance"]
        b = loaded["significance_filtered"][0]["pair_significance"]
        key = lambda d: set(zip(d.loc[d["significant"], "channel_a"], d.loc[d["significant"], "channel_b"]))
        out["significance_stability"] = pd.DataFrame([{
            "significant_unfiltered": len(key(a)), "significant_filtered": len(key(b)),
            "same_pairs": key(a) == key(b)}])
    if "link_prediction" in loaded:
        out["hidden_links"] = _ranking(loaded["link_prediction"][0]["link_prediction_summary"])
    if "forward_links" in loaded:
        t = loaded["forward_links"][0]
        out["forward_all"] = _ranking(t["forward_summary"])
        out["forward_without_two_largest"] = _ranking(t["forward_summary_s1"])
    if "bot_injection" in loaded:
        r = loaded["bot_injection"][0]["injection_results"]
        g = r.groupby(["method", "attack", "bots", "filtered"]).agg(
            mean_rank=("rank_after", "mean"), pairs_top_1=("became_top_1", "sum"), pairs=("became_top_1", "size"),
            bots_removed=("bots_removed_share", "mean")).reset_index()
        out["fake_accounts"] = g[g["method"] == "audience_bridge_score"].drop(columns="method")
        pivot = r[r["filtered"]].pivot_table(index="method", columns=["attack", "bots"], values="rank_after", aggfunc="mean")
        pivot.columns = [f"{a} {b}" for a, b in pivot.columns]
        out["fake_accounts_by_method"] = _methods(pivot.reset_index())
    if "variant_checks" in loaded:
        t = loaded["variant_checks"][0]
        out["variants_hidden_links"] = _ranking(t["hidden_links"], "minus_bridge_mrr")
        a = t["attacks"][t["attacks"]["filtered"]]
        pivot = a.pivot_table(index="method", columns=["attack", "bots"], values="rank_after", aggfunc="mean")
        pivot.columns = [f"{x} {y}" for x, y in pivot.columns]
        out["variants_fake_accounts"] = _methods(pivot.reset_index())
        out["variants_top_picks"] = _methods(t["top_picks"])
    if "pair_growth" in loaded:
        t = loaded["pair_growth"][0]
        out["pair_growth_predictors"] = t["predictors"]
        out["pair_growth_hypotheses"] = t["hypotheses"]
    if "sensitivity_checks" in loaded:
        t = loaded["sensitivity_checks"][0]
        out["sensitivity_filter"] = t["filter_sensitivity"]
        out["sensitivity_score"] = t["score_sensitivity"]
    sparse = hg.graph_dir(snapshot).parent / "evaluation" / EVALUATION[0] / "sparse_robustness_results.parquet"
    if runs is PAPER_RUNS and sparse.is_file():
        d = pd.read_parquet(sparse)
        d = d[d["metric"] == "spearman"]
        out["sparse_data_spearman"] = _methods(d.pivot_table(index="method", columns="retain_fraction", values="value",
                                                             aggfunc="mean").reset_index())
    return out, {k: m for k, (_, m) in loaded.items()}


def _markdown(df: pd.DataFrame) -> str:
    shown = df.copy()
    for c in shown.columns:
        if pd.api.types.is_float_dtype(shown[c]):
            shown[c] = shown[c].map(lambda v: "" if pd.isna(v) else f"{v:.3f}")
    head = "| " + " | ".join(map(str, shown.columns)) + " |"
    rule = "|" + "---|" * len(shown.columns)
    rows = ["| " + " | ".join(map(str, r)) + " |" for r in shown.itertuples(index=False)]
    return "\n".join([head, rule, *rows])


def write(tables: dict[str, pd.DataFrame], metas: dict[str, dict], snapshot: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = [f"# Component 3 paper tables ({snapshot})", "",
             "Generated by `python -m research.component_3.reproduce`. Do not edit by hand.", "", "## Runs", "",
             "| Kind | Run | Git commit | Uncommitted changes |", "|---|---|---|---|"]
    for kind, m in metas.items():
        p = m.get("provenance") or {}
        commit = (p.get("git_commit") or "")[:10] or "not recorded"
        parts.append(f"| {kind} | `{m['experiment_id']}` | {commit} | "
                     f"{p.get('uncommitted_changes', 'not recorded')} |")
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
        parts += ["", f"## {name}", "", _markdown(df)]
    path = out_dir / "tables.md"
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="reproduce", description="Rebuild the Component 3 paper tables.")
    ap.add_argument("--snapshot", default=SNAPSHOT)
    ap.add_argument("--commands", action="store_true", help="print the commands that recreate each run")
    ap.add_argument("--figures", action="store_true", help="also draw the paper figures (PNG and PDF)")
    args = ap.parse_args(argv)
    if args.commands:
        for kind, (eid, cmd) in {**PAPER_RUNS, "evaluation": EVALUATION}.items():
            print(f"# {kind} -> {eid}\npython -m research.component_3.{cmd} --snapshot {args.snapshot}")
        return 0
    try:
        tables, metas = build(args.snapshot)
    except ReproduceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    out = write(tables, metas, args.snapshot, Path(__file__).resolve().parent / "results" / args.snapshot)
    print(f"{len(tables)} tables from {len(metas)} runs (checksums verified) -> {out}")
    if args.figures:
        from research.component_3 import figures

        files = figures.draw_all(tables, out.parent / "figures")
        print(f"{len(files) // 2} figures (PNG and PDF) -> {out.parent / 'figures'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
