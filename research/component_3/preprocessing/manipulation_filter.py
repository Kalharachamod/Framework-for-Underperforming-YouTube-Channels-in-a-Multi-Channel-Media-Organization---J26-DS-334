"""Manipulation filter: flag comments that look automated or coordinated before the graph is built.

    python -m research.component_3.preprocessing.manipulation_filter          # report on the latest snapshot

Rules (each comment gets every rule that matches):
  link_spam         a link outside YouTube, or a WhatsApp / Telegram contact
  repeated_text     the same account repeats the same text; the first occurrence is kept
  burst             three or more comments by one account, each within 10 s of the previous; the first is kept
  coordinated_text  near-identical text (character n-gram cosine >= 0.90) from three or more accounts within 24 h
  synchronised      three or more accounts linked by commenting within 60 s of each other on videos of two or
                    more channels; every comment of those accounts is flagged
  same_videos       three or more accounts active on two or more channels that comment on nearly the same set of
                    videos (TF-IDF cosine >= 0.90, so rarely shared videos count more), at any time and with any
                    text; every comment of those accounts is flagged

The filter is opt-in: stored snapshots and the frozen scoring method are unchanged. It reads only the stored
public comments, uses no identity beyond the pseudonym, and a flag is a pattern match, not proof of a bot.

Text is normalised by Unicode category (letters, combining marks, digits), because Python's ``\\w`` drops
Sinhala and Tamil vowel signs and would make different words look equal. Character n-grams are used instead
of sentence embeddings: multilingual E5 gives unrelated short texts cosines near 0.8-0.9, so a 0.90 cut-off
there would remove genuine comments.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.csgraph import connected_components

RULES = ("link_spam", "repeated_text", "burst", "coordinated_text", "synchronised", "same_videos")
_LINK = re.compile(r"(?:https?://|www\.)(?P<host>[^\s/?#]+)|\b(?:wa\.me|t\.me|chat\.whatsapp\.com)/\S+", re.IGNORECASE)
_YOUTUBE = re.compile(r"(?:^|\.)(?:youtube\.com|youtu\.be)$", re.IGNORECASE)


@dataclass(frozen=True)
class FilterConfig:
    repeat_min_letters: int = 10          # shorter texts ("wow", emoji) repeat naturally
    burst_seconds: float = 10.0
    burst_min_comments: int = 3
    similarity: float = 0.90
    similar_min_letters: int = 20
    similar_min_accounts: int = 3
    similar_window_hours: float = 24.0
    sync_seconds: float = 60.0
    sync_min_channels: int = 2
    sync_min_accounts: int = 3
    video_similarity: float = 0.90
    video_min_accounts: int = 3


def normalise(text: str | None) -> str:
    """Case-folded letters, combining marks and digits; everything else becomes a single space."""
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t).split())


def has_spam_link(text: str | None) -> bool:
    for m in _LINK.finditer(text or ""):
        host = m.group("host")
        if host is None or not _YOUTUBE.search(host.split(":")[0]):
            return True
    return False


def _groups(a: np.ndarray, b: np.ndarray, n: int) -> np.ndarray:
    """Connected-component label of each of n items linked by the edges a-b."""
    graph = sparse.coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n))
    return connected_components(graph, directed=False)[1]


def _burst(df: pd.DataFrame, cfg: FilterConfig) -> pd.Series:
    d = df.sort_values(["author_channel_id", "published_at", "comment_id"], kind="stable")
    gap = d.groupby("author_channel_id")["published_at"].diff().dt.total_seconds()
    follows = gap < cfg.burst_seconds
    run = (~follows).cumsum()
    size = run.groupby(run).transform("size")
    return (follows & (size >= cfg.burst_min_comments)).reindex(df.index)


def _coordinated_text(df: pd.DataFrame, norm: pd.Series, cfg: FilterConfig) -> pd.Series:
    flag = pd.Series(False, index=df.index)
    d = df[norm.str.replace(" ", "").str.len() >= cfg.similar_min_letters].sort_values(["published_at", "comment_id"])
    if d["author_channel_id"].nunique() < cfg.similar_min_accounts:
        return flag
    from sklearn.feature_extraction.text import TfidfVectorizer

    x = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), dtype=np.float32).fit_transform(norm[d.index])
    t = d["published_at"].astype("datetime64[us, UTC]").astype("int64").to_numpy() / 3.6e9  # hours
    author = pd.factorize(d["author_channel_id"])[0]
    left, right = [], []
    for start in range(0, len(d), 500):
        stop = min(start + 500, len(d))
        end = int(np.searchsorted(t, t[stop - 1] + cfg.similar_window_hours, side="right"))
        sim = (x[start:stop] @ x[start:end].T).tocoo()
        i, j = sim.row + start, sim.col + start
        keep = (sim.data >= cfg.similarity) & (i < j) & (author[i] != author[j]) & (t[j] - t[i] <= cfg.similar_window_hours)
        left.append(i[keep])
        right.append(j[keep])
    a, b = np.concatenate(left), np.concatenate(right)
    if not len(a):
        return flag
    group = pd.Series(_groups(a, b, len(d)), index=d.index)
    accounts = pd.Series(author, index=d.index).groupby(group).transform("nunique")
    flag[accounts.index[accounts >= cfg.similar_min_accounts]] = True
    return flag


def _synchronised(df: pd.DataFrame, cfg: FilterConfig) -> pd.Series:
    d = df.sort_values(["video_id", "published_at", "comment_id"], kind="stable")
    codes, _ = pd.factorize(d["author_channel_id"])
    video = pd.factorize(d["video_id"])[0]
    channel = pd.factorize(d["channel_id"])[0]
    t = d["published_at"].astype("datetime64[us, UTC]").astype("int64").to_numpy() / 1e6
    found = []
    for step in range(1, len(d)):          # compare each comment with the step-th later one on the same video
        near = np.flatnonzero((video[step:] == video[:-step]) & (t[step:] - t[:-step] <= cfg.sync_seconds))
        if not len(near):
            break
        i, j = codes[near], codes[near + step]
        differ = i != j
        found.append(np.column_stack([np.minimum(i, j), np.maximum(i, j), channel[near]])[differ])
    flag = pd.Series(False, index=df.index)
    if not found:
        return flag
    links = pd.DataFrame(np.concatenate(found), columns=["a", "b", "channel"]).drop_duplicates()
    strong = links.groupby(["a", "b"]).size()
    strong = strong[strong >= cfg.sync_min_channels].reset_index()
    if strong.empty:
        return flag
    group = _groups(strong["a"].to_numpy(), strong["b"].to_numpy(), int(codes.max()) + 1)
    size = np.bincount(group)
    flag[d.index] = size[group[codes]] >= cfg.sync_min_accounts
    return flag


def _same_videos(df: pd.DataFrame, cfg: FilterConfig) -> pd.Series:
    """Only accounts on two or more channels are compared: no other account can create a bridge."""
    flag = pd.Series(False, index=df.index)
    d = df[df.groupby("author_channel_id")["channel_id"].transform("nunique") > 1]
    account, names = pd.factorize(d["author_channel_id"])
    if len(names) < cfg.video_min_accounts:
        return flag
    from sklearn.feature_extraction.text import TfidfTransformer

    pairs = np.unique(np.column_stack([account, pd.factorize(d["video_id"])[0]]), axis=0)    # each video once
    x = TfidfTransformer().fit_transform(sparse.csr_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1]))))
    sim = (x @ x.T).tocoo()
    keep = (sim.data >= cfg.video_similarity) & (sim.row < sim.col)
    group = _groups(sim.row[keep], sim.col[keep], len(names))
    flag[d.index] = np.bincount(group)[group[account]] >= cfg.video_min_accounts
    return flag


def flag_comments(comments: pd.DataFrame, config: FilterConfig = FilterConfig()) -> pd.DataFrame:
    """One boolean column per rule plus ``flagged``, aligned with ``comments``. Comments without a commenter
    id are never flagged by the account rules (they add no graph evidence anyway)."""
    df = comments.reset_index(drop=True)
    known = df[df["author_channel_id"].notna()]
    norm = df["comment_text"].map(normalise)
    out = pd.DataFrame(False, index=df.index, columns=list(RULES))
    out["link_spam"] = df["comment_text"].map(has_spam_link).astype(bool)
    if len(known):
        ordered = known.assign(_n=norm[known.index]).sort_values(["published_at", "comment_id"], kind="stable")
        long = ordered["_n"].str.replace(" ", "").str.len() >= config.repeat_min_letters
        out.loc[ordered.index, "repeated_text"] = ordered.duplicated(["author_channel_id", "_n"]) & long
        out.loc[known.index, "burst"] = _burst(known, config)
        out.loc[known.index, "coordinated_text"] = _coordinated_text(known, norm[known.index], config)
        out.loc[known.index, "synchronised"] = _synchronised(known, config)
        out.loc[known.index, "same_videos"] = _same_videos(known, config)
    out["flagged"] = out[list(RULES)].any(axis=1)
    out.index = comments.index
    return out


def clean(comments: pd.DataFrame, config: FilterConfig = FilterConfig()) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Comments without the flagged ones. A kept reply whose parent was removed becomes a top-level comment:
    the reply itself is still genuine evidence."""
    flags = flag_comments(comments, config)
    kept = comments[~flags["flagged"]].reset_index(drop=True)
    orphan = kept["parent_comment_id"].notna() & ~kept["parent_comment_id"].isin(set(kept["comment_id"]))
    kept["parent_comment_id"] = kept["parent_comment_id"].mask(orphan)
    before, after = comments["author_channel_id"].nunique(), kept["author_channel_id"].nunique()
    return kept, {
        "config": asdict(config), "comments_before": int(len(comments)), "comments_removed": int(flags["flagged"].sum()),
        "commenters_before": int(before), "commenters_removed": int(before - after),
        "comments_per_rule": {r: int(flags[r].sum()) for r in RULES}, "replies_detached": int(orphan.sum())}


def main(argv: list[str] | None = None) -> int:
    import argparse

    from research.component_3.evaluation import robustness as rb
    from shared.utils import snapshots

    ap = argparse.ArgumentParser(prog="manipulation_filter", description="Report the manipulation filter's effect.")
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        comments = rb.read_frames(sid)["comments"]
    except (ValueError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    kept, m = clean(comments)
    links = lambda c: int((c.groupby("author_channel_id")["channel_id"].nunique() > 1).sum())  # noqa: E731
    print(f"Manipulation filter on {sid} (report only, nothing is stored)")
    print(f"  comments {m['comments_before']} -> {len(kept)} (removed {m['comments_removed']}, "
          f"{m['comments_removed'] / max(m['comments_before'], 1):.2%})")
    print(f"  commenters removed entirely {m['commenters_removed']} of {m['commenters_before']}")
    print(f"  cross-channel commenters {links(comments)} -> {links(kept)}")
    for rule, n in m["comments_per_rule"].items():
        print(f"  {rule}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
