"""One snapshot of the peer channels' recent videos, for the peer comparison.

What it reads:
    config/cohorts/component_1_peers.json: the peer channel ids.
    The YouTube API key from text_backfill.KEY_PATH, at run time, only when not --dry-run. The key
    handling, the X-Goog-Api-Key header, the retries and the quota stop are text_backfill.py's
    (read_key, fetch_json): the key is never in a URL and is never printed, logged or written.

What it calls, per channel (each call costs 1 quota unit; retries count too):
    channels.list        part=snippet,contentDetails,statistics: title, uploads playlist, subscribers
    playlistItems.list   the uploads playlist, 50 per page, newest first; paging stops after a page
                         whose videos are all older than the window, or at MAX_PAGES
    videos.list          up to 50 ids per call: snippet (title, description, tags, publishedAt,
                         categoryId), contentDetails (duration), statistics (views, likes, comments)
    Kept: videos published 2026-10-01 to 2026-12-24 (Asia/Colombo days), by videos.list publishedAt.

What it writes (git-ignored: research/*/results/* in the root .gitignore and
research/component_1/.gitignore):
    results/peer_snapshot/peers_2026-12-31.parquet, one row per kept video, and next to it
    peers_2026-12-31.manifest.json (window, per-channel counts, quota, hashes; no video text).
    Written once and never overwritten. On any error nothing is written.

What it prints, per channel: channel title, subscriber count, videos kept, quota units. Never a video
title, description or tag, and never the key.

Usage (from the repository root):
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/peer_snapshot.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/peer_snapshot.py
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_spec = importlib.util.spec_from_file_location("c1_text_backfill_for_peers", Path(__file__).with_name("text_backfill.py"))
tb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tb)
freeze = tb.freeze

BackfillError, QuotaError, Usage = tb.BackfillError, tb.QuotaError, tb.Usage

CONFIG_PATH = freeze.ROOT / "config/cohorts/component_1_peers.json"
OUT_DIR = freeze.RESULTS / "peer_snapshot"
OUT_NAME = "peers_2026-12-31.parquet"
MANIFEST_NAME = "peers_2026-12-31.manifest.json"

COLOMBO = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 10, 1, tzinfo=COLOMBO)  # first day kept
END = datetime(2026, 12, 25, tzinfo=COLOMBO)   # first day not kept: 24 Dec is the last

API = "https://www.googleapis.com/youtube/v3/"
CHANNEL_PART = "snippet,contentDetails,statistics"
CHANNEL_FIELDS = ("items(id,snippet(title),contentDetails(relatedPlaylists(uploads)),"
                  "statistics(subscriberCount,hiddenSubscriberCount))")
PLAYLIST_FIELDS = "nextPageToken,items(contentDetails(videoId,videoPublishedAt))"
VIDEO_PART = "snippet,contentDetails,statistics"
VIDEO_FIELDS = ("items(id,snippet(title,description,tags,publishedAt,categoryId),contentDetails(duration),"
                "statistics(viewCount,likeCount,commentCount))")
PAGE_SIZE = 50
MAX_PAGES = 200  # 10,000 uploads per channel at most
AGENT = "c1-peer-snapshot"

_CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_\-]{22}$")
_PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_\-]{2,64}$")
_DURATION = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
_TS = pa.timestamp("us", tz="UTC")

OUT_SCHEMA = pa.schema([
    pa.field("channel_id", pa.string(), nullable=False),
    pa.field("channel_title", pa.string()),
    pa.field("subscriber_count", pa.int64()),
    pa.field("video_id", pa.string(), nullable=False),
    pa.field("published_at", _TS, nullable=False),
    pa.field("title", pa.string()),
    pa.field("description", pa.string()),
    pa.field("tags", pa.list_(pa.string())),
    pa.field("category_id", pa.string()),
    pa.field("duration_seconds", pa.int64()),
    pa.field("view_count", pa.int64()),
    pa.field("like_count", pa.int64()),
    pa.field("comment_count", pa.int64()),
    pa.field("fetched_at", _TS, nullable=False),
])


def load_peers(path: Path = CONFIG_PATH) -> list[str]:
    """The peer channel ids of the config, in its order, checked."""
    try:
        ids = json.loads(Path(path).read_text(encoding="utf-8"))["channel_ids"]
    except (OSError, ValueError, KeyError, TypeError):
        raise BackfillError(f"{Path(path).name} could not be read as a peer list") from None
    if not ids or not all(isinstance(c, str) and _CHANNEL_ID.match(c) for c in ids) or len(set(ids)) != len(ids):
        raise BackfillError(f"{Path(path).name} must list unique channel ids (UC + 22 characters)")
    return list(ids)


def check_output(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    parquet, manifest = Path(out_dir) / OUT_NAME, Path(out_dir) / MANIFEST_NAME
    for path in (parquet, manifest):
        if path.exists():
            raise BackfillError(f"{path.name} already exists; it is never overwritten")
    return parquet, manifest


def url(method: str, **params: str) -> str:
    return f"{API}{method}?{urlencode(params)}"


def _time(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise BackfillError("a response holds an unreadable time")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        raise BackfillError("a response holds an unreadable time") from None


def _count(value: Any) -> int | None:
    return int(value) if isinstance(value, str) and value.isdigit() else None


def duration_seconds(value: Any) -> int | None:
    match = _DURATION.match(value) if isinstance(value, str) else None
    if not match or value in ("P", "PT"):
        return None
    days, hours, minutes, seconds = (int(g or 0) for g in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def in_window(published: datetime) -> bool:
    return START <= published < END


def channel_info(channel_id: str, get: Callable[[str], dict]) -> dict[str, Any]:
    payload = get(url("channels", part=CHANNEL_PART, id=channel_id, fields=CHANNEL_FIELDS))
    items = payload.get("items") or []
    if len(items) != 1 or not isinstance(items[0], dict) or items[0].get("id") != channel_id:
        raise BackfillError(f"channel {channel_id} was not returned")
    item = items[0]
    uploads = (item.get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads")
    if not isinstance(uploads, str) or not _PLAYLIST_ID.match(uploads):
        raise BackfillError(f"channel {channel_id} has no uploads playlist")
    stats = item.get("statistics") or {}
    title = (item.get("snippet") or {}).get("title")
    return {"title": title if isinstance(title, str) else None, "uploads": uploads,
            "subscribers": None if stats.get("hiddenSubscriberCount") else _count(stats.get("subscriberCount"))}


def window_ids(uploads: str, get: Callable[[str], dict]) -> tuple[list[str], int]:
    """Video ids of the uploads playlist that may fall in the window, and the pages read."""
    ids: list[str] = []
    token, pages = None, 0
    while pages < MAX_PAGES:
        params = {"part": "contentDetails", "playlistId": uploads, "maxResults": str(PAGE_SIZE), "fields": PLAYLIST_FIELDS}
        if token:
            params["pageToken"] = token
        payload = get(url("playlistItems", **params))
        pages += 1
        items = payload.get("items") or []
        older = 0
        for item in items:
            details = (item or {}).get("contentDetails") or {}
            vid, published = details.get("videoId"), _time(details.get("videoPublishedAt"))
            if not isinstance(vid, str) or not tb._VIDEO_ID.match(vid):
                raise BackfillError("a playlist item has no valid video id")
            if published is not None and published < START:
                older += 1
            elif (published is None or published < END) and vid not in ids:
                ids.append(vid)
        token = payload.get("nextPageToken")
        if not token or (items and older == len(items)):
            break
    return ids, pages


def video_rows(ids: Sequence[str], get: Callable[[str], dict], sleep: Callable[[float], None]) -> tuple[list[dict], int]:
    """The kept videos (published in the window), and the ids the API did not return."""
    rows, missing = [], 0
    for start in range(0, len(ids), tb.BATCH_SIZE):
        if start:
            sleep(tb.PAUSE_SECONDS)
        batch = list(ids[start:start + tb.BATCH_SIZE])
        payload = get(url("videos", part=VIDEO_PART, id=",".join(batch), fields=VIDEO_FIELDS))
        items = payload.get("items") or []
        found = {}
        for item in items:
            vid = item.get("id") if isinstance(item, dict) else None
            if vid not in batch or vid in found:
                raise BackfillError("a response holds an id that was not asked for, or holds it twice")
            found[vid] = item
        missing += len(batch) - len(found)
        for vid in batch:
            item = found.get(vid)
            if item is None:
                continue
            snippet, stats = item.get("snippet") or {}, item.get("statistics") or {}
            published = _time(snippet.get("publishedAt"))
            tags = snippet.get("tags", [])
            if published is None or not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
                raise BackfillError("a response item has an unexpected shape")
            if not in_window(published):
                continue
            text = lambda name: snippet.get(name) if isinstance(snippet.get(name), str) else None
            rows.append({"video_id": vid, "published_at": published, "title": text("title"),
                         "description": text("description"), "tags": tags, "category_id": text("categoryId"),
                         "duration_seconds": duration_seconds((item.get("contentDetails") or {}).get("duration")),
                         "view_count": _count(stats.get("viewCount")), "like_count": _count(stats.get("likeCount")),
                         "comment_count": _count(stats.get("commentCount"))})
    return rows, missing


def snapshot(peers: Sequence[str], key: str, *, send: tb.Send, sleep: Callable[[float], None],
             clock: Callable[[], datetime], usage: Usage, report: Callable[[str], None] = print
             ) -> tuple[pa.Table, list[dict[str, Any]]]:
    """All channels; the table and one summary per channel (no video text)."""
    get = lambda u: tb.fetch_json(u, key, send=send, sleep=sleep, usage=usage, agent=AGENT)
    rows: dict[str, list[Any]] = {name: [] for name in OUT_SCHEMA.names}
    channels = []
    for number, channel_id in enumerate(peers):
        if number:
            sleep(tb.PAUSE_SECONDS)
        before = usage.quota
        info = channel_info(channel_id, get)
        ids, pages = window_ids(info["uploads"], get)
        kept, missing = video_rows(ids, get, sleep)
        fetched_at = clock().astimezone(timezone.utc)
        for row in kept:
            row |= {"channel_id": channel_id, "channel_title": info["title"], "subscriber_count": info["subscribers"],
                    "fetched_at": fetched_at}
            for name in OUT_SCHEMA.names:
                rows[name].append(row[name])
        summary = {"channel_id": channel_id, "channel_title": info["title"], "subscriber_count": info["subscribers"],
                   "playlist_pages": pages, "candidates": len(ids), "missing": missing, "videos_kept": len(kept),
                   "quota_units": usage.quota - before}
        channels.append(summary)
        subscribers = "hidden" if info["subscribers"] is None else f"{info['subscribers']:,}"
        report(f"{info['title']}: subscribers {subscribers}, videos kept {len(kept)}, quota {summary['quota_units']} units")
    table = pa.table({name: pa.array(rows[name], type=OUT_SCHEMA.field(name).type) for name in OUT_SCHEMA.names},
                     schema=OUT_SCHEMA)
    return table, channels


def write_output(table: pa.Table, channels: list[dict[str, Any]], usage: Usage, config: Path, parquet: Path,
                 manifest_path: Path, *, started: datetime, finished: datetime) -> dict[str, Any]:
    """Parquet, then a manifest with counts and hashes (no video text); each moved into place, never overwritten."""
    parquet.parent.mkdir(parents=True, exist_ok=True)
    tmp = parquet.with_name(f".{parquet.name}.partial")
    tmp.unlink(missing_ok=True)
    pq.write_table(table, tmp)
    tmp.rename(parquet)  # fails if the file appeared meanwhile
    manifest = {
        "note": "public YouTube data of peer channels for the peer comparison; local only, never commit",
        "config": {"path": config.name, "sha256": freeze.file_sha256(config)},
        "window": {"first_day": "2026-10-01", "last_day": "2026-12-24", "timezone": "Asia/Colombo",
                   "start_utc": START.astimezone(timezone.utc).isoformat(), "end_utc": END.astimezone(timezone.utc).isoformat()},
        "api": {"channels": {"part": CHANNEL_PART, "fields": CHANNEL_FIELDS},
                "playlistItems": {"part": "contentDetails", "fields": PLAYLIST_FIELDS, "max_pages": MAX_PAGES},
                "videos": {"part": VIDEO_PART, "fields": VIDEO_FIELDS, "batch_size": tb.BATCH_SIZE}},
        "fetch_started_at_utc": started.astimezone(timezone.utc).isoformat(),
        "fetch_finished_at_utc": finished.astimezone(timezone.utc).isoformat(),
        "channels": channels,
        "videos": table.num_rows,
        "requests": usage.requests,
        "quota_units": usage.quota,
        "columns": [{"name": f.name, "type": str(f.type)} for f in OUT_SCHEMA],
        "files": {"parquet": parquet.name, "parquet_sha256": freeze.file_sha256(parquet), "parquet_bytes": parquet.stat().st_size},
        "content_sha256": freeze.content_sha256(table),
        "git_commit": freeze.git_commit(),
        "versions": {"python": platform.python_version(), "pyarrow": pa.__version__, "pandas": pd.__version__},
    }
    tmp = manifest_path.with_name(f".{manifest_path.name}.partial")
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(manifest_path)
    return manifest


def main(argv: Sequence[str] | None = None, *, config_path: Path | None = None, out_dir: Path | None = None,
         key_path: Path | None = None, send: tb.Send | None = None, sleep: Callable[[float], None] | None = None,
         clock: Callable[[], datetime] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Snapshot the peer channels' videos of 1 Oct to 24 Dec 2026.")
    parser.add_argument("--dry-run", action="store_true", help="show the plan; no key is read and nothing is sent")
    args = parser.parse_args(argv)
    send, sleep = send or tb.urllib_send, sleep or time.sleep
    clock = clock or (lambda: datetime.now(timezone.utc))
    config = Path(config_path) if config_path is not None else CONFIG_PATH
    usage = Usage()
    try:
        peers = load_peers(config)
        parquet, manifest_path = check_output(Path(out_dir) if out_dir is not None else OUT_DIR)
        print(f"peer channels: {len(peers)}; videos published 2026-10-01 to 2026-12-24 (Asia/Colombo)")
        if args.dry_run:
            print(f"dry run: per channel 1 channels.list call, 1 or more playlistItems.list pages of {PAGE_SIZE} and "
                  f"1 videos.list call per {tb.BATCH_SIZE} videos; 1 quota unit each, at least {3 * len(peers)} units")
            print("dry run: no key read, nothing sent, nothing written")
            return 0
        key = tb.read_key(Path(key_path) if key_path is not None else tb.KEY_PATH)
        started = clock()
        table, channels = snapshot(peers, key, send=send, sleep=sleep, clock=clock, usage=usage)
        write_output(table, channels, usage, config, parquet, manifest_path, started=started, finished=clock())
    except QuotaError as exc:
        print(f"peer snapshot stopped: {exc}; nothing written", file=sys.stderr)
        print(f"quota used: {usage.quota} units ({usage.requests} requests)", file=sys.stderr)
        return 3
    except BackfillError as exc:
        print(f"peer snapshot refused: {exc}; nothing written", file=sys.stderr)
        if usage.requests:
            print(f"quota used: {usage.quota} units ({usage.requests} requests)", file=sys.stderr)
        return 2
    print(f"videos kept: {table.num_rows}; quota used: {usage.quota} units ({usage.requests} requests)")
    print(f"written: {parquet.parent.name}/{parquet.name} and {parquet.parent.name}/{manifest_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
