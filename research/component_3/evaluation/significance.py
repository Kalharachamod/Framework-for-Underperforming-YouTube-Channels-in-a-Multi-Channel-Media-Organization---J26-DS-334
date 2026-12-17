"""Is a channel pair's shared audience larger than chance? Degree-preserving null model.

    python -m research.component_3.evaluation.significance                 # latest snapshot
    python -m research.component_3.evaluation.significance --filtered      # after the manipulation filter

Statistic: the number of public commenters two channels share. Null model: random commenter-channel
participation matrices in which every commenter keeps their number of channels and every channel keeps its
number of commenters, sampled with the Curveball algorithm (Strona et al. 2014). So a pair is significant
when it shares more commenters than the two channels' sizes and the commenters' activity explain.

Per unordered pair (the statistic is symmetric):
  z_score  = (observed - null mean) / null standard deviation
  p_value  = (1 + #{null >= observed}) / (samples + 1)             one-sided Monte Carlo p-value
  q_value  = Benjamini-Hochberg adjusted p-value over all tested pairs

Every null matrix has the same total overlap as the data (it depends only on commenter degrees), so the test
is about which pairs are over-represented, not about whether the organisation shares an audience at all.
This annotates bridges; it does not change the Audience Bridge Score.
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import robustness as rb
from shared.utils import snapshots

KIND = "significance"
VERSION = "1.0"
COLUMNS = ["channel_a", "channel_b", "commenters_a", "commenters_b", "shared_commenters", "expected_shared",
           "null_std", "z_score", "p_value", "q_value", "significant"]


@dataclass(frozen=True)
class SignificanceConfig:
    samples: int = 999          # smallest possible p = 1 / (samples + 1); 100 samples could not survive correction
    burn_in_sweeps: int = 20    # one sweep = one trade per channel pair
    sweeps_between_samples: int = 1
    fdr: float = 0.05
    seed: int = 42

    def __post_init__(self):
        if self.samples < 1 or self.burn_in_sweeps < 0 or self.sweeps_between_samples < 1:
            raise ValueError("samples and sweeps_between_samples must be positive, burn_in_sweeps non-negative")
        if not 0 < self.fdr < 1:
            raise ValueError("fdr must be in (0, 1)")


def participation(comments: pd.DataFrame, channels: list[str]) -> np.ndarray:
    """Boolean commenter x channel matrix (one column per channel, in the given order)."""
    df = comments[["author_channel_id", "channel_id"]].dropna().drop_duplicates()
    who = {a: i for i, a in enumerate(sorted(df["author_channel_id"].unique()))}
    col = {c: j for j, c in enumerate(channels)}
    m = np.zeros((len(who), len(channels)), dtype=bool)
    m[df["author_channel_id"].map(who).to_numpy(), df["channel_id"].map(col).to_numpy()] = True
    return m


def shared_counts(m: np.ndarray) -> np.ndarray:
    x = m.astype(np.float32)
    return np.rint(x.T @ x).astype(np.int64)


def sweep(m: np.ndarray, pairs: np.ndarray, rng: np.random.Generator) -> None:
    """One Curveball trade per channel pair, in random order, in place: the commenters on exactly one of the
    two channels are reassigned at random, keeping both channels' sizes and every commenter's degree."""
    for i, j in pairs[rng.permutation(len(pairs))]:
        a, b = m[:, i], m[:, j]
        exclusive = np.flatnonzero(a ^ b)
        n_a = int(a[exclusive].sum())
        if n_a == 0 or n_a == len(exclusive):
            continue
        to_a = np.zeros(len(exclusive), dtype=bool)
        to_a[rng.choice(len(exclusive), size=n_a, replace=False)] = True
        m[exclusive, i], m[exclusive, j] = to_a, ~to_a


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    order = np.argsort(p, kind="stable")
    scaled = p[order] * len(p) / np.arange(1, len(p) + 1)
    q = np.empty(len(p))
    q[order] = np.minimum(np.minimum.accumulate(scaled[::-1])[::-1], 1.0)
    return q


def test_pairs(comments: pd.DataFrame, channels: list[str],
               config: SignificanceConfig = SignificanceConfig()) -> pd.DataFrame:
    """Every unordered pair of channels that have at least one commenter."""
    active = sorted(set(channels) & set(comments.dropna(subset=["author_channel_id"])["channel_id"]))
    if len(active) < 2:
        return pd.DataFrame(columns=COLUMNS)
    m = participation(comments[comments["channel_id"].isin(active)], active)
    sizes, degrees = m.sum(axis=0), m.sum(axis=1)
    ia, ib = np.triu_indices(len(active), k=1)
    pairs = np.column_stack([ia, ib])
    observed = shared_counts(m)[ia, ib]

    rng = np.random.default_rng(config.seed)
    null = m.copy()
    for _ in range(config.burn_in_sweeps):
        sweep(null, pairs, rng)
    total, squares, at_least = np.zeros(len(pairs)), np.zeros(len(pairs)), np.zeros(len(pairs), dtype=np.int64)
    for _ in range(config.samples):
        for _ in range(config.sweeps_between_samples):
            sweep(null, pairs, rng)
        x = shared_counts(null)[ia, ib]
        total += x
        squares += x.astype(float) ** 2
        at_least += x >= observed
    if not (np.array_equal(null.sum(axis=0), sizes) and np.array_equal(null.sum(axis=1), degrees)):
        raise RuntimeError("the null model did not preserve the degrees")

    mean = total / config.samples
    std = np.sqrt(np.maximum(squares / config.samples - mean**2, 0.0))
    z = np.divide(observed - mean, std, out=np.full(len(pairs), np.nan), where=std > 0)
    p = (1 + at_least) / (config.samples + 1)
    q = benjamini_hochberg(p)
    out = pd.DataFrame({
        "channel_a": [active[i] for i in ia], "channel_b": [active[j] for j in ib],
        "commenters_a": sizes[ia], "commenters_b": sizes[ib], "shared_commenters": observed,
        "expected_shared": mean, "null_std": std, "z_score": z, "p_value": p, "q_value": q,
        "significant": q <= config.fdr})
    return out[COLUMNS].sort_values(["q_value", "z_score", "channel_a", "channel_b"],
                                    ascending=[True, False, True, True], kind="stable").reset_index(drop=True)


test_pairs.__test__ = False  # a statistical test, not a pytest test


def run(snapshot_id: str, config: SignificanceConfig = SignificanceConfig(), *, filtered: bool = False):
    """(table, metadata, experiment_id) for a stored snapshot; nothing is saved."""
    frames = rb.read_frames(snapshot_id)
    comments, filter_meta = frames["comments"], None
    if filtered:
        from research.component_3.preprocessing import manipulation_filter as mf

        comments, filter_meta = mf.clean(comments)
    table = test_pairs(comments, sorted(frames["channels"]["channel_id"]), config)
    manifest = snapshots.get_research_snapshot(snapshot_id).manifest
    eid = store.experiment_id("sig", {"comments": manifest["datasets"]["comments"]["sha256"], "version": VERSION,
                                      "config": asdict(config),
                                      "filter": filter_meta["config"] if filter_meta else None})
    with_overlap = table["shared_commenters"] > 0
    meta = {
        "method": "degree-preserving null model (Curveball), one-sided, Benjamini-Hochberg", "version": VERSION,
        "config": asdict(config), "filtered": filtered, "filter": filter_meta,
        "pairs_tested": int(len(table)), "pairs_with_shared_commenters": int(with_overlap.sum()),
        "significant_pairs": int(table["significant"].sum()),
        "significant_without_correction": int((table["p_value"] <= config.fdr).sum()),
        "pairs_below_expectation": int((with_overlap & (table["shared_commenters"] < table["expected_shared"])).sum()),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Significant = more shared public commenters than channel sizes and commenter activity explain. "
                "Not evidence of audience migration or causality.",
    }
    return table, meta, eid


def main(argv: list[str] | None = None) -> int:
    import argparse

    d = SignificanceConfig()
    ap = argparse.ArgumentParser(prog="significance", description="Shared-audience significance test (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--samples", type=int, default=d.samples)
    ap.add_argument("--seed", type=int, default=d.seed)
    ap.add_argument("--filtered", action="store_true", help="apply the manipulation filter first")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        table, meta, eid = run(sid, SignificanceConfig(samples=args.samples, seed=args.seed), filtered=args.filtered)
        out = store.save(sid, KIND, eid, {"pair_significance": table}, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Significance {eid} on {sid} -> {out}")
    print(f"  pairs tested {meta['pairs_tested']} | sharing commenters {meta['pairs_with_shared_commenters']} | "
          f"significant (q <= {d.fdr}) {meta['significant_pairs']} | p <= {d.fdr} uncorrected "
          f"{meta['significant_without_correction']} | below expectation {meta['pairs_below_expectation']}")
    for r in table.head(10).itertuples():
        print(f"  {r.channel_a} - {r.channel_b}: shared {r.shared_commenters} vs expected {r.expected_shared:.1f}, "
              f"z {r.z_score:.1f}, q {r.q_value:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
