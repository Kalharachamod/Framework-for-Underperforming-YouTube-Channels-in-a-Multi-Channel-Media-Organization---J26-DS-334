"""Resumable, read-only collection of one channel's videos and comments for Component 2.

Writes the same record format as the earlier expansion run (videos.jsonl, comments.jsonl,
done_videos.txt, run_manifest.json) so build_expanded_corpus-style code can read it.
Author identifiers are pseudonymised before anything is written.

    python -m research.component_2.feasibility_experiment.collect_channel \
        --channel-id UCCK3OZi788Ok44K97WAhLKQ --channel-name "Ada Derana" --stage videos
    python -m ... --stage comments --max-units 3000

Videos are listed newest-first from the uploads playlist back to --since (about 1 unit per 50
videos). Comments are collected from a seeded random sample of videos that have at least
--min-comments comments, up to --thread-cap threads each, until --max-units is spent. Run it
again to continue: finished videos are skipped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from shared.data_collection import youtube_api_client as yc
from shared.data_collection.env import load_dotenv
from shared.utils import privacy

REPO_ROOT = Path(__file__).resolve().parents[3]
SEED = 20261119


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def collect_videos(client: yc.YouTubeClient, channel_id: str, channel_name: str, since: str, out: Path) -> int:
    playlist = "UU" + channel_id[2:]  # a channel's uploads playlist
    existing = {v["video_id"] for v in _read_jsonl(out / "videos.jsonl")}
    ids: list[str] = []
    token = None
    while True:
        page = client.playlist_items_list(playlist_id=playlist, part="contentDetails", max_results=50, page_token=token)
        stop = False
        for item in page.items:
            details = item.get("contentDetails") or {}
            published = details.get("videoPublishedAt") or ""
            if published and published[:10] < since:
                stop = True
                continue
            vid = details.get("videoId")
            if vid and vid not in existing:
                ids.append(vid)
        token = page.next_page_token
        if stop or not token:
            break
    written = 0
    with (out / "videos.jsonl").open("a", encoding="utf-8") as handle:
        for start in range(0, len(ids), 50):
            for item in client.videos_list(part="snippet,contentDetails,statistics", id=ids[start:start + 50]).items:
                snippet, stats = item.get("snippet") or {}, item.get("statistics") or {}
                record = {
                    "video_id": item["id"], "channel_id": channel_id, "channel_name": channel_name,
                    "title": snippet.get("title", ""), "description": snippet.get("description", ""),
                    "tags": snippet.get("tags", []), "category_id": snippet.get("categoryId"),
                    "published_at": snippet.get("publishedAt"),
                    "duration": (item.get("contentDetails") or {}).get("duration"),
                    "view_count": int(stats.get("viewCount", 0)), "like_count": int(stats.get("likeCount", 0)),
                    "comment_count": int(stats.get("commentCount", 0)), "collected_at": _now(),
                }
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                written += 1
    return written


def _comment_record(raw: dict, video: dict, parent_id: str | None, salt: bytes) -> dict | None:
    snippet = raw.get("snippet") or {}
    cid = raw.get("id")
    if not cid or not yc.is_valid_id(cid):
        return None
    author = (snippet.get("authorChannelId") or {}).get("value") or ""
    return {
        "comment_id": cid, "video_id": video["video_id"], "channel_id": video["channel_id"],
        "channel_name": video["channel_name"], "text": snippet.get("textDisplay", ""),
        "published_at": snippet.get("publishedAt"), "updated_at": snippet.get("updatedAt"),
        "like_count": int(snippet.get("likeCount", 0)), "parent_id": parent_id,
        "is_reply": parent_id is not None, "total_reply_count": 0,
        "author_hash": privacy.pseudonymize_id(author, salt) if author else "",
        "collected_at": _now(),
    }


def collect_comments(client: yc.YouTubeClient, out: Path, min_comments: int, thread_cap: int, max_units: int) -> dict:
    salt = privacy.get_salt()
    videos = [v for v in _read_jsonl(out / "videos.jsonl") if v["comment_count"] >= min_comments]
    videos.sort(key=lambda v: hashlib.sha256(f"{SEED}:{v['video_id']}".encode()).hexdigest())
    done_path = out / "done_videos.txt"
    done = set(done_path.read_text().split()) if done_path.exists() else set()
    stats = {"videos": 0, "comments": 0, "stopped": ""}
    with (out / "comments.jsonl").open("a", encoding="utf-8") as sink, done_path.open("a") as done_sink:
        for video in videos:
            if video["video_id"] in done:
                continue
            if client.quota_used >= max_units:
                stats["stopped"] = "unit budget reached"
                break
            token, threads = None, 0
            try:
                while threads < thread_cap:
                    page = client.comment_threads_list(
                        part="snippet,replies", video_id=video["video_id"],
                        max_results=min(100, thread_cap - threads), page_token=token, order="time", text_format="plainText")
                    for thread in page.items:
                        top = (thread.get("snippet") or {}).get("topLevelComment") or {}
                        parent = _comment_record(top, video, None, salt)
                        if parent is None:
                            continue
                        parent["total_reply_count"] = (thread.get("snippet") or {}).get("totalReplyCount", 0)
                        rows = [parent] + [
                            r for r in (_comment_record(c, video, parent["comment_id"], salt)
                                        for c in (thread.get("replies") or {}).get("comments", [])) if r
                        ]
                        for row in rows:
                            sink.write(json.dumps(row, ensure_ascii=False) + "\n")
                        stats["comments"] += len(rows)
                        threads += 1
                    token = page.next_page_token
                    if not token:
                        break
            except yc.QuotaExceededError:
                stats["stopped"] = "YouTube daily quota exceeded"
                break
            except (yc.ForbiddenError, yc.NotFoundError, yc.BadRequestError):
                pass  # comments disabled, video unavailable or an API processing failure: skip the video
            sink.flush()
            done_sink.write(video["video_id"] + "\n")
            done_sink.flush()
            stats["videos"] += 1
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--channel-id", required=True)
    parser.add_argument("--channel-name", required=True)
    parser.add_argument("--since", default="2025-04-01")
    parser.add_argument("--stage", choices=["videos", "comments"], required=True)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--min-comments", type=int, default=20)
    parser.add_argument("--thread-cap", type=int, default=300)
    parser.add_argument("--max-units", type=int, default=3000, help="stop comment collection after about this many API units")
    args = parser.parse_args()

    load_dotenv(REPO_ROOT / ".env")
    slug = args.channel_name.lower().replace(" ", "_")
    out = args.out_dir or REPO_ROOT / "data" / "raw" / "component_2" / f"{slug}_20261119"
    out.mkdir(parents=True, exist_ok=True)
    client = yc.YouTubeClient()
    if args.stage == "videos":
        result: dict = {"videos_added": collect_videos(client, args.channel_id, args.channel_name, args.since, out)}
    else:
        result = collect_comments(client, out, args.min_comments, args.thread_cap, args.max_units)
    result.update(units_used=client.quota_used, out_dir=str(out))
    manifest = out / "run_manifest.json"
    runs = json.loads(manifest.read_text()) if manifest.exists() else []
    runs.append({"stage": args.stage, "finished_at": _now(), "since": args.since, "thread_cap": args.thread_cap,
                 "replies": "embedded commentThreads replies only (max 5 per thread)", **result})
    manifest.write_text(json.dumps(runs, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
