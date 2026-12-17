"""Component 3 trust experiments for the dashboard: significance of shared audiences, the manipulation
filter, bot injection and hidden-link prediction.

Read-only. Values come from the stored runs (docs/architecture/trust_experiments.md); only averages over
the two attacked pairs and id-to-name lookups happen here. An experiment that was not run for the snapshot
is reported as ``missing``. No commenter identifier is stored in these runs or returned.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from backend.database.component_3_artifacts import Component3Store, SnapshotRef
from backend.services.component_3.service import Component3Service, _clean, _ts, _v

RUN_FILE = "run.json"
EMBEDDING_KEYS = ("walks_per_node", "walk_length", "epochs", "dimensions", "window", "negative")
NOTE = ("Significance, robustness and hidden-link results describe public co-commenting. They do not show "
        "audience migration, causality or growth.")


class TrustService:
    def __init__(self, base: Component3Service):
        self.base = base
        self.store: Component3Store = base.store

    def trust(self, snapshot_id: str | None) -> dict[str, Any]:
        snap = self.base._snapshot(snapshot_id)
        channels = self.base._channels(snap)
        names = {str(i): _v(n) for i, n in zip(channels["channel_id"], channels["channel_name"])}
        sig_runs = self.store.runs(snap.snapshot_id, "significance", "sig", RUN_FILE)
        bots = self._latest(snap, "bot_injection", "bots")
        out = {"snapshot_id": snap.snapshot_id,
               "significance": self._significance(sig_runs, names),
               "manipulation_filter": self._filter(sig_runs, bots),
               "bot_injection": self._bots(snap, bots, names),
               "link_prediction": self._links(snap),
               "note": NOTE}
        _clean(out)
        return out

    def _latest(self, snap: SnapshotRef, kind: str, prefix: str) -> dict[str, Any] | None:
        runs = self.store.runs(snap.snapshot_id, kind, prefix, RUN_FILE)
        return runs[-1] if runs else None

    def _table(self, run: dict[str, Any], name: str, order_by: str = "") -> pd.DataFrame:
        return self.store.query(run["_dir"] / f"{name}.parquet", order_by=order_by)

    def _embedding_settings(self, snap: SnapshotRef, run: dict[str, Any]) -> str:
        """``full`` when the run used the metapath2vec settings of the snapshot's stored embedding, ``reduced``
        when it used others, ``unknown`` when there is nothing to compare with."""
        stored = self.store.runs(snap.snapshot_id, "embeddings", "m2v", "experiment.json")
        used, reference = run.get("metapath2vec") or {}, (stored[-1].get("config") or {}) if stored else {}
        if not used or not reference:
            return "unknown"
        return "full" if all(used.get(k) == reference.get(k) for k in EMBEDDING_KEYS) else "reduced"

    def _significance(self, runs: list[dict[str, Any]], names: dict[str, Any]) -> dict[str, Any]:
        if not runs:
            return {"status": "missing"}
        plain = [r for r in runs if not r.get("filtered")]
        cleaned = [r for r in runs if r.get("filtered")]
        run = plain[-1] if plain else cleaned[-1]
        t = self._table(run, "pair_significance", "z_score DESC NULLS LAST, channel_a, channel_b")

        def pairs(df: pd.DataFrame) -> set[frozenset[str]]:
            return {frozenset((str(a), str(b))) for a, b, s in zip(df["channel_a"], df["channel_b"], df["significant"])
                    if bool(s)}

        after = None
        if plain and cleaned:
            same = pairs(self._table(cleaned[-1], "pair_significance"))
            after = {"experiment_id": cleaned[-1].get("experiment_id"), "significant_pairs": len(same),
                     "same_pairs": same == pairs(t)}
        cfg = run.get("config") or {}
        items = [{"channel_a": str(r.channel_a), "channel_a_name": names.get(str(r.channel_a)),
                  "channel_b": str(r.channel_b), "channel_b_name": names.get(str(r.channel_b)),
                  "shared_commenters": _v(r.shared_commenters), "expected_shared": _v(r.expected_shared),
                  "z_score": _v(r.z_score), "p_value": _v(r.p_value), "q_value": _v(r.q_value),
                  "significant": bool(r.significant)} for r in t.itertuples()]
        return {"status": "available", "experiment_id": run.get("experiment_id"), "created_at": _ts(run.get("created_at")),
                "filtered": bool(run.get("filtered")), "samples": cfg.get("samples"), "fdr": cfg.get("fdr"),
                "pairs_tested": run.get("pairs_tested"), "pairs_sharing": run.get("pairs_with_shared_commenters"),
                "significant_pairs": run.get("significant_pairs"),
                "significant_without_correction": run.get("significant_without_correction"),
                "after_filter": after, "items": items}

    @staticmethod
    def _filter(sig_runs: list[dict[str, Any]], bots: dict[str, Any] | None) -> dict[str, Any]:
        """Effect of the filter on the collected comments, as recorded by a run that used it."""
        recorded = [r.get("filter") for r in sig_runs if r.get("filtered")] + [(bots or {}).get("filter_on_real_data")]
        meta = next((m for m in reversed(recorded) if isinstance(m, dict) and "comments_before" in m), None)
        if meta is None:
            return {"status": "missing"}
        return {"status": "available", **{k: meta.get(k) for k in ("comments_before", "comments_removed",
                                                                  "commenters_before", "commenters_removed")},
                "comments_per_rule": {str(k): int(v) for k, v in (meta.get("comments_per_rule") or {}).items()}}

    def _bots(self, snap: SnapshotRef, run: dict[str, Any] | None, names: dict[str, Any]) -> dict[str, Any]:
        if run is None:
            return {"status": "missing"}
        t = self._table(run, "injection_results")
        mean = t.groupby(["method", "attack", "bots", "filtered"], sort=True).agg(
            rank_before=("rank_before", "mean"), rank_after=("rank_after", "mean"), score_after=("score_after", "mean"),
            rank_correlation=("spearman", "mean"), accounts_stopped=("bots_removed_share", "mean"),
            best_rank=("rank_after", "min")).reset_index()
        return {"status": "available", "experiment_id": run.get("experiment_id"), "created_at": _ts(run.get("created_at")),
                "embedding_settings": self._embedding_settings(snap, run),
                "destinations": int(snap.row_counts.get("channels", len(names))) - 1,
                "targets": [{"source_channel_id": a, "source_name": names.get(a), "destination_channel_id": b,
                             "destination_name": names.get(b)} for a, b in run.get("targets", [])],
                "items": [{k: _v(v) for k, v in row.items()} for row in mean.to_dict("records")]}

    def _links(self, snap: SnapshotRef) -> dict[str, Any]:
        """The newest run with the bridge score's own embedding settings; a quick run only if there is no other."""
        runs = [(self._embedding_settings(snap, r), r) for r in
                self.store.runs(snap.snapshot_id, "link_prediction", "links", RUN_FILE)]
        if not runs:
            return {"status": "missing"}
        settings, run = next((x for x in reversed(runs) if x[0] == "full"), runs[-1])
        t = self._table(run, "link_prediction_summary", "mrr DESC, method")
        rename = {"method": "method", "queries": "queries", "mrr": "mrr", "auc": "auc", "hit@1": "hit_at_1",
                  "hit@3": "hit_at_3", "ndcg@5": "ndcg_at_5", "bridge_minus_method_mrr": "bridge_minus_method",
                  "ci_low": "ci_low", "ci_high": "ci_high"}
        return {"status": "available", "experiment_id": run.get("experiment_id"), "created_at": _ts(run.get("created_at")),
                "embedding_settings": settings, "hidden_links": run.get("hidden_links"),
                "tuned": {k: _v(v) for k, v in (run.get("tuned") or {}).items()},
                "items": [{new: _v(row.get(old)) for old, new in rename.items()} for row in t.to_dict("records")]}
