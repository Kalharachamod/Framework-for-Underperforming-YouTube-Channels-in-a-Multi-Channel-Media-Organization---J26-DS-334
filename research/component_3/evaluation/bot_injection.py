"""Bot-injection test: how far can fake commenters move a bridge, and does the manipulation filter help?

    python -m research.component_3.evaluation.bot_injection --jobs 4

Fake accounts are added to a copy of the snapshot's comments, each commenting on both channels of a target
pair that shares no real commenter. Every scenario is scored with and without the manipulation filter and
compared with the unattacked reference that uses the same filter setting.

Attacks:
  single_account  one account posts 250 comments on each channel (tests the ln(1 + n) dampening)
  naive           many accounts, template text, seconds apart on one video per channel
  stealthy        many accounts, varied text built from real comments, random times over 30 days and several
                  videos. Made to evade the filter's rules, so it shows what the filter cannot do.

Injected data exists only in a temporary directory.
"""

from __future__ import annotations

import hashlib
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import metrics as mt
from research.component_3.evaluation import scenario as sc
from research.component_3.preprocessing import graph_features as gf
from research.component_3.preprocessing import manipulation_filter as mf
from shared.utils import snapshots

KIND = "bot_injection"
VERSION = "1.1"   # 1.1: bridge score 2.1; method 2.0 is kept as a comparison
ATTACKS = ("single_account", "naive", "stealthy")
COLUMNS = ["attack", "bots", "target_source", "target_destination", "filtered", "method", "score_before",
           "score_after", "rank_before", "rank_after", "became_top_1", "spearman", "kendall", "bots_removed_share"]


@dataclass(frozen=True)
class InjectionConfig:
    bot_counts: tuple[int, ...] = (5, 20, 100)
    bot_shares: tuple[float, ...] = (0.05,)     # of all commenters in the snapshot
    targets: int = 2
    min_commenters: int = 20                    # both target channels must have a real audience
    single_account_comments: int = 250          # per channel
    stealth_days: int = 30
    stealth_videos: int = 5                     # per channel
    seed: int = 42


def bot_ids(n: int, label: str) -> list[str]:
    return ["anon_" + hashlib.sha256(f"injected:{label}:{i}".encode()).hexdigest() for i in range(n)]


def choose_targets(comments: pd.DataFrame, config: InjectionConfig) -> list[tuple[str, str]]:
    """Ordered channel pairs without any shared commenter, drawn at random (seeded)."""
    known = comments.dropna(subset=["author_channel_id"])
    people = {c: set(a) for c, a in known.groupby("channel_id")["author_channel_id"]}
    big = sorted(c for c, s in people.items() if len(s) >= config.min_commenters)
    free = [(a, b) for a in big for b in big if a != b and not people[a] & people[b]]
    if not free:
        raise ValueError("no channel pair without shared commenters is available as an attack target")
    rng = np.random.default_rng(config.seed)
    return [free[i] for i in rng.permutation(len(free))[:config.targets]]


def inject(comments: pd.DataFrame, target: tuple[str, str], attack: str, bots: int, as_of: pd.Timestamp,
           config: InjectionConfig = InjectionConfig()) -> tuple[pd.DataFrame, set[str]]:
    """(comments + fake comments, fake commenter ids). Real comments are unchanged."""
    if attack not in ATTACKS:
        raise ValueError(f"attack must be one of {ATTACKS}")
    if bots < 1 or (attack == "single_account" and bots != 1):
        raise ValueError("bots must be positive, and 1 for the single_account attack")
    label = f"{attack}:{bots}:{target[0]}:{target[1]}"
    rng = np.random.default_rng([config.seed, *hashlib.sha256(label.encode()).digest()[:8]])
    ids = bot_ids(bots, label)
    real = comments[comments["comment_text"].map(mf.normalise).str.len() >= 20]["comment_text"].to_numpy() \
        if attack != "naive" else np.array([])

    def text(i: int) -> str:
        if attack == "naive":
            return f"Best channel ever, everyone please subscribe and watch now {i}"
        if not len(real):
            return f"comment {rng.integers(10**9)} {rng.integers(10**9)}"
        a, b = (str(real[k]).split() for k in rng.integers(len(real), size=2))
        return " ".join(a[: max(1, len(a) // 2)] + b[len(b) // 2:])

    rows = []
    for c, channel in enumerate(target):
        own = comments[comments["channel_id"] == channel]
        videos = own.groupby("video_id")["published_at"].max().sort_values(ascending=False).index[:config.stealth_videos]
        per_bot = config.single_account_comments if attack == "single_account" else 1
        for i in range(bots * per_bot):
            if attack == "naive":
                video, when = videos[0], as_of - pd.Timedelta(days=1 + c) + pd.Timedelta(seconds=2 * i)
            else:
                video = videos[int(rng.integers(len(videos)))]
                when = as_of - pd.Timedelta(seconds=int(rng.integers(1, config.stealth_days * 86400)))
            rows.append({"comment_id": f"injected-{c}-{i}", "video_id": video, "channel_id": channel,
                         "author_channel_id": ids[i % bots], "comment_text": text(i), "published_at": when,
                         "like_count": 0, "collected_at": as_of, "parent_comment_id": None, "edited_at": None})
    fake = pd.DataFrame(rows).reindex(columns=comments.columns)
    for col, dtype in comments.dtypes.items():
        fake[col] = pd.to_datetime(fake[col], utc=True).astype(dtype) if "datetime" in str(dtype) else fake[col].astype(dtype)
    return pd.concat([comments, fake], ignore_index=True), set(ids)


def compare(reference: pd.DataFrame, attacked: pd.DataFrame, target: tuple[str, str]) -> list[dict]:
    """Per method: the target pair's score and rank before / after, and the per-source rank correlation of all
    pairs with the reference. Tied destinations share their average rank."""
    s, d = (f"channel:{c}" for c in target)
    out = []
    for m in sc.METHODS:
        ranks, scores = [], []
        for t in (reference, attacked):
            x = t[t["source_channel_id"] == s].set_index("destination_channel_id")[m]
            ranks.append(float(x.rank(ascending=False, method="average")[d]))
            scores.append(float(x[d]))
        corr = {}
        for kind in ("spearman", "kendall"):
            values = []
            for src, g in reference.groupby("source_channel_id"):
                h = attacked[attacked["source_channel_id"] == src]
                values.append(mt.rank_correlation(dict(zip(g["destination_channel_id"], g[m])),
                                                  dict(zip(h["destination_channel_id"], h[m])), kind)[0])
            defined = [v for v in values if v is not None]
            corr[kind] = float(np.mean(defined)) if defined else np.nan
        out.append({"method": m, "score_before": scores[0], "score_after": scores[1], "rank_before": ranks[0],
                    "rank_after": ranks[1], "became_top_1": ranks[1] == 1.0 and ranks[0] > 1.0, **corr})
    return out


def run(base: sc.Base, config: InjectionConfig = InjectionConfig(), *, m2v_config=sc.LIGHT_M2V, jobs: int = 1,
        progress=None) -> tuple[pd.DataFrame, dict]:
    comments = base.frames["comments"]
    as_of = pd.Timestamp(gf._snapshot_time(snapshots.get_research_snapshot(base.snapshot_id)))
    counts = sorted({*config.bot_counts, *(max(1, round(s * comments["author_channel_id"].nunique()))
                                           for s in config.bot_shares)})
    targets = choose_targets(comments, config)
    reference_filtered, filter_meta = mf.clean(comments)
    plan, variants = [], [comments, reference_filtered]
    for target in targets:
        for attack, n in [("single_account", 1)] + [(a, n) for a in ("naive", "stealthy") for n in counts]:
            attacked, ids = inject(comments, target, attack, n, as_of, config)
            cleaned, _ = mf.clean(attacked)
            for filtered, v in ((False, attacked), (True, cleaned)):
                linked = v[v["author_channel_id"].isin(ids)].groupby("author_channel_id")["channel_id"].nunique()
                plan.append((attack, n, target, filtered, 1 - float((linked > 1).sum()) / n))
                variants.append(v)
    tables = sc.score_many(base, variants, m2v_config=m2v_config, jobs=jobs, progress=progress)
    rows = []
    for (attack, n, target, filtered, removed), table in zip(plan, tables[2:]):
        for r in compare(tables[int(filtered)], table, target):
            rows.append({"attack": attack, "bots": n, "target_source": target[0], "target_destination": target[1],
                         "filtered": filtered, "bots_removed_share": removed, **r})
    meta = {"version": VERSION, "config": asdict(config), "metapath2vec": m2v_config.to_dict(), "bot_counts": counts,
            "targets": [list(t) for t in targets], "filter_on_real_data": filter_meta,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "bots_removed_share": "share of bots that no longer link the two channels",
            "note": "Synthetic attacks on a temporary copy; target pairs share no real commenter."}
    return pd.DataFrame(rows, columns=COLUMNS), meta


def summarise(results: pd.DataFrame, method: str = "audience_bridge_score") -> pd.DataFrame:
    r = results[results["method"] == method]
    return r.groupby(["attack", "bots", "filtered"]).agg(
        rank_before=("rank_before", "mean"), rank_after=("rank_after", "mean"), score_after=("score_after", "mean"),
        top_1=("became_top_1", "mean"), spearman=("spearman", "mean"), kendall=("kendall", "mean"),
        bots_removed=("bots_removed_share", "mean")).reset_index()


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="bot_injection", description="Bot-injection robustness test (Component 3).")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--targets", type=int, default=InjectionConfig.targets)
    ap.add_argument("--bot-counts", type=int, nargs="+", default=list(InjectionConfig.bot_counts))
    ap.add_argument("--bot-shares", type=float, nargs="*", default=list(InjectionConfig.bot_shares),
                    help="bot numbers as shares of all commenters; give none to skip")
    ap.add_argument("--jobs", type=int, default=1, help="parallel processes")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        config = InjectionConfig(targets=args.targets, bot_counts=tuple(args.bot_counts),
                                 bot_shares=tuple(args.bot_shares))
        base = sc.load_base(sid)
        results, meta = run(base, config, jobs=args.jobs,
                            progress=lambda i, n: print(f"  scored {i}/{n}", flush=True))
        eid = store.experiment_id("bots", {"snapshot": sid, "topic": base.topic.experiment_id, "version": VERSION,
                                           "config": asdict(config), "m2v": sc.LIGHT_M2V.to_dict(),
                                           "filter": asdict(mf.FilterConfig())})
        out = store.save(sid, KIND, eid, {"injection_results": results}, meta)
    except (ValueError, FileExistsError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Bot injection {eid} on {sid} -> {out}")
    print(summarise(results).round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
