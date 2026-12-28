# Component 1 refinement plan

Written on **25 December 2026, before any result of these refinements exists.** No
counterfactual, conformal or holdout result had been computed when this was written.
Any change made after a result is known goes in "Amendments" at the end, with its date
and reason, and the original text stays.

Revised 27 Dec 2026 before any result: test week made primary.
Corrected 27 Dec 2026 before any result: FM Derana has 5 training videos; its zero coverage comes from the existing under-20 rule in confidence.levels().

| Refinement | What | Status |
|---|---|---|
| 1 | Actionable recommendations (counterfactual plans) | run once 27 Dec 2026; results in component_1_model_data.md |
| 2 | Uncertainty-aware confidence (Mondrian conformal prediction) | optional, if time allows |
| 3 | Holdout test on the Capital Maharaja channels | run once 28 Dec 2026; results in component_1_model_data.md |

## Rules for every refinement

- **The saved final models only.** The `similarity_weighted` XGBoost models of run 4
  (`run4_final/models/`). Nothing is trained, retrained or tuned, and no setting is
  chosen on the test period (30 Nov 2026 on).
- **Local files only.** The verified freeze through `load_frozen()` (both hashes
  checked), the files of `run4_final/` and the committed artifacts. No database
  connection, no `.env`, no YouTube API, and no read of `c1.evaluation_observations`.
- **Component 1 files only.** Shared files (`requirements.txt`, `backend/main.py`,
  `AppRoutes.tsx`, `shared/`) are not edited.
- **One run.** Each script writes to a new folder under `run4_final/` and refuses to
  run if that folder exists, like `top_quartile.py`.
- **The test period was already seen once,** in run 1, before the strategies were
  redesigned (see `component_1_model_data.md`). Every report of a test-week number
  says so.

## What the refinements build on

| Item | Value | Where |
|---|---|---|
| Models | 10 saved `similarity_weighted` models, one per channel with test videos. 8 channels have at least 20 training videos and are offered in "Plan a video". FM Derana (5) and TV Derana LIVE (4) have a model but fewer than 20 | `run4_final/models/index.csv`; `artifacts/models/` |
| Training rows of the models | the 3,441 labelled videos published before 22 Nov 2026, **validation week included** | `final.py`, `final_fold()` |
| Model inputs | the 22 columns of `plan.json` `columns`; the exact rows of every training and test video | `models/inputs_base_{train,test}.parquet` |
| Class threshold | 0.432139: the highest F1 on the validation week, with the validation models | `classification_metrics.csv` |
| Usual range | length between the 5th and 95th percentile of the channel's training videos; at least 5 training videos at that hour; gap at most their 95th percentile. Weekday and category not checked | `confidence.usual_range()`, `predictions.outside_usual()` |
| Confidence level | High / Medium / Low by training videos (100, 20) and inside/outside the usual range | `predictions.confidence()` |
| "Plan a video" and top opportunities | score one made-up plan, or a fixed grid of 5 lengths × 24 hours × 7 weekdays × categories at the typical gap, with the channel's state at the freeze cutoff | `predictions.py`, `export_dashboard.py`, `PlanVideo.tsx` |

## Refinement 1: actionable recommendations

### Question

For a planned video that the model puts below the threshold, what are the smallest
changes to its length, publish hour, weekday or upload gap, inside the channel's
usual range, that bring the model's estimate to the threshold or above? How often do
such changes exist, how large are they, and do they stay plausible for the channel?

The answer is **the model's what-if**. It shows how the saved model responds, not
what would happen to the views.

### Models and starting plans

- The channel's saved final `similarity_weighted` XGBoost model, read with
  `predictions.load_model()` and scored with the same `DMatrix` as
  `predictions.score()`, without its SHAP values (a test checks that the probabilities
  are identical).
- **Starting plan:** the video's real model inputs, read row by row from
  `inputs_base_test.parquet` (test week) or `inputs_base_train.parquet` (validation
  week). History features are the video's own values at its publication, so the
  `n_prior` cap of "Plan a video" does not apply.
- **Below threshold:** a starting plan with a probability below 0.432139. Only these
  get suggestions. "Reaches the threshold" means a probability ≥ 0.432139, as on the
  dashboard.
- Before searching, the script checks that the saved models reproduce the saved run 4
  test scores (tolerance 1e-6), as `export_dashboard.py` does, and stops if they do not.

### Actionable and fixed features

| Kind | Model inputs | Rule |
|---|---|---|
| Actionable | `duration_seconds` (with `duration_bucket_short`/`_long` set from it: short if ≤ 60 s) | may change |
| Actionable | `publish_hour` | may change |
| Actionable | `publish_weekday` | may change |
| Actionable | `days_since_previous_upload` | may change; stays missing for a channel's first video in the data (`is_first_in_data`) |
| Fixed | channel (the model itself), `category_id_*` | never changes |
| Fixed | `baseline_7/14/30`, `n_prior_7/14/30`, `size_band_*`, `size_band_backfilled`, `is_first_in_data` | never changes |

### Feasible values: the usual range

Feasible values come from `confidence.usual_range()` applied to **the channel's
training rows of its final model** (videos published before 22 Nov 2026). For the 8
offered channels this is exactly `usual_length`, `videos_per_hour` and
`longest_usual_gap_days` in `plan.json`. The same range is used for both weeks.

| Feature | Grid values tried (each plus the starting value) | Feasible if |
|---|---|---|
| Length | the 5th, 10th, …, 95th percentiles of the channel's training lengths, rounded to whole seconds (19 values) | between the 5th and 95th percentile (`usual_length`) |
| Hour | 0 to 23 | at least 5 training videos at that hour |
| Weekday | Monday to Sunday | always (the rule does not check weekday) |
| Gap | the 0th, 10th, …, 90th and 95th percentiles of the channel's training gaps (11 values) | at most the 95th percentile |

- **A suggested plan must be inside the usual range as a whole:**
  `outside_usual()` returns an empty list. So a starting value outside the range
  (for example an hour with fewer than 5 training videos) has to change, and this
  change counts. A suggestion for a channel with at least 20 training videos is
  therefore never Low confidence because of the plan.
- **FM Derana (5 training videos) and TV Derana LIVE (4) have fewer than 20.** The
  existing rule counts no plan of such a channel as inside its usual range
  (`confidence.levels()`: inside needs at least 20 training videos, `MIN_MEDIUM`), so
  they have no feasible plan and get no suggestions. Their coverage is 0 by
  construction. This is reported, not patched. A fallback to the usual range of similar
  channels is not part of this plan.

### Method: exhaustive grid search

1. Build every combination of the grid values of the four features. At most 20
   lengths × 24 hours × 7 weekdays × 12 gaps = 40,320 plans per video. Keep the
   feasible ones that differ from the start.
2. Score them all with the channel's model in one `DMatrix`.
3. **Candidates:** feasible plans with a probability ≥ 0.432139.
4. **Order:** fewest changed features first, then the largest probability gain, then
   the smallest proximity (defined below), then the feature order length, hour,
   weekday, gap with the smaller value first. The order is fully determined, so a
   second run gives the same suggestions.
5. **Up to 3 diverse suggestions:** go down the order and take a candidate unless an
   already chosen suggestion changes exactly the same set of features. For example,
   "change the hour" and "change the hour to another value" are not both taken.
6. A video without candidates gets no suggestion. Its best reachable probability in
   the grid is still recorded (descriptive).

The search takes a `predict(rows) -> probabilities` function, so the tests can use
hand-written models with known optima.

### Baselines

| Baseline | Difference from the main method |
|---|---|
| Unconstrained grid | No usual-range limit. Length: the 1st, 5th, 10th, …, 95th and 99th percentiles of **all channels'** training lengths (21 values). Hour: all 24. Weekday: all 7. Gap: the 0th, 10th, …, 90th, 95th and 99th percentiles of all channels' training gaps (12 values). Same order and diversity rule |
| One feature at a time | Changes exactly one feature, to its best feasible value (the usual-range rule of that feature only). The others keep their starting values, even if they are outside the range. Suggestions: the single-feature changes that reach the threshold, one per feature, by largest gain, up to 3 |

The main method gives the same first suggestion as one-at-a-time whenever one change
is enough and the start is inside the range. It can differ only when two or more
changes are needed, or when the start is outside the range. The comparison shows how
often that happens.

### Optional comparison with DiCE

DiCE not run: decided 27 Dec 2026 before any result, because its code path is untested and needs a separate environment.

DiCE (`dice-ml`) is run **only if it installs without changing the pinned versions of
`research/component_1/requirements-modeling.txt` (xgboost 3.2.0, scikit-learn 1.9.1)
or the shared pandas and numpy.** It is never added to the shared `requirements.txt`
or the main `.venv`.

- **How:** a separate virtual environment outside the repository (for example
  `C:\Users\acer\venvs\c1-dice`). Install `requirements.txt`, then
  `requirements-modeling.txt`, then `dice-ml` with
  `pip install --dry-run dice-ml` first. If the dry run would change any pinned
  version, DiCE is not run and the report says "not run: dependency conflict".
  The exact version goes in a new Component 1 file,
  `research/component_1/requirements-dice.txt`.
- `counterfactuals.py --dice` imports `dice_ml` only then. The model is wrapped as a
  `predict_proba` function that fills in the fixed features of the video. Settings:
  method `random` (model-agnostic), `total_CFs=3`, `desired_class=1`,
  `features_to_vary` = the four actionable features, `permitted_range` = the usual
  range (hour as a categorical with the feasible hours only), `stopping_threshold` =
  0.432139, `random_seed=42`.
- Scored with the same metrics on the test week (the primary set) only. It is a
  comparison and chooses nothing.

### Metrics

Computed for the main method and both baselines, overall and per channel. The validity
denominator is the below-threshold starting plans of channels with a saved model.

| Metric | Definition |
|---|---|
| Validity | share of below-threshold starting plans with at least one suggestion ≥ 0.432139. Reported with and without FM Derana and TV Derana LIVE |
| Mean probability gain | probability of the first suggestion minus that of the start, in percentage points, over plans with a suggestion; also over all suggestions |
| Sparsity | mean number of changed features (1 to 4) of the first suggestion; share with exactly one change |
| Proximity | mean over the four features of a normalized distance in [0, 1]: length \|log10(1 + L′) − log10(1 + L)\| / (log10(1 + p95) − log10(1 + p5)) of the channel's lengths; hour circular distance / 12; weekday circular distance / 3; gap \|log10(1 + 24g′) − log10(1 + 24g)\| / log10(1 + 24·p95 gap), in hours. Each part capped at 1; an unchanged feature counts 0; a zero range counts 1 if changed |
| Plausibility | share of suggestions with `outside_usual()` empty; also the share of suggestions by confidence level, under the existing rule. 100% for the main method by construction (checked) |
| Diversity | over plans with at least 2 suggestions: mean pairwise number of features whose values differ (0 to 4); also the share of plans with 2 or 3 suggestions |
| Coverage per channel | per channel: below-threshold starting plans, plans with a suggestion and their share. Every plan without one gets a reason: "no saved model", "no feasible plan" or "nothing feasible reaches the threshold". Channels with videos in the week but without a saved model are listed with "no saved model" |

### Evaluation

| Set | Videos | Use |
|---|---|---|
| **Primary: test week**, 30 Nov to 5 Dec 2026 | the 634 test videos, out-of-sample for the final models; each video's real settings are its starting plan | all metrics, all methods, DiCE if run |
| **Secondary: validation week**, 15 to 21 Nov 2026 | the 641 validation videos, same starting-plan rule, **in-sample for the final models** | the same metrics, main method and both baselines, no DiCE |

- **Why the test week is primary:** the final models never saw it, and the metrics of
  Refinement 1 (validity, gain, sparsity, proximity, plausibility, diversity, coverage)
  need no label. Nothing is chosen from them: every setting of the search is fixed in
  this document. The only part that reads test labels is the backtest below, which stays
  exploratory and observational.
- **The test week was seen once before,** in run 1, before the strategies were
  redesigned. Every test-week number in the report says so.
- **The final models were trained on the validation week.** Their scores on those videos
  are in-sample, so the starting probabilities are more extreme than on new videos, and
  the share below the threshold differs from that of a new week. The validation models
  of `classification.py`, which did not see that week, were not saved, and refitting them
  would be retraining. Every validation-week number is marked "in-sample for the final
  models".

### Exploratory backtest on the test week

**Observational, not causal.** It uses the test labels, so it chooses nothing.

- **Target plan:** for each of the 634 test videos, the feasible plan with the highest
  probability in its own grid, history fixed (ties: fewest changes, then the order
  above). The suggestions themselves exist only for below-threshold videos, so this
  target is used to treat every video the same way.
- **Close:** the proximity between the video's real settings and its target plan is
  at most 0.10. The same split at 0.05 and 0.20 is reported as sensitivity, fixed now.
- **Reported:** videos and above-baseline rate (the real label) for close and others;
  their difference with a 95% bootstrap interval (5,000 resamples of videos within
  channels, seed 42, as in run 4); the mean of per-channel differences over channels
  with at least 10 videos in both groups; and both, split by whether the video's own
  probability is below or at or above the threshold.
- **Reading:** a close video is one the model already rates highly, so a positive
  difference partly repeats the model's ranking (test ROC-AUC 0.705). The split by
  the video's own probability limits that. Channel, topic and news events are not
  controlled. A difference is consistent with the suggestions being useful, but it
  does not show that changing a plan would change the views.

### Outputs

`run4_final/counterfactuals/` (git-ignored): `summary.md`, `metrics_overall.csv`,
`metrics_channel.csv`, `suggestions_test.csv`, `suggestions_validation.csv`,
`backtest_test.csv`, `videos.csv` (start and backtest target per video), `status.csv`
(status per video and method), `dice_test.csv` (only if run), and `run.json` (threshold,
grids, versions, commit, and the note that the test week was seen in run 1). The results
then go in `component_1_model_data.md`, in a new section "Actionable recommendations".

### Limitations

- **The suggestions are the model's what-if, not proof of cause and effect.** The model
  learned associations in past videos. A change it rewards may only stand for something
  else, such as the news cycle at that hour.
- The actionable features are not independent in practice. Moving the publish time also
  changes the gap and maybe the weekday. The grid treats them separately.
- Length and gap are tried at 19 and 11 values. A better value between two grid values
  can be missed.
- The probabilities are too high above 60% (validation calibration). A suggestion just
  above the threshold is not a promise of being above baseline.
- Validation-week starting probabilities are in-sample (see "Evaluation"); that week is
  secondary for this reason.
- Only the 10 channels with a saved model can get suggestions, and 2 of them have no
  feasible plan.

## Refinement 2: uncertainty-aware confidence (optional, if time allows)

Started only after Refinement 1 is reported. A prediction set, a subset of {above
baseline, not above baseline}, that should contain the real result for 90% of videos.

| Setting | Value |
|---|---|
| Method | Mondrian (group-conditional) split conformal prediction |
| Score | nonconformity s = 1 − p̂(true class), with p̂ the probability of the class |
| Calibration | validation week only, 641 videos. The scores are `run4_final/validation_scores.csv` (validation models, which did not see that week). The final models' scores on the validation week are in-sample and are not used |
| Target coverage | 90% (α = 0.10). Group quantile: the ⌈(n + 1)(1 − α)⌉-th smallest score of its n calibration videos |
| Groups | the channel. Minimum n = 20 calibration videos. Below that: the channel's videos plus those of its 3 most similar channels (final `channel_similarity.csv`, same order as the models), and if still below 20, all channels. Which fallback each channel used is reported |
| Applied to | the saved run 4 test scores (final models) |
| Reported on the test week | per channel and overall: coverage, mean set size, share of sets with one class, with both, and empty |
| Comparison with High / Medium / Low | coverage and set size within each level; a table of level against set size |

- **The guarantee is only approximate.** It needs calibration and test scores from the
  same model. Here they come from the validation models and the final models, so the
  coverage is checked on the test week, not assumed.
- With 2 classes and a 90% target, many sets will contain both classes. That is the
  honest answer for this model (ROC-AUC about 0.7) and is reported as such.
- The test week is read once to report. α, groups and the minimum are fixed here.

## Refinement 3: holdout test (not run)

The holdout test has not been run. Its plan is **unchanged** by this document:

- The 23 Capital Maharaja channels are the holdout organization
  (`component_1_collection_design.md`, "2026-10-20 revision"). Their data never enters
  training or tuning and reaches model code only through `c1.evaluation_observations`.
- Model code is refused that view until `009_model_reader_grant_evaluation.sql` is run,
  at evaluation time only, after the final model, the freeze manifest it was trained on
  and their hashes are recorded (`component_1_model_data.md`, "Access model").
- The timeline on the Model & Methodology page lists it for 22 Dec 2026 as planned. It
  has not happened, and the freeze table in `component_1_model_data.md` still has no
  recorded totals and hashes. That record is a prerequisite of the existing plan, not a
  change to it.
- Refinements 1 and 2 never read the holdout. Whether suggestions or conformal sets are
  later shown for holdout channels is outside this plan.

### Holdout test: pre-registered

Written on **28 December 2026, before any holdout data was read.** No holdout row,
count or result existed when this was written: `c1.evaluation_observations` had not
been read by any code, `009` had not been run, and there was no holdout export. The
existing plan above is unchanged; this section fixes the analysis it left open. It is
the one refinement allowed to read `c1.evaluation_observations`, once, through
`evaluation_freeze.py`.

**Prerequisites, done 28 Dec 2026:** the training freeze's totals and both hashes, and
the SHA-256 of `models/index.csv` and of the 11 model files below, are recorded in
`component_1_model_data.md`.

| Setting | Value |
|---|---|
| Models | the saved run 4 XGBoost models only. No training, retraining or tuning of any kind; no B\* variants; no other algorithm |
| B (primary) | each holdout channel is scored by the saved `similarity_weighted` model of its most similar Derana channel, among the 10 Derana channels with a saved model |
| A (comparator) | the saved `traditional_pooled` model |
| `channel_only` (reference) | a channel with no training videos gets the training positive rate over all channels (0.4316, 3,441 videos), a constant, so its ROC-AUC is 0.5 by construction |
| Not run | (C), the average of the 3 most similar channels' models |
| Similarity profile | profile v2 of the holdout channel from its own snapshots and videos published before 22 Nov 2026 00:00 Colombo (the final training period). The columns are those of the Derana profiles of run 4 (the Derana top categories 24 and 25; a holdout channel with none of them has share 0, and its other categories are not used). Standardized with the Derana channels' means and spreads (population SD), so each holdout channel is placed on its own and no holdout channel changes another's neighbour. Cosine similarity, as `strategies.similarity_matrix` |
| Neighbour | the highest cosine similarity; a tie takes the first in channel id byte order. A missing profile feature counts as the Derana mean; a channel with no profile at all has similarity 0 with every channel, takes the first in channel id order and is flagged `profile_missing`. Each holdout channel's neighbour and similarity are recorded |
| Videos | published 30 Nov to 5 Dec 2026 (Asia/Colombo midnights: from 30 Nov 00:00, before 6 Dec 00:00), from observations before 14 Dec 2026 00:00 Colombo (the training freeze's cutoff). A video counts only if its 7-day window closed before that cutoff |
| Label | `above_baseline` at 7 days against the channel's own baseline (`labels.py`), MIN_PRIOR 5. No `top_quartile` |
| Inputs | the 22 columns of the saved models, built by the run 4 code (`features.py`; categories fixed by the Derana training rows). A category the training rows never had gives zeros in every category column. Size band from the channel's own subscriber snapshots. The channel's own `baseline_7` and `n_prior_7` from its own earlier videos, as for every video. No view filter |
| Primary metric | mean per-channel ROC-AUC over holdout channels with at least 10 scored videos and both classes |
| Secondary | overall ROC-AUC and PR-AUC for B, A and `channel_only`; B's classes at the existing threshold 0.432139 (not re-tuned): accuracy, balanced accuracy, precision, recall, F1; and the majority class baseline, always "not above baseline" as in run 4 |
| Intervals | 95% percentile intervals from 5,000 resamples of videos within each counted channel, seed 42 (`evaluate.bootstrap_difference`). B's primary metric: B against a constant 0.5, plus 0.5, so it uses the same resamples. B minus A: paired. A resample where a channel has one class leaves that channel out of that resample |
| Comparison with Derana | the Derana test week (0.702 for `similarity_weighted`) is described, not tested |

**Success rules, fixed now. Both are reported whatever the result.**

- "B generalizes" if the lower end of B's 95% interval is above 0.5.
- "Similarity helps on the holdout" if the B minus A interval is entirely above 0.
- If no channel qualifies, neither interval is defined and neither claim is made.

**Data access and order:**

1. `009` is run in the SQL Editor; `evaluation_freeze.py --check` prints counts only.
2. `evaluation_freeze.py` exports once. Its manifest must have organizations exactly
   {capital_maharaja}.
3. `008` is run again to take the view away.
4. The export's totals and both hashes are recorded in `component_1_model_data.md`,
   before any scoring.
5. `holdout.py` runs once. It refuses unless every hash above is in that doc, this
   section exists, the threshold is 0.432139, and the inputs and saved models reproduce
   run 4. It writes `run4_final/holdout/` once.

**Reporting:**

Revised 28 Dec 2026 before any holdout data was read: a separate "Holdout validation"
dashboard page, approved by the team leader, replaces "nothing on the dashboard".

- Per-channel results are anonymized ("channel 1..n", in channel id byte order) in the
  docs and on the dashboard. The key to the numbers stays in the git-ignored
  `predictions.csv`.
- The dashboard gets a separate "Holdout validation" page later (not built yet). It shows
  only:
  - aggregate results: B's primary metric with its 95% interval, B minus A with its
    interval, and the number of qualifying channels;
  - the anonymized per-channel rows (channel 1..n).
- The page never names the holdout organization or any of its channels, and shows no
  channel id, video or observation. The other dashboard pages show nothing from the
  holdout. `test_c1_no_competitor_exposure` keeps passing.
- If fewer than 23 channels qualify, that is reported and nothing is adjusted.
- No confidence levels or suggestions are made for holdout channels: they have no
  training videos.
- The holdout was never seen before, unlike the test week (seen in run 1). The models,
  settings and threshold were all fixed on Derana data.

## Amendments

| Date | Change | Reason | Made after a result was known? |
|---|---|---|---|
| — | — | — | — |
