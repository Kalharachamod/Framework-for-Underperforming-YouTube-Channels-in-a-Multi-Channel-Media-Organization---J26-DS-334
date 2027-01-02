"""Export the partner observations once more, with a later cutoff, for the fresh-week test.

Pre-registered in docs/component_1_fresh_week_plan.md ("Export"), committed before any fresh-week
data was exported. The rules of freeze.py, reused from it unchanged:
- a c1_model_reader URL with sslmode=require or verify-full, from C1_MODEL_DB_URL;
- one REPEATABLE READ, READ ONLY transaction that is always rolled back, with the effective role
  checked first;
- exported rows must equal the view's count in the same snapshot, (video_id, observed_at) must be
  unique, and every observation must be before the cutoff;
- rows in byte order of video_id and observed_at, with the same Parquet and content hashes.

What differs from freeze.py: the cutoff is 29 Dec 2026 00:00 Asia/Colombo (2026-12-28T18:30Z,
exclusive), and the folder is results/fresh_week_2026-12-28/. The view is the same
(c1.training_observations) and the partner organization (derana) is the only one allowed.
freeze_2026-12-13 is never read or written here.

Modes:
    --check   counts only: organization, channels and rows before the cutoff; exports and writes nothing
    (none)    export once to results/fresh_week_2026-12-28/ (git-ignored); never overwritten
    --verify  check an export against its manifest and print its report; no connection

The export and --verify print:
- the totals and both hashes as a table row for docs/component_1_model_data.md;
- observations per night (rows, runs, videos per Asia/Colombo date of observed_at, 14 to 28 Dec 2026);
- whether the missed night of 25 Dec 2026 is confirmed.
This script never edits a doc. Database errors are reported by type only, so no URL or credential is
printed; no video or channel id is printed either.

Usage, with C1_MODEL_DB_URL set in the environment (see docs/component_1_model_data.md):
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/fresh_week_freeze.py --check
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/fresh_week_freeze.py
    .venv/Scripts/python.exe -I -B research/component_1/preprocessing/fresh_week_freeze.py --verify research/component_1/results/fresh_week_2026-12-28
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

_spec = importlib.util.spec_from_file_location("c1_freeze_for_fresh_week", Path(__file__).with_name("freeze.py"))
freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(freeze)

FreezeError = freeze.FreezeError
ENV_VAR, ROLE, COLOMBO, VIEW = freeze.ENV_VAR, freeze.ROLE, freeze.COLOMBO, freeze.VIEW
CUTOFF = datetime(2026, 12, 29, tzinfo=COLOMBO)  # exclusive: up to 2026-12-28 23:59:59 Asia/Colombo
ORGANIZATIONS = {"derana"}  # the partner organization only
EXPORT_NAME = "fresh_week_2026-12-28"
PARQUET_NAME = "fresh_week_observations.parquet"
MANIFEST_NAME = freeze.MANIFEST_NAME
NOTE = "fresh-week evaluation data: never for training or tuning"
PLAN = "docs/component_1_fresh_week_plan.md"
NIGHTS = tuple(date(2026, 12, 14) + timedelta(days=i) for i in range(15))  # 14..28 Dec 2026, Asia/Colombo
MISSED_NIGHT = date(2026, 12, 25)  # the 02:00 Colombo run: cron fired, no run row (plan, "Missed night")
COLUMNS = freeze.COLUMNS

EXPORT_SQL = freeze.EXPORT_SQL  # c1.training_observations WHERE observed_at < cutoff, byte order
COUNTS_SQL = freeze.COUNTS_SQL
CHECK_SQL = (
    f"SELECT organization_id, count(DISTINCT channel_id), count(*) FROM {VIEW} "
    "WHERE observed_at < %(cutoff)s GROUP BY organization_id ORDER BY organization_id"
)


def results() -> Path:
    return freeze.RESULTS


def check_cutoff_passed(now: datetime) -> None:
    if now < CUTOFF:
        raise FreezeError("the fresh-week cutoff 2026-12-29 00:00 Asia/Colombo has not passed")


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
    with conn.cursor(name="c1_fresh_week_export") as cur:  # server-side cursor: rows arrive in batches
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
        conn = connect(url, connect_timeout=10, application_name="c1-fresh-week-export", prepare_threshold=None)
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


# Checks, nights, writing and reading ----------------------------------------------------------

def validate(table: pa.Table, expected_rows: int, cutoff: datetime) -> None:
    """freeze.validate's checks, with the partner organization as the only one allowed."""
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


def observations_per_night(table: pa.Table) -> list[dict[str, Any]]:
    """Rows, distinct run_id and distinct videos per Asia/Colombo date of observed_at, 14 to 28 Dec 2026."""
    df = table.select(["video_id", "run_id", "observed_at"]).to_pandas()
    df["night"] = pd.to_datetime(df["observed_at"], utc=True).dt.tz_convert(COLOMBO).dt.date
    out = []
    for night in NIGHTS:
        rows = df[df["night"] == night]
        out.append({"date": night.isoformat(), "rows": int(len(rows)), "runs": int(rows["run_id"].nunique()),
                    "videos": int(rows["video_id"].nunique())})
    return out


def missed_night(nights: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Confirmed when 25 Dec has 0 rows and 0 runs and every other date has observations (plan, "Missed night")."""
    missed = next(n for n in nights if n["date"] == MISSED_NIGHT.isoformat())
    empty = [n["date"] for n in nights if n["date"] != MISSED_NIGHT.isoformat() and n["rows"] == 0]
    return {"date": MISSED_NIGHT.isoformat(), "rows": missed["rows"], "runs": missed["runs"],
            "other_dates_without_observations": empty,
            "confirmed": missed["rows"] == 0 and missed["runs"] == 0 and not empty}


def check_out_dir(out_dir: Path) -> Path:
    """A new folder under results/: not the practice folder, the training freeze or the holdout export."""
    out = freeze.check_out_dir(out_dir, practice=False)
    if out.name in (freeze.FREEZE_NAME, "evaluation_2026-12-13"):
        raise FreezeError("the fresh-week export cannot use the training freeze's or the holdout export's folder name")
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
    nights = observations_per_night(table)
    manifest = {
        "freeze_id": out.name,
        "practice": False,
        "holdout": False,
        "fresh_week": True,
        "note": NOTE,
        "plan": PLAN,
        "source": {"view": VIEW, "role": ROLE},
        "cutoff": {"exclusive_utc": cutoff.astimezone(timezone.utc).isoformat(),
                   "exclusive_asia_colombo": cutoff.astimezone(COLOMBO).isoformat(),
                   "rule": "observed_at < cutoff"},
        "exported_at_utc": exported_at.astimezone(timezone.utc).isoformat(),
        "git_commit": freeze.git_commit(),
        **freeze.summarize(table),
        "observations_per_night": nights,
        "missed_night": missed_night(nights),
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
    """freeze.verify_freeze (file hash, schema, rows, content hash), and that it is the fresh-week export."""
    manifest = freeze.read_manifest(out_dir)
    if manifest.get("source", {}).get("view") != VIEW or manifest.get("fresh_week") is not True:
        raise FreezeError("not a fresh-week export")
    if manifest.get("holdout") is not False or manifest.get("practice") is not False:
        raise FreezeError("the export manifest is marked holdout or practice")
    if set(manifest.get("organizations", [])) != ORGANIZATIONS:
        raise FreezeError("the export manifest has unexpected organizations")
    manifest, table = freeze.verify_freeze(out_dir)
    if set(table.column("organization_id").unique().to_pylist()) != ORGANIZATIONS:
        raise FreezeError("the export holds an organization other than the partner organization")
    if manifest_cutoff(manifest) != CUTOFF:
        raise FreezeError("the export does not use the pre-registered cutoff")
    if table.num_rows and pd.Timestamp(table.column("observed_at").to_pandas().max()) >= pd.Timestamp(CUTOFF):
        raise FreezeError("an observation is not before the cutoff")
    return manifest, table


def load_fresh_week(out_dir: Path | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The only way fresh-week code reads the fresh export: verified rows and the manifest."""
    manifest, table = verify_export(Path(out_dir) if out_dir is not None else results() / EXPORT_NAME)
    return table.to_pandas(), manifest


def manifest_cutoff(manifest: Mapping[str, Any]) -> datetime:
    return freeze.manifest_cutoff(manifest)


# Report ---------------------------------------------------------------------------------------

def report(manifest: Mapping[str, Any], table: pa.Table) -> str:
    """Totals, both hashes and the nights, as Markdown ready for docs/component_1_model_data.md. No ids."""
    nights = observations_per_night(table)
    missed = missed_night(nights)
    files = manifest["files"]
    lines = [
        f"Fresh-week export {manifest['freeze_id']}: observations {manifest['first_observed_at']} .. "
        f"{manifest['last_observed_at']}, exported {manifest['exported_at_utc']}, commit {manifest['git_commit']}",
        f"cutoff (exclusive) {manifest['cutoff']['exclusive_asia_colombo']}",
        f"parquet sha256 {files['parquet_sha256']}",
        f"content sha256 {manifest['content_sha256']}",
        "",
        "| Export | Rows | Channels | Videos | Runs | Parquet SHA-256 | Content SHA-256 |",
        "|---|---|---|---|---|---|---|",
        f"| {manifest['freeze_id']} | {manifest['rows']:,} | {manifest['channels']} | {manifest['videos']:,} | "
        f"{manifest['runs']} | `{files['parquet_sha256']}` | `{manifest['content_sha256']}` |",
        "",
        "Observations per night (Asia/Colombo date of observed_at):",
        "",
        "| Date | Rows | Runs | Videos |",
        "|---|---|---|---|",
        *(f"| {n['date']} | {n['rows']:,} | {n['runs']} | {n['videos']:,} |" for n in nights),
        "",
    ]
    if missed["confirmed"]:
        lines.append(f"Missed night {missed['date']}: confirmed (0 rows, 0 runs; every other date from "
                     f"{NIGHTS[0].isoformat()} to {NIGHTS[-1].isoformat()} has observations)")
    else:
        others = ", ".join(missed["other_dates_without_observations"]) or "none"
        lines.append(f"Missed night {missed['date']}: NOT confirmed ({missed['rows']} rows, {missed['runs']} runs on "
                     f"{missed['date']}; other dates without observations: {others}). Record this under "
                     f"\"Amendments\" in {PLAN}.")
    return "\n".join(lines) + "\n"


# Command line ---------------------------------------------------------------------------------

def _print(text: str) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(text, end="")


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None,
         connect: Callable[..., Any] | None = None, environ: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export c1.training_observations once, for the fresh-week test.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="print counts only; export nothing")
    mode.add_argument("--verify", metavar="DIR", help="check an existing export against its manifest; no connection")
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    try:
        if args.verify:
            manifest, table = verify_export(Path(args.verify))
            _print(f"OK {manifest['freeze_id']}: {manifest['rows']} rows, {manifest['channels']} channels, "
                   f"content {manifest['content_sha256']}\n" + report(manifest, table))
            return 0
        now = now or datetime.now(timezone.utc)
        check_cutoff_passed(now)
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
        print(f"fresh-week export refused: {exc}", file=sys.stderr)
        return 2
    _print(report(manifest, table))
    return 0


if __name__ == "__main__":
    sys.exit(main())
