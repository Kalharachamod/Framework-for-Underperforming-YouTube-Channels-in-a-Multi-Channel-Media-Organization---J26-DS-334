# Component 1 fresh-week plan

Written on **2 January 2027**. At that point no fresh-week data had been exported, no label, score or metric had been computed for these videos, and no code for this test existed. Every rule below is fixed now and is reported whatever the result.

## Purpose

The frozen final models are scored **once** on partner (Derana) videos published after the training freeze. No model has seen these videos. Nothing is trained, retrained, tuned or chosen. The models, settings and thresholds were all fixed earlier: run 4 on 14 Dec 2026, run 5 on 29 Dec 2026.

The fresh week is different from the earlier tests:

- The Derana test week (30 Nov to 5 Dec 2026, 634 videos) was scored in run 1, run 4 and run 5.
- The holdout has been scored twice.
- The fresh week is the first Derana data that no run, choice or result has used. The dashboard's Data Collection page shows snapshot counts per night, never a video's views or label.

## Settings

| Setting | Value |
|---|---|
| Videos | published from 14 Dec 2026 00:00 to 21 Dec 2026 00:00 Asia/Colombo (2026-12-13T18:30Z inclusive to 2026-12-20T18:30Z exclusive), on the 10 Derana channels with a saved `similarity_weighted` model (see "Frozen models") |
| Label | `above_baseline` at 7 days, by the unchanged rule of `preprocessing/labels.py`. Views are taken from the snapshot nearest publish + 7 days, at most 1 day away (both ends included; a tie takes the earlier snapshot). The window closes at publish + 7 days + 1 day. The baseline is the median of log10(1 + views) over the channel's windows that closed strictly before the video was published, and needs at least 5 such windows (MIN_PRIOR 5). A video whose window had not closed before the cutoff is censored |
| Scored videos | those with `label_status_7` = ok. Censored, no-snapshot and insufficient-history videos are excluded and counted, per channel |
| Excluded channels | Derana channels without a saved model: their videos are excluded and counted |
| Data | a new export of `c1.training_observations`: partner organization only, cutoff **29 Dec 2026 00:00 Asia/Colombo** (exclusive), written to `results/fresh_week_2026-12-28/` (see "Export") |
| Inputs, run 4 | the 22 features of `preprocessing/features.py`, built from the fresh export by the same code. One column per category, with the categories fixed by the Derana final-fold training rows: `holdout.model_inputs`, whose training rows come from `freeze_2026-12-13` and were published before 22 Nov 2026 00:00 Colombo |
| Inputs, run 5 | the run 4 inputs plus the 20 text features of `preprocessing/text_features.py`, computed from the fresh text file (see "Text"). `holdout_run5.text_inputs` |
| B | each video is scored by the saved `similarity_weighted` model of **its own channel**. No neighbour search |
| A | the saved `traditional_pooled` model |
| Counted channels | channels with at least 10 scored videos and both classes (`evaluate.MIN_CHANNEL_ROWS`). The scored videos are the same for every model, so the counted channels are too |
| Primary metric | mean per-channel ROC-AUC over the counted channels |
| Intervals | 95%, from 5,000 resamples of videos within each counted channel, seed 42. The four rules use the same resamples: paired for the differences, and for a single model against a constant 0.5, as in `holdout.intervals` |
| Thresholds | run 4 `similarity_weighted` 0.432139, run 5 `similarity_weighted` 0.372174, both from the Derana validation week. They are not re-tuned |

The labels and inputs of a fresh-week video are the same for any cutoff on or after 29 Dec 2026 00:00 Colombo:

- the last window closes before then;
- baselines and features use only data from before the video was published.

## Pre-registered rules

Fixed now, reported whatever the result:

- **R1 (primary) "Run 4 holds on a fresh week"**: the lower end of the 95% interval of run 4 `similarity_weighted` mean per-channel ROC-AUC is above 0.5.
- **R2 "Run 5 holds on a fresh week"**: the same, for run 5 `similarity_weighted`.
- **R3 "Text-style features help on a fresh week"**: the paired interval of run 5 minus run 4 `similarity_weighted` is entirely above 0.
- **R4 "Similarity helps on a fresh week"**: the paired interval of run 4 `similarity_weighted` minus run 4 `traditional_pooled` is entirely above 0.

R1 is the primary rule. **The four rules are not corrected for multiple comparisons.** If no channel qualifies, no interval is defined, no rule is met and no claim is made.

## Described only (not rules)

None of these changes a rule or decides a claim.

- **channel_only**, run 4 and run 5:
  - the 8 saved `channel_only` models;
  - FM Derana and TV Derana LIVE get the run 4 constant-rate fallback: the positive rate of their own training videos (fewer than 20). This fallback is used for channel_only only.
- **The bstar models**, run 4 and run 5 (`traditional_pooled_bstar` and `similarity_weighted_bstar`):
  - B\* is computed by `strategies.shrinkage_baseline`, with the top-3 neighbours of the final fold's similarity (profile at 22 Nov 2026). Neighbour baselines come from the fresh export, with windows that closed before each video was published.
  - If the B\* inputs rebuilt for the saved Derana test week do not equal `inputs_bstar_test.parquet`, the bstar rows are left out and the reason is reported.
- **Overall ROC-AUC and PR-AUC** of every model and heuristic.
- **Classes at the fixed thresholds** (0.432139 run 4, 0.372174 run 5) for `similarity_weighted`, against the majority class ("not above baseline").
- **Per-channel ROC-AUC**, with the Derana channel names.
- **Sensitivity check**: R1 to R4's measures again, without videos whose day-7 snapshot is more than 12 hours from the target (|offset| > 12 h), with counted channels recomputed on the remaining videos.
- **Offset distribution**: |offset| of the day-7 snapshot in bands of 0–6, 6–12, 12–18 and 18–24 h, for videos in the gap (see "Missed night") and all others.
- **First observation relative to publish time**: the distribution of hours, with the number of videos first observed after day 1 and after day 7.
- **Two simple heuristic baselines**, on the same scored videos and counted channels:
  - (a) **length rule**: score = `duration_seconds`. A missing duration gets the lowest score (−1).
  - (b) **hour rule**: score = the channel's `above_baseline` rate at that publish hour (Asia/Colombo) in the frozen training rows, i.e. the 3,441 labelled videos of the final fold, published before 22 Nov 2026 00:00 Colombo. If the channel has fewer than 5 training videos at that hour, its overall training rate is used instead.
- **Consistency checks** (reported, not a refusal):
  - the number of (video_id, observed_at) rows of `freeze_2026-12-13` missing from the fresh export, with the number of videos they belong to (see "Rows missing from the fresh export");
  - the rows of the fresh export observed before 14 Dec 2026 00:00 Colombo, against `freeze_2026-12-13`: row counts, content hash of that slice, and the number of rows that differ by column. The view joins the *current* `duration_seconds`, `category_id` and `published_at`;
  - the run 4 inputs of the 634 saved Derana test-week videos, rebuilt from the fresh export, against `inputs_base_test.parquet`: the number of videos and columns that differ.

## Missed night (25 Dec 2026)

The collection run of **25 Dec 2026 02:00 Asia/Colombo** (scheduled 2026-12-24T20:30Z) did not happen: cron fired, but no run row was written.

**Effect on labels.** Snapshots are normally daily, around 02:00–03:00 Colombo, so a day-7 snapshot is usually up to about 12 h from its target.

- Videos whose day-7 target falls between the last snapshot before the gap (24 Dec) and the first after it (26 Dec) get a snapshot up to about 24 h away. These are the "gap videos", roughly those published from 17 Dec about 02:00 to 19 Dec about 03:00 Colombo; the exact range comes from the observation times.
- A target in the first half of the gap takes the earlier snapshot (fewer views); one in the second half takes the later snapshot.
- If the two runs around the gap are more than 48 h apart, targets in the middle band have no snapshot within 1 day. Those videos are excluded as `no_snapshot`.
- Baselines and features are not affected: they use only windows that closed before the video was published.

The label rule is **not changed**: no interpolation, no wider window. The effect is shown by the sensitivity check and the offset distribution.

**Confirmation.** The export report gives observations per night: rows, distinct `run_id` and distinct videos, per Asia/Colombo calendar date of `observed_at`, from 14 Dec to 28 Dec 2026. It states whether the missed night is confirmed: 25 Dec has 0 rows and 0 runs, and every other date has observations. If it is not confirmed, or another night is missing or short, that is recorded under "Amendments" with the counts. No rule changes.

## Export

`research/component_1/preprocessing/fresh_week_freeze.py` (new) is modelled on `evaluation_freeze.py` and imports `freeze.py` unchanged:

- **Connection:** a `c1_model_reader` URL with sslmode require or verify-full, from `C1_MODEL_DB_URL`.
- **Transaction:** one REPEATABLE READ, READ ONLY transaction, always rolled back, with the effective role checked first.
- **Data:** the view `c1.training_observations`, where `observed_at` < 2026-12-28T18:30Z (29 Dec 2026 00:00 Colombo).
- **Organization:** partner only (`{"derana"}`). Any other is refused.
- **Checks:** exported rows equal the view's count in the same snapshot; (video_id, observed_at) is unique; every observation is before the cutoff; rows are in byte order of video_id and observed_at.
- **Manifest:** the Parquet SHA-256 and the content SHA-256 (as in `freeze.py`), the cutoff, and the note "fresh-week evaluation data: never for training or tuning".
- **Writing:** to `results/fresh_week_2026-12-28/` (git-ignored). It refuses a folder that already exists, the training freeze's name and the practice folder, and never overwrites. `freeze_2026-12-13` is not touched.
- **Modes:** `--check` prints counts only and exports nothing. `--verify` checks the hashes, the organization and the cutoff without connecting.

No SQL change is needed: `c1_model_reader` already has SELECT on `c1.training_observations` (008). Database errors are reported by type only. The totals and both hashes go into `component_1_model_data.md` before `fresh_week.py` runs, and `fresh_week.py` refuses until they are there.

### Rows missing from the fresh export (pre-registered)

History is append-only. The only way to delete it is a deliberate retention purge, a manual transaction that sets `c1.retention_purge` (`001_schema.sql`). No such purge is known to have run. Fixed now, whatever the export shows:

If any (video_id, observed_at) row of freeze_2026-12-13 is missing from the fresh export, labels, baselines and features are built from the union of the two files: freeze_2026-12-13 rows for observed_at before 14 Dec 2026 00:00 Colombo, fresh export rows from then on, with (video_id, observed_at) unique. The number of missing rows is reported. Otherwise the fresh export is used alone.

Both files are read only after their hashes verify. The union is built in memory and is not written.

## Text

`text_backfill.py` gets a `--fresh-week` mode, separate from the two existing modes:

- **Videos:** it reads the verified fresh export and selects the videos published in the fresh week on the 10 model channels, **whatever their label status**. The selection never uses a label.
- **Call:** `videos.list`, as now, with the key in the header and never printed. A `--dry-run` comes first.
- **Output:** `results/text_backfill/derana_fresh_week_text_<fetch date>.parquet` plus its manifest. The name is fixed in code before the fetch. The manifest records the source export's id and content hash and the selection rule.
- **Check:** `text_features.load_fresh_week_text` accepts the file only if its ids equal that selection, in id order.

About one quota unit per 50 videos. The fetch is run by the project owner, and its hashes go into `component_1_model_data.md` before scoring. A video the API does not return gets `text_missing` 1 and NaN features, as in training.

**Assumption.** The title, description and tags are fetched 2 to 3 weeks after upload and are assumed to be those of the upload day. The training text was fetched on 29 Dec 2026, weeks to months after upload, so the two fetches are not at the same video age. Edits made after publication can carry later information into the features, and the amount of editing can differ between training and fresh videos.

## Scoring script

`research/component_1/modeling/fresh_week.py` (new) reads only local verified files: no database, `.env` or network.

**Before reading any fresh-week data, it refuses unless:**

1. this plan exists with its "Pre-registered rules" section;
2. every model file and `index.csv` of both runs has the SHA-256 listed under "Frozen models";
3. the `similarity_weighted` thresholds in `classification_metrics.csv` are 0.432139 (run 4) and 0.372174 (run 5), to within 1e-6;
4. `freeze_2026-12-13` verifies, and both runs' `run.json` name its content hash;
5. the run 4 inputs built from the training freeze equal the saved run 4 inputs, and the saved run 4 models reproduce the saved run 4 test scores (`holdout.derana_side`);
6. the same holds for run 5 with the Derana text (`holdout_run5.run5_derana_side`);
7. the fresh export's and the fresh text file's hashes are written in `component_1_model_data.md`, and both files verify.

**Then:**
- it counts the rows of `freeze_2026-12-13` missing from the fresh export. It builds the fresh table with `dataset.build_dataset` on the fresh export alone, or on the union if any row is missing (see "Rows missing from the fresh export"). Then it selects the scored videos and builds the inputs;
- it checks that they have the saved models' columns;
- it scores, computes the rules and the described measures, and writes `results/modeling/freeze_2026-12-13/fresh_week/` (git-ignored) **once**: `summary.md`, `metrics.csv`, `classification.csv`, `channels.csv`, `checks.json` (nights, offsets, first observations, consistency), `predictions.csv` and `run.json`;
- it writes nothing if it stops.

No title, description or tag is printed or written.

## Frozen models

Read from `research/component_1/results/modeling/freeze_2026-12-13/<run>/models/` (git-ignored). The dashboard's exported copies are not used.

All models are XGBoost. Each was trained on the 3,441 labelled Derana videos published before 22 Nov 2026 00:00 Colombo, from `freeze_2026-12-13` (content SHA-256 `cdee5c153a4736fca16fd30fcc6de3880cb2d852153ada3a9d8ce4f3837aae00`).

The hashes below were computed on 2 Jan 2027 from the files:

- The 12 run 4 hashes already in `component_1_model_data.md` (`index.csv`, `traditional_pooled`, the 10 `similarity_weighted`) are unchanged.
- The 12 run 5 hashes recorded by the holdout run 5 on 29 Dec 2026 are unchanged.
- The `channel_only` and bstar hashes are recorded here for the first time.

**run4_final**

| File | Strategy | Channel | SHA-256 |
|---|---|---|---|
| `models/index.csv` | — | — | `bd5b4b3911a9c51071977383d13e17787c89cd0c4a9e7714d51a8ec23fe49f76` |
| `models/traditional_pooled__all_channels.json` | traditional_pooled | all channels | `c7c55e07847dd9cac489d9db0c98acc08c834a19831110edb9a5cfdec230c735` |
| `models/similarity_weighted__UCCK3OZi788Ok44K97WAhLKQ.json` | similarity_weighted | Ada Derana | `3ed69d569db41aee749869a2bf5f6b273b2d6486e62d56b2071667ade48801f1` |
| `models/similarity_weighted__UCV1NPkc2O0YZBtx_rhDkicw.json` | similarity_weighted | Ada Derana Education | `8d3b761e36efff4afb982e94faf716e3b7cb77a1704b4dbb137203be6b8e6678` |
| `models/similarity_weighted__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | similarity_weighted | Ada Derana News Channel | `bc8c494d23230f4db5b112834f68d32015b79b02fc728aa1bfe6e61a30520886` |
| `models/similarity_weighted__UCuOtdpOPjHeoEAT4i44mVOg.json` | similarity_weighted | Ada Derana News Channel \| English | `14f54c1bb72ed623f155006538845de4f3a1377ae5aaa1ea2db5aac4b5168758` |
| `models/similarity_weighted__UC11bd3xGXwzf_naIePO1n4g.json` | similarity_weighted | Ada Derana Tamil | `cebd6ee8ffd44e7fae2ca395335230091e50db0cbc636a7f780d76715f982013` |
| `models/similarity_weighted__UCs8gVM6lPhRZk3L_zZmedpw.json` | similarity_weighted | Dream Star | `aed89e0b5552bf61d6c68f8e05d614c5d72c112dc0a23f68ddeba3bed5566609` |
| `models/similarity_weighted__UCOPPH1_whpThgY6e7r3qg-w.json` | similarity_weighted | FM Derana | `51a7707822779926bdc376ed992c44d8648851fe5b675c8d22ca5815c3c7eb47` |
| `models/similarity_weighted__UCVsi4vIpAcKl825aPQV4IjA.json` | similarity_weighted | Pulse.lk | `bae8517e9eece1aa0991efc2317cc3039d86aa22f6481289a1542cdf33f0b4dd` |
| `models/similarity_weighted__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | similarity_weighted | TV Derana | `906fec206847976d2b81e54dba47e2ad94b686a9c4a9df1ada47a8fd45db7017` |
| `models/similarity_weighted__UCbkMFGQ_RWIf0OiYeOpf6Ng.json` | similarity_weighted | TV Derana LIVE | `91a0e0bd3b992eb17109d745bbe331d4cbea38d30d9ae8255d6822a2123d5902` |
| `models/channel_only__UCCK3OZi788Ok44K97WAhLKQ.json` | channel_only | Ada Derana | `1bcd55d99047a98902fbd046d3a92a25c0911e5668e42dd7853012e5b0ed5611` |
| `models/channel_only__UCV1NPkc2O0YZBtx_rhDkicw.json` | channel_only | Ada Derana Education | `15d4e856b30b09d8cfd864f06805122a04d462bac0d6be3187d577b19a2e4806` |
| `models/channel_only__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | channel_only | Ada Derana News Channel | `27e203b06e3b07f9c90636348906b38be07334e14f2ad124e5082aefb308d7c1` |
| `models/channel_only__UCuOtdpOPjHeoEAT4i44mVOg.json` | channel_only | Ada Derana News Channel \| English | `391468d9eae70da94180cf10a9c2424d54e9f29cf7b6b8e5687a60051568affd` |
| `models/channel_only__UC11bd3xGXwzf_naIePO1n4g.json` | channel_only | Ada Derana Tamil | `224267732478f5cfb4326d7b18437d4c03b878a095f4ffe494fca9b8f2e04490` |
| `models/channel_only__UCs8gVM6lPhRZk3L_zZmedpw.json` | channel_only | Dream Star | `c043211c0a305b7196bb4c40245db9ad5cb4871d759de0fffdc1905ccbe10a79` |
| `models/channel_only__UCVsi4vIpAcKl825aPQV4IjA.json` | channel_only | Pulse.lk | `9e66b9a61d2e5df557fd68a813c298ebfd3fd08f377c3448a16870b02168d71c` |
| `models/channel_only__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | channel_only | TV Derana | `8fd134de57cfff679add0f9326bd8110190a04f929cd7c24a520f075284469aa` |
| `models/traditional_pooled_bstar__all_channels.json` | traditional_pooled_bstar | all channels | `df38a04d6cbac7825d738fa63fe03f70a6bb76cfbf091a5b353f666d4f006fe4` |
| `models/similarity_weighted_bstar__UCCK3OZi788Ok44K97WAhLKQ.json` | similarity_weighted_bstar | Ada Derana | `d7d6c3f5eb4c59bfbb9c1f8012ce8a1d021b091ccd0a4788843552c6995f20ed` |
| `models/similarity_weighted_bstar__UCV1NPkc2O0YZBtx_rhDkicw.json` | similarity_weighted_bstar | Ada Derana Education | `a27c08706fd997218a4fbcb90f51114f9ce17649ea6bedd636663e33b0c8ca3a` |
| `models/similarity_weighted_bstar__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | similarity_weighted_bstar | Ada Derana News Channel | `024e6f4115a923b95c782fd60be576e9d40eae81e85eced6efddce701f0c3813` |
| `models/similarity_weighted_bstar__UCuOtdpOPjHeoEAT4i44mVOg.json` | similarity_weighted_bstar | Ada Derana News Channel \| English | `19adff77d4b3ea8450b2f984605aa21f1fe63fd7a873d6372543fe20104e5b55` |
| `models/similarity_weighted_bstar__UC11bd3xGXwzf_naIePO1n4g.json` | similarity_weighted_bstar | Ada Derana Tamil | `abb65d3346c7a44ad9bc04c7d689fab3f9cf0b01880bdec35b37aaa5caf4d7b9` |
| `models/similarity_weighted_bstar__UCs8gVM6lPhRZk3L_zZmedpw.json` | similarity_weighted_bstar | Dream Star | `9eb11ce6a75f50d393c649e9a754f504d34cdab64c7410f827c6152aa0447d68` |
| `models/similarity_weighted_bstar__UCOPPH1_whpThgY6e7r3qg-w.json` | similarity_weighted_bstar | FM Derana | `51c71a08079cbc3e7192d7fd913534e3e5f1988b84b325a088550ec6f9666273` |
| `models/similarity_weighted_bstar__UCVsi4vIpAcKl825aPQV4IjA.json` | similarity_weighted_bstar | Pulse.lk | `62ef6384dbb1ce4fae16e4ef4d70949737d7db5831b625f39b766e45b43c2079` |
| `models/similarity_weighted_bstar__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | similarity_weighted_bstar | TV Derana | `c40b8f384d6b6c98ea8f4cb4e3768b60ef80204193a4195c7918e9066e16ec0a` |
| `models/similarity_weighted_bstar__UCbkMFGQ_RWIf0OiYeOpf6Ng.json` | similarity_weighted_bstar | TV Derana LIVE | `8f6f0024f7df21a5317cbeccc0a3ae2b58aa7a985c79cdea154e6c3e5deca9fb` |

**run5_text**

| File | Strategy | Channel | SHA-256 |
|---|---|---|---|
| `models/index.csv` | — | — | `b10221a69a240b4c0652913f92e5500ea1958c9bff8f31673efab8734ad161c9` |
| `models/traditional_pooled__all_channels.json` | traditional_pooled | all channels | `6ed88625750c9aba7cf7f90e42ca6b1fdd1a1dffa848b36b0b1635335e5d7e55` |
| `models/similarity_weighted__UCCK3OZi788Ok44K97WAhLKQ.json` | similarity_weighted | Ada Derana | `e745ec1399806353464dc38ef31186c00f6ca6e2693a0bc1d8d0853119f1669f` |
| `models/similarity_weighted__UCV1NPkc2O0YZBtx_rhDkicw.json` | similarity_weighted | Ada Derana Education | `789f536bf1aae908420d046eb6efff24e2ff74075dd31450153fc448789c2dab` |
| `models/similarity_weighted__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | similarity_weighted | Ada Derana News Channel | `c62ce7d02d10f3b4171b337d59c1bfcaea019a7bc6dfa19a63823a4fc5cf26a1` |
| `models/similarity_weighted__UCuOtdpOPjHeoEAT4i44mVOg.json` | similarity_weighted | Ada Derana News Channel \| English | `fa9d45756550b1523445393a583f032bd1f7d5b21eaf830386f9f9cada39da72` |
| `models/similarity_weighted__UC11bd3xGXwzf_naIePO1n4g.json` | similarity_weighted | Ada Derana Tamil | `0a387f78e0fba401eab0a07df8fac5b3ad5f4bf8fabaf6b19ca49f85e13408ef` |
| `models/similarity_weighted__UCs8gVM6lPhRZk3L_zZmedpw.json` | similarity_weighted | Dream Star | `1e15c973a883bcaa4e2006f1ac48dae2e8aadfc33abe2bf5ab2cb77038af6e24` |
| `models/similarity_weighted__UCOPPH1_whpThgY6e7r3qg-w.json` | similarity_weighted | FM Derana | `53f7b5e9edfe7c170be45437294d55f8a9b44b0979abab66ef947a62c7af962a` |
| `models/similarity_weighted__UCVsi4vIpAcKl825aPQV4IjA.json` | similarity_weighted | Pulse.lk | `ee2634cfa79c70dadacb380b3fe1dd0020ee6933b587ca71791001950aa83145` |
| `models/similarity_weighted__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | similarity_weighted | TV Derana | `e9b3cd51a249aaca81d30142ab23fba4bc0325aa3b5898ee1bb48f91d60bd97f` |
| `models/similarity_weighted__UCbkMFGQ_RWIf0OiYeOpf6Ng.json` | similarity_weighted | TV Derana LIVE | `3880391e61b7dd20484df3f27bb926ad8d837fcf5d426c8e58e6c3158619e43f` |
| `models/channel_only__UCCK3OZi788Ok44K97WAhLKQ.json` | channel_only | Ada Derana | `deb975d95a1fc09a96a89235e8647ac8cbe8c527e615a93ab2c58b3e798bb00a` |
| `models/channel_only__UCV1NPkc2O0YZBtx_rhDkicw.json` | channel_only | Ada Derana Education | `ccae3a475de6ed28ecbcbdd854a0c6002dad230a56e9842137a4b31d13a76a3e` |
| `models/channel_only__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | channel_only | Ada Derana News Channel | `fb299516656d7f698a81f4ed975b3593210d3d77be0c5f78631a06a5d5bd0014` |
| `models/channel_only__UCuOtdpOPjHeoEAT4i44mVOg.json` | channel_only | Ada Derana News Channel \| English | `b22f43795e722dbe647722fd802d1ced392ff03608ccc40e22845ea5820e8161` |
| `models/channel_only__UC11bd3xGXwzf_naIePO1n4g.json` | channel_only | Ada Derana Tamil | `793ba01f0df0756e3d0df24495fbf28095d154032d678ab8c8355a73ca714ccb` |
| `models/channel_only__UCs8gVM6lPhRZk3L_zZmedpw.json` | channel_only | Dream Star | `d7151dbaa1d25104c3d58f4a86a5f93e45f382488b659afc9999b5cf84f7df3e` |
| `models/channel_only__UCVsi4vIpAcKl825aPQV4IjA.json` | channel_only | Pulse.lk | `ec3574f3f09f8ee471e360379ef266c6120e5143aaf76098e1dcc67847ae425f` |
| `models/channel_only__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | channel_only | TV Derana | `b9fa6ce728c508ad9f3558eaf494854ccf94b085e7863b062d313b71c39f913d` |
| `models/traditional_pooled_bstar__all_channels.json` | traditional_pooled_bstar | all channels | `6ff8688446538e188fc695775c1da360352089accb46fcf6053732418ea254fd` |
| `models/similarity_weighted_bstar__UCCK3OZi788Ok44K97WAhLKQ.json` | similarity_weighted_bstar | Ada Derana | `0b6a822c1c0b19a1550a4f6c9f774eaf43b3d3857b07fa6107946a199f2ae90d` |
| `models/similarity_weighted_bstar__UCV1NPkc2O0YZBtx_rhDkicw.json` | similarity_weighted_bstar | Ada Derana Education | `b90ec95013334de267f67fcc413517d9ebeec5ffb8c89fb2356a2d5dc0c7b511` |
| `models/similarity_weighted_bstar__UCW_rA_jb-_vbZtU4cTpnT5Q.json` | similarity_weighted_bstar | Ada Derana News Channel | `14e4ddf1212102edc880a3f601ddff92b85913d3557b3dce07da0ed7f8cd82c5` |
| `models/similarity_weighted_bstar__UCuOtdpOPjHeoEAT4i44mVOg.json` | similarity_weighted_bstar | Ada Derana News Channel \| English | `63b5d90ecbd36ff700ad31122670e4ebd306342ebf00af61eed66f47f073ef63` |
| `models/similarity_weighted_bstar__UC11bd3xGXwzf_naIePO1n4g.json` | similarity_weighted_bstar | Ada Derana Tamil | `fe517b5b819ee6dcc99cf899847c629938a35947aab33f013665d08bd56cdba6` |
| `models/similarity_weighted_bstar__UCs8gVM6lPhRZk3L_zZmedpw.json` | similarity_weighted_bstar | Dream Star | `a59ab9f621f4b253992bc624dd421cc34c61bd5231daf859e4dc695ee5c3c4dc` |
| `models/similarity_weighted_bstar__UCOPPH1_whpThgY6e7r3qg-w.json` | similarity_weighted_bstar | FM Derana | `c5ce320ef564cc60c5d670a04702decea594577e304dbc7f8ca5af51faead834` |
| `models/similarity_weighted_bstar__UCVsi4vIpAcKl825aPQV4IjA.json` | similarity_weighted_bstar | Pulse.lk | `126f7ec117a359791bdbff08a00772ff80ae0d8a80a2ea58b93cc0083db47c44` |
| `models/similarity_weighted_bstar__UCRDDfbYPHX_GUJ4lcQYTc8A.json` | similarity_weighted_bstar | TV Derana | `389d510ee05536d84b30f792a2ff91af2d569104da156f2dce6735edc52c3b67` |
| `models/similarity_weighted_bstar__UCbkMFGQ_RWIf0OiYeOpf6Ng.json` | similarity_weighted_bstar | TV Derana LIVE | `5b450e310656000cb938c2f901c1d2604976213857b1d8d5e489b2e6517fd0d6` |

## Order of work

1. This plan is committed before the fresh export is made.
2. Code and tests, on synthetic data only:
   - `preprocessing/fresh_week_freeze.py`;
   - the `--fresh-week` mode of `text_backfill.py`;
   - `text_features.load_fresh_week_text`;
   - `modeling/fresh_week.py`.
3. Export: `fresh_week_freeze.py --check`, then the export, then `--verify`. The totals, both hashes and the observations-per-night report go into `component_1_model_data.md`.
4. Text: `text_backfill.py --fresh-week --dry-run`, then the fetch, then the text check. The hashes go into `component_1_model_data.md`.
5. `fresh_week.py` runs once.
6. The results are recorded in `component_1_model_data.md`, with the notes below. Any dashboard change is proposed separately, after the results are recorded.

Steps 3 to 5 each run once. A failure before a result is written may be fixed and run again. A change after any result is known goes in "Amendments".

## Limitations

- **One week, few channels.** The intervals resample videos within the counted channels, so they do not cover other weeks, channels or training data.
- **The week before Christmas** may not be a typical week.
- **Missed night of 25 Dec:** about 2 of the 7 days have day-7 snapshots up to 24 h from their target (see "Missed night").
- **Current values:** `duration_seconds`, `category_id` and `published_at` come from the view's current values, not the values at upload.
- **Late discovery:** the collector's discovery budget can find some uploads late. First observations are reported.
- **Upload-day text is assumed, not known** (see "Text"). The fresh text is fetched at a different video age than the training text.
- **Four rules, no correction** for multiple comparisons. R1 is primary.

## Amendments

| Date | Change | Reason | Made after a result was known? |
|---|---|---|---|
