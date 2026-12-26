# Component 3: Reproduction Guide

This guide is for a new researcher reproducing Component 3. The commands are the ones that exist in the repository.

- **Windows PowerShell** (as used for the reported runs): `.venv\Scripts\python.exe -m …`
- **macOS / Linux:** activate the virtual environment, then use `python -m …`

## 1. Environment setup

**Quick setup (one command).** After cloning, run `python scripts/setup_env.py`. It creates `.venv`, installs the pinned versions from `requirements-lock.txt` plus the project, creates `.env` from `.env.example` if there is no `.env` (an existing one is never read), and checks that the paper snapshot data is in `data/`. Add `--frontend` to also install the dashboard packages, or `--check` to only report what is missing. The manual steps below do the same thing.

Prerequisites: Python 3.10 or later (the reported runs used 3.13.2), Node.js 18 or later, Git, and about 2 GB of free disk space.

```powershell
git clone <repository-url>
cd J26-DS-334-Growth-Intelligence
python -m venv .venv
.venv\Scripts\activate                    # macOS/Linux: source .venv/bin/activate
```

## 2. Dependency installation

```powershell
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU PyTorch first
pip install -r requirements.txt
pip install -e .
cd frontend; npm install; cd ..
```

`requirements.txt` gives minimum versions. For an **exact** reproduction of the reported runs, install the pinned versions instead: `pip install -r requirements-lock.txt` and then `pip install -e .` (Python 3.13.2; the file includes PyTorch's CPU package index). Each experiment manifest also records its versions. The first topic run downloads `intfloat/multilingual-e5-small` (~470 MB) at the pinned revision.

## 3. Configuration

```powershell
Copy-Item .env.example .env               # macOS/Linux: cp .env.example .env
```

Fill in `.env`, which must never be committed:
- `YOUTUBE_API_KEY`
- `COMMENTER_HASH_SALT`: use the team's salt to reproduce the same pseudonyms
- `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_DB_URL`
- optionally `VITE_API_URL`

## 4. API configuration

- **YouTube key:** see [../architecture/youtube_api.md](../architecture/youtube_api.md).
- **Database:** see [../architecture/supabase.md](../architecture/supabase.md). Create the tables once with:

  ```powershell
  .venv\Scripts\python.exe -m shared.database.migrate
  ```

## 5–6. Data collection and snapshot creation

```powershell
.venv\Scripts\python.exe -m shared.data_collection.run_collection --max-videos 50 --snapshot
```

This creates a new `rs-<time>` research snapshot.
- **Exit code 1 means some items failed.** Read the run log in `data/raw/collection_runs/` and do not treat that snapshot as complete.
- **Without API access:** use an existing snapshot instead.
- **Pipeline only, no API calls:** `.venv\Scripts\python.exe -m research.component_3.pilot --config config/experiments/component_3_full.json --snapshot rs-…` runs every stage with timings on a snapshot created by the runner.

## 7. Processing

```powershell
.venv\Scripts\python.exe -m research.component_3.preprocessing.research_dataset
.venv\Scripts\python.exe -m research.component_3.model.topic_similarity --topics 10
```

## 8. Graph construction

```powershell
.venv\Scripts\python.exe -m research.component_3.preprocessing.hetero_graph --topic-run latest
.venv\Scripts\python.exe -m research.component_3.preprocessing.graph_features
```

Check that the graph output reports `topic 10` and `has_topic` > 0. Without `--topic-run`, the graph has no topic nodes and the VTV metapath is unused.

## 9. Model execution

```powershell
.venv\Scripts\python.exe -m research.component_3.model.metapath2vec
.venv\Scripts\python.exe -m research.component_3.model.hgt
.venv\Scripts\python.exe -m research.component_3.model.ppr_diffusion
```

## 10. Scoring

```powershell
.venv\Scripts\python.exe -m research.component_3.model.audience_bridge
# ablations (documented variants, not replacements):
.venv\Scripts\python.exe -m research.component_3.model.audience_bridge --embedding-source hgt
.venv\Scripts\python.exe -m research.component_3.model.audience_bridge --weights 0.5 0 0.5 --embedding-source none
```

## 11. Baselines

```powershell
.venv\Scripts\python.exe -m research.component_3.model.baselines louvain
.venv\Scripts\python.exe -m research.component_3.model.baselines node2vec
```

## 12. Evaluation and explanations

```powershell
.venv\Scripts\python.exe -m research.component_3.evaluation.evaluate                 # full: can take hours
.venv\Scripts\python.exe -m research.component_3.evaluation.evaluate --skip-sparse   # quick, no robustness
.venv\Scripts\python.exe -m research.component_3.explainability.explain
.venv\Scripts\python.exe -m research.component_3.findings --snapshot rs-20261010T081534Z   # report from stored artifacts
```

- Every stage takes `--snapshot rs-…`; the default is the latest snapshot.
- Results are write-once: re-running with identical inputs reproduces the same experiment ID.
- Keep the machine awake during a full evaluation (Finding 1).

## 12a. Trust experiments and forward tests (the paper's results)

Always pass `--snapshot`. The paper uses `rs-20261210T171708Z`. Run the commands **one at a time**: the scenario experiments need about 1 GB of memory each and take hours. An interrupted run continues from `data/cache/component_3_scenarios/` when the same command is started again.

```powershell
$S = "rs-20261210T171708Z"
.venv\Scripts\python.exe -m research.component_3.evaluation.significance --snapshot $S              # about 30 s
.venv\Scripts\python.exe -m research.component_3.evaluation.significance --snapshot $S --filtered
.venv\Scripts\python.exe -m research.component_3.evaluation.link_prediction --snapshot $S           # hours
.venv\Scripts\python.exe -m research.component_3.evaluation.bot_injection --snapshot $S --targets 8 --bot-counts 5 20 100 --bot-shares --jobs 1
.venv\Scripts\python.exe -m research.component_3.evaluation.forward_links --snapshot $S             # pre-registered
.venv\Scripts\python.exe -m research.component_3.evaluation.variant_checks --snapshot $S --targets 8 --bot-counts 5 20 100 --bot-shares
.venv\Scripts\python.exe -m research.component_3.evaluation.pair_growth --snapshot $S               # pre-registered
```

The two pre-registrations are [component3_preregistration.md](component3_preregistration.md) and [component3_preregistration_pair_growth.md](component3_preregistration_pair_growth.md). Results and their meaning are in [trust_experiments.md](../architecture/trust_experiments.md).

**What to expect.** Every run is deterministic: fixed seeds and write-once storage. With the same snapshot, code and library versions, you get the same experiment id and the same tables. If a run already exists with different tables, saving it is refused. Each `run.json` records the git commit, whether there were uncommitted changes, and the Python and library versions (`provenance`; runs made before 2026-12-16 do not have it).

## 12b. Paper tables

```powershell
.venv\Scripts\python.exe -m research.component_3.reproduce              # all paper tables from the stored runs
.venv\Scripts\python.exe -m research.component_3.reproduce --commands   # the command behind each run
.venv\Scripts\python.exe -m research.component_3.reproduce --figures    # tables plus the paper figures
```

- `--figures` also draws seven figures from the same checked tables, as PNG (slides) and PDF (paper), in `research/component_3/results/<snapshot>/figures/`: significant pairs (observed vs expected), hidden links, the forward test, the fake-account attack, pair growth, less data, and filter sensitivity. Bridge score 2.1 is the blue bar or line; the other methods are grey or have their own fixed colour.

- The script loads the runs listed in `PAPER_RUNS` in `research/component_3/reproduce.py`, checks every table against its checksum in `run.json`, and writes `research/component_3/results/<snapshot>/tables.md` plus one CSV per table.
- Copy numbers into the thesis or paper from `tables.md`, never by hand from a terminal.
- When a run is redone, change its id in `PAPER_RUNS`.

**Data access.** The raw comments are not published. They are personal data under the YouTube API terms and the project's ethics rules. A researcher outside the team can reproduce the method on a newly collected snapshot (sections 5–12a), but not the exact numbers.

## 13. Backend

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000    # docs: http://localhost:8000/docs
```

## 14. Dashboard

Run this in a second terminal:

```powershell
cd frontend; npm run dev                                                     # http://localhost:5173
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/backend tests/component_3 tests/integration -q
cd frontend; npx tsc -b; npx vitest run
```

Tests use synthetic data and never call the YouTube API or production Supabase. One pilot preflight test requires at least 1 GB of free disk space.

On GitHub, `.github/workflows/component3-tests.yml` runs the Component 3 Python tests and the dashboard type check, build and tests on every push and pull request that touches Component 3.
