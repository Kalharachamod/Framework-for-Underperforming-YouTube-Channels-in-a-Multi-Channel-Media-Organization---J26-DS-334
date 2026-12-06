"""Freeze Component 1 training observations to Parquet with a hash manifest.

Reads only c1.training_observations, logged in as c1_model_reader through
C1_MODEL_DB_URL (never SUPABASE_DB_URL), in one REPEATABLE READ, READ ONLY
transaction that is always rolled back. Rows observed before the cutoff are
written under research/component_1/results/ (git-ignored) with a manifest of
the cutoff, counts and SHA-256 hashes. Model code reads them with load_frozen().

Real freeze: cutoff 2026-12-14 00:00 Asia/Colombo (exclusive), refused before
then, written once to results/freeze_2026-12-13/ and never overwritten.
Practice (--practice): cutoff = now, written to results/practice/ and replaced
on every run; the manifest is marked practice and not for reporting.

Database errors are reported by type only, so no URL or credential is printed.

Usage, with C1_MODEL_DB_URL set in the environment (see docs/component_1_model_data.md):
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/freeze.py --practice
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/freeze.py
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/freeze.py --verify research/component_1/results/freeze_2026-12-13
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qsl, unquote, urlsplit

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ENV_VAR = "C1_MODEL_DB_URL"
ROLE = "c1_model_reader"
VIEW = "c1.training_observations"
# Asia/Colombo has no daylight saving time; a fixed offset avoids a tzdata dependency on Windows.
COLOMBO = timezone(timedelta(hours=5, minutes=30))
CUTOFF = datetime(2026, 12, 14, tzinfo=COLOMBO)  # exclusive: up to 2026-12-13 23:59:59 Asia/Colombo
FREEZE_NAME = "freeze_2026-12-13"
PRACTICE_NAME = "practice"
PARQUET_NAME = "training_observations.parquet"
MANIFEST_NAME = "manifest.json"
ORGANIZATIONS = {"derana"}
BATCH_ROWS = 10_000
ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "research/component_1/results"

_USER = re.compile(rf"^{ROLE}(\.[a-z0-9]{{20}})?$")  # plain, or the Supabase pooler form user.<project-ref>
_SSLMODES = {"require", "verify-full"}
_TS = pa.timestamp("us", tz="UTC")

# Column order and types follow c1.training_observations in 001_schema.sql.
SCHEMA = pa.schema([
    ("video_id", pa.string()), ("channel_id", pa.string()), ("organization_id", pa.string()),
    ("observed_at", _TS), ("run_id", pa.string()),
    ("view_count", pa.int64()), ("like_count", pa.int64()), ("comment_count", pa.int64()),
    ("published_at", _TS), ("duration_seconds", pa.int64()), ("category_id", pa.string()),
    ("channel_observed_at", _TS), ("subscriber_count", pa.int64()),
    ("channel_view_count", pa.int64()), ("channel_video_count", pa.int64()),
])
COLUMNS = tuple(SCHEMA.names)

EXPORT_SQL = (
    f"SELECT {', '.join(COLUMNS)} FROM {VIEW} "
    'WHERE observed_at < %(cutoff)s ORDER BY video_id COLLATE "C", observed_at'
)
COUNTS_SQL = (
    f"SELECT count(*) FROM {VIEW} WHERE observed_at < %(cutoff)s"
)


class FreezeError(Exception):
    """The freeze was refused or failed. The message is safe to print; it holds no URL or credential."""


def check_url(url: str) -> None:
    """Accept only a c1_model_reader PostgreSQL URL with sslmode require or verify-full."""
    parts = urlsplit(url)
    if parts.scheme not in ("postgresql", "postgres"):
        raise FreezeError("URL scheme must be postgresql")
    if not _USER.match(unquote(parts.username or "")):
        raise FreezeError(f"URL user must be {ROLE}")
    options = dict(parse_qsl(parts.query))
    if set(options) != {"sslmode"} or options["sslmode"] not in _SSLMODES:
        raise FreezeError("URL must set only sslmode=require or sslmode=verify-full")


def check_cutoff_passed(now: datetime) -> None:
    if now < CUTOFF:
        raise FreezeError("the freeze cutoff 2026-12-14 00:00 Asia/Colombo has not passed; use --practice")


def check_out_dir(out_dir: Path, practice: bool) -> Path:
    """Practice writes only results/practice; a real freeze writes a new folder elsewhere under results/."""
    results = RESULTS.resolve()
    out = out_dir.resolve()
    practice_dir = results / PRACTICE_NAME
    if practice:
        if out != practice_dir:
            raise FreezeError("practice output must be research/component_1/results/practice")
        return out
    if out == results or results not in out.parents:
        raise FreezeError("freeze output must be a folder under research/component_1/results")
    if out == practice_dir or practice_dir in out.parents:
        raise FreezeError("a real freeze cannot be written to the practice folder")
    if out.exists():
        raise FreezeError(f"{out.name} already exists; a freeze is never overwritten")
    return out


# Database access ------------------------------------------------------------------------------

def read_frozen(conn: Any, cutoff: datetime) -> tuple[pa.Table, int]:
    """Read the view in one REPEATABLE READ, READ ONLY transaction; return the rows and the SQL count."""
    params = {"cutoff": cutoff}
    with conn.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cur.execute("SET LOCAL statement_timeout = '300s'")
        cur.execute("SET LOCAL TimeZone = 'UTC'")
        cur.execute("SELECT current_user")
        if cur.fetchone()[0] != ROLE:
            raise FreezeError(f"effective role is not {ROLE}")
        cur.execute(COUNTS_SQL, params)
        expected = cur.fetchone()[0]
    batches = []
    with conn.cursor(name="c1_freeze") as cur:  # server-side cursor: rows arrive in batches
        cur.execute(EXPORT_SQL, params)
        while rows := cur.fetchmany(BATCH_ROWS):
            batches.append(to_batch(rows))
    return to_table(batches), expected


def export(url: str, cutoff: datetime, connect: Callable[..., Any] | None = None) -> tuple[pa.Table, int]:
    if connect is None:
        import psycopg
        connect = psycopg.connect
    conn = None
    try:
        conn = connect(url, connect_timeout=10, application_name="c1-freeze", prepare_threshold=None)
        return read_frozen(conn, cutoff)
    except FreezeError:
        raise
    except Exception as exc:  # driver errors can quote connection details; report the type only
        raise FreezeError(f"database read failed ({type(exc).__name__})") from None
    finally:
        if conn is not None:
            try:
                conn.rollback()
                conn.close()
            except Exception:
                pass


# Table, checks and hashes ---------------------------------------------------------------------

def to_batch(rows: Sequence[Sequence[Any]]) -> pa.RecordBatch:
    columns = list(zip(*rows))
    run_id = COLUMNS.index("run_id")
    columns[run_id] = [None if v is None else str(v) for v in columns[run_id]]  # uuid.UUID from the driver
    return pa.RecordBatch.from_arrays(
        [pa.array(values, type=field.type) for values, field in zip(columns, SCHEMA)], schema=SCHEMA)


def to_table(batches: Sequence[pa.RecordBatch]) -> pa.Table:
    """One table in byte order of video_id, then observed_at, independent of the database collation."""
    table = pa.Table.from_batches(batches, schema=SCHEMA)
    return table.sort_by([("video_id", "ascending"), ("observed_at", "ascending")])


def validate(table: pa.Table, expected_rows: int, cutoff: datetime) -> None:
    if table.num_rows != expected_rows:
        raise FreezeError(f"exported {table.num_rows} rows but the view counted {expected_rows}")
    if table.num_rows == 0:
        raise FreezeError("no observations before the cutoff")
    organizations = set(table.column("organization_id").unique().to_pylist())
    if organizations != ORGANIZATIONS:
        raise FreezeError(f"unexpected organizations: {sorted(map(str, organizations))}")
    keys = table.select(["video_id", "observed_at"]).to_pandas()
    if keys.duplicated().any():
        raise FreezeError("duplicate (video_id, observed_at) observations")
    if table.column("observed_at").null_count or keys["observed_at"].max() >= cutoff:
        raise FreezeError("an observation is not before the cutoff")


def _canonical(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value


def content_sha256(table: pa.Table) -> str:
    """SHA-256 of one canonical JSON line per row (header first), independent of the Parquet encoding."""
    digest = hashlib.sha256()
    digest.update(json.dumps(list(table.column_names)).encode() + b"\n")
    for batch in table.to_batches():
        for row in zip(*(column.to_pylist() for column in batch.columns)):
            digest.update(json.dumps([_canonical(v) for v in row], separators=(",", ":")).encode() + b"\n")
    return digest.hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except Exception:
        return None


def _iso(value: Any) -> str | None:
    return None if value is None or pd.isna(value) else pd.Timestamp(value).tz_convert("UTC").isoformat()


def summarize(table: pa.Table) -> dict[str, Any]:
    df = table.select(["channel_id", "video_id", "run_id", "observed_at", "organization_id"]).to_pandas()
    per_channel = {
        channel: {"rows": int(len(g)), "videos": int(g["video_id"].nunique()), "runs": int(g["run_id"].nunique()),
                  "first_observed_at": _iso(g["observed_at"].min()), "last_observed_at": _iso(g["observed_at"].max())}
        for channel, g in df.groupby("channel_id", sort=True)
    }
    return {
        "rows": int(len(df)), "channels": int(df["channel_id"].nunique()), "videos": int(df["video_id"].nunique()),
        "runs": int(df["run_id"].nunique()), "organizations": sorted(df["organization_id"].unique().tolist()),
        "first_observed_at": _iso(df["observed_at"].min()), "last_observed_at": _iso(df["observed_at"].max()),
        "per_channel": per_channel,
    }


def write_freeze(table: pa.Table, out_dir: Path, *, practice: bool, cutoff: datetime,
                 exported_at: datetime) -> dict[str, Any]:
    """Write Parquet and manifest to a temporary folder, then move it into place."""
    out = check_out_dir(out_dir, practice)
    tmp = out.with_name(f".{out.name}.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    parquet = tmp / PARQUET_NAME
    pq.write_table(table, parquet)
    import psycopg  # only for the version string; no connection is made here
    manifest = {
        "freeze_id": out.name,
        "practice": practice,
        "note": "practice data: not for reporting" if practice else "training data freeze",
        "source": {"view": VIEW, "role": ROLE},
        "cutoff": {"exclusive_utc": cutoff.astimezone(timezone.utc).isoformat(),
                   "exclusive_asia_colombo": cutoff.astimezone(COLOMBO).isoformat(),
                   "rule": "observed_at < cutoff"},
        "exported_at_utc": exported_at.astimezone(timezone.utc).isoformat(),
        "git_commit": git_commit(),
        **summarize(table),
        "columns": [{"name": f.name, "type": str(f.type)} for f in SCHEMA],
        "files": {"parquet": PARQUET_NAME, "parquet_sha256": file_sha256(parquet),
                  "parquet_bytes": parquet.stat().st_size},
        "content_sha256": content_sha256(table),
        "versions": {"python": platform.python_version(), "pyarrow": pa.__version__,
                     "pandas": pd.__version__, "psycopg": psycopg.__version__},
    }
    (tmp / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if practice and out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    return manifest


# Reading a freeze -----------------------------------------------------------------------------

def read_manifest(out_dir: Path) -> dict[str, Any]:
    path = Path(out_dir) / MANIFEST_NAME
    if not path.is_file():
        raise FreezeError(f"no {MANIFEST_NAME} in {Path(out_dir).name}")
    return json.loads(path.read_text(encoding="utf-8"))


def verify_freeze(out_dir: Path) -> tuple[dict[str, Any], pa.Table]:
    """Check the Parquet file and its content against the manifest; return both."""
    manifest = read_manifest(out_dir)
    parquet = Path(out_dir) / manifest["files"]["parquet"]
    if file_sha256(parquet) != manifest["files"]["parquet_sha256"]:
        raise FreezeError("Parquet file hash does not match the manifest")
    table = pq.read_table(parquet)
    if table.schema != SCHEMA:
        raise FreezeError("Parquet schema does not match")
    if table.num_rows != manifest["rows"] or content_sha256(table) != manifest["content_sha256"]:
        raise FreezeError("Parquet content does not match the manifest")
    return manifest, table


def load_frozen(out_dir: Path | None = None, *, allow_practice: bool = False) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The only way model code reads observations: verified rows and the manifest (with the cutoff)."""
    out_dir = Path(out_dir) if out_dir is not None else RESULTS / FREEZE_NAME
    if read_manifest(out_dir).get("practice") is not False and not allow_practice:
        raise FreezeError("practice data is not for reporting; pass allow_practice=True to use it")
    manifest, table = verify_freeze(out_dir)
    return table.to_pandas(), manifest


def manifest_cutoff(manifest: Mapping[str, Any]) -> datetime:
    return datetime.fromisoformat(manifest["cutoff"]["exclusive_utc"])


# Command line ---------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None, *, now: datetime | None = None,
         connect: Callable[..., Any] | None = None, environ: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Freeze c1.training_observations to Parquet.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--practice", action="store_true", help="cutoff = now, written to results/practice")
    mode.add_argument("--verify", metavar="DIR", help="check an existing freeze against its manifest")
    parser.add_argument("--out", metavar="DIR", help=f"real freeze folder (default results/{FREEZE_NAME})")
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    try:
        if args.verify:
            manifest, _ = verify_freeze(Path(args.verify))
            print(f"OK {manifest['freeze_id']}: {manifest['rows']} rows, content {manifest['content_sha256']}")
            return 0
        now = now or datetime.now(timezone.utc)
        if args.practice:
            if args.out:
                raise FreezeError("--out cannot be used with --practice")
            cutoff, out_dir = now.replace(microsecond=0), RESULTS / PRACTICE_NAME
        else:
            check_cutoff_passed(now)
            cutoff, out_dir = CUTOFF, Path(args.out) if args.out else RESULTS / FREEZE_NAME
        check_out_dir(out_dir, args.practice)  # refuse before connecting
        url = environ.get(ENV_VAR)
        if not url:
            raise FreezeError(f"{ENV_VAR} is not set")
        check_url(url)
        table, expected = export(url, cutoff, connect)
        validate(table, expected, cutoff)
        manifest = write_freeze(table, out_dir, practice=args.practice, cutoff=cutoff, exported_at=now)
    except FreezeError as exc:
        print(f"freeze refused: {exc}", file=sys.stderr)
        return 2
    print(f"{'PRACTICE ' if args.practice else ''}freeze {manifest['freeze_id']}: {manifest['rows']} rows, "
          f"{manifest['channels']} channels, {manifest['videos']} videos, {manifest['runs']} runs, "
          f"observations {manifest['first_observed_at']} .. {manifest['last_observed_at']}")
    print(f"cutoff (exclusive) {manifest['cutoff']['exclusive_asia_colombo']}")
    print(f"parquet sha256 {manifest['files']['parquet_sha256']}")
    print(f"content sha256 {manifest['content_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
