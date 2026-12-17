"""Write-once storage for the Component 3 trust experiments (significance, bot injection, link prediction).

data/processed/component_3/<snapshot_id>/<kind>/<experiment_id>/ holds one Parquet file per table and
``run.json``. Saving the same experiment again is accepted only when the tables are identical.

``run.json`` also records where a result came from (``provenance``): the git commit, whether the working tree had
uncommitted changes, and the Python and key library versions. It is recorded, never part of the experiment id.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

import pandas as pd

from research.component_3.preprocessing import hetero_graph as hg
from shared.utils.parquet_io import read_dataset, write_dataset

RUN_FILE = "run.json"
PACKAGES = ("numpy", "pandas", "scipy", "scikit-learn", "networkx", "torch", "torch-geometric", "sentence-transformers",
            "pyarrow", "duckdb")
ROOT = Path(__file__).resolve().parents[3]


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def provenance() -> dict[str, Any]:
    """Code and environment a result was made with. Missing values are None (e.g. no git on the machine)."""
    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = None
    status = _git("status", "--porcelain", "--untracked-files=no")
    return {"git_commit": _git("rev-parse", "HEAD"), "git_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
            "uncommitted_changes": None if status is None else bool(status),
            "python": platform.python_version(), "platform": platform.platform(), "packages": versions}


def experiment_id(prefix: str, payload: dict[str, Any]) -> str:
    text = json.dumps(payload, sort_keys=True, default=str)
    return f"{prefix}-{hashlib.sha256(text.encode()).hexdigest()[:12]}"


def experiment_dir(snapshot_id: str, kind: str, eid: str) -> Path:
    return hg.graph_dir(snapshot_id).parent / kind / eid


def digest(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False, float_format="%.12g", lineterminator="\n").encode()).hexdigest()


def save(snapshot_id: str, kind: str, eid: str, tables: dict[str, pd.DataFrame], metadata: dict[str, Any]) -> Path:
    target = experiment_dir(snapshot_id, kind, eid)
    digests = {name: digest(df) for name, df in tables.items()}
    if (target / RUN_FILE).is_file():
        stored = json.loads((target / RUN_FILE).read_text(encoding="utf-8"))
        if stored.get("table_sha256") == digests:
            return target
        raise FileExistsError(f"experiment {eid} already exists with different results")
    staging = target.with_name(f".{target.name}.staging")
    for name, df in tables.items():
        write_dataset(df, staging / f"{name}.parquet", overwrite=True)
    meta = {**metadata, "experiment_id": eid, "snapshot_id": snapshot_id, "table_sha256": digests,
            "provenance": provenance()}
    (staging / RUN_FILE).write_text(json.dumps(meta, indent=2, default=str) + "\n", encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staging, target)
    return target


def load(directory: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    meta = json.loads((directory / RUN_FILE).read_text(encoding="utf-8"))
    return {name: read_dataset(directory / f"{name}.parquet") for name in meta["table_sha256"]}, meta
