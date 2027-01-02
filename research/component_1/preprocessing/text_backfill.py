"""Fetch the title, description and tags of the frozen videos, once.

The nightly collector (supabase/functions/c1-collect/) asks YouTube for the title only and
overwrites it on every refresh; it never asks for the description or tags. This script
fills that gap, for text features later, in three modes that never mix:

    (default)     the 7,220 Derana videos of the training freeze
    --holdout     the Capital Maharaja videos of the holdout export
    --fresh-week  the Derana videos of the fresh-week export published 14 to 20 Dec 2026 (Asia/Colombo)
                  on the 10 channels with a saved model (docs/component_1_fresh_week_plan.md, "Text")

What it reads:
    Default: research/component_1/results/freeze_2026-12-13/ through freeze.verify_freeze (file
    hash, schema, content hash). It refuses anything that is not the training freeze of the
    Derana organization, so the holdout export is never read in this mode.
    --holdout: research/component_1/results/evaluation_2026-12-13/ through
    evaluation_freeze.verify_export (holdout flag, view, file hash, schema, content hash,
    cutoff). The organizations must be exactly {capital_maharaja}. Only video ids and publish
    times are taken; no label, score or result is computed, and nothing under
    results/modeling/ (holdout predictions included) is read.
    --fresh-week: research/component_1/results/fresh_week_2026-12-28/ through
    fresh_week_freeze.verify_export (fresh-week flag, view, organization, file hash, schema, content
    hash, cutoff). The organizations must be exactly {derana}. A video is selected when the
    publish time and channel of its first observation fall in [14 Dec 2026 00:00, 21 Dec 2026 00:00)
    Asia/Colombo and among the 10 model channels (FRESH_WEEK_CHANNELS). Only video ids, channels,
    observation and publish times are read, so no label, view count or score can affect the selection.
    The YouTube API key from KEY_PATH, at run time, only when not --dry-run. The key is sent
    in the X-Goog-Api-Key header (as the collector does), never in the URL, and is never
    printed, logged or written.

What it calls:
    videos.list, part=snippet, fields=items(id,snippet(title,description,tags,publishedAt)),
    up to 50 ids per call; each call costs 1 quota unit (7,220 videos: 145 calls, 145 units).
    Redirects are refused. Network errors, HTTP 429, 5xx and rate-limit reasons are retried
    with a growing pause (2, 4, 8, 16, 32 s, or the server's Retry-After up to 60 s); a quota
    reason (quotaExceeded, dailyLimitExceeded) stops at once; any other error stops at once.
    Calls are spaced by PAUSE_SECONDS.

What it writes (git-ignored: results/* in the root .gitignore and research/component_1/.gitignore):
    results/text_backfill/derana_text_2026-12-29.parquet (default) or
    results/text_backfill/capital_maharaja_text_2026-12-29.parquet (--holdout) or
    results/text_backfill/derana_fresh_week_text_<FRESH_WEEK_FETCH_DATE>.parquet (--fresh-week; the
    fetch is refused on any other Asia/Colombo date, so the name is the fetch date), with video_id,
    title, description, tags, fetched_at. One row per frozen (or selected) video; a video the API did not
    return (deleted or private) has null title, description and tags. A video with no tags has
    an empty list. Next to it, <same name>.manifest.json: counts, quota, hashes; no text. The
    --fresh-week manifest also records the selection rule.
    Written once and never overwritten. On any error nothing is written.

What it prints: counts only (videos, calls, missing, empty descriptions, quota). Never any
title, description, tag or the key. publishedAt is fetched only to count videos whose
publish time differs from the freeze or export (a check that the right videos came back);
it is not saved.

Usage (from the repository root):
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py --holdout --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py --holdout
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py --fresh-week --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_backfill.py --fresh-week
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import platform
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple, Optional, Sequence
from urllib.parse import urlencode

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_spec = importlib.util.spec_from_file_location("c1_freeze_for_text_backfill", Path(__file__).with_name("freeze.py"))
freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(freeze)
_spec = importlib.util.spec_from_file_location("c1_evaluation_freeze_for_text_backfill",
                                               Path(__file__).with_name("evaluation_freeze.py"))
evaluation_freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaluation_freeze)
_spec = importlib.util.spec_from_file_location("c1_fresh_week_freeze_for_text_backfill",
                                               Path(__file__).with_name("fresh_week_freeze.py"))
fresh_week_freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fresh_week_freeze)

KEY_PATH = Path(r"C:\Users\acer\c1_youtube_key.txt")
FREEZE_DIR = freeze.RESULTS / freeze.FREEZE_NAME
ORGANIZATIONS = {"derana"}
OUT_DIR = freeze.RESULTS / "text_backfill"
OUT_NAME = "derana_text_2026-12-29.parquet"
MANIFEST_NAME = "derana_text_2026-12-29.manifest.json"

HOLDOUT_DIR = freeze.RESULTS / evaluation_freeze.EXPORT_NAME
HOLDOUT_ORGANIZATIONS = {"capital_maharaja"}
HOLDOUT_OUT_NAME = "capital_maharaja_text_2026-12-29.parquet"
HOLDOUT_MANIFEST_NAME = "capital_maharaja_text_2026-12-29.manifest.json"

# --fresh-week (docs/component_1_fresh_week_plan.md, "Text"): fixed before the fetch.
FRESH_DIR = freeze.RESULTS / fresh_week_freeze.EXPORT_NAME
FRESH_ORGANIZATIONS = {"derana"}
FRESH_WEEK_START = datetime(2026, 12, 14, tzinfo=freeze.COLOMBO)  # inclusive
FRESH_WEEK_END = datetime(2026, 12, 21, tzinfo=freeze.COLOMBO)  # exclusive
FRESH_WEEK_CHANNELS = (  # the 10 channels with a saved similarity_weighted model (plan, "Frozen models")
    "UC11bd3xGXwzf_naIePO1n4g", "UCCK3OZi788Ok44K97WAhLKQ", "UCOPPH1_whpThgY6e7r3qg-w", "UCRDDfbYPHX_GUJ4lcQYTc8A",
    "UCV1NPkc2O0YZBtx_rhDkicw", "UCVsi4vIpAcKl825aPQV4IjA", "UCW_rA_jb-_vbZtU4cTpnT5Q", "UCbkMFGQ_RWIf0OiYeOpf6Ng",
    "UCs8gVM6lPhRZk3L_zZmedpw", "UCuOtdpOPjHeoEAT4i44mVOg",
)
FRESH_WEEK_FETCH_DATE = "2027-01-02"  # Asia/Colombo; a fetch on any other date is refused, so the name is true
FRESH_OUT_NAME = f"derana_fresh_week_text_{FRESH_WEEK_FETCH_DATE}.parquet"
FRESH_MANIFEST_NAME = f"derana_fresh_week_text_{FRESH_WEEK_FETCH_DATE}.manifest.json"
FRESH_RULE = ("published_at in [published_from, published_before) and channel_id among the channels, both from "
              "the video's first observation in the fresh-week export; no label, view count or score is used")

API_URL = "https://www.googleapis.com/youtube/v3/videos"
PART = "snippet"
FIELDS = "items(id,snippet(title,description,tags,publishedAt))"
BATCH_SIZE = 50
QUOTA_PER_CALL = 1  # videos.list costs 1 unit per call, whatever the part or fields
TIMEOUT_SECONDS = 30
PAUSE_SECONDS = 0.5
BACKOFF_SECONDS = (2, 4, 8, 16, 32)  # one pause per retry: at most 6 attempts per call
MAX_RETRY_AFTER = 60
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg"}
RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded"}

_KEY = re.compile(r"^[A-Za-z0-9_\-]{20,100}$")
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_\-]{11}$")
_REASON = re.compile(r"^[A-Za-z]{1,40}$")
_TS = pa.timestamp("us", tz="UTC")

OUT_SCHEMA = pa.schema([
    pa.field("video_id", pa.string(), nullable=False),
    pa.field("title", pa.string()),
    pa.field("description", pa.string()),
    pa.field("tags", pa.list_(pa.string())),
    pa.field("fetched_at", _TS, nullable=False),
])

# send(url, headers, timeout) -> (status, headers, body). Raises on network errors.
Send = Callable[[str, Mapping[str, str], float], "tuple[int, Mapping[str, str], bytes]"]


class BackfillError(Exception):
    """The backfill was refused or failed. The message is safe to print: no key and no video text."""


class QuotaError(BackfillError):
    """YouTube reported the daily quota as used up. Stop; do not retry."""


class Usage:
    """Every request sent, retries included: each may cost QUOTA_PER_CALL."""

    def __init__(self) -> None:
        self.requests = 0

    @property
    def quota(self) -> int:
        return self.requests * QUOTA_PER_CALL


class Video(NamedTuple):
    video_id: str
    published_at: Optional[datetime]


class Mode(NamedTuple):
    """What one run reads and writes. The two modes share nothing but the API code."""
    organizations: frozenset
    source_word: str  # "freeze" or "export", in printed counts
    out_name: str
    manifest_name: str
    note: str


DERANA = Mode(frozenset(ORGANIZATIONS), "freeze", OUT_NAME, MANIFEST_NAME,
              "public YouTube video text for Derana training videos; local only, never commit")
HOLDOUT = Mode(frozenset(HOLDOUT_ORGANIZATIONS), "export", HOLDOUT_OUT_NAME, HOLDOUT_MANIFEST_NAME,
               "public YouTube video text for Capital Maharaja holdout videos; holdout data: never for "
               "training or tuning; local only, never commit")
FRESH_WEEK = Mode(frozenset(FRESH_ORGANIZATIONS), "export", FRESH_OUT_NAME, FRESH_MANIFEST_NAME,
                  "public YouTube video text for Derana fresh-week videos; evaluation data: never for training "
                  "or tuning; local only, never commit")


def fresh_week_selection() -> dict[str, Any]:
    """The fixed selection rule of --fresh-week, as recorded in its manifest (without the video count)."""
    return {"rule": FRESH_RULE, "plan": fresh_week_freeze.PLAN,
            "published_from_utc": FRESH_WEEK_START.astimezone(timezone.utc).isoformat(),
            "published_before_utc": FRESH_WEEK_END.astimezone(timezone.utc).isoformat(),
            "channels": sorted(FRESH_WEEK_CHANNELS)}


# Inputs ---------------------------------------------------------------------------------------

def load_videos(freeze_dir: Path = FREEZE_DIR) -> tuple[list[Video], dict[str, Any]]:
    """The training freeze's videos, sorted by id, after the freeze's own hash checks."""
    manifest = freeze.read_manifest(freeze_dir)
    if manifest.get("freeze_id") != freeze.FREEZE_NAME or manifest.get("holdout") is True:
        raise BackfillError(f"not the training freeze {freeze.FREEZE_NAME}")
    if manifest.get("practice") is not False or manifest.get("source", {}).get("view") != freeze.VIEW:
        raise BackfillError("the freeze is practice data or not from the training view")
    if set(manifest.get("organizations", [])) != ORGANIZATIONS:
        raise BackfillError("the freeze manifest lists an organization other than derana")
    try:
        manifest, table = freeze.verify_freeze(freeze_dir)
    except freeze.FreezeError as exc:
        raise BackfillError(str(exc)) from None
    if set(table.column("organization_id").unique().to_pylist()) != ORGANIZATIONS:
        raise BackfillError("the freeze holds an organization other than derana")
    return _videos(table, manifest, "freeze"), manifest


def load_holdout_videos(holdout_dir: Path = HOLDOUT_DIR) -> tuple[list[Video], dict[str, Any]]:
    """The holdout export's videos, sorted by id, after evaluation_freeze.verify_export's checks."""
    if evaluation_freeze.ORGANIZATIONS != HOLDOUT_ORGANIZATIONS:
        raise BackfillError("evaluation_freeze.py no longer names capital_maharaja as the only organization")
    manifest = freeze.read_manifest(holdout_dir)
    if manifest.get("freeze_id") != evaluation_freeze.EXPORT_NAME:
        raise BackfillError(f"not the holdout export {evaluation_freeze.EXPORT_NAME}")
    try:
        manifest, table = evaluation_freeze.verify_export(holdout_dir)
    except evaluation_freeze.FreezeError as exc:
        raise BackfillError(str(exc)) from None
    if (set(manifest.get("organizations", [])) != HOLDOUT_ORGANIZATIONS
            or set(table.column("organization_id").unique().to_pylist()) != HOLDOUT_ORGANIZATIONS):
        raise BackfillError("the holdout export holds an organization other than capital_maharaja")
    return _videos(table, manifest, "export"), manifest


def load_fresh_week_videos(fresh_dir: Path = FRESH_DIR) -> tuple[list[Video], dict[str, Any]]:
    """The selected fresh-week videos, sorted by id, after fresh_week_freeze.verify_export's checks."""
    if fresh_week_freeze.ORGANIZATIONS != FRESH_ORGANIZATIONS:
        raise BackfillError("fresh_week_freeze.py no longer names derana as the only organization")
    manifest = freeze.read_manifest(fresh_dir)
    if manifest.get("freeze_id") != fresh_week_freeze.EXPORT_NAME or Path(fresh_dir).name != fresh_week_freeze.EXPORT_NAME:
        raise BackfillError(f"not the fresh-week export {fresh_week_freeze.EXPORT_NAME}")
    try:
        manifest, table = fresh_week_freeze.verify_export(fresh_dir)
    except fresh_week_freeze.FreezeError as exc:
        raise BackfillError(str(exc)) from None
    if (set(manifest.get("organizations", [])) != FRESH_ORGANIZATIONS
            or set(table.column("organization_id").unique().to_pylist()) != FRESH_ORGANIZATIONS):
        raise BackfillError("the fresh-week export holds an organization other than derana")
    videos = fresh_week_videos(table)
    if not videos:
        raise BackfillError("no video of the fresh-week export is in the fresh week on the model channels")
    return videos, manifest


def fresh_week_videos(table: pa.Table) -> list[Video]:
    """The --fresh-week selection: one Video per id, in id order. Only id, channel, observation and publish
    times are read; the publish time and channel are those of the video's first observation, as in
    labels.videos and features.catalogue."""
    df = table.select(["video_id", "channel_id", "observed_at", "published_at"]).to_pandas()
    first = df.sort_values(["video_id", "observed_at"], kind="stable").drop_duplicates("video_id")
    published = pd.to_datetime(first["published_at"], utc=True)
    chosen = first[(published >= pd.Timestamp(FRESH_WEEK_START)) & (published < pd.Timestamp(FRESH_WEEK_END))
                   & first["channel_id"].isin(FRESH_WEEK_CHANNELS)].sort_values("video_id")
    videos = [Video(str(vid), pd.Timestamp(pub).to_pydatetime()) for vid, pub in
              zip(chosen["video_id"], pd.to_datetime(chosen["published_at"], utc=True))]
    if not all(_VIDEO_ID.match(v.video_id) for v in videos):
        raise BackfillError("a video id in the export is not 11 letters, digits, - or _")
    return videos


def check_fetch_date(now: datetime) -> None:
    """The --fresh-week file name holds the fetch date; a fetch on another Asia/Colombo date is refused."""
    if now.astimezone(freeze.COLOMBO).date().isoformat() != FRESH_WEEK_FETCH_DATE:
        raise BackfillError(f"the fresh-week file is named for a fetch on {FRESH_WEEK_FETCH_DATE} (Asia/Colombo); "
                            "change FRESH_WEEK_FETCH_DATE in text_backfill.py to the fetch date first")


def _videos(table: pa.Table, manifest: Mapping[str, Any], word: str) -> list[Video]:
    """One Video per id, in id order, with the publish time of its latest observation."""
    df = table.select(["video_id", "observed_at", "published_at"]).to_pandas()
    latest = df.sort_values(["video_id", "observed_at"]).groupby("video_id", sort=True).last()
    videos = [Video(str(vid), None if pd.isna(pub) else pub.to_pydatetime())
              for vid, pub in latest["published_at"].items()]
    if len(videos) != manifest["videos"]:
        raise BackfillError(f"{len(videos)} videos but the manifest lists {manifest['videos']}")
    if not all(_VIDEO_ID.match(v.video_id) for v in videos):
        raise BackfillError(f"a video id in the {word} is not 11 letters, digits, - or _")
    return videos


def read_key(path: Path = KEY_PATH) -> str:
    """The key, stripped. Errors never quote the file's content."""
    try:
        key = Path(path).read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError:
        raise BackfillError(f"no key file at {path}") from None
    except (OSError, UnicodeError) as exc:
        raise BackfillError(f"the key file could not be read ({type(exc).__name__})") from None
    if not _KEY.match(key):
        raise BackfillError("the key file must hold one API key on one line (letters, digits, - or _)")
    return key


def check_output(out_dir: Path = OUT_DIR, mode: Mode = DERANA) -> tuple[Path, Path]:
    parquet, manifest = Path(out_dir) / mode.out_name, Path(out_dir) / mode.manifest_name
    for path in (parquet, manifest):
        if path.exists():
            raise BackfillError(f"{path.name} already exists; it is never overwritten")
    return parquet, manifest


def batches(videos: Sequence[Video], size: int = BATCH_SIZE) -> list[list[Video]]:
    return [list(videos[i:i + size]) for i in range(0, len(videos), size)]


def plan(n_videos: int) -> tuple[int, int]:
    calls = math.ceil(n_videos / BATCH_SIZE)
    return calls, calls * QUOTA_PER_CALL


# HTTP -----------------------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a 3xx then comes back as an HTTP error and is not followed


def _read_bounded(response: Any) -> bytes:
    body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise BackfillError("a response was larger than the limit")
    return body


def urllib_send(url: str, headers: Mapping[str, str], timeout: float) -> tuple[int, dict[str, str], bytes]:
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, _read_bounded(response)
    except urllib.error.HTTPError as exc:
        try:
            body = _read_bounded(exc)
        except Exception:
            body = b""
        return exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, body


def request_url(ids: Sequence[str]) -> str:
    return f"{API_URL}?{urlencode({'part': PART, 'id': ','.join(ids), 'fields': FIELDS})}"


def _reasons(body: bytes) -> set[str]:
    try:
        errors = json.loads(body.decode("utf-8")).get("error", {}).get("errors", [])
        return {e["reason"] for e in errors if isinstance(e.get("reason"), str) and _REASON.match(e["reason"])}
    except Exception:
        return set()


def _retry_after(headers: Mapping[str, str]) -> int | None:
    value = {k.lower(): v for k, v in headers.items()}.get("retry-after", "")
    return min(int(value), MAX_RETRY_AFTER) if value.strip().isdigit() else None


def fetch_batch(ids: Sequence[str], key: str, *, send: Send, sleep: Callable[[float], None],
                usage: Usage) -> dict[str, Any]:
    """One videos.list call, retried politely; the decoded JSON body."""
    return fetch_json(request_url(ids), key, send=send, sleep=sleep, usage=usage)


def fetch_json(url: str, key: str, *, send: Send, sleep: Callable[[float], None], usage: Usage,
               agent: str = "c1-text-backfill") -> dict[str, Any]:
    """One GET to the YouTube Data API with the key in the header, retried politely; the decoded JSON body.
    Also used by peer_snapshot.py."""
    headers = {"X-Goog-Api-Key": key, "Accept": "application/json", "User-Agent": agent}
    for attempt in range(len(BACKOFF_SECONDS) + 1):
        usage.requests += 1
        wait: float = BACKOFF_SECONDS[attempt] if attempt < len(BACKOFF_SECONDS) else 0
        try:
            status, response_headers, body = send(url, headers, TIMEOUT_SECONDS)
        except BackfillError:
            raise
        except Exception as exc:  # a network error can quote the request; report the type only
            problem = f"network error ({type(exc).__name__})"
        else:
            reasons = _reasons(body) if status != 200 else set()
            if status == 200:
                try:
                    payload = json.loads(body.decode("utf-8"))
                except (UnicodeError, ValueError):
                    raise BackfillError("a response was not valid JSON") from None
                if not isinstance(payload, dict):
                    raise BackfillError("a response was not a JSON object")
                return payload
            shown = f" ({', '.join(sorted(reasons))})" if reasons else ""
            if reasons & QUOTA_REASONS:
                raise QuotaError(f"YouTube quota exceeded: HTTP {status}{shown}")
            if not (status == 429 or status >= 500 or reasons & RATE_REASONS):
                raise BackfillError(f"request rejected: HTTP {status}{shown}")
            problem = f"HTTP {status}{shown}"
            wait = _retry_after(response_headers) or wait
        if attempt == len(BACKOFF_SECONDS):
            raise BackfillError(f"gave up after {attempt + 1} attempts: {problem}")
        sleep(wait)
    raise AssertionError("unreachable")


def parse_items(payload: Mapping[str, Any], ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    """id -> {title, description, tags, published_at}. Checks the shape; never quotes the text."""
    items = payload.get("items", [])
    if not isinstance(items, list):
        raise BackfillError("a response has no item list")
    wanted, found = set(ids), {}
    for item in items:
        vid = item.get("id") if isinstance(item, dict) else None
        if vid not in wanted or vid in found:
            raise BackfillError("a response holds an id that was not asked for, or holds it twice")
        snippet = item.get("snippet", {})
        title, description = snippet.get("title", ""), snippet.get("description", "")
        tags, published = snippet.get("tags", []), snippet.get("publishedAt")
        if not (isinstance(title, str) and isinstance(description, str) and isinstance(tags, list)
                and all(isinstance(t, str) for t in tags) and (published is None or isinstance(published, str))):
            raise BackfillError("a response item has an unexpected shape")
        found[vid] = {"title": title, "description": description, "tags": tags, "published_at": _parse_time(published)}
    return found


def _parse_time(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        raise BackfillError("a response item has an unreadable publishedAt") from None


# Backfill -------------------------------------------------------------------------------------

def backfill(videos: Sequence[Video], key: str, *, send: Send, sleep: Callable[[float], None],
             clock: Callable[[], datetime], usage: Usage) -> tuple[pa.Table, dict[str, int]]:
    """All calls; the output table (one row per freeze video, in id order) and the counts."""
    rows: dict[str, list[Any]] = {name: [] for name in OUT_SCHEMA.names}
    counts = {"requested": len(videos), "fetched": 0, "missing": 0, "empty_title": 0, "empty_description": 0,
              "no_tags": 0, "published_differs": 0}
    for number, batch in enumerate(batches(videos)):
        if number:
            sleep(PAUSE_SECONDS)
        ids = [v.video_id for v in batch]
        found = parse_items(fetch_batch(ids, key, send=send, sleep=sleep, usage=usage), ids)
        fetched_at = clock().astimezone(timezone.utc)
        for video in batch:
            item = found.get(video.video_id)
            rows["video_id"].append(video.video_id)
            rows["fetched_at"].append(fetched_at)
            if item is None:
                counts["missing"] += 1
                for name in ("title", "description", "tags"):
                    rows[name].append(None)
                continue
            counts["fetched"] += 1
            counts["empty_title"] += not item["title"].strip()
            counts["empty_description"] += not item["description"].strip()
            counts["no_tags"] += not item["tags"]
            if (video.published_at is not None and item["published_at"] is not None
                    and video.published_at.replace(microsecond=0) != item["published_at"].replace(microsecond=0)):
                counts["published_differs"] += 1
            for name in ("title", "description", "tags"):
                rows[name].append(item[name])
    table = pa.table({name: pa.array(rows[name], type=OUT_SCHEMA.field(name).type) for name in OUT_SCHEMA.names},
                     schema=OUT_SCHEMA)
    return table, counts


def write_output(table: pa.Table, counts: Mapping[str, int], usage: Usage, freeze_manifest: Mapping[str, Any],
                 parquet: Path, manifest_path: Path, *, started: datetime, finished: datetime,
                 mode: Mode = DERANA, selection: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Parquet, then a manifest with counts and hashes (no text); each moved into place, never overwritten.
    selection (--fresh-week only) is recorded as given; the other modes' manifests are unchanged."""
    parquet.parent.mkdir(parents=True, exist_ok=True)
    tmp = parquet.with_name(f".{parquet.name}.partial")
    tmp.unlink(missing_ok=True)
    pq.write_table(table, tmp)
    tmp.rename(parquet)  # fails if the file appeared meanwhile
    manifest = {
        "note": mode.note,
        "source": {"freeze_id": freeze_manifest["freeze_id"], "content_sha256": freeze_manifest["content_sha256"],
                   "organizations": sorted(mode.organizations), "videos": freeze_manifest["videos"]},
        **({"selection": dict(selection)} if selection is not None else {}),
        "api":{"method": "videos.list", "part": PART, "fields": FIELDS, "batch_size": BATCH_SIZE},
        "fetch_started_at_utc": started.astimezone(timezone.utc).isoformat(),
        "fetch_finished_at_utc": finished.astimezone(timezone.utc).isoformat(),
        "counts": dict(counts),
        "requests": usage.requests,
        "quota_units": usage.quota,
        "columns": [{"name": f.name, "type": str(f.type)} for f in OUT_SCHEMA],
        "files": {"parquet": parquet.name, "parquet_sha256": freeze.file_sha256(parquet),
                  "parquet_bytes": parquet.stat().st_size},
        "content_sha256": freeze.content_sha256(table),
        "git_commit": freeze.git_commit(),
        "versions": {"python": platform.python_version(), "pyarrow": pa.__version__, "pandas": pd.__version__},
    }
    tmp = manifest_path.with_name(f".{manifest_path.name}.partial")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.rename(manifest_path)
    return manifest


# Command line ---------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None, *, freeze_dir: Path | None = None, holdout_dir: Path | None = None,
         out_dir: Path | None = None, key_path: Path | None = None, send: Send | None = None,
         sleep: Callable[[float], None] | None = None, clock: Callable[[], datetime] | None = None,
         fresh_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch title, description and tags for the frozen videos.")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the number of calls and quota units; no key is read and nothing is sent")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--holdout", action="store_true",
                        help="the Capital Maharaja videos of the holdout export instead of the Derana training freeze")
    source.add_argument("--fresh-week", action="store_true",
                        help="the selected Derana videos of the fresh-week export (docs/component_1_fresh_week_plan.md)")
    args = parser.parse_args(argv)
    send, sleep = send or urllib_send, sleep or time.sleep
    clock = clock or (lambda: datetime.now(timezone.utc))
    mode = HOLDOUT if args.holdout else FRESH_WEEK if args.fresh_week else DERANA
    usage = Usage()
    selection = None
    try:
        if args.holdout:
            videos, freeze_manifest = load_holdout_videos(Path(holdout_dir) if holdout_dir is not None else HOLDOUT_DIR)
        elif args.fresh_week:
            videos, freeze_manifest = load_fresh_week_videos(Path(fresh_dir) if fresh_dir is not None else FRESH_DIR)
            selection = {**fresh_week_selection(), "videos": len(videos)}
        else:
            videos, freeze_manifest = load_videos(Path(freeze_dir) if freeze_dir is not None else FREEZE_DIR)
        parquet, manifest_path = check_output(Path(out_dir) if out_dir is not None else OUT_DIR, mode)
        calls, units = plan(len(videos))
        print(f"videos in {freeze_manifest['freeze_id']} ({', '.join(sorted(mode.organizations))}): {len(videos)}")
        if args.fresh_week:
            print(f"selected: published 14 Dec 2026 00:00 to 21 Dec 2026 00:00 Asia/Colombo on the "
                  f"{len(FRESH_WEEK_CHANNELS)} model channels, of {freeze_manifest['videos']} videos in the export; "
                  f"no label used")
            print(f"output: {mode.out_name} (the fetch must run on {FRESH_WEEK_FETCH_DATE}, Asia/Colombo)")
        if args.dry_run:
            print(f"dry run: {calls} calls of up to {BATCH_SIZE} ids, {units} quota units "
                  f"({QUOTA_PER_CALL} per videos.list call, before any retry)")
            print("dry run: no key read, nothing sent, nothing written")
            return 0
        if args.fresh_week:
            check_fetch_date(clock())
        key = read_key(Path(key_path) if key_path is not None else KEY_PATH)
        started = clock()
        table, counts = backfill(videos, key, send=send, sleep=sleep, clock=clock, usage=usage)
        write_output(table, counts, usage, freeze_manifest, parquet, manifest_path, started=started, finished=clock(),
                     mode=mode, selection=selection)
    except QuotaError as exc:
        print(f"text backfill stopped: {exc}; nothing written", file=sys.stderr)
        print(f"quota used: {usage.quota} units ({usage.requests} requests)", file=sys.stderr)
        return 3
    except BackfillError as exc:
        print(f"text backfill refused: {exc}; nothing written", file=sys.stderr)
        if usage.requests:
            print(f"quota used: {usage.quota} units ({usage.requests} requests)", file=sys.stderr)
        return 2
    print(f"videos fetched: {counts['fetched']}")
    print(f"missing (deleted or private): {counts['missing']}")
    print(f"empty descriptions: {counts['empty_description']}")
    print(f"empty titles: {counts['empty_title']}; without tags: {counts['no_tags']}; "
          f"publish time differs from the {mode.source_word}: {counts['published_differs']}")
    print(f"quota used: {usage.quota} units ({usage.requests} requests, {calls} planned)")
    print(f"written: {parquet.parent.name}/{parquet.name} and {parquet.parent.name}/{manifest_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
