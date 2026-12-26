"""Set up the project environment in one command.

    python scripts/setup_env.py              # create .venv, install the locked packages and the project
    python scripts/setup_env.py --check      # only report what is missing; change nothing
    python scripts/setup_env.py --frontend   # also install the dashboard packages (npm ci)

Steps: check the Python version, create .venv if it is missing, install requirements-lock.txt (CPU PyTorch,
exact versions used for the paper results) and the project itself (pip install -e .), copy .env.example to .env
if there is no .env yet (an existing .env is never read or changed), and check that the paper's snapshot data
is present. The data folder is not in git: copy it from your backup into data/ before running reproduce.
Run with any Python 3.10+; the packages go into .venv, not into the Python that runs this script.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
LOCK = ROOT / "requirements-lock.txt"
MIN_PYTHON = (3, 10)
PAPER_PYTHON = (3, 13)
SNAPSHOT = "rs-20261210T171708Z"


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(cmd: list[str], cwd: Path = ROOT) -> None:
    print("  $ " + " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def check_python() -> bool:
    v = sys.version_info[:2]
    if v < MIN_PYTHON:
        print(f"[fail] Python {v[0]}.{v[1]} is too old; install Python {PAPER_PYTHON[0]}.{PAPER_PYTHON[1]}.")
        return False
    note = "" if v == PAPER_PYTHON else f" (paper results used {PAPER_PYTHON[0]}.{PAPER_PYTHON[1]})"
    print(f"[ok]   Python {v[0]}.{v[1]}{note}")
    return True


def ensure_venv(check: bool) -> bool:
    if venv_python().is_file():
        print(f"[ok]   virtual environment {VENV.name}/")
        return True
    if check:
        print(f"[todo] no {VENV.name}/ yet")
        return False
    print(f"[..]   creating {VENV.name}/")
    venv.EnvBuilder(with_pip=True).create(VENV)
    return True


def packages_ok() -> bool:
    if not venv_python().is_file():
        return False
    probe = "import numpy, pandas, torch, torch_geometric, sentence_transformers, research.component_3"
    return subprocess.run([str(venv_python()), "-c", probe], cwd=ROOT, capture_output=True).returncode == 0


def ensure_packages(check: bool) -> bool:
    if packages_ok():
        print("[ok]   packages installed and the project imports")
        return True
    if check:
        print("[todo] packages missing (run without --check to install)")
        return False
    py = str(venv_python())
    run([py, "-m", "pip", "install", "--upgrade", "pip"])
    run([py, "-m", "pip", "install", "-r", str(LOCK)])
    run([py, "-m", "pip", "install", "-e", ".", "--no-deps"])
    ok = packages_ok()
    print("[ok]   packages installed" if ok else "[fail] packages installed but the project does not import")
    return ok


def ensure_env_file(check: bool) -> bool:
    env, example = ROOT / ".env", ROOT / ".env.example"
    if env.is_file():
        print("[ok]   .env exists (not read)")
        return True
    if check or not example.is_file():
        print("[todo] no .env: copy .env.example to .env and fill in your keys")
        return False
    shutil.copyfile(example, env)
    print("[ok]   created .env from .env.example: open it and fill in your keys")
    return True


def check_data() -> bool:
    snap = ROOT / "data" / "processed" / "component_3" / SNAPSHOT
    if snap.is_dir():
        print(f"[ok]   paper snapshot data {SNAPSHOT}")
        return True
    print(f"[todo] no data for {SNAPSHOT}: copy your data backup into data/ (it is not in git)")
    return False


def ensure_frontend(check: bool) -> bool:
    front = ROOT / "frontend"
    if (front / "node_modules").is_dir():
        print("[ok]   dashboard packages (frontend/node_modules)")
        return True
    if check:
        print("[todo] dashboard packages missing (run with --frontend)")
        return False
    npm = shutil.which("npm")
    if not npm:
        print("[fail] npm not found: install Node.js 24")
        return False
    run([npm, "ci"], cwd=front)
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="setup_env", description="Set up the project environment.")
    ap.add_argument("--check", action="store_true", help="only report; change nothing")
    ap.add_argument("--frontend", action="store_true", help="also install the dashboard packages")
    args = ap.parse_args(argv)
    if not check_python():
        return 1
    try:
        results = [ensure_venv(args.check), ensure_packages(args.check), ensure_env_file(args.check), check_data()]
        if args.frontend:
            results.append(ensure_frontend(args.check))
    except subprocess.CalledProcessError as exc:
        print(f"[fail] command failed with exit code {exc.returncode}: {' '.join(map(str, exc.cmd))}")
        return 1
    if all(results):
        print("\nReady. Rebuild the paper tables and figures with:\n"
              f"  {venv_python().relative_to(ROOT)} -m research.component_3.reproduce --figures")
        return 0
    print("\nSome steps need attention (see [todo] / [fail] above).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
