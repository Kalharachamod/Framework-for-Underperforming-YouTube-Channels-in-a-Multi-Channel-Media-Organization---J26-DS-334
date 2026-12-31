# Component 1 model data

Model code reads collected data only through `c1.training_observations` (Derana,
the non-holdout organization: 18 owned channels), logged in as `c1_model_reader`
through `C1_MODEL_DB_URL`. The 23 Capital Maharaja channels are the holdout and
reach model code only through `c1.evaluation_observations`, at evaluation time.

## Access model

- `002b_access.sql` granted `c1_model_reader` SELECT on both model views.
  `008_model_reader_training_only.sql` revokes the holdout view, so during
  modelling the database itself refuses holdout reads.
- `009_model_reader_grant_evaluation.sql` restores it. Run it only at evaluation
  time, after the final model, the freeze manifest it was trained on and their
  hashes are recorded.
- Both views are owner-rights barrier views; the reader has no base-table
  privilege and cannot bypass the holdout filter.

## Run order (you run each step yourself)

1. **Apply 008.** In the Supabase SQL Editor (as `postgres`, which can still
   `SET ROLE c1_owner` because 005 has not been run) run
   `research/component_1/sql/008_model_reader_training_only.sql`. It raises an
   exception and rolls back unless the reader ends up with training access only.
2. **Create a password in a private file outside the repository** (PowerShell):

   ```powershell
   $bytes = New-Object byte[] 32
   [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
   -join ($bytes | ForEach-Object { $_.ToString('x2') }) | Set-Content -NoNewline -Encoding ascii C:\Users\acer\c1_model_pw.txt
   ```

   This is 64 lowercase hex characters, so it needs no URL encoding.
3. **Compute a SCRAM-SHA-256 verifier locally** with the Python standard library
   (from the repository root). Only the verifier is printed; the password never
   leaves the file:

   ```powershell
   $env:C1_PW_FILE = 'C:\Users\acer\c1_model_pw.txt'
   @'
   import base64, hashlib, hmac, os, pathlib
   password = pathlib.Path(os.environ["C1_PW_FILE"]).read_text(encoding="ascii").strip().encode()
   salt, iterations = os.urandom(16), 4096
   salted = hashlib.pbkdf2_hmac("sha256", password, salt, iterations)
   client_key = hmac.new(salted, b"Client Key", "sha256").digest()
   server_key = hmac.new(salted, b"Server Key", "sha256").digest()
   b64 = lambda b: base64.b64encode(b).decode()
   print(f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(hashlib.sha256(client_key).digest())}:{b64(server_key)}")
   '@ | .venv\Scripts\python.exe -I -
   Remove-Item Env:C1_PW_FILE
   ```

4. **Set the verifier** in the Supabase SQL Editor (paste the whole printed line):

   ```sql
   ALTER ROLE c1_model_reader PASSWORD 'SCRAM-SHA-256$4096:…';
   ```

   The server stores the verifier as given; the plain password is never sent.
   Optional: `ALTER ROLE c1_model_reader CONNECTION LIMIT 2;` (the role has no
   limit today; the freeze needs one connection).
5. **Run the read-only check as the reader** through the session pooler with
   Docker psql:

   ```powershell
   $env:PGPASSWORD = (Get-Content -Raw C:\Users\acer\c1_model_pw.txt).Trim()
   $check = (Resolve-Path research/component_1/sql/007_model_reader_check.sql).Path
   try {
     docker run --rm -e PGPASSWORD --mount "type=bind,source=$check,target=/check/007_model_reader_check.sql,readonly" postgres:17 `
       psql "host=aws-0-ap-southeast-1.pooler.supabase.com port=5432 dbname=postgres user=c1_model_reader.kbukuimdsnlcmtkozzuh sslmode=require" `
       -v ON_ERROR_STOP=1 -f /check/007_model_reader_check.sql
   } finally {
     Remove-Item Env:PGPASSWORD
   }
   ```

   Expect `login_role = c1_model_reader`, `training_select_expected_true = t`,
   `evaluation_select_expected_false = f`,
   `c1_selectable_expected_training_only = training_observations`,
   `c1_writable_expected_0 = 0`, 15 columns, 18 channel rows all `derana`,
   `channels_expected_18 = 18`, `organizations_expected_derana = derana` and
   `duplicate_observations_expected_0 = 0`. Review `db_temp_review` and
   `other_schemas_readable_review` as for the dashboard reader.
6. **Add this line to your local root `.env` yourself:**

   ```text
   C1_MODEL_DB_URL=postgresql://c1_model_reader.kbukuimdsnlcmtkozzuh:<password>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```

## Freezing the training data

`research/component_1/preprocessing/freeze.py` exports `c1.training_observations`
to Parquet under `research/component_1/results/` (git-ignored) with a
`manifest.json`. It accepts only a `c1_model_reader` URL with
`sslmode=require` or `verify-full`, checks `current_user`, reads in one
REPEATABLE READ, READ ONLY transaction (always rolled back), and refuses to
write unless: exported rows equal the view's count in the same snapshot, the
only organization is `derana`, `(video_id, observed_at)` is unique, and every
observation is before the cutoff. Rows are sorted by `video_id` (byte order) and
`observed_at`.

| Mode | Cutoff (exclusive) | Folder | Overwrite |
|---|---|---|---|
| real (default) | 2026-12-14 00:00 Asia/Colombo = 2026-12-13 18:30 UTC; refused before then | `results/freeze_2026-12-13/` (or `--out` under `results/`) | never |
| `--practice` | now, to the second | `results/practice/` only | replaced each run |

The manifest records the cutoff, export time, git commit, rows, channels,
videos, runs, first/last observation, per-channel counts, columns and types,
the Parquet file's SHA-256 and a content SHA-256 (canonical JSON per row,
independent of the Parquet encoding), and library versions. A practice
manifest has `"practice": true` and `"note": "practice data: not for
reporting"`. Model code reads only through `load_frozen()`, which verifies both
hashes and refuses practice data unless called with `allow_practice=True`.

Run it from the repository root. The URL is copied from `.env` into this shell
session only and never printed:

```powershell
$env:C1_MODEL_DB_URL = (Select-String -Path .env -Pattern '^C1_MODEL_DB_URL=').Line -replace '^C1_MODEL_DB_URL=', ''
try {
  .venv\Scripts\python.exe -I -B research/component_1/preprocessing/freeze.py --practice   # this week
  # .venv\Scripts\python.exe -I -B research/component_1/preprocessing/freeze.py            # on or after 14 Dec
} finally {
  Remove-Item Env:C1_MODEL_DB_URL
}
.venv\Scripts\python.exe -I -B research/component_1/preprocessing/freeze.py --verify research/component_1/results/freeze_2026-12-13
```

After the real freeze, record its totals and both hashes here (no per-channel
data):

| Freeze | Rows | Channels | Videos | Runs | Parquet SHA-256 | Content SHA-256 |
|---|---|---|---|---|---|---|
| freeze_2026-12-13 | 176,072 | 14 | 7,220 | 54 | `3b869b9bdb48626cef649a62c370d54b54df40ee127f5d55e284d8833f78daea` | `cdee5c153a4736fca16fd30fcc6de3880cb2d852153ada3a9d8ce4f3837aae00` |

Recorded 28 Dec 2026 from the manifest, after `freeze.py --verify` passed (exported
14 Dec 2026 02:59 UTC, commit `3a9aedb`, organizations `derana` only, observations
20 Oct to 12 Dec 2026 UTC). 14 of the 18 owned channels have observations.

**Final models used by the holdout test** (run 4, `run4_final/models/`, XGBoost; each
trained on the 3,441 labelled videos published before 22 Nov 2026). Recorded 28 Dec 2026,
before any holdout data was read; `holdout.py` refuses unless these hashes are here.

| File | Channel | SHA-256 |
|---|---|---|
| `models/index.csv` | — | `bd5b4b3911a9c51071977383d13e17787c89cd0c4a9e7714d51a8ec23fe49f76` |
| `models/traditional_pooled__all_channels.json` | all channels | `c7c55e07847dd9cac489d9db0c98acc08c834a19831110edb9a5cfdec230c735` |
| `models/similarity_weighted__UC11bd3xGXwzf_naIePO1n4g.json` | Ada Derana Tamil | `cebd6ee8ffd44e7fae2ca395335230091e50db0cbc636a7f780d76715f982013` |
| `models/similarity_weighted__UCCK3OZi788Ok44K97WAhLKQ.json` | Ada Derana | `3ed69d569db41aee749869a2bf5f6b273b2d6486e62d56b2071667ade48801f1` |
| `models/similarity_weighted__UCOPPH1_whpThgY6e7r3qg-w.json` | FM Derana | `51a7707822779926bdc376ed992c44d8648851fe5b675c8d22ca5815c3c7eb47` |
| `models/similarity_weighted__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | TV Derana | `906fec206847976d2b81e54dba47e2ad94b686a9c4a9df1ada47a8fd45db7017` |
| `models/similarity_weighted__UCV1NPkc2O0YZBtx_rhDkicw.json` | Ada Derana Education | `8d3b761e36efff4afb982e94faf716e3b7cb77a1704b4dbb137203be6b8e6678` |
| `models/similarity_weighted__UCVsi4vIpAcKl825aPQV4IjA.json` | Pulse.lk | `bae8517e9eece1aa0991efc2317cc3039d86aa22f6481289a1542cdf33f0b4dd` |
| `models/similarity_weighted__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | Ada Derana News Channel | `bc8c494d23230f4db5b112834f68d32015b79b02fc728aa1bfe6e61a30520886` |
| `models/similarity_weighted__UCbkMFGQ_RWIf0OiYeOpf6Ng.json` | TV Derana LIVE | `91a0e0bd3b992eb17109d745bbe331d4cbea38d30d9ae8255d6822a2123d5902` |
| `models/similarity_weighted__UCs8gVM6lPhRZk3L_zZmedpw.json` | Dream Star | `aed89e0b5552bf61d6c68f8e05d614c5d72c112dc0a23f68ddeba3bed5566609` |
| `models/similarity_weighted__UCuOtdpOPjHeoEAT4i44mVOg.json` | Ada Derana News Channel \| English | `14f54c1bb72ed623f155006538845de4f3a1377ae5aaa1ea2db5aac4b5168758` |

## Holdout export (Refinement 3)

Rules: `component_1_refinement_plan.md`, "Holdout test: pre-registered".
`research/component_1/preprocessing/evaluation_freeze.py` reads
`c1.evaluation_observations` with the checks of `freeze.py` (reader role, TLS, one
REPEATABLE READ, READ ONLY transaction always rolled back, row count, cutoff
14 Dec 2026 00:00 Colombo, unique observations), refuses any organization other than
`capital_maharaja`, and writes `results/evaluation_2026-12-13/` once. `--check` prints
counts only (organization, channels, rows) and exports nothing; `--verify` checks an
export without connecting. No Docker is needed.

After the export, record its totals and both hashes here, **before** `holdout.py` is
run; `holdout.py` refuses until they are written in this table:

| Export | Rows | Channels | Videos | Runs | Parquet SHA-256 | Content SHA-256 |
|---|---|---|---|---|---|---|
| evaluation_2026-12-13 | 138,586 | 15 | 5,984 | 54 | `67c0e95551c596e071292748dbb85fd0543db3ae44f6acf3024f1cef216b1e7b` | `52b2059a892d7eb2daac3accfd0bf841e5460814fa7e66545f1c05e9094168c4` |

Recorded 28 Dec 2026 from the manifest only, after `evaluation_freeze.py --verify`
passed and before `holdout.py` was run. 009 was run before the export and 008 again
after it, both on 28 Dec 2026, so the model reader is back to training access only.
The export was made at 28 Dec 2026 10:05 UTC from commit `84ef9f3` (the pushed
pre-registration). Its organizations are `capital_maharaja` only, its cutoff is
14 Dec 2026 00:00 Colombo, and its observations run from 20 Oct to 12 Dec 2026 UTC.
15 of the 23 holdout channels have observations before the cutoff.

## Label and feature rules

From the Data Analysis Report, Section 3:

> "The channel baseline B(c, a) is the median of log v over channel c's videos
> whose age-a window closed before the prediction date, so no future data is
> used. Videos with no snapshot inside the window are excluded, not imputed."

### Labels (`research/component_1/preprocessing/labels.py`)

| Setting | Value |
|---|---|
| Ages a | 7, 14 and 30 days |
| Views at age a | snapshot nearest `published_at + a days`, at most 1 day away, both ends included; a tie takes the earlier snapshot; snapshots without a view count are not used |
| log v | `log10(1 + views)` (the report log10-transforms all counts) |
| Prediction date | `published_at` |
| Window closes | `published_at + a days + 1 day`; "before the prediction date" is strict (`<`) |
| Censored | a window that has not closed before the freeze cutoff is excluded at that age |
| B(c, a) | median of log v over channel c's own videos with an included age-a value whose window closed before the prediction date |
| q75(c, a) | 75th percentile of the same values (numpy linear interpolation) |
| MIN_PRIOR | 5: with fewer earlier videos there is no baseline and no label |
| above_baseline | log v > B(c, a) |
| top_quartile | log v > q75(c, a) |

`label_table()` keeps every video and age with a status (`ok`,
`no_published_at`, `censored`, `no_snapshot`, `insufficient_history`);
`make_labels()` returns the `ok` rows only; `exclusion_report()` counts rows per
age and status for the report.

### Features (`research/component_1/preprocessing/features.py`)

Known at publish time only; one row per video. No view, like or comment count
of the video itself is used.

| Feature | Rule |
|---|---|
| `duration_seconds`, `category_id` | current values in `c1.videos` (a category edited after upload is a known limitation) |
| `duration_bucket` | `short` if ≤ 60 s (the report's short-form rule), `long` above, `unknown` if missing |
| `publish_hour`, `publish_weekday` | in Asia/Colombo (UTC+05:30, no daylight saving); weekday 0 = Monday |
| `days_since_previous_upload` | gap to the channel's previous upload in the data, in days |
| `is_first_in_data` | the channel's first video in the data (gap NaN; uploads before the admission cutoff are not collected) |
| `size_band` | latest subscriber snapshot at or before `published_at`: small < 50,000; medium 50,000–500,000; large > 500,000 |
| `size_band_backfilled` | documented exception: a video published before the channel's first snapshot (before 21 Oct 2026) takes the earliest snapshot; the bands are wide |
| `baseline_a`, `n_prior_a` (a = 7, 14, 30) | B(c, a) and its count at `published_at`, computed by `labels.prior_baselines()`, the same function the labels use |

### No-leakage tests (synthetic data only)

- `test_c1_labels.py`: for every video, baselines recomputed from only the
  observations made before its publication are identical; scaling every later
  view count by 1,000 and adding later uploads changes no earlier baseline; a
  window closing exactly at the prediction date is not counted.
- `test_c1_features.py`: for every video, features recomputed after replacing
  everything observed after its publication and removing later uploads are
  identical. Only `size_band` is exempt, and only where
  `size_band_backfilled` is true; the test asserts the flag is set exactly for
  videos published before their channel's first snapshot.

## Learning strategy comparison

`research/component_1/modeling/` compares the learning strategies on the frozen
data. It reads only `load_frozen()` and writes to
`research/component_1/results/modeling/<freeze_id>/` (git-ignored). Packages:
`research/component_1/requirements-modeling.txt`.

| Run | Output folder | Status |
|---|---|---|
| Run 1 | `run1_exploratory/` | Exploratory only. It scored the test period once, with default LightGBM settings, and only the similarity strategy had B\*. Code: commit `ba60cae`. Its test scores are not used for any design choice and are not the final result |
| Run 2 | `run2_validation/` | LightGBM design and tuning on the validation period only. Every observation from the test start on is dropped before the dataset is built. Code: commit `9e2255b` |
| Run 3 | `run3_algorithms/` | The run 2 setup, also on the validation period only, with four algorithms, plus the cold-start evaluation and the bootstrap intervals |
| Run 4 | `run4_final/` | The final run. It scores the test period once, with `final_run_settings` of `run3_algorithms/settings.json` |

**The test period was seen once before the final run:** run 1 scored it before the
strategies were redesigned. Runs 2 and 3 did not read it, but the redesign was made
by people who had seen run 1's test scores. Every report of the run 4 results must
say so.

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/tuning.py   # run 3, about 30 minutes
.venv\Scripts\python.exe -I -B research/component_1/modeling/final.py    # run 4, once; refuses if run4_final/ exists
```

### Primary metric (fixed on 14 December 2026)

The primary metric is the **mean per-channel ROC-AUC**: the unweighted mean of
the ROC-AUC of each channel with at least 10 scored videos and both classes. The
research question is channel-specific, because each video is compared with its
own channel's baseline. Overall ROC-AUC and PR-AUC (average precision) are
secondary.

It was fixed after the run 2 validation results were known and before the final
run. In run 2 the two ROC-AUC measures ranked the strategies differently, so the
final report must say when this choice was made. It does not change again.

### Decisions before the final run (fixed on 14 December 2026)

Both were fixed after the run 3 validation results and before run 4 scored the
test period.

1. The main algorithm is **XGBoost**, because it has the highest validation
   average of the primary metric across the three main strategies
   (`channel_only`, `traditional_pooled`, `similarity_weighted`). LightGBM,
   Random Forest and logistic regression are secondary.
2. Settings are still chosen by the run 2 rule, overall ROC-AUC averaged over
   the folds.

### Periods

By `published_at`, not shuffled; Asia/Colombo midnights; first day included,
last day excluded. They are the run 1 periods, chosen from publish dates only.

| Period | From | Before |
|---|---|---|
| Training (runs 2 and 3, validation table) | — | 7 Nov 2026 |
| Validation | 15 Nov 2026 | 22 Nov 2026 |
| Training (run 4) | — | 22 Nov 2026 |
| Test (read in runs 1 and 4 only) | 30 Nov 2026 | — |

A label window closes 8 days after publication, so the gaps keep every training
label known before the next period starts. The final models train on every
labelled video whose window closes before the test start: training, validation and
the gap between them. A test video is scored if its own window closed before the
freeze cutoff. Tuning uses three rolling folds, each
trained on the videos published at least 8 days before the fold starts:

| Fold | Trained on videos before | Scored on |
|---|---|---|
| 1 | 28 Oct 2026 | 5–9 Nov 2026 |
| 2 | 2 Nov 2026 | 10–14 Nov 2026 |
| 3 | 7 Nov 2026 | 15–21 Nov 2026 (the validation period) |

### Strategies

| Setting | Value |
|---|---|
| Label | `above_baseline` at 7 days |
| Inputs | the same publish-time features for every strategy, including the channel's own baseline `baseline_7`; no channel id |
| `channel_only` | one model per channel; fewer than 20 training videos or one class: the channel's training positive rate; no training videos: the rate over all channels. Flagged in `source` |
| `traditional_pooled` | one model on all channels, equal weights |
| `similarity_weighted` | one model per target channel: own videos weight 1, every other channel α + (1 − α)·s, s = similarity clipped to [0, 1]. With k = 3 only the 3 most similar channels keep their s; the others have s = 0. α = 1 is traditional pooling |
| `traditional_pooled_bstar`, `similarity_weighted_bstar` | ablation: the same strategies with B\* as one more input |
| `b_star` | B\* = λ·B(own) + (1 − λ)·Σ w·B(neighbour), λ = n/(n + 10), n = `n_prior_7`, over the 3 most similar channels, w normalised to sum to 1, every B at the video's own `published_at` |
| Tuned for `similarity_weighted*` | α 0, 0.25, 0.5, 0.75 and k 3, all, for every algorithm setting |

### Algorithms (`modeling/algorithms.py`)

Every strategy runs with every algorithm, on the same folds and features. All
get the strategy's sample weights and seed 42.

| Algorithm | Tuned | Fixed |
|---|---|---|
| `lightgbm` | `num_leaves` 7, 15, 31; `min_child_samples` 5, 10, 20 | 100 trees, learning rate 0.1 (defaults) |
| `xgboost` | `max_depth` 2, 3, 4; `min_child_weight` 1, 5, 10 | 200 trees, learning rate 0.1 |
| `random_forest` | `max_depth` 4, 8, none; `min_samples_leaf` 5, 10, 20 | 300 trees |
| `logistic_regression` | `C` 0.01, 0.1, 1, 10 | L2 penalty |

LightGBM reads the categorical features directly; the others get one column per
category. The tree models handle missing values themselves. Logistic regression
gets the training mean plus a missing flag, and its inputs are standardized on
the rows each model is trained on.

### Channel similarity (profile v2)

Cosine on standardized features, recomputed for each fold from its own training
period. Neighbours must have training videos.

| Feature | Rule |
|---|---|
| `log_subscribers`, `log_videos`, `log_views_per_video` | latest channel snapshot before the training end |
| `short_share` | share of videos ≤ 60 s |
| `median_log_duration` | median of log10(1 + seconds) |
| `log_uploads_per_week` | uploads per week since the channel's first collected video (at least one week) |
| `category_<id>_share` | share of each category that holds at least 10% on average over channels |

All logs are log10(1 + x). The content features use only videos published before
the training end. A channel without a feature gets the mean of the channels.

### Choosing settings and reading the validation table

- Settings are compared by overall ROC-AUC averaged over folds; a tie takes the
  first, simplest setting.
- This rule is unchanged from run 2: settings are chosen by overall ROC-AUC,
  strategies are compared by the primary metric.
- The similarity strategies try 8 times as many settings as the others (72
  against 9; 32 against 4 for logistic regression). Choosing and scoring on the
  same videos would favour them, so the validation table uses settings chosen on
  folds 1 and 2 only.
- The settings for the final run are chosen on all three folds. Their fold
  scores are optimistic and are not a comparison between strategies.
- `bootstrap_intervals.csv` has paired 95% intervals of the primary metric for
  `similarity_weighted` against `traditional_pooled` and `channel_only`: 5,000
  resamples of the videos within each channel, the same videos for both
  strategies. The channels and trained models stay fixed, so the intervals do
  not cover other channels or other training data.

### Cold start (leave one channel out)

Each channel with at least 10 validation videos is scored once as if it had no
labelled history, with models trained on the other channels.

| Hidden | Kept |
|---|---|
| the channel's training videos and their labels | duration, category and publish times of its videos |
| its views, for every baseline and B\*, its own and other channels' | its channel snapshots (subscribers, videos, views) for the similarity profile and size band |
| its own baseline features `baseline_a` and `n_prior_a` | |

- `channel_only` has no own labels left, so every video gets the positive rate of
  the other channels. Its ROC-AUC is 0.5 by construction.
- B\* of the hidden channel is the neighbour baseline only.
- The own-baseline columns are left out of the cold-start models for all
  channels. No training video lacks `baseline_7`, so each library would fill the
  gap in its own way (LightGBM reads it as 0).
- The settings are those of the validation table. They were chosen on folds 1
  and 2 with all channels present, so the hidden channel had a small influence on
  the settings, never on the training rows.

`test_c1_modeling.py` (synthetic data only) checks that α = 1 gives the weights
and scores of traditional pooling for every algorithm; that the content features
ignore videos published from the training end on; that changing or removing
everything from the test start on changes nothing in tuning or cold start; that
each fold's inputs are the same when the data ends at the fold's start; and that
the validation table's settings do not depend on the validation labels. For cold
start it checks that no video or label of the hidden channel reaches training,
that new view counts for the hidden channel change no input or score, and that
its B\* equals the neighbour baseline.

### Final run (`modeling/final.py`)

- All four algorithms and all five strategies, with the saved settings. Nothing
  is chosen on the test period.
- The similarity profiles and B\* use the final training period (videos published
  before 22 Nov 2026). As always, the baselines of a video use only windows
  closed before its publication.
- The cold start is repeated on the test period, for channels with at least 10
  test videos.

| File in `run4_final/` | Content |
|---|---|
| `summary.md`, `test_metrics.csv`, `cold_start_metrics.csv`, `bootstrap_intervals.csv` | results |
| `test_predictions.csv`, `cold_start_predictions.csv` | one score per video, algorithm and strategy |
| `run.json` | settings, periods, versions, commit and the note on run 1 |
| `models/index.csv`, `models/*.json` | the trained XGBoost models: one for all channels (`traditional_pooled*`) or one per channel |
| `models/inputs_{base,bstar}_{train,test}.parquet` | the exact model inputs by `video_id`, for SHAP; `index.csv` says which one a model uses |

`test_c1_final.py` (synthetic data only) checks the training rows, that training
needs nothing observed from the test start on, that the test labels do not reach
the scores, that a second run is refused, and that the saved models reproduce the
scores from the saved inputs.

### Final results (run 4, 14 December 2026)

**The test period was seen once before, in run 1, before the strategies were
redesigned.** Trained on 3,441 labelled videos, tested on 634 (published 30 Nov to
5 Dec 2026, positive rate 0.383). Primary metric: mean per-channel ROC-AUC over
the 6 channels with at least 10 test videos.

| Algorithm | Strategy | Primary | ROC-AUC | PR-AUC | Cold start, primary |
|---|---|---|---|---|---|
| XGBoost (main) | `channel_only` | 0.660 | 0.706 | 0.627 | 0.500 |
| XGBoost (main) | `traditional_pooled` | 0.650 | 0.703 | 0.655 | 0.573 |
| XGBoost (main) | `similarity_weighted` | 0.702 | 0.705 | 0.661 | 0.586 |
| XGBoost (main) | `traditional_pooled_bstar` | 0.646 | 0.687 | 0.631 | 0.553 |
| XGBoost (main) | `similarity_weighted_bstar` | 0.666 | 0.685 | 0.623 | 0.561 |
| LightGBM | `channel_only` | 0.653 | 0.693 | 0.601 | 0.500 |
| LightGBM | `traditional_pooled` | 0.686 | 0.684 | 0.637 | 0.563 |
| LightGBM | `similarity_weighted` | 0.703 | 0.692 | 0.638 | 0.522 |
| LightGBM | `traditional_pooled_bstar` | 0.704 | 0.709 | 0.663 | 0.541 |
| LightGBM | `similarity_weighted_bstar` | 0.651 | 0.712 | 0.665 | 0.568 |
| Random Forest | `channel_only` | 0.681 | 0.675 | 0.613 | 0.500 |
| Random Forest | `traditional_pooled` | 0.723 | 0.698 | 0.653 | 0.661 |
| Random Forest | `similarity_weighted` | 0.694 | 0.675 | 0.615 | 0.552 |
| Random Forest | `traditional_pooled_bstar` | 0.724 | 0.690 | 0.630 | 0.692 |
| Random Forest | `similarity_weighted_bstar` | 0.716 | 0.685 | 0.629 | 0.632 |
| Logistic regression | `channel_only` | 0.707 | 0.635 | 0.566 | 0.500 |
| Logistic regression | `traditional_pooled` | 0.673 | 0.646 | 0.580 | 0.690 |
| Logistic regression | `similarity_weighted` | 0.678 | 0.635 | 0.568 | 0.698 |
| Logistic regression | `traditional_pooled_bstar` | 0.672 | 0.647 | 0.583 | 0.695 |
| Logistic regression | `similarity_weighted_bstar` | 0.678 | 0.643 | 0.579 | 0.693 |

Paired bootstrap differences in the primary metric, with 95% intervals:

| Evaluation | Algorithm | `similarity_weighted` − `traditional_pooled` | `similarity_weighted` − `channel_only` |
|---|---|---|---|
| Test | XGBoost (main) | +0.052 (-0.029 to 0.141) | +0.042 (-0.031 to 0.119) |
| Test | LightGBM | +0.017 (-0.070 to 0.105) | +0.050 (-0.050 to 0.144) |
| Test | Random Forest | -0.030 (-0.091 to 0.026) | +0.013 (-0.058 to 0.077) |
| Test | Logistic regression | +0.005 (-0.019 to 0.027) | -0.030 (-0.109 to 0.051) |
| Cold start | XGBoost (main) | +0.013 (-0.068 to 0.095) | +0.086 (0.005 to 0.163) |
| Cold start | LightGBM | -0.041 (-0.143 to 0.065) | +0.022 (-0.069 to 0.115) |
| Cold start | Random Forest | -0.109 (-0.203 to -0.013) | +0.052 (-0.041 to 0.140) |
| Cold start | Logistic regression | +0.009 (-0.014 to 0.038) | +0.198 (0.120 to 0.269) |

- With the main algorithm, `similarity_weighted` has the highest primary metric,
  but both intervals include 0, so the test does not show that it is better than
  `traditional_pooled` or `channel_only`.
- In cold start, XGBoost `similarity_weighted` is above `channel_only` (0.5 by
  construction) but not clearly above `traditional_pooled`. With Random Forest it
  is below `traditional_pooled`.
- The intervals are not corrected for the number of comparisons, and the
  validation and test means do not cover the same channels (7 and 6).

### Classification metrics (`modeling/classification.py`)

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/classification.py   # under a minute
```

The final XGBoost models on the 634 test videos, as a yes/no prediction of "above
baseline". Run 4 chose no threshold, so this was added after run 4 (14 December
2026). The rule below was fixed before any of these metrics was computed.

- The threshold of a strategy is the score with the highest F1 on the validation
  period (15 to 21 Nov 2026, 641 videos), one for all channels. Nothing is tuned on
  the test period.
- The validation scores come from the same strategy with its final settings, trained
  on the videos published before 7 Nov 2026. The saved final models cannot be used
  for this, because they were trained on the validation videos.
- The test scores are those saved by run 4; nothing is scored again.
- Precision, recall and F1 are those of the class "above baseline". The majority
  class baseline always predicts "not above baseline".

| Strategy | Threshold | Accuracy | Balanced accuracy | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| `channel_only` | 0.226 | 0.620 | 0.643 | 0.503 | 0.741 | 0.599 |
| `traditional_pooled` | 0.455 | 0.661 | 0.625 | 0.569 | 0.473 | 0.517 |
| `similarity_weighted` | 0.432 | 0.672 | 0.639 | 0.585 | 0.498 | 0.538 |
| `traditional_pooled_bstar` | 0.396 | 0.662 | 0.625 | 0.574 | 0.465 | 0.514 |
| `similarity_weighted_bstar` | 0.386 | 0.658 | 0.626 | 0.561 | 0.490 | 0.523 |
| Majority class | – | 0.617 | 0.500 | undefined | 0.000 | 0.000 |

- Accuracy is only 0.003 to 0.055 above the majority class, because 61.7% of the
  test videos are not above baseline. Balanced accuracy, 0.625 to 0.643 against
  0.500, shows better that the models have learned something.
- `similarity_weighted` has the highest accuracy and precision, `channel_only` the
  highest balanced accuracy, recall and F1. `channel_only` gets its recall by
  predicting "above baseline" for 56.5% of the videos; the others do so for 31% to
  33%.
- F1 has its own simple baseline: always predicting "above baseline" gives 0.554.
  Only `channel_only` is above it.
- The validation thresholds do not carry over well for the other four strategies.
  They predict "above baseline" for 46% to 64% of the validation videos but only
  31% to 33% of the test videos, which lowers their recall. The threshold was not
  changed for this.
- These are secondary metrics without intervals. The primary metric stays the mean
  per-channel ROC-AUC, and the note that run 1 had already seen the test period
  applies here too.

The table, with the validation F1 and the share of positive predictions, is in
`run4_final/classification_metrics.csv`. `test_c1_classification.py` (synthetic data
only) checks the metrics by hand, that the threshold ignores the test rows, and that
the validation scores need nothing observed from the test start on.

### Confidence level (`modeling/confidence.py`)

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/confidence.py   # after classification.py; under a minute
```

Every prediction on the dashboard gets a level that says **how much evidence is behind
it**, not how likely it is to be right.

| Training videos of the channel | Inside its usual range | Outside its usual range |
|---|---|---|
| 100 or more | High | Low |
| 20 to 99 | Medium | Low |
| fewer than 20 | Low | Low |

Inside the usual range means all three, measured on the channel's training videos: the
length is between their 5th and 95th percentile, at least 5 of them were published at
that hour, and the time since the previous upload is at most their 95th percentile.
Weekday and category are not checked. The code is `confidence()` and `outside_usual()`
in `backend/services/component_1/predictions.py`.

**The rule was set on 15 December 2026, after the test results were known.** It was
chosen with validation scores and reasoning only, and its check below uses only the
validation period, but it is not blind to the test.

**Class accuracy by level, validation period only** (641 videos, 15 to 21 Nov 2026, at the
threshold 0.432; training videos counted before 7 Nov 2026):

| Level | Videos | Class right | Accuracy | Always guessing the commoner result |
|---|---|---|---|---|
| High | 390 | 271 | 69.5% | 66.4% |
| Medium | 80 | 53 | 66.2% | 52.5% |
| Low | 171 | 113 | 66.1% | 53.2% |

- **The levels hardly differ in accuracy.** High is about 3 points above Medium and Low,
  and Medium and Low are equal. High videos are also easier to guess: 66.4% of them are
  not above baseline. Against that guess the model gains 3 points for High and about 13
  for Medium and Low. So the level must be read as the amount of evidence, never as the
  chance of being right.
- Only Ada Derana and TV Derana had 100 training videos at that time, so every High
  video is theirs.
- The threshold was chosen on the same videos, so these accuracies are slightly
  optimistic. The level is not checked on the test period.

**Calibration, validation period.** Final settings, the same 641 videos, ROC-AUC 0.723:

| Predicted chance | Videos | Mean predicted | Really above baseline | Difference |
|---|---|---|---|---|
| 0% to 20% | 78 | 15.6% | 20.5% | -4.9 points |
| 20% to 40% | 236 | 29.9% | 26.3% | +3.6 points |
| 40% to 60% | 178 | 49.7% | 43.8% | +5.9 points |
| 60% to 80% | 70 | 69.5% | 61.4% | +8.1 points |
| 80% to 100% | 79 | 90.8% | 77.2% | +13.6 points |

High chances are too high, by 14 points in the top range. The probabilities are not
corrected for this, and the level does not include it. The dashboard's track record
shows the same comparison on the test videos and is labelled as test results.

The validation scores are those that `classification.py` makes: the validation models
refitted with the final settings on videos published before 7 Nov 2026. It now saves them
as `run4_final/validation_scores.csv`; the refit gave the same threshold (0.432139) and
the same metrics file as before. The final models are unchanged. `test_c1_confidence.py`
(synthetic data only) checks the rule, its edges and both tables.

### Secondary outcome: top quartile at 7 days (`modeling/top_quartile.py`)

This is a **secondary** outcome, added on 15 December 2026 after the final run. A video is
in the top quartile if its 7-day views are above the 75th percentile of its channel's
earlier videos (`top_quartile` in the label table). There is no model for it: the check
asks how well the existing `similarity_weighted` score, trained for "above baseline",
also ranks top-quartile videos.

Fixed before it was computed: overall ROC-AUC and mean per-channel ROC-AUC (channels with
at least 10 videos and both classes), on the validation scores above and once on the
saved run 4 test scores. Nothing is trained, tuned or scored again.

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/top_quartile.py   # once; refuses if its result exists
```

| Period | Videos | Top quartile | ROC-AUC | Mean per-channel ROC-AUC |
|---|---|---|---|---|
| Validation, 15 to 21 Nov 2026 | 641 | 123 (19.2%) | 0.756 | 0.701 (7 channels) |
| Test, 30 Nov to 5 Dec 2026 | 634 | 124 (19.6%) | 0.750 | 0.736 (6 channels) |

- The score ranks top-quartile videos about as well on the test period as on the
  validation period, although it was not trained for them.
- The other strategies were not checked, so this does not show that
  `similarity_weighted` is better than a baseline at this. There are no intervals.
- The outcome was added after the main test results were known, and run 1 had already
  seen the test period. It supports the main result and does not replace it.
- `test_c1_top_quartile.py` (synthetic data only) checks both measures by hand.

### Proposal criteria and what was found

The proposal measures success by accuracy, precision, recall, F1 and ROC-AUC against
both baselines. Its Section 3.3 (Baseline / Benchmark) names them: channel-only learning
(`channel_only`) and traditional pooled learning (`traditional_pooled`). Final XGBoost
models, 634 test videos, classes at each strategy's validation threshold:

| Criterion | `similarity_weighted` | `channel_only` | `traditional_pooled` | Better than both? |
|---|---|---|---|---|
| Accuracy | 0.672 | 0.620 | 0.661 | Yes |
| Precision | 0.585 | 0.503 | 0.569 | Yes |
| Recall | 0.498 | 0.741 | 0.473 | No: below `channel_only` |
| F1 | 0.538 | 0.599 | 0.517 | No: below `channel_only` |
| ROC-AUC, all test videos | 0.705 | 0.706 | 0.703 | No: practically equal |
| ROC-AUC, mean per channel (primary) | 0.702 | 0.660 | 0.650 | Higher, but both 95% intervals include 0 |

- **The proposal's criteria are not met as a whole.** `similarity_weighted` is ahead of
  both baselines on accuracy and precision, behind `channel_only` on recall and F1, and
  equal on overall ROC-AUC. On the primary metric it is highest, but the test does not
  show a real difference: +0.042 (-0.031 to 0.119) against `channel_only` and +0.052
  (-0.029 to 0.141) against `traditional_pooled`.
- The first four rows depend on the threshold and have no intervals, so small
  differences in them, such as 0.011 in accuracy, must not be read as a win.
- Accuracy is 0.672 against 0.617 for always predicting "not above baseline". F1 is
  below the 0.554 of always predicting "above baseline".
- The mean per-channel ROC-AUC was not in the proposal's list. It was made primary
  before the final run, because the research question is channel-specific.
- The clearest gain is for a channel without history (cold start): 0.586 against 0.500
  for `channel_only` (+0.086, 0.005 to 0.163). Against `traditional_pooled` it is not
  clear (+0.013, -0.068 to 0.095).

**Why rolling time-based folds instead of stratified k-fold.** Stratified k-fold
shuffles the videos and keeps the class share equal in every fold. That does not fit
this data:

- **It would train on the future.** A shuffled fold trains on videos published after the
  ones it scores. In use, the model only ever predicts videos that come later.
- **The videos are linked through time.** A video's inputs and its label both use the
  channel's earlier videos (the baseline), so neighbours in time share information. With
  shuffling, that information would leak between training and scoring and the scores
  would look too good.
- **Labels need time to close.** A 7-day label is known only 8 days after publication.
  The rolling folds leave that gap before each fold; shuffled folds cannot.

Each of the three folds trains only on earlier videos (see Periods). The price: there are
only three folds, the first has little training data (365 videos against 1,771 in the third), and the class share is
not held equal. It is 45.6%, 41.2% and 40.6% in folds 1 to 3. ROC-AUC, used for tuning and as the primary
metric, does not depend on the class share; accuracy, precision and F1 do.

### SHAP explanations (`modeling/explain.py`)

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/explain.py   # under a minute
```

Explains the saved XGBoost models of run 4 on the test videos; nothing is trained
or scored again. Each video is explained by the model that scored it, and the
script stops if the SHAP values do not add up to the saved scores. The columns of
one categorical feature are added up, so each feature appears once. Values are in
log-odds.

`run4_final/shap/` has, for `similarity_weighted` and `traditional_pooled`, a bar
chart of mean |SHAP|, a beeswarm plot and a bar chart per size band; three example
videos as waterfall plots; the SHAP values as CSV; and `shap_summary.md`. The
examples follow a fixed rule: the surest correct above-baseline prediction of a
small and of a large channel, and the surest wrong prediction, with a cut of 0.5.
SHAP describes what the model uses, not what causes views.

### Manipulation resilience (`preprocessing/view_filter.py`, `modeling/robustness.py`)

There are two versions of the filter. Version 1 failed; its rule and results are
kept here. Version 2 is the second attempt, made after seeing why version 1 failed.
Each rule, with its test design, was fixed in this document before that version was
run on the frozen data (both on 14 December 2026).

#### Version 1 (failed)

**Filter rule, version 1.** A video is flagged if, between two consecutive nightly snapshots,

- its log view growth is above Q3 + 3·IQR of its channel's nightly log growth in
  the training period, or
- its view count goes down, by any amount.

| Detail | Value |
|---|---|
| Log view growth | log10(1 + v) minus log10(1 + v) one snapshot earlier |
| Consecutive nightly snapshots | two snapshots of one video, one after the other, at most 36 hours apart; the 5 to 7 day gaps of older videos are not used |
| Training period for the limit | videos published before 22 Nov 2026, snapshots before the test start (30 Nov 2026) |
| Small channels | fewer than 20 such pairs: the limit over all channels |
| A flagged video | its views are not used: no label, no training row, no part in any baseline. Its upload time, length and category stay |

**Injection test, version 1.** With the final XGBoost settings and all five strategies:

- The views of a random 5% of the final training videos are multiplied by 10 in
  every snapshot from 2 days after publication on. Seeds 1 to 5.
- Labels and baselines are rebuilt, the models retrained and the test period
  scored, for three conditions: clean, injected, and injected with the filter. A
  fourth, clean with the filter, shows what the filter costs on its own.
- The filter sees only what the model builder would: the changed data, with limits
  recomputed from it, and only snapshots from before the test start.
- Test videos are never changed or removed. Every condition is scored on the same
  test videos against their clean labels.
- Reported: the primary metric, mean and range over the seeds.

This is a robustness check after the final run. It chooses nothing, and the final
result stays run 4. The clean condition must reproduce the run 4 scores, or the
script stops.

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/robustness.py --filter v1   # about 5 minutes
```

Results: `run4_final/robustness/` (`summary.md`, `metrics.csv`, `predictions.csv`,
`real_videos_flags.csv`, `filter_on_training_data.csv`, `robustness.png`).
`test_c1_robustness.py` (synthetic data only) checks each part of the filter rule,
the injection, and that the filter does not look past the test start.

**Results of version 1 (14 December 2026).** Primary metric on the test period, mean (lowest to
highest) over the 5 seeds:

| Strategy | Clean | Clean, filter | Injected | Injected, filter |
|---|---|---|---|---|
| `channel_only` | 0.660 | 0.500 | 0.657 (0.651 to 0.672) | 0.500 |
| `traditional_pooled` | 0.650 | 0.500 | 0.716 (0.688 to 0.756) | 0.500 |
| `similarity_weighted` | 0.702 | 0.500 | 0.702 (0.688 to 0.721) | 0.500 |
| `traditional_pooled_bstar` | 0.646 | 0.500 | 0.658 (0.619 to 0.675) | 0.500 |
| `similarity_weighted_bstar` | 0.666 | 0.500 | 0.695 (0.658 to 0.724) | 0.500 |

- **The spikes alone did little harm.** They changed 109 to 137 of the 3,441
  training labels, and no strategy's mean fell by more than 0.003. The rise of
  `traditional_pooled` is not a benefit of fake views; it shows how much the
  primary metric moves when the training data changes a little.
- **The filter rule fails as written.** It caught 859 of the 860 injected videos,
  but it also flagged 3,434 of the 3,441 real training videos (99.8%), and 6,577
  of the 7,112 videos of the whole freeze (92.5%). With 3 or 4 training videos
  left, the models are no better than chance.
- **Why:** the rule has one limit per channel for all ages. Views grow fast in the
  first nights (median x1.25 on the second night) and hardly at all later (x1.002
  by the sixth), so 99% of the normal second-night steps are above the limit.
  Most falls in views are also tiny: 95% are smaller than 1%.
- Version 1 was not changed after these results and must not be used to clean the
  data. A limit per age, and a minimum size for falls, make a new rule: version 2.

#### Version 2 (second attempt)

**Filter rule, version 2.** Each video is compared with videos of the same age. It
is flagged if, between two consecutive nightly snapshots,

- **spike:** at an age of 1 to 30 nights, its log view growth is above Q3 + 3·IQR of
  the growth of its channel's training videos at the same age. If the channel has
  fewer than 20 training videos at that age, all channels' training videos at that
  age are used; or
- **drop:** its views fall by more than 1%.

| Detail | Value |
|---|---|
| Age in nights | that of the later snapshot; night n lies between n − 1 and n days after publication |
| Channel or all channels | decided for each age on its own |
| After night 30 | no spike check; falls are still checked |
| A fall of exactly 1% | not flagged |
| Log view growth, consecutive snapshots, training period, what happens to a flagged video | as in version 1 |

**Injection test, version 2.** As in version 1 (same models, test videos, clean
labels, seeds 1 to 5, 5% of the final training videos, changed from 2 days after
publication on), but with two spike sizes, x10 and x3. A seed picks the same videos
for both sizes, and the same as in version 1. Conditions: clean; clean with the
filter; injected; injected with the filter. Reported: the share of real videos
flagged per channel, the share of injected videos caught, and the primary metric
with mean and range over the seeds. Whatever the result, the rule is not tuned
further on this test, and run 4 stays the final result.

Version 2 was designed with knowledge of how the real training data behaves, which
version 1 was not. A video is also checked on up to 29 nights, so a small rate of
false alarms per night can add up to many flagged videos.

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/robustness.py   # version 2, about 5 minutes
```

Results: `run4_final/robustness_v2/`, with the same files as version 1.

**Results of version 2 (14 December 2026).** Primary metric on the test period, mean
(lowest to highest) over the 5 seeds:

| Strategy | Clean | Clean, filter | Injected x10 | Injected x10, filter | Injected x3 | Injected x3, filter |
|---|---|---|---|---|---|---|
| `channel_only` | 0.660 | 0.685 | 0.657 (0.651 to 0.672) | 0.673 (0.667 to 0.681) | 0.665 (0.653 to 0.681) | 0.677 (0.667 to 0.685) |
| `traditional_pooled` | 0.650 | 0.726 | 0.716 (0.688 to 0.756) | 0.741 (0.695 to 0.781) | 0.713 (0.686 to 0.739) | 0.740 (0.695 to 0.776) |
| `similarity_weighted` | 0.702 | 0.721 | 0.702 (0.688 to 0.721) | 0.719 (0.711 to 0.731) | 0.707 (0.671 to 0.755) | 0.719 (0.710 to 0.738) |
| `traditional_pooled_bstar` | 0.646 | 0.735 | 0.658 (0.619 to 0.675) | 0.720 (0.686 to 0.741) | 0.659 (0.631 to 0.681) | 0.722 (0.686 to 0.745) |
| `similarity_weighted_bstar` | 0.666 | 0.684 | 0.695 (0.658 to 0.724) | 0.676 (0.658 to 0.702) | 0.703 (0.663 to 0.748) | 0.670 (0.643 to 0.708) |

Real training videos flagged in the clean data (snapshots before the test start):

| Channel | Videos | Flagged | Share |
|---|---|---|---|
| Ada Derana | 2,280 | 898 | 39.4% |
| TV Derana | 633 | 100 | 15.8% |
| Ada Derana Tamil | 195 | 112 | 57.4% |
| Ada Derana News Channel \| English | 111 | 51 | 45.9% |
| Dream Star | 79 | 5 | 6.3% |
| Ada Derana News Channel | 48 | 15 | 31.2% |
| Ada Derana Education | 39 | 13 | 33.3% |
| Pulse.lk | 37 | 10 | 27.0% |
| Derana Shorts | 8 | 8 | 100.0% |
| FM Derana | 5 | 4 | 80.0% |
| TV Derana LIVE | 4 | 3 | 75.0% |
| Lokaya Saha Lokayo | 2 | 2 | 100.0% |
| All channels | 3,441 | 1,221 | 35.5% |

In the whole freeze it flags 2,821 of 7,112 videos (39.7%).

- **It catches the fake spikes.** 859 of 860 at x10 and 857 of 860 at x3 over the 5
  seeds. This is not luck from the many false alarms: the injected step itself is
  above the limit for 859 and 855 of them.
- **It still flags far too many real videos**, 35.5% of the training videos against
  99.8% for version 1. In the injected data about 1,155 real and 172 fake videos are
  flagged, so only about 13% of the flagged videos are fakes.
- **Why:** old videos hardly grow, so the limits become tiny. The typical limit is
  x4.6 on night 2, x1.27 on night 3, x1.01 on night 8 and x1.001 on night 20. About
  6% of the nightly steps are above their limit, and a video has about 22 of them.
  For half of the videos flagged for a spike, the largest flagged step is below
  2.2%. Drops are no longer the problem: 33 training videos.
- **The flagged videos are not a random part of the data.** 33.8% of them are above
  their channel baseline at day 7, against 48.3% of the others, so the filter
  changes what the models learn from.
- **The higher primary metric with the filter is not evidence that it helps.** With
  clean data it rises for all five strategies (by 0.018 to 0.089), but the overall
  ROC-AUC falls for all five (by 0.001 to 0.025). Such changes are within the
  uncertainty of the final results, whose 95% intervals for the difference between
  two strategies are about 0.15 to 0.17 wide.
- **The order of the strategies is not stable.** `traditional_pooled` has a higher
  mean than `similarity_weighted` in every condition but the clean one. This agrees
  with run 4, where the interval of their difference includes zero.
- Version 2 is a sensitive detector of large spikes, not a filter for removing videos
  automatically. It is not used to clean the data, and run 4 stays the final result.

## Actionable recommendations (Refinement 1, 27 Dec 2026)

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/counterfactuals.py   # once; refuses if its folder exists
```

For a video that its channel's saved final `similarity_weighted` XGBoost model puts
below the class threshold (0.432139), an exhaustive grid search over length, publish
hour, weekday and upload gap finds the fewest changes that bring the estimate to the
threshold. Every setting, metric and baseline is in `docs/component_1_refinement_plan.md`,
fixed before any result (written 25 Dec 2026, revised and corrected 27 Dec 2026 before
the run). Nothing was trained, tuned or chosen. Run once on 27 Dec 2026, without DiCE.
Results: `run4_final/counterfactuals/` (git-ignored). `test_c1_counterfactuals.py`
(synthetic data and hand-written models only) checks the search, the ranking, the
usual-range rule, the metrics and the backtest.

| Method | What may change |
|---|---|
| `usual_range` (main) | any of the four features; the whole suggested plan must be inside the channel's usual range (the confidence rule's definition) |
| `unconstrained` | the same grid without the usual-range limit |
| `one_at_a_time` | one feature, to its best value inside that feature's rule |

**Test week (primary).** 30 Nov to 5 Dec 2026, 634 videos, out-of-sample for the final
models; 427 of them are below the threshold. **The test period was seen once before, in
run 1, before the strategies were redesigned.** These metrics need no label, and nothing
was chosen from them.

| Method | Validity | Mean gain, first suggestion | Sparsity (changes) | One change | Proximity | Plausibility |
|---|---|---|---|---|---|---|
| `usual_range` | 99.5% (425 of 427) | +53.6 points | 1.094 | 90.6% | 0.182 | 100% |
| `unconstrained` | 100% (427 of 427) | +56.8 points | 1.009 | 99.1% | 0.190 | 21.9% |
| `one_at_a_time` | 98.6% (421 of 427) | +53.1 points | 1.000 | 100% | 0.169 | 89.1% |

**Validation week (secondary, in-sample for the final models).** 15 to 21 Nov 2026, 641
videos, 399 below the threshold. The final models were trained on these videos.

| Method | Validity | Mean gain, first suggestion | Sparsity (changes) | One change | Proximity | Plausibility |
|---|---|---|---|---|---|---|
| `usual_range` | 99.0% (395 of 399) | +54.6 points | 1.086 | 91.4% | 0.188 | 100% |
| `unconstrained` | 100% (399 of 399) | +57.0 points | 1.013 | 98.7% | 0.190 | 16.9% |
| `one_at_a_time` | 98.0% (391 of 399) | +54.3 points | 1.000 | 100% | 0.171 | 88.2% |

- Validity: share of below-threshold plans with a suggestion that reaches the threshold.
  Gain: probability of the first suggestion minus that of the real plan. Proximity: mean
  normalized distance of the four features, 0 to 1. Plausibility: share of suggestions
  inside the usual range. All defined in the plan.

**Coverage per channel, test week, `usual_range`:**

| Channel | Below threshold | With a suggestion |
|---|---|---|
| Ada Derana | 271 | 271 |
| TV Derana | 78 | 78 |
| Ada Derana Tamil | 38 | 38 |
| Ada Derana News Channel \| English | 14 | 14 |
| Pulse.lk | 11 | 11 |
| Dream Star | 8 | 8 |
| Ada Derana Education | 3 | 3 |
| Ada Derana News Channel | 2 | 2 |
| TV Derana LIVE | 2 | 0 (no feasible plan) |
| FM Derana | 0 | – |

In the validation week every below-threshold plan of the 8 channels with at least 20
training videos got a suggestion. FM Derana (1) and TV Derana LIVE (3) got none, and
Derana Shorts (2 videos) has no saved model.

**What the first suggestions change** (test week, `usual_range`, 425 videos): length only
339, gap 36, length and hour 21, length and gap 15, hour 10, hour and gap 4. The mean
probability goes from 0.248 to 0.784.

**Main finding.** The usual-range limit keeps validity (99.5% against 100% without it)
and costs 3.2 points of mean gain, while plausibility rises from 22% (unconstrained) and
89% (one at a time) to 100%. Validity alone does not separate the methods: the model can
almost always be pushed over the threshold.

**Backtest (exploratory, observational): inconclusive.** It compares the above-baseline
rate of test videos whose real settings were close to their highest-probability feasible
plan with that of the others. At the primary cut, proximity ≤ 0.10, only 6 of 629 videos
are close, and none of them is below the threshold: rate 0.833 against 0.379 (difference
+0.455, 95% interval 0.085 to 0.648), on too few videos to read, with no channel mean. At
0.05 no video is close. The 0.20 row (33 close, +0.363, 0.204 to 0.522) is a sensitivity
check, not the primary result. It is observational, and it partly repeats the model's
ranking, because a close video is one the model already rates highly.

**Limitations.**

- The suggestions are the model's what-if, not cause and effect. They show how the
  saved model responds, not what a change would do to the views.
- They are dominated by length: 339 of 425 first suggestions change the length only,
  in line with the models' preference for longer videos.
- Probabilities above 60% are optimistic (validation calibration: 14 points too high in
  the top range), so a suggested 0.78 is not a promise.
- The ranking takes the largest gain among the plans with the fewest changes, not the
  smallest change that is just enough. That is why the gains are large.
- TV Derana LIVE and FM Derana get no suggestions: with fewer than 20 training videos no
  plan is inside their usual range (`confidence.levels()`).
- DiCE was not run (decided before any result: untested code path, separate
  environment needed).

## Holdout test (Refinement 3), 28 Dec 2026

Scored once on 28 Dec 2026 by `research/component_1/modeling/holdout.py` (commit
`1aab2b7`), with every rule fixed beforehand in `component_1_refinement_plan.md`,
"Holdout test: pre-registered". The export and its hashes are recorded above
("Holdout export"). Results: `run4_final/holdout/` (git-ignored). Everything below comes
from those files.

- **Models:** the saved run 4 XGBoost models. Nothing was trained or tuned.
- **B:** each holdout channel scored by the `similarity_weighted` model of its most
  similar Derana channel.
- **A:** the `traditional_pooled` model.
- **Data:** the holdout channels were never used for training, tuning or any choice.
  Unlike the Derana test week, they had never been seen.
- **Videos:** published 30 Nov to 5 Dec 2026. 560 were scored, from 12 holdout channels.
  8 channels qualify (at least 10 scored videos and both classes).
- **Coverage:** the export has 15 of the 23 holdout channels. Fewer than 23 qualify; that
  is reported and nothing was adjusted.

**The result in brief.**

- Overall ROC-AUC 0.641 shows some transfer to the other organization.
- **The pre-registered primary metric does not confirm generalization:** mean per-channel
  ROC-AUC 0.555, 95% CI 0.480 to 0.619, and the lower end is not above 0.5.
- **Similarity-based model choice was no better than the pooled model:** B minus A
  +0.003, 95% CI -0.072 to 0.079.

**Pre-registered rules:**

| Rule | Criterion | Result |
|---|---|---|
| "B generalizes" | lower end of B's 95% interval above 0.5 | **Not met** (0.480) |
| "Similarity helps on the holdout" | B minus A interval entirely above 0 | **Not met** (-0.072 to 0.079) |

**Primary and secondary metrics** (560 videos, positive rate 0.480; 8 qualifying channels):

| Model | Mean per-channel ROC-AUC (primary) | ROC-AUC, all videos | PR-AUC |
|---|---|---|---|
| B: `similarity_weighted`, most similar Derana channel | 0.555 | 0.641 | 0.655 |
| A: `traditional_pooled` | 0.553 | 0.629 | 0.647 |
| `channel_only` (constant, 0.5 by construction) | 0.500 | 0.500 | 0.480 |

**Intervals** (5,000 resamples of videos within the 8 qualifying channels, seed 42; the
channels and models are fixed):

| Measure | Estimate | 95% interval |
|---|---|---|
| B, mean per-channel ROC-AUC | 0.555 | 0.480 to 0.619 |
| B minus A | +0.003 | -0.072 to 0.079 |

**Comparison with the Derana test week, described, not tested:** 0.702 for
`similarity_weighted` on 6 Derana channels. That test period had been seen once before,
in run 1. On the holdout the primary metric is 0.147 lower.

**Classes at the existing threshold 0.432139** (not re-tuned):

| Model | Predicted above | Accuracy | Balanced accuracy | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| B: `similarity_weighted` | 0.398 | 0.589 | 0.585 | 0.587 | 0.487 | 0.533 |
| Majority class (always "not above baseline") | 0.000 | 0.520 | 0.500 | undefined | 0.000 | 0.000 |

- Accuracy is 0.069 above the majority class, and balanced accuracy 0.085 above 0.5.
- F1 is below the 0.649 of always predicting "above baseline". 48% of holdout videos are
  above their channel's baseline, against 38% in the Derana test week.
- These are secondary metrics, without intervals.

**Per channel** (anonymized; channel 1..n in channel id order; the key stays in the
git-ignored `predictions.csv`). The neighbour is the Derana channel whose saved model
scored the holdout channel; its similarity is the cosine of profile v2. `channel_only`
is 0.5 for every channel with both classes.

| Channel | Videos | Above baseline | Positive rate | ROC-AUC, B | ROC-AUC, A | Counted | Neighbour | Similarity |
|---|---|---|---|---|---|---|---|---|
| channel 1 | 1 | 1 | 1.000 | n/a | n/a | no | Ada Derana News Channel \| English | 0.390 |
| channel 2 | 49 | 22 | 0.449 | 0.469 | 0.455 | yes | TV Derana LIVE | 0.820 |
| channel 3 | 12 | 6 | 0.500 | 0.000 | 0.250 | yes | FM Derana | 0.677 |
| channel 4 | 62 | 33 | 0.532 | 0.596 | 0.632 | yes | Dream Star | 0.816 |
| channel 5 | 4 | 0 | 0.000 | n/a | n/a | no | FM Derana | 0.776 |
| channel 6 | 10 | 5 | 0.500 | 0.760 | 0.400 | yes | TV Derana LIVE | 0.791 |
| channel 7 | 12 | 4 | 0.333 | 0.812 | 0.750 | yes | Dream Star | 0.622 |
| channel 8 | 274 | 134 | 0.489 | 0.619 | 0.604 | yes | Ada Derana | 0.884 |
| channel 9 | 40 | 21 | 0.525 | 0.336 | 0.494 | yes | Dream Star | 0.620 |
| channel 10 | 89 | 39 | 0.438 | 0.852 | 0.837 | yes | TV Derana | 0.895 |
| channel 11 | 3 | 1 | 0.333 | 1.000 | 1.000 | no | TV Derana LIVE | 0.859 |
| channel 12 | 4 | 3 | 0.750 | 0.667 | 0.000 | no | Dream Star | 0.745 |

No holdout channel lacked a profile.

**Remarks (exploratory, not pre-registered):** these describe the table above. They
were not planned, are not tested, and must not be read as findings.

- *Exploratory, not pre-registered:* the overall ROC-AUC pools all 560 videos, and
  channel 8 alone has 274 of them. The primary metric weights each of the 8 qualifying
  channels equally, and 3 of them have only 10 to 12 videos. Channel 3 (12 videos) has
  ROC-AUC 0.000 with B. A per-channel ROC-AUC on so few videos is very uncertain, which
  helps explain why the two measures differ and why the interval is wide.
- *Exploratory, not pre-registered:* the two largest holdout channels (274 and 89 videos)
  have the two highest similarities to their neighbour (0.884 and 0.895). They also have
  B ROC-AUCs of 0.619 and 0.852. The three counted channels with similarity below 0.70
  have 0.000, 0.812 and 0.336, with no clear pattern. Eight channels are too few to say
  whether size or similarity matters.

**Limitations:**

- The holdout covers 15 of 23 channels, 12 of them with scored videos and 8 qualifying.
  The week is the same as the Derana test week (30 Nov to 5 Dec 2026).
- The intervals resample videos within the 8 channels, so they do not cover other
  channels, other weeks or other models.
- The models, settings and threshold were all chosen on Derana data. The holdout tests
  them as they are; it does not say how a model tuned for this organization would do.

## Run 5: text-style features (29 Dec 2026)

Scored once on 29 Dec 2026 by `research/component_1/modeling/run5_text.py` (commit
`e0a658e`), with every rule fixed beforehand in `component_1_run5_plan.md`. Results:
`run5_text/` (git-ignored). Every number below is copied from `run5_text/summary.md`.

Run 5 is an **added experiment, reported beside run 4**. Run 4 and the holdout result stay
the main results.

**Two warnings apply to every number in this section:**

- **The test week is reused.** It was scored in run 1 (before the strategies were
  redesigned) and in run 4, and both results were known when the text features were
  chosen. Run 5 scores it a third time, once, with settings chosen on the folds only, so
  its test-week numbers are not a fresh test.
- **Upload-day text is assumed.** The title, description and tags fetched on 29 Dec 2026
  are assumed to be those of the upload day. Edits and deletions after publication can
  carry later information into the features.

**Setup:**

- XGBoost only, the five run 4 strategies, the run 3 grid. Settings were chosen again on
  the three folds, because the inputs changed.
- Trained on 3441 labelled videos, tested on 634.
- Inputs: the run 4 inputs plus the 20 text-style features (`text_features.py`), from
  `derana_text_2026-12-29.parquet` (SHA-256
  `3f4f3d3fdd15343889a80e92d6b2ad5cbad5ba09364281573a02cf4e9659f924`, content
  `37af4e7ccda7f3abc4881bba6b038408ac6aba2af2b95cdcbfb22acb535e8ac1`).
- Checked before training: the saved run 4 models reproduced all 3,165 saved run 4
  XGBoost test scores. Checked before writing: the run 4 columns of the run 5 inputs equal
  the saved run 4 inputs.

**Pre-registered rule:**

| Rule | Criterion | Result |
|---|---|---|
| "Text-style features help" | 95% interval of run 5 minus run 4 entirely above 0 | **Met** (0.007 to 0.159), on the reused test week |

**Primary comparison** (XGBoost `similarity_weighted`, mean per-channel ROC-AUC):

| Comparison | Strategy | Run 5 | Run 4 | Difference | Low | High | Channels | Videos |
|---|---|---|---|---|---|---|---|---|
| run 5 - run 4 | `similarity_weighted` | 0.782 | 0.702 | 0.081 | 0.007 | 0.159 | 6 | 634 |

- Paired bootstrap, 5000 resamples of videos within each counted channel, seed 42.
- The difference is computed from unrounded values, so it is not exactly 0.782 minus
  0.702.
- The lower end of the interval (0.007) is close to 0.

**Secondary, described, not tested.** The intervals are not corrected for the number of
comparisons. None of these changes the primary rule.

Test week, beside run 4:

| Strategy | Run 5 primary | Run 5 ROC-AUC | Run 5 PR-AUC | Run 4 primary | Run 4 ROC-AUC | Run 4 PR-AUC | Run 5 settings |
|---|---|---|---|---|---|---|---|
| `channel_only` | 0.669 | 0.761 | 0.688 | 0.660 | 0.706 | 0.627 | max_depth=4, min_child_weight=1 |
| `traditional_pooled` | 0.757 | 0.768 | 0.706 | 0.650 | 0.703 | 0.655 | max_depth=4, min_child_weight=1 |
| `similarity_weighted` | 0.782 | 0.779 | 0.729 | 0.702 | 0.705 | 0.661 | max_depth=4, min_child_weight=5, alpha=0.25, k=all |
| `traditional_pooled_bstar` | 0.741 | 0.778 | 0.722 | 0.646 | 0.687 | 0.631 | max_depth=4, min_child_weight=10 |
| `similarity_weighted_bstar` | 0.812 | 0.784 | 0.727 | 0.666 | 0.685 | 0.623 | max_depth=4, min_child_weight=5, alpha=0.5, k=3 |

Run 5 paired intervals between strategies (primary metric):

| Comparison | Difference | Low | High |
|---|---|---|---|
| `similarity_weighted` - `traditional_pooled` | 0.025 | -0.069 | 0.106 |
| `similarity_weighted` - `channel_only` | 0.114 | 0.032 | 0.200 |

Classes at the run 5 thresholds (each chosen on the validation week):

| Strategy | Threshold | Accuracy | Balanced accuracy | Precision | Recall | F1 | Predicted above |
|---|---|---|---|---|---|---|---|
| `channel_only` | 0.253 | 0.667 | 0.677 | 0.550 | 0.720 | 0.624 | 0.502 |
| `traditional_pooled` | 0.434 | 0.713 | 0.675 | 0.663 | 0.510 | 0.577 | 0.295 |
| `similarity_weighted` | 0.372 | 0.710 | 0.683 | 0.636 | 0.568 | 0.600 | 0.342 |
| `traditional_pooled_bstar` | 0.400 | 0.719 | 0.683 | 0.670 | 0.527 | 0.590 | 0.301 |
| `similarity_weighted_bstar` | 0.387 | 0.721 | 0.693 | 0.654 | 0.576 | 0.613 | 0.338 |
| Majority class | n/a | 0.617 | 0.500 | n/a | 0.000 | 0.000 | 0.000 |

Test videos without text, by class:

| `text_missing` | Above baseline | Videos |
|---|---|---|
| 0 | 0 | 391 |
| 0 | 1 | 243 |

Every test video has text, so the missing flag is 0 for all 634.

SHAP (`similarity_weighted`): **the 20 text columns get 0.462 of the mean |SHAP|.** The
top 10 features:

| Feature | Mean \|SHAP\| |
|---|---|
| `duration_seconds` | 0.622 |
| `description_chars` | 0.341 |
| `title_latin_share` | 0.305 |
| `days_since_previous_upload` | 0.261 |
| `baseline_7` | 0.241 |
| `publish_hour` | 0.227 |
| `n_prior_30` | 0.221 |
| `title_sinhala_share` | 0.220 |
| `title_upper_share_latin` | 0.200 |
| `n_prior_14` | 0.187 |

SHAP describes what the models use, not cause and effect.

**Remarks (exploratory, not pre-registered):** these describe the tables above. They were
not planned, are not tested, and must not be read as findings.

- *Exploratory, not pre-registered:* on this week every strategy has a higher primary
  metric, ROC-AUC and PR-AUC in run 5 than in run 4. `channel_only` gains least on the
  primary metric (0.669 against 0.660).
- *Exploratory, not pre-registered:* 4 of the 10 features with the highest mean |SHAP| are
  text features: `description_chars`, `title_latin_share`, `title_sinhala_share` and
  `title_upper_share_latin`.

**Limitations:**

- Both warnings above. The decision to add text was made after the run 4 result was
  known, so the "met" result on the reused week is weaker evidence than a fresh test.
- 6 channels are counted. The intervals resample videos within those channels, so they do
  not cover other channels, other weeks or other training data.
- The text features describe the form of the text only. They do not say which words or
  topics matter, and SHAP does not show that changing a title would change the views.

## Holdout run 5: text-style features (29 Dec 2026, secondary)

Scored once on 29 Dec 2026 by `research/component_1/modeling/holdout_run5.py` (commit
`3233605`), with every rule fixed beforehand in `component_1_run5_plan.md`, "Holdout run 5
(secondary)". Results: `run5_text/holdout/` (git-ignored). Every number below is copied
from `run5_text/holdout/summary.md`, except the reproduction count and the text file
hashes, which come from its `run.json`.

**The original holdout result ("Holdout test (Refinement 3)" above, run 4 models, 28 Dec
2026) stays the primary holdout result.** This is an added experiment and does not
replace it. The original rules and their outcome ("not met", "not met") are not
revisited.

**Two warnings apply to every number in this section:**

- **The holdout is no longer unseen.** It was scored on 28 Dec 2026 with the run 4
  models, and that result was known when the text features were chosen. This is a second
  look at the same videos.
- **Upload-day text is assumed.** The title, description and tags fetched on 29 Dec 2026
  are assumed to be those of the upload day. Edits and deletions after publication can
  carry later information into the features.

**Setup:**

- **Models:** the saved run 5 XGBoost models. Nothing was trained or tuned on the holdout.
- **B:** each holdout channel scored by the run 5 `similarity_weighted` model of its most
  similar Derana channel. **A:** the run 5 `traditional_pooled` model.
- **Videos:** published 30 Nov to 5 Dec 2026 (Asia/Colombo), 560 scored. 12 holdout channels
  have scored videos, and 8 qualify (at least 10 scored videos and both classes). The
  videos, labels and counted channels are the same as in the original holdout test.
- **Inputs:** the run 4 inputs plus the 20 text-style features. The features come from the
  holdout text file in `results/text_backfill/` (git-ignored; SHA-256
  `d40ea47e87ed07caaf8e9545f6d037f998da0cd0c75b0de6782123b2188a1cc2`, content
  `06c08bab5481f46d51e65f5433d06c3ee353a5158fef6bd7f50b95c70e9c8f8f`).
- **Threshold:** the run 5 `similarity_weighted` threshold from the Derana validation week,
  0.372174, not re-tuned.
- **Checked first:**
  - the saved run 5 models reproduced the 1,268 saved run 5 Derana test scores;
  - the run 4 holdout scores, recomputed from the saved run 4 models, reproduce the
    recorded result (B 0.555, 8 counted channels);
  - the run 5 neighbours equal those recorded by `holdout.py`.

**The result in brief.**

- **B generalizes with the run 5 models:** mean per-channel ROC-AUC 0.606, 95% CI 0.523 to
  0.680. The lower end is above 0.5.
- **Similarity-based model choice was not shown to beat the pooled model:** B minus A
  0.054, 95% CI -0.021 to 0.131.
- **The text features were not shown to help on the holdout:** B (run 5) minus B (run 4)
  0.051, 95% CI -0.043 to 0.145.

**Pre-registered rules (run 5):**

| Rule | Criterion | Result |
|---|---|---|
| "B generalizes (run 5)" | lower end of B's 95% interval above 0.5 | **Met** (0.523) |
| "Similarity helps on the holdout (run 5)" | B minus A interval entirely above 0 | **Not met** (-0.021 to 0.131) |
| "Text-style features help on the holdout" | B (run 5) minus B (run 4) interval entirely above 0 | **Not met** (-0.043 to 0.145) |

The holdout was seen before, so "met" here is weaker evidence than the original, unseen
test. The original "B generalizes" result (not met, with the run 4 models) still stands.

**Metrics** (560 videos, 269 above baseline, positive rate 0.480; 8 qualifying channels):

| Run | Model | Mean per-channel ROC-AUC (primary) | ROC-AUC, all videos | PR-AUC |
|---|---|---|---|---|
| run 5 | B: `similarity_weighted` | 0.606 | 0.579 | 0.618 |
| run 5 | A: `traditional_pooled` | 0.552 | 0.589 | 0.602 |
| run 5 | `channel_only` (constant, 0.5 by construction) | 0.500 | 0.500 | 0.480 |
| run 4 (recomputed) | B: `similarity_weighted` | 0.555 | 0.641 | 0.655 |
| run 4 (recomputed) | A: `traditional_pooled` | 0.553 | 0.629 | 0.647 |
| run 4 (recomputed) | `channel_only` | 0.500 | 0.500 | 0.480 |

**Intervals** (5,000 resamples of videos within the 8 qualifying channels, seed 42, paired;
the channels and models are fixed):

| Measure | Estimate | 95% interval |
|---|---|---|
| B (run 5), mean per-channel ROC-AUC | 0.606 | 0.523 to 0.680 |
| B minus A (run 5) | 0.054 | -0.021 to 0.131 |
| B (run 5) minus B (run 4) | 0.051 | -0.043 to 0.145 |
| B (run 4, recomputed), mean per-channel ROC-AUC | 0.555 | 0.480 to 0.619 |
| B minus A (run 4, recomputed) | 0.003 | -0.072 to 0.079 |

**Classes at the run 5 threshold 0.372174** (Derana validation week; not re-tuned):

| Model | Predicted above | Accuracy | Balanced accuracy | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| B: `similarity_weighted` (run 5) | 0.752 | 0.500 | 0.510 | 0.487 | 0.762 | 0.594 |
| Majority class (always "not above baseline") | 0.000 | 0.520 | 0.500 | n/a | 0.000 | 0.000 |

Always predicting "above baseline" would give F1 0.649. These are secondary metrics,
without intervals.

**Holdout videos without text, by class:**

| `text_missing` | Above baseline | Videos |
|---|---|---|
| 0 | 0 | 289 |
| 0 | 1 | 269 |
| 1 | 0 | 2 |

**Per channel** (anonymized; channel 1..n with the numbering of the original holdout test;
the key stays in the git-ignored `predictions.csv`). Similarity is the cosine of profile v2
to the Derana channel whose saved run 5 model scored the holdout channel. It is unchanged
from the original holdout test, and so is each channel's neighbour. `channel_only` is 0.5 for every channel
with both classes.

| Channel | Videos | Above baseline | Positive rate | ROC-AUC, B (run 5) | PR-AUC, B (run 5) | ROC-AUC, A (run 5) | ROC-AUC, B (run 4) | ROC-AUC, A (run 4) | Counted | Similarity |
|---|---|---|---|---|---|---|---|---|---|---|
| channel 1 | 1 | 1 | 1.000 | n/a | 1.000 | n/a | n/a | n/a | no | 0.390 |
| channel 2 | 49 | 22 | 0.449 | 0.414 | 0.434 | 0.340 | 0.469 | 0.455 | yes | 0.820 |
| channel 3 | 12 | 6 | 0.500 | 0.500 | 0.645 | 0.028 | 0.000 | 0.250 | yes | 0.677 |
| channel 4 | 62 | 33 | 0.532 | 0.649 | 0.625 | 0.718 | 0.596 | 0.632 | yes | 0.816 |
| channel 5 | 4 | 0 | 0.000 | n/a | n/a | n/a | n/a | n/a | no | 0.776 |
| channel 6 | 10 | 5 | 0.500 | 0.840 | 0.885 | 0.720 | 0.760 | 0.400 | yes | 0.791 |
| channel 7 | 12 | 4 | 0.333 | 0.812 | 0.775 | 0.875 | 0.812 | 0.750 | yes | 0.622 |
| channel 8 | 274 | 134 | 0.489 | 0.614 | 0.643 | 0.617 | 0.619 | 0.604 | yes | 0.884 |
| channel 9 | 40 | 21 | 0.525 | 0.243 | 0.431 | 0.368 | 0.336 | 0.494 | yes | 0.620 |
| channel 10 | 89 | 39 | 0.438 | 0.777 | 0.823 | 0.748 | 0.852 | 0.837 | yes | 0.895 |
| channel 11 | 3 | 1 | 0.333 | 0.500 | 0.500 | 1.000 | 1.000 | 1.000 | no | 0.859 |
| channel 12 | 4 | 3 | 0.750 | 0.333 | 0.806 | 0.667 | 0.667 | 0.000 | no | 0.745 |

**Remarks (exploratory, not pre-registered):** these describe the tables above. They were
not planned, are not tested, and must not be read as findings.

- *Exploratory, not pre-registered:* the overall ROC-AUC of B fell from 0.641 (run 4) to
  0.579 (run 5), while the mean per-channel ROC-AUC rose from 0.555 to 0.606. The overall
  measure pools all 560 videos and also depends on how scores compare across channels.
  The primary metric only ranks videos within each channel and weights the 8 qualifying
  channels equally. One reading: the run 5 scores rank videos within a channel somewhat
  better here, but are less comparable across channels. The intervals do not test this.
- *Exploratory, not pre-registered:* the run 5 threshold did not transfer. At 0.372174, B
  predicts 75% of holdout videos as above baseline (0.752), and its accuracy (0.500) is
  below the majority class (0.520). On the Derana test week the same threshold predicted
  0.342 as above baseline.
- *Exploratory, not pre-registered:* the per-channel changes from run 4 to run 5 are mixed.
  Of the 8 counted channels, B's ROC-AUC rose in 3 (channels 3, 4 and 6), was the same to three
  decimals in 1 (channel 7) and fell in 4 (channels 2, 8, 9 and 10). Channel 3 has 12 videos, and its
  rise from 0.000 to 0.500 alone adds about 0.06 to the mean.

**Limitations:**

- Both warnings above. The holdout result with the run 4 models was known when the text
  features were chosen, so this second look is not an independent test.
- Several comparisons were made, without correction. Only the three pre-registered rules
  are claims.
- The same 8 counted channels as the original holdout test. The intervals resample videos
  within them, so they do not cover other channels, other weeks or other models.

## Peer comparison (31 Dec 2026)

Run once on 31 Dec 2026 by `research/component_1/modeling/peer_comparison.py` (commit
`e0a4e85`), with every rule fixed beforehand in `component_1_peer_plan.md`. Results:
`results/peer_comparison/` (git-ignored). Every number below is copied from its
`summary.md`, `sanity.csv`, `matches.csv` and `classes.csv`.

The comparison is an **added, outside view**. Run 4 stays the main Derana result, run 5
stays an added experiment, and the holdout results are not revisited.

**Correlational, not causal: the effects describe the models, not proof that a practice causes better results.**

**The peer label (views at the fetch date, above the median of the channel and 7-day age bin) is not the Derana label (7-day views above the channel's own prior baseline); effects are compared by direction only.**

**Only the form of the text is used (run 5 text-style features); no topics or words, so no overlap with Component 2.**

**Peer channels are named Peer channel A, B, ... (config order); only peer_key.csv holds their ids.**

**The result in brief.**

- 10 targets, 15 peer channels, 31443 labelled peer videos.
- **7 of 10 targets matched** at least one peer with similarity 0.5 or more. 3 have "no
  similar peer".
- All 7 matched targets passed the sanity check (ROC-AUC 0.664 to 0.876).
- **19 suggestions** in total: 3 for five targets and 2 for two.

**Targets** (Derana channels named as in `config/organizations/derana.json`):

| Target | Matched peers | Sanity ROC-AUC | Weak | Suggestions |
|---|---|---|---|---|
| Ada Derana Tamil | Peer channel H, Peer channel I | 0.733 | no | 3 |
| Ada Derana | Peer channel E, Peer channel G, Peer channel I | 0.744 | no | 3 |
| FM Derana | Peer channel B, Peer channel L, Peer channel M | 0.865 | no | 3 |
| TV Derana | Peer channel C, Peer channel A, Peer channel D | 0.843 | no | 2 |
| Ada Derana Education | no similar peer |  | yes | 0 |
| Pulse.lk | no similar peer |  | yes | 0 |
| Ada Derana News Channel | no similar peer |  | yes | 0 |
| TV Derana LIVE | Peer channel K, Peer channel N, Peer channel D | 0.876 | no | 3 |
| Dream Star | Peer channel M, Peer channel J, Peer channel L | 0.800 | no | 3 |
| Ada Derana News Channel \| English | Peer channel H | 0.664 | no | 2 |

**Matching** (profile v2 on both sides, top 3 peers per target; matched if similarity is at
least 0.5):

| Target | Peer 1 | Similarity | Peer 2 | Similarity | Peer 3 | Similarity |
|---|---|---|---|---|---|---|
| Ada Derana Tamil | Peer channel H | 0.834965 | Peer channel I | 0.628475 | Peer channel G | 0.495747 (not matched) |
| Ada Derana | Peer channel E | 0.953817 | Peer channel G | 0.952515 | Peer channel I | 0.895663 |
| FM Derana | Peer channel B | 0.816441 | Peer channel L | 0.590941 | Peer channel M | 0.578801 |
| TV Derana | Peer channel C | 0.959949 | Peer channel A | 0.90962 | Peer channel D | 0.59353 |
| Ada Derana Education | Peer channel L | 0.408272 (not matched) | Peer channel J | 0.069116 (not matched) | Peer channel K | 0.064139 (not matched) |
| Pulse.lk | Peer channel L | 0.339575 (not matched) | Peer channel J | 0.211691 (not matched) | Peer channel K | 0.203013 (not matched) |
| Ada Derana News Channel | Peer channel H | 0.369006 (not matched) | Peer channel I | 0.336662 (not matched) | Peer channel G | 0.281535 (not matched) |
| TV Derana LIVE | Peer channel K | 0.883679 | Peer channel N | 0.665959 | Peer channel D | 0.613413 |
| Dream Star | Peer channel M | 0.852433 | Peer channel J | 0.785618 | Peer channel L | 0.767846 |
| Ada Derana News Channel \| English | Peer channel H | 0.501742 | Peer channel I | 0.325547 (not matched) | Peer channel G | 0.228282 (not matched) |

*Note (not pre-registered):* similarity matching put the news peers with Ada Derana and
the TV peers with TV Derana, although no channel was labelled news or TV. The match uses
only the profile v2 numbers (subscribers, short-form share, median length, uploads per
week and the YouTube category shares); the category shares may carry part of this.

**Sanity check** (peer model trained on matched peers' videos aged 21 days or more, scored
on their newest two weeks, 7–13 and 14–20 days):

| Target | Training videos | Newest videos | Newest above peer baseline | ROC-AUC | Weak |
|---|---|---|---|---|---|
| Ada Derana Tamil | 4133 | 783 | 390 | 0.733144 | no |
| Ada Derana | 12625 | 2949 | 1473 | 0.744258 | no |
| FM Derana | 453 | 105 | 51 | 0.865287 | no |
| TV Derana | 5154 | 1045 | 520 | 0.842738 | no |
| Ada Derana Education | 0 | 0 | 0 |  | yes (no similar peer) |
| Pulse.lk | 0 | 0 | 0 |  | yes (no similar peer) |
| Ada Derana News Channel | 0 | 0 | 0 |  | yes (no similar peer) |
| TV Derana LIVE | 2470 | 574 | 286 | 0.875862 | no |
| Dream Star | 421 | 118 | 58 | 0.800287 | no |
| Ada Derana News Channel \| English | 2093 | 396 | 197 | 0.664031 | no |

**Classes** (practice values per target; "Works for both": both effects above +0.02;
"Avoid": both below −0.02; "Peer only": peer above +0.02 and Derana 0 or below; "Unclear":
anything else):

| Target | Works for both | Peer only | Avoid | Unclear |
|---|---|---|---|---|
| Ada Derana Tamil | 7 | 17 | 9 | 83 |
| Ada Derana | 17 | 16 | 19 | 70 |
| FM Derana | 19 | 16 | 21 | 67 |
| TV Derana | 8 | 8 | 17 | 92 |
| TV Derana LIVE | 7 | 12 | 4 | 94 |
| Dream Star | 17 | 8 | 8 | 90 |
| Ada Derana News Channel \| English | 8 | 9 | 24 | 79 |

**Suggestions** ("Works for both", the target's typical practice in another bin; at most
one per practice and 3 per target, ranked by the smaller effect). Length is in seconds and
gap in days. The Derana and peer effects are differences of predicted chance on different
labels, so they are not comparable as numbers:

| Target | Rank | Practice | Value | Typical | Derana effect | Peer effect |
|---|---|---|---|---|---|---|
| Ada Derana Tamil | 1 | length | 30 | 108 | +0.127 | +0.065 |
| Ada Derana Tamil | 2 | gap | 0.014037 | 0.0335301 | +0.234 | +0.033 |
| Ada Derana Tamil | 3 | hour | 20 | 17 | +0.047 | +0.021 |
| Ada Derana | 1 | length | 2092 | 116.5 | +0.293 | +0.288 |
| Ada Derana | 2 | title_emoji_count | 1 | 0 | +0.144 | +0.286 |
| Ada Derana | 3 | hour | 19 | 17 | +0.084 | +0.094 |
| FM Derana | 1 | length | 2277 | 1831 | +0.050 | +0.203 |
| FM Derana | 2 | title_latin_share | 0.5 | 0.366667 | +0.046 | +0.129 |
| FM Derana | 3 | title_chars | 20 | 54 | +0.027 | +0.036 |
| TV Derana | 1 | length | 2347 | 108 | +0.272 | +0.229 |
| TV Derana | 2 | description_lines | 27 | 16 | +0.023 | +0.027 |
| TV Derana LIVE | 1 | title_sinhala_share | 0 | 0.633025 | +0.079 | +0.226 |
| TV Derana LIVE | 2 | hour | 5 | 14 | +0.033 | +0.109 |
| TV Derana LIVE | 3 | description_chars | 527 | 452.5 | +0.022 | +0.064 |
| Dream Star | 1 | description_chars | 1925 | 1919 | +0.077 | +0.135 |
| Dream Star | 2 | hour | 19 | 1 | +0.070 | +0.060 |
| Dream Star | 3 | title_latin_share | 0.5 | 0.736842 | +0.059 | +0.037 |
| Ada Derana News Channel \| English | 1 | length | 3288 | 1227 | +0.121 | +0.454 |
| Ada Derana News Channel \| English | 2 | description_chars | 853 | 257 | +0.226 | +0.118 |

**Remarks (exploratory, not pre-registered):** these describe the tables above. They were
not planned, are not tested, and must not be read as findings.

- *Exploratory, not pre-registered:* the large length suggestions likely reflect content
  type (full programmes against clips) more than length itself. Ada Derana is suggested
  2092 s (about 35 min) against a typical 116.5 s, and TV Derana 2347 s (about 39 min)
  against 108 s, both about 2 min. Ada Derana News Channel | English is suggested 3288 s
  (about 55 min) against 1227 s. In these models, length therefore acts partly as a proxy
  for content type: a longer clip is not the same as a full programme.
- *Exploratory, not pre-registered:* Dream Star's description length suggestion, 1,925
  characters against a typical 1,919, is practically the typical value. It is an artifact
  of the quintile bins: the typical median falls just across a bin edge, so the bin median
  of 1,925 counts as "another bin".

**Limitations:**

- Correlational, not causal; the two labels differ, so only the direction of the effects
  is compared (the bold notes above).
- **One practice at a time.** Each effect changes one practice while all the others stay
  fixed. Linked practices (for example length and content type, title characters and
  title words, the Sinhala and Latin shares, gap and weekday) are not moved together, so
  some values set this way may never occur together on a real video.
- 3 of 10 targets have no similar peer, and the 7 matched targets have 1 to 3 peers from
  15 in total. A peer model learns from those channels only.
- Two profile v2 features were dropped for both sides, so the matching is not the run 4 or
  run 5 matching.
- The ±0.02, 0.5 and 0.55 cut-offs are fixed choices, not tested. There are no intervals
  and no correction for the many practice values compared, so the classes are descriptive.
- Peer text and views are those of 31 Dec 2026, and the Derana effects use videos the run 5
  models were trained on.

## Collection run health

`research/component_1/sql/run_health.sql` prints, per collection night: run
status, attempts used against the budget, refresh batches and videos due, work
items by phase, status and failure code, budget deferrals, and nights with no
run row. Run it as `c1_collector` exactly like `demo_readonly.sql` (see
`research/component_1/README.md`), mounting `run_health.sql` instead.
`c1_collector` can read every table it uses: 002b grants it SELECT on
`c1.cohorts`, `c1.collection_runs` and `c1.collection_work`, with `USING (true)`
read policies. If it runs before 02:00 Asia/Colombo, today's night is listed as
having no run.

### What the attempt budget does (cohort 0.3.0: 200 total, 70 discovery, 20 reserve)

- **Before a run starts** (`store.mjs` `claim`): if refresh batches (50 videos
  each) + channel batches (1) + the 20-attempt candidate reserve exceed 200, it
  throws `INITIAL_BUDGET` before the run row is inserted. The claim runs inside
  `sql.begin` (`driver.mjs`), which rolls back on a thrown error, so no
  `collection_runs` or `collection_work` row is written and the set-once
  admission cutoff update is undone. The handler answers HTTP 503 with code
  `INITIAL_BUDGET`; the only trace is the Edge function response and log. The
  unit test `collection.test.mjs` asserts the refusal and that no INSERT is sent.
  The limit is 179 refresh batches, i.e. 8,950 videos due.
- **During a run** (`core.mjs` `reservation`): first attempts of refresh batches
  and the candidate reserve are protected. Work that would cut into them is
  marked `deferred` with `TOTAL_BUDGET`; discovery pages beyond 70 get
  `DISCOVERY_BUDGET`; a fourth attempt gets `RETRY_LIMIT`. Discovery gets
  `min(70, 179 − refresh batches)` pages. Every channel's newest page is queued
  before any channel's next page, so new uploads are found for all 41 channels
  only while discovery gets at least 41 pages (refresh batches ≤ 138, about
  6,900 videos due).
- **Status:** deferred or failed work leaves its phase incomplete, so the run
  ends `partial` with `failure_code` NULL (only `WINDOW_EXPIRED` or a fatal error
  sets it); `failed` means a fatal error. Discovery pages back to the fixed
  admission cutoff with at most 10 pages per channel, so `discovery_complete`
  stays false once a channel has more than 500 uploads since the cutoff:
  `partial` alone does not mean data was lost. Check sections 2 and 3.

### Refresh load estimate

Rules: daily refresh to age 30 days, then on ages divisible by 7 to day 365.
Assuming uniform uploads since the admission cutoff (21 Sep 2026):

| Night | Due at 210/day | Batches | Discovery pages | Due at 156/day | Batches | Discovery pages |
|---|---|---|---|---|---|---|
| 2026-10-21 | 6,300 | 126 | 53 | 4,680 | 94 | 70 |
| 2026-12-06 | 7,770 | 156 | 23 | 5,772 | 116 | 63 |
| 2026-12-13 | 7,980 | 160 | 19 | 5,928 | 119 | 60 |
| 2027-01-12 | 9,030 | 181 | 0 | 6,708 | 135 | 44 |
| 2027-04-27 | 12,180 | 244 | 0 | 9,048 | 181 | 0 |
| steady (≥ 1 year) | 16,590 | 332 | 0 | 12,324 | 247 | 0 |

- At 210 new uploads/day, fewer than 41 discovery pages from **3 Nov 2026**,
  and due passes 8,950 on **12 Jan 2027**: from then every night is refused
  with `INITIAL_BUDGET` and no run is recorded.
- 156/day is the average implied by 11,865 videos over 76 days; then the
  dates are 26 Jan 2027 and 27 Apr 2027.
- Neither date affects the 13 Dec freeze. The "Refresh videos due" column of
  `run_health.sql` gives the real nightly figure to replace this estimate.
