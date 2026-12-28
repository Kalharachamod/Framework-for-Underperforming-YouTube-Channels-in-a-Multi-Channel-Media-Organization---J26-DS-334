"""Export the holdout observations (c1.evaluation_observations) once, for the holdout test.

Refinement 3, pre-registered in docs/component_1_refinement_plan.md ("Holdout test:
pre-registered") before any holdout data is read. The view is readable by
c1_model_reader only after 009_model_reader_grant_evaluation.sql; run 008 again after
the export.

The rules of freeze.py, reused from it unchanged: a c1_model_reader URL with
sslmode=require or verify-full from C1_MODEL_DB_URL, one REPEATABLE READ, READ ONLY
transaction that is always rolled back, the effective role checked first, exported rows
equal to the view's count in the same snapshot, (video_id, observed_at) unique, every
observation before the cutoff (the training freeze's, 2026-12-14 00:00 Asia/Colombo),
rows in byte order of video_id and observed_at, and the same Parquet and content
hashes. In addition the only organization must be the holdout organization.

Modes:
    --check   counts only: organization, channels and rows before the cutoff; exports and writes nothing
    (none)    export once to results/evaluation_2026-12-13/ (git-ignored); never overwritten
    --verify  check an export against its manifest; no connection

Database errors are reported by type only, so no URL or credential is printed.

Usage, with C1_MODEL_DB_URL set in the environment (see docs/component_1_model_data.md):
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/evaluation_freeze.py --check
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/evaluation_freeze.py
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/evaluation_freeze.py --verify research/component_1/results/evaluation_2026-12-13
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_spec = importlib.util.spec_from_file_location("c1_freeze_for_evaluation", Path(__file__).with_name("freeze.py"))
freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(freeze)

FreezeError = freeze.FreezeError
ENV_VAR, ROLE, COLOMBO, CUTOFF = freeze.ENV_VAR, freeze.ROLE, freeze.COLOMBO, freeze.CUTOFF
VIEW = "c1.evaluation_observations"
ORGANIZATIONS = {"capital_maharaja"}
EXPORT_NAME = "evaluation_2026-12-13"
PARQUET_NAME = "evaluation_observations.parquet"
MANIFEST_NAME = freeze.MANIFEST_NAME
NOTE = "holdout evaluation data: never for training or tuning"
COLUMNS = freeze.COLUMNS  # the two views have identical columns (001_schema.sql; test_c1_sql_static.py)

EXPORT_SQL = (
    f"SELECT {', '.join(COLUMNS)} FROM {VIEW} "
    'WHERE observed_at < %(cutoff)s ORDER BY video_id COLLATE "C", observed_at'
)
COUNTS_SQL = f"SELECT count(*) FROM {VIEW} WHERE observed_at < %(cutoff)s"
CHECK_SQL = (
    f"SELECT organization_id, count(DISTINCT channel_id), count(*) FROM {VIEW} "
    "WHERE observed_at < %(cutoff)s GROUP BY organization_id ORDER BY organization_id"
)


def results() -> Path:
    return freeze.RESULTS


# Database access ------------------------------------------------------------------------------

def _begin(cur: Any) -> None:
    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    cur.execute("SET LOCAL statement_timeout = '300s'")
    cur.execute("SET LOCAL TimeZone = 'UTC'")
    cur.execute("SELECT current_user")
    if cur.fetchone()[0] != ROLE:
        raise FreezeError(f"effective role is not {ROLE}")


def read_counts(conn: Any, cutoff: datetime) -> list[tuple[str, int, int]]:
    """Organization, channels and rows before the cutoff; no observation is read."""
    with conn.cursor() as cur:
        _begin(cur)
        cur.execute(CHECK_SQL, {"cutoff": cutoff})
        return [(str(org), int(channels), int(rows)) for org, channels, rows in cur.fetchall()]


def read_export(conn: Any, cutoff: datetime) -> tuple[pa.Table, int]:
    """The rows and the SQL count, in one REPEATABLE READ, READ ONLY transaction."""
    params = {"cutoff": cutoff}
    with conn.cursor() as cur:
        _begin(cur)
        cur.execute(COUNTS_SQL, params)
        expected = cur.fetchone()[0]
    batches = []
    with conn.cursor(name="c1_evaluation_export") as cur:  # server-side cursor: rows arrive in batches
        cur.execute(EXPORT_SQL, params)
        while rows := cur.fetchmany(freeze.BATCH_ROWS):
            batches.append(freeze.to_batch(rows))
    return freeze.to_table(batches), expected


def with_connection(url: str, read: Callable[[Any], Any], connect: Callable[..., Any] | None = None) -> Any:
    if connect is None:
        import psycopg
        connect = psycopg.connect
    conn = None
    try:
        conn = connect(url, connect_timeout=10, application_name="c1-evaluation-export", prepare_threshold=None)
        return read(conn)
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


# Checks, writing and reading ------------------------------------------------------------------

def validate(table: pa.Table, expected_rows: int, cutoff: datetime) -> None:
    """freeze.validate's checks, with the holdout organization as the only one allowed."""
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


def check_out_dir(out_dir: Path) -> Path:
    """A new folder under results/, not the practice folder and not the training freeze."""
    out = freeze.check_out_dir(out_dir, practice=False)
    if out.name == freeze.FREEZE_NAME:
        raise FreezeError("the holdout export cannot use the training freeze's folder name")
    return out


def write_export(table: pa.Table, out_dir: Path, *, cutoff: datetime, exported_at: datetime) -> dict[str, Any]:
    """Parquet and manifest to a temporary folder, then moved into place."""
    out = check_out_dir(out_dir)
    tmp = out.with_name(f".{out.name}.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    parquet = tmp / PARQUET_NAME
    pq.write_table(table, parquet)
    import psycopg  # only for the version string; no connection is made here
    manifest = {
        "freeze_id": out.name,
        "practice": False,
        "holdout": True,
        "note": NOTE,
        "source": {"view": VIEW, "role": ROLE},
        "cutoff": {"exclusive_utc": cutoff.astimezone(timezone.utc).isoformat(),
                   "exclusive_asia_colombo": cutoff.astimezone(COLOMBO).isoformat(),
                   "rule": "observed_at < cutoff"},
        "exported_at_utc": exported_at.astimezone(timezone.utc).isoformat(),
        "git_commit": freeze.git_commit(),
        **freeze.summarize(table),
        "columns": [{"name": f.name, "type": str(f.type)} for f in freeze.SCHEMA],
        "files": {"parquet": PARQUET_NAME, "parquet_sha256": freeze.file_sha256(parquet),
                  "parquet_bytes": parquet.stat().st_size},
        "content_sha256": freeze.content_sha256(table),
        "versions": {"python": platform.python_version(), "pyarrow": pa.__version__,
                     "pandas": pd.__version__, "psycopg": psycopg.__version__},
    }
    (tmp / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.rename(out)
    return manifest


def verify_export(out_dir: Path) -> tuple[dict[str, Any], pa.Table]:
    """freeze.verify_freeze (file hash, schema, rows, content hash), and that it is a holdout export."""
    manifest = freeze.read_manifest(out_dir)
    if manifest.get("source", {}).get("view") != VIEW or manifest.get("holdout") is not True:
        raise FreezeError("not a holdout export")
    if set(manifest.get("organizations", [])) != ORGANIZATIONS or manifest.get("practice") is not False:
        raise FreezeError("the export manifest has unexpected organizations or is practice data")
    manifest, table = freeze.verify_freeze(out_dir)
    if set(table.column("organization_id").unique().to_pylist()) != ORGANIZATIONS:
        raise FreezeError("the export holds an organization other than the holdout")
    if manifest_cutoff(manifest) != CUTOFF:
        raise FreezeError("the export does not use the pre-registered cutoff")
    return manifest, table


def load_evaluation(out_dir: Path | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The only way the holdout test reads holdout observations: verified rows and the manifest."""
    manifest, table = verify_export(Path(out_dir) if out_dir is not None else results() / EXPORT_NAME)
    return table.to_pandas(), manifest


def manifest_cutoff(manifest: Mapping[str, Any]) -> datetime:
    return freeze.manifest_cutoff(manifest)


# Command line ---------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None, *, now: datetime | None = None,
         connect: Callable[..., Any] | None = None, environ: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export c1.evaluation_observations once, for the holdout test.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="print counts only; export nothing")
    mode.add_argument("--verify", metavar="DIR", help="check an existing export against its manifest")
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    try:
        if args.verify:
            manifest, _ = verify_export(Path(args.verify))
            print(f"OK {manifest['freeze_id']}: {manifest['rows']} rows, {manifest['channels']} channels, "
                  f"content {manifest['content_sha256']}")
            return 0
        now = now or datetime.now(timezone.utc)
        freeze.check_cutoff_passed(now)
        out_dir = results() / EXPORT_NAME
        if not args.check:
            check_out_dir(out_dir)  # refuse before connecting
        url = environ.get(ENV_VAR)
        if not url:
            raise FreezeError(f"{ENV_VAR} is not set")
        freeze.check_url(url)
        if args.check:
            counts = with_connection(url, lambda conn: read_counts(conn, CUTOFF), connect)
            for org, channels, rows in counts:
                print(f"organization {org}: {channels} channels, {rows} rows before the cutoff")
            organizations = {org for org, _, _ in counts}
            if organizations != ORGANIZATIONS:
                raise FreezeError(f"unexpected organizations: {sorted(organizations)}")
            print("check OK: nothing exported")
            return 0
        table, expected = with_connection(url, lambda conn: read_export(conn, CUTOFF), connect)
        validate(table, expected, CUTOFF)
        manifest = write_export(table, out_dir, cutoff=CUTOFF, exported_at=now)
    except FreezeError as exc:
        print(f"evaluation export refused: {exc}", file=sys.stderr)
        return 2
    print(f"evaluation export {manifest['freeze_id']}: {manifest['rows']} rows, {manifest['channels']} channels, "
          f"{manifest['videos']} videos, {manifest['runs']} runs, "
          f"observations {manifest['first_observed_at']} .. {manifest['last_observed_at']}")
    print(f"cutoff (exclusive) {manifest['cutoff']['exclusive_asia_colombo']}")
    print(f"parquet sha256 {manifest['files']['parquet_sha256']}")
    print(f"content sha256 {manifest['content_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
