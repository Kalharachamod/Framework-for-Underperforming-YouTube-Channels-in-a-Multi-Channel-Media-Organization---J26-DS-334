"""Text-style features for run 5, exactly as defined in docs/component_1_run5_plan.md.

The features describe the form of the title, description and tags only: length,
punctuation, scripts, emoji, separators, hashtags, links and counts. No words, word lists,
topics, embeddings, language model or sentiment (those are Component 2's work).

Reading the text (plan, "Text data"):
    A text parquet written by text_backfill.py is used only after its SHA-256 and its content
    hash match its .manifest.json, its schema is text_backfill.OUT_SCHEMA, its source is the
    expected freeze or export (same id and content hash), and its video ids equal that
    freeze's or export's video ids exactly. load_derana_text() reads only the Derana file and
    the training freeze; load_holdout_text() reads only the holdout file and the holdout
    export, and is for the holdout run 5 only. load_fresh_week_text() reads only the fresh-week
    file and the fresh-week export, and accepts the file only if its ids equal the --fresh-week
    selection of text_backfill.py, in id order (docs/component_1_fresh_week_plan.md, "Text").

Features (plan, "Features (20 new columns)"): see FEATURE_COLUMNS and video_features().
    Text is NFC-normalized and its line ends become "\\n" before counting. A video the API
    did not return (title, description and tags all null) gets NaN in every feature and
    text_missing 1. "Empty" for description_lines means empty after stripping whitespace,
    as for description_is_empty, so the two always agree.

Nothing here prints a title, description or tag, and no error message quotes one.

Usage (from the repository root), counts and hashes only, no feature computed:
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_features.py --check
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_features.py --check --holdout
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/text_features.py --check --fresh-week
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_spec = importlib.util.spec_from_file_location("c1_text_backfill_for_text_features",
                                               Path(__file__).with_name("text_backfill.py"))
text_backfill = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(text_backfill)
freeze = text_backfill.freeze

TEXT_DIR = text_backfill.OUT_DIR
NaN = math.nan

FEATURE_COLUMNS = (
    "title_chars", "title_words", "title_has_digit", "title_question_count", "title_exclamation_count",
    "title_emoji_count", "title_upper_share_latin", "title_sinhala_share", "title_latin_share",
    "title_tamil_share", "title_separator_count", "title_hashtag_count",
    "description_chars", "description_lines", "description_url_count", "description_hashtag_count",
    "description_has_timestamps", "description_is_empty",
    "tag_count", "text_missing",
)

_NOT_COUNTED = {"\u200c", "\u200d", "\ufe0e", "\ufe0f"}  # zero-width (non-)joiner, variation selectors
_SEPARATORS = {"|", "-", ":"}
_HASHTAG = re.compile(r"#[^\s#]+")
_URL = re.compile(r"(?:https?://|www\.)\S+")
# A line that starts (after spaces, optionally inside ( or [) with m:ss, mm:ss or h:mm:ss.
_TIMESTAMP_LINE = re.compile(r"^[^\S\n]*[(\[]?[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?![0-9])", re.MULTILINE)


class TextError(Exception):
    """A text file was refused. The message is safe to print: it never quotes any text."""


# Character classes ---------------------------------------------------------------------------

def normalize(text: str) -> str:
    """NFC, then "\\r\\n" and "\\r" become "\\n"."""
    return unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")


def is_sinhala(ch: str) -> bool:
    return 0x0D80 <= ord(ch) <= 0x0DFF


def is_tamil(ch: str) -> bool:
    return 0x0B80 <= ord(ch) <= 0x0BFF


def is_latin(ch: str) -> bool:
    cp = ord(ch)
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or (0x00C0 <= cp <= 0x024F and cp not in (0x00D7, 0x00F7))


def is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF


def is_counted(ch: str) -> bool:
    return not ch.isspace() and ch not in _NOT_COUNTED


def _share(part: int, whole: int) -> float:
    return part / whole if whole else NaN


# Features ------------------------------------------------------------------------------------

def title_features(title: str) -> dict[str, float]:
    t = normalize(title)
    counted = [ch for ch in t if is_counted(ch)]
    ascii_letters = [ch for ch in t if ("A" <= ch <= "Z") or ("a" <= ch <= "z")]
    return {
        "title_chars": len(t),
        "title_words": len(t.split()),
        "title_has_digit": int(any(ch.isdecimal() for ch in t)),
        "title_question_count": t.count("?"),
        "title_exclamation_count": t.count("!"),
        "title_emoji_count": sum(is_emoji(ch) for ch in t),
        "title_upper_share_latin": _share(sum("A" <= ch <= "Z" for ch in ascii_letters), len(ascii_letters)),
        "title_sinhala_share": _share(sum(is_sinhala(ch) for ch in counted), len(counted)),
        "title_latin_share": _share(sum(is_latin(ch) for ch in counted), len(counted)),
        "title_tamil_share": _share(sum(is_tamil(ch) for ch in counted), len(counted)),
        "title_separator_count": sum(ch in _SEPARATORS for ch in t),
        "title_hashtag_count": len(_HASHTAG.findall(t)),
    }


def description_features(description: str) -> dict[str, float]:
    d = normalize(description)
    empty = not d.strip()
    return {
        "description_chars": len(d),
        "description_lines": 0 if empty else d.count("\n") + 1,
        "description_url_count": len(_URL.findall(d)),
        "description_hashtag_count": len(_HASHTAG.findall(d)),
        "description_has_timestamps": int(bool(_TIMESTAMP_LINE.search(d))),
        "description_is_empty": int(empty),
    }


def video_features(title: str | None, description: str | None, tags: Sequence[str] | None) -> dict[str, float]:
    """The 20 features of one video. All three None: the API did not return it."""
    nulls = (title is None, description is None, tags is None)
    if all(nulls):
        return {**{name: NaN for name in FEATURE_COLUMNS}, "text_missing": 1}
    if any(nulls):
        raise TextError("a video has some text fields null and others not")
    if not (isinstance(title, str) and isinstance(description, str) and all(isinstance(t, str) for t in tags)):
        raise TextError("a video has a text field of the wrong type")
    return {**title_features(title), **description_features(description), "tag_count": len(tags),
            "text_missing": 0}


def text_features(rows: pd.DataFrame | pa.Table) -> pd.DataFrame:
    """video_id plus the 20 features, one row per input row, in input order.

    Each row's features depend on that row's own title, description and tags only.
    """
    df = rows.to_pandas() if isinstance(rows, pa.Table) else rows
    missing = {"video_id", "title", "description", "tags"} - set(df.columns)
    if missing:
        raise TextError(f"text rows lack columns {sorted(missing)}")
    if df["video_id"].duplicated().any():
        raise TextError("a video id appears twice in the text rows")
    records = [video_features(_none(title), _none(description), _tags(tags))
               for title, description, tags in zip(df["title"], df["description"], df["tags"])]
    out = pd.DataFrame(records, columns=list(FEATURE_COLUMNS), index=df.index).astype("float64")
    out["text_missing"] = out["text_missing"].astype("int64")
    out.insert(0, "video_id", df["video_id"].to_numpy())
    return out.reset_index(drop=True)


def _none(value: Any) -> Any:
    return None if value is None or (isinstance(value, float) and math.isnan(value)) else value


def _tags(value: Any) -> list[str] | None:
    value = _none(value)
    return None if value is None else list(value)  # a numpy array from Parquet becomes a list


def join_text_features(inputs: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """inputs (with video_id) and its columns unchanged, then the 20 features; every video needs a text row."""
    if list(features.columns) != ["video_id", *FEATURE_COLUMNS]:
        raise TextError("the feature table does not have the 20 text feature columns")
    clash = set(FEATURE_COLUMNS) & set(inputs.columns)
    if clash:
        raise TextError(f"the inputs already have text feature columns {sorted(clash)}")
    lookup = features.set_index("video_id")
    if not inputs["video_id"].isin(lookup.index).all():
        raise TextError("an input video has no text row")
    added = lookup.loc[inputs["video_id"].to_numpy()].reset_index(drop=True)
    added.index = inputs.index
    return pd.concat([inputs, added], axis=1)


# Reading a text file -------------------------------------------------------------------------

def verify_text(parquet: Path, manifest_path: Path) -> tuple[dict[str, Any], pa.Table]:
    """The file's hash, schema, content hash and counts against its manifest; the table and manifest."""
    if not parquet.is_file() or not manifest_path.is_file():
        raise TextError(f"{parquet.name} or {manifest_path.name} is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", {})
    if files.get("parquet") != parquet.name:
        raise TextError("the manifest names another Parquet file")
    if freeze.file_sha256(parquet) != files.get("parquet_sha256"):
        raise TextError("Parquet file hash does not match the manifest")
    table = pq.read_table(parquet)
    if table.schema != text_backfill.OUT_SCHEMA:
        raise TextError("Parquet schema does not match text_backfill.OUT_SCHEMA")
    if freeze.content_sha256(table) != manifest.get("content_sha256"):
        raise TextError("Parquet content does not match the manifest")
    counts = manifest.get("counts", {})
    nulls = [table.column(name).is_null() for name in ("title", "description", "tags")]
    returned = sum(1 for t, d, g in zip(*(n.to_pylist() for n in nulls)) if not (t or d or g))
    not_returned = sum(1 for t, d, g in zip(*(n.to_pylist() for n in nulls)) if t and d and g)
    if returned + not_returned != table.num_rows:
        raise TextError("a row has some text fields null and others not")
    if (table.num_rows, returned, not_returned) != (counts.get("requested"), counts.get("fetched"), counts.get("missing")):
        raise TextError("row counts do not match the manifest counts")
    if len(set(table.column("video_id").to_pylist())) != table.num_rows:
        raise TextError("a video id appears twice in the text file")
    return manifest, table


def _check_source(manifest: Mapping[str, Any], table: pa.Table, source_manifest: Mapping[str, Any],
                  video_ids: Iterable[str], organizations: set[str]) -> None:
    source = manifest.get("source", {})
    if source.get("freeze_id") != source_manifest["freeze_id"]:
        raise TextError(f"the text file is not from {source_manifest['freeze_id']}")
    if source.get("content_sha256") != source_manifest["content_sha256"]:
        raise TextError("the text file's source content hash does not match the freeze or export")
    if set(source.get("organizations", [])) != organizations:
        raise TextError("the text file's organizations do not match")
    expected = list(video_ids)
    if table.column("video_id").to_pylist() != expected:
        raise TextError("the text file's video ids do not equal the freeze's or export's, in id order")


def load_derana_text(text_dir: Path = TEXT_DIR, freeze_dir: Path = text_backfill.FREEZE_DIR
                     ) -> tuple[pa.Table, dict[str, Any], dict[str, Any]]:
    """The verified Derana text table, its manifest and the training freeze manifest. Never the holdout."""
    text_dir = Path(text_dir)
    manifest, table = verify_text(text_dir / text_backfill.OUT_NAME, text_dir / text_backfill.MANIFEST_NAME)
    try:
        videos, freeze_manifest = text_backfill.load_videos(Path(freeze_dir))
    except text_backfill.BackfillError as exc:
        raise TextError(str(exc)) from None
    _check_source(manifest, table, freeze_manifest, (v.video_id for v in videos), text_backfill.ORGANIZATIONS)
    return table, manifest, freeze_manifest


def load_holdout_text(text_dir: Path = TEXT_DIR, holdout_dir: Path = text_backfill.HOLDOUT_DIR
                      ) -> tuple[pa.Table, dict[str, Any], dict[str, Any]]:
    """The verified holdout text table, its manifest and the export manifest. For the holdout run 5 only."""
    text_dir = Path(text_dir)
    manifest, table = verify_text(text_dir / text_backfill.HOLDOUT_OUT_NAME,
                                  text_dir / text_backfill.HOLDOUT_MANIFEST_NAME)
    try:
        videos, export_manifest = text_backfill.load_holdout_videos(Path(holdout_dir))
    except text_backfill.BackfillError as exc:
        raise TextError(str(exc)) from None
    _check_source(manifest, table, export_manifest, (v.video_id for v in videos),
                  text_backfill.HOLDOUT_ORGANIZATIONS)
    return table, manifest, export_manifest


def load_fresh_week_text(text_dir: Path = TEXT_DIR, fresh_dir: Path = text_backfill.FRESH_DIR
                         ) -> tuple[pa.Table, dict[str, Any], dict[str, Any]]:
    """The verified fresh-week text table, its manifest and the fresh-week export manifest
    (docs/component_1_fresh_week_plan.md, "Text"). Accepted only if its ids equal the --fresh-week selection
    of the verified export, in id order, and its manifest records that selection rule."""
    text_dir = Path(text_dir)
    manifest, table = verify_text(text_dir / text_backfill.FRESH_OUT_NAME,
                                  text_dir / text_backfill.FRESH_MANIFEST_NAME)
    try:
        videos, export_manifest = text_backfill.load_fresh_week_videos(Path(fresh_dir))
    except text_backfill.BackfillError as exc:
        raise TextError(str(exc)) from None
    _check_source(manifest, table, export_manifest, (v.video_id for v in videos),
                  text_backfill.FRESH_ORGANIZATIONS)
    expected = {**text_backfill.fresh_week_selection(), "videos": len(videos)}
    if manifest.get("selection") != expected:
        raise TextError("the text file's selection rule is not the fresh-week selection")
    return table, manifest, export_manifest


# Command line --------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None, *, text_dir: Path | None = None, freeze_dir: Path | None = None,
         holdout_dir: Path | None = None, fresh_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a text file against its manifest and its freeze; "
                                                 "counts and hashes only.")
    parser.add_argument("--check", action="store_true", required=True,
                        help="verify hashes, counts and video ids; compute no feature, print no text")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--holdout", action="store_true", help="the holdout text file instead of the Derana one")
    which.add_argument("--fresh-week", action="store_true", help="the fresh-week text file instead of the Derana one")
    args = parser.parse_args(argv)
    text_dir = Path(text_dir) if text_dir is not None else TEXT_DIR
    try:
        if args.holdout:
            table, manifest, source = load_holdout_text(
                text_dir, Path(holdout_dir) if holdout_dir is not None else text_backfill.HOLDOUT_DIR)
        elif args.fresh_week:
            table, manifest, source = load_fresh_week_text(
                text_dir, Path(fresh_dir) if fresh_dir is not None else text_backfill.FRESH_DIR)
        else:
            table, manifest, source = load_derana_text(
                text_dir, Path(freeze_dir) if freeze_dir is not None else text_backfill.FREEZE_DIR)
    except (TextError, freeze.FreezeError) as exc:
        print(f"text check refused: {exc}", file=sys.stderr)
        return 2
    counts = manifest["counts"]
    print(f"text file: {manifest['files']['parquet']} ({manifest['files']['parquet_bytes']} bytes)")
    print(f"parquet sha256 {manifest['files']['parquet_sha256']}: matches the manifest")
    print(f"content sha256 {manifest['content_sha256']}: matches the manifest")
    print(f"source {source['freeze_id']} content sha256 {source['content_sha256']}: matches")
    if args.fresh_week:
        print(f"rows {table.num_rows}; video ids equal the fresh-week selection of {source['freeze_id']} exactly "
              f"({manifest['selection']['videos']} of {source['videos']} videos)")
    else:
        print(f"rows {table.num_rows}; video ids equal the {source['freeze_id']} video ids exactly ({source['videos']})")
    print(f"returned by the API {counts['fetched']}, not returned {counts['missing']} (both match the manifest)")
    print(f"quota used when fetched: {manifest['quota_units']} units")
    print("check OK: no feature computed, no text printed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
