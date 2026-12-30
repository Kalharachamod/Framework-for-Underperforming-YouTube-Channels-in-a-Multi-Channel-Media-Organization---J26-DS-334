# Component 1 run 5 plan: text-style features (pre-registered)

Written on **29 December 2026, before any run 5 result exists.** No text feature had been
computed, no run 5 model trained and no run 5 score made when this was written. The only
facts known about the text were the counts printed by `text_backfill.py`. Any change
made after a result is known goes in "Amendments" at the end, with its date and reason,
and the original text stays.

| Step | What | Status |
|---|---|---|
| Text backfill | title, description and tags from `videos.list` | done 29 Dec 2026: Derana 7,200 of 7,220 videos, holdout 5,963 of 5,984 |
| Run 5 on Derana | run 4 with text-style features added | run once 29 Dec 2026 (commit `e0a658e`); "Text-style features help" met on the reused test week; results in `component_1_model_data.md` |
| Holdout run 5 | the holdout test with the run 5 models | run once 29 Dec 2026 (commit `3233605`); "B generalizes (run 5)" met, "Similarity helps on the holdout (run 5)" and "Text-style features help on the holdout" not met; secondary, the original holdout result stays primary; results in `component_1_model_data.md` |

## Why run 5, and what it does not change

The supervisor asked to add the title and description. Run 5 is an **added experiment,
reported beside the main results**. It replaces nothing:

- Run 4 (`run4_final/`, 14 Dec 2026) stays the main Derana result. Its models stay the
  models of the dashboard, "Plan a video" and the SHAP explanations.
- The holdout test (`run4_final/holdout/`, 28 Dec 2026) stays the main holdout result.
  Its pre-registered rules and their outcome ("not met", "not met") are not revisited.
- Run 5 asks one question: **do text-style features of the title, description and tags
  improve the `similarity_weighted` model?**

## Rules

- **Local files only.** The verified training freeze through `load_frozen()`, the files
  of `run4_final/`, the text files below, and for the holdout run 5 only, the verified
  holdout export through `evaluation_freeze.load_evaluation()`. No database, no `.env`,
  no YouTube API.
- **Component 1 files only.** Shared files are not edited.
- **One run each.** Run 5 writes `results/modeling/freeze_2026-12-13/run5_text/` once, and
  the holdout run 5 writes `run5_text/holdout/` once. Each script refuses to run if its
  folder exists. `run4_final/` is read, never written.
- **The holdout key stays closed.** No run 5 code reads `run4_final/holdout/predictions.csv`.
- **Nothing is chosen on the test week or the holdout.** Settings, threshold and feature
  definitions are fixed before either is scored.

## Text data

| File (git-ignored, `results/text_backfill/`) | Videos | Returned by the API | Read by |
|---|---|---|---|
| `derana_text_2026-12-29.parquet` | 7,220 (the training freeze) | 7,200 | run 5 only |
| `capital_maharaja_text_2026-12-29.parquet` | 5,984 (the holdout export) | 5,963 | holdout run 5 only |

- Each file is read only after its SHA-256 and content hash match its
  `.manifest.json`, and its video ids match the freeze or export exactly.
- Run 5 never opens the holdout text file.
- A video the API did not return (deleted or private on 29 Dec 2026) has null title,
  description and tags.

## Assumption: today's text is the upload-day text

`text_backfill.py` fetched the text on 29 Dec 2026, after the videos were published: for
the test-week videos (30 Nov to 5 Dec 2026), 24 to 29 days after. The collector never kept the first-seen title (it overwrites it every night,
and the history tables keep only a hash), so the upload-day text cannot be recovered
from local files.

**Run 5 assumes that the title, description and tags on 29 Dec 2026 are those the video
had when it was published.** This is a limitation, not a fact:

- An editor may change a title or description after seeing how a video performs. Such
  a change carries information from after publication into a "publish-time" feature.
- A video deleted or made private after publication gets the missing flag. Deletion may
  depend on performance, so the flag can also carry later information. This affects 20
  Derana and 21 holdout videos.
- How often titles were edited cannot be measured from local data. Every run 5 report
  states this assumption.

## Text-style features

The features describe the **form** of the text only: length, punctuation, scripts,
emoji, separators, hashtags, links and counts. They use **no words, no word lists, no
topics, no embeddings, no language model and no sentiment**. Topics and meaning are
Component 2's work (BERTopic demand and supply topics, comment intent), and run 5 does
not overlap with it.

### Common definitions

- Text is normalized to Unicode NFC before counting; line ends `\r\n` and `\r` become
  `\n`.
- A **character** is a Unicode code point after NFC.
- **Counted characters** (the denominator of the script shares) are the characters that
  are not whitespace and not U+200C, U+200D, U+FE0E or U+FE0F (zero-width joiners and
  variation selectors).
- **Sinhala** is U+0D80–U+0DFF. **Tamil** is U+0B80–U+0BFF. **Latin** is A–Z, a–z and
  U+00C0–U+024F, without U+00D7 and U+00F7.
- An **emoji** is a code point in U+1F000–U+1FAFF, U+2600–U+27BF or U+2B00–U+2BFF.
  Joiners and variation selectors are not counted, so a joined emoji sequence counts as
  several.
- A **hashtag** is `#` followed by one or more characters that are neither whitespace nor
  `#` (regex `#[^\s#]+`, counted without overlap).

### Features (20 new columns)

| Column | Rule | Empty text | Video not returned |
|---|---|---|---|
| `title_chars` | number of characters | 0 | NaN |
| `title_words` | number of whitespace-separated pieces (`str.split()`) | 0 | NaN |
| `title_has_digit` | 1 if any character is a decimal digit (`str.isdecimal`, any script), else 0 | 0 | NaN |
| `title_question_count` | number of `?` | 0 | NaN |
| `title_exclamation_count` | number of `!` | 0 | NaN |
| `title_emoji_count` | number of emoji code points | 0 | NaN |
| `title_upper_share_latin` | uppercase A–Z over all A–Z and a–z | NaN (no Latin letters) | NaN |
| `title_sinhala_share` | Sinhala characters over counted characters | NaN (no counted characters) | NaN |
| `title_latin_share` | Latin characters over counted characters | NaN | NaN |
| `title_tamil_share` | Tamil characters over counted characters | NaN | NaN |
| `title_separator_count` | number of `\|`, `-` and `:` characters (a hyphen inside a word counts; en and em dashes do not) | 0 | NaN |
| `title_hashtag_count` | number of hashtags | 0 | NaN |
| `description_chars` | number of characters | 0 | NaN |
| `description_lines` | number of `\n` plus 1; 0 if the description is empty | 0 | NaN |
| `description_url_count` | matches of `(?:https?://\|www\.)\S+` | 0 | NaN |
| `description_hashtag_count` | number of hashtags | 0 | NaN |
| `description_has_timestamps` | 1 if a line starts (after spaces, optionally inside `(` or `[`) with a time `m:ss`, `mm:ss` or `h:mm:ss`, as in chapter lists, else 0 | 0 | NaN |
| `description_is_empty` | 1 if the description is empty after stripping whitespace, else 0 | 1 | NaN |
| `tag_count` | number of tags; 0 if the video has none | 0 | NaN |
| `text_missing` | 1 if the API did not return the video, else 0 | 0 | 1 |

- **Missing text is NaN plus the flag `text_missing`.** XGBoost handles NaN itself. No
  value is imputed and no video is dropped, so run 5 scores exactly the videos run 4
  scored.
- The text features are **model inputs only**. They are not added to the similarity
  profile (profile v2 is unchanged, so every neighbour stays the same) or to B\*.
- Run 5 models have **42 inputs**: the 22 of run 4, unchanged, plus these 20.
- **Tests, synthetic data only:**
  - every feature is checked by hand on invented titles in Sinhala, Tamil, English and
    mixed text, with emoji, joiners, chapters and links;
  - changing another video's text changes no feature of a video;
  - a video that was not returned gets NaN in every text feature and `text_missing` 1;
  - the run 4 columns are identical with and without the text features.

## Run 5 on Derana

The run 3 tuning and the run 4 final run, repeated with the 42 inputs. **Everything
except the inputs is that of run 4.**

| Setting | Value |
|---|---|
| Data | `freeze_2026-12-13` through `load_frozen()`, plus `derana_text_2026-12-29.parquet` |
| Periods | the run 4 periods: training before 22 Nov 2026, validation 15 to 21 Nov, test from 30 Nov 2026 (Asia/Colombo midnights) |
| Folds | the three rolling folds of runs 2 and 3 (scored 5–9 Nov, 10–14 Nov, 15–21 Nov 2026) |
| Label | `above_baseline` at 7 days, MIN_PRIOR 5 (`labels.py`) |
| Training rows (final) | the 3,441 labelled videos published before 22 Nov 2026 |
| Test videos | the same 634 videos as run 4 (published 30 Nov to 5 Dec 2026) |
| Algorithm | **XGBoost only**, the main algorithm fixed on 14 Dec 2026. LightGBM, Random Forest and logistic regression are not run, to keep the comparisons few |
| Strategies | the five of run 4: `channel_only`, `traditional_pooled`, `similarity_weighted`, `traditional_pooled_bstar`, `similarity_weighted_bstar` |
| Tuning grid | the run 3 XGBoost grid: `max_depth` 2, 3, 4; `min_child_weight` 1, 5, 10; 200 trees, learning rate 0.1. For `similarity_weighted*` also α 0, 0.25, 0.5, 0.75 and k 3, all |
| Choosing settings | the run 3 rule: overall ROC-AUC averaged over the three folds; a tie takes the first, simplest setting. Settings are chosen again because the inputs changed |
| Seed | 42 |
| Threshold | the `classification.py` rule: the highest F1 on the validation week, with run 5 models trained before 7 Nov 2026. It is fixed before the test week is scored |

**The test week is reused.** It was scored in run 1 (before the strategies were
redesigned) and in run 4, and both results are known. Run 5 scores it a third time.
It is scored once in run 5, with settings chosen on the folds only, but:

- the idea of adding text came after the run 4 and holdout results were known;
- so the run 5 test-week numbers are not a fresh test, and every report says so.

### Primary comparison, fixed now

| Setting | Value |
|---|---|
| Compared | run 5 against run 4, both XGBoost `similarity_weighted` |
| Metric | mean per-channel ROC-AUC over the test channels with at least 10 scored videos and both classes. These are the 6 channels of run 4, because the videos are the same |
| Run 4 scores | `run4_final/test_predictions.csv`, checked first against the saved run 4 models and inputs |
| Interval | paired bootstrap of run 5 minus run 4: 5,000 resamples of the videos within each counted channel, the same videos for both runs, seed 42, 95% percentile interval (`evaluate.bootstrap_difference`) |

**Rule: "Text-style features help"** only if the 95% interval of run 5 minus run 4 is
**entirely above 0**.

- If the interval includes 0, the report says the test week does not show that the text
  features help.
- If it is entirely below 0, the report says that, and nothing else is claimed.
- The result is reported whatever it is.

### Secondary, described, not tested

- Run 5's overall ROC-AUC and PR-AUC for the five strategies, beside run 4's.
- Run 5 `similarity_weighted` minus `traditional_pooled` and minus `channel_only`, with
  paired intervals as in run 4.
- Classes at the run 5 threshold: accuracy, balanced accuracy, precision, recall, F1,
  and the majority class.
- The number of test videos with `text_missing` 1, per class.
- SHAP for the run 5 `similarity_weighted` models, with the share of SHAP importance that
  goes to the text columns.
- None of these changes the primary rule. The intervals are not corrected for the number
  of comparisons.

## Holdout run 5 (secondary)

The holdout test of 28 Dec 2026 repeated once, with the run 5 models. **The original
holdout result stays primary.** Every rule of "Holdout test: pre-registered"
(`component_1_refinement_plan.md`) applies unchanged, except the models and inputs:

| Setting | Value |
|---|---|
| Models | the saved run 5 XGBoost models. Nothing is trained or tuned on the holdout |
| B | each holdout channel scored by the run 5 `similarity_weighted` model of its most similar Derana channel. The neighbours must equal those recorded by `holdout.py`, or the script refuses |
| A | the run 5 `traditional_pooled` model |
| Videos, label, counted channels | as pre-registered: published 30 Nov to 5 Dec 2026, `above_baseline` at 7 days, channels with at least 10 scored videos and both classes |
| Inputs | the 22 holdout inputs built as by `holdout.py`, plus the 20 text features from `capital_maharaja_text_2026-12-29.parquet` |
| Run 4 scores | recomputed from the saved run 4 models, as `holdout.py` does. They must reproduce the recorded primary metric (0.555) before anything else is reported. `predictions.csv` is not read |
| Threshold | the run 5 threshold from the Derana validation week; not tuned on the holdout |
| Intervals | as pre-registered: 5,000 resamples of videos within each counted channel, seed 42, paired |

**Rules, fixed now, reported whatever the result:**

- "B generalizes (run 5)" if the lower end of B's 95% interval is above 0.5.
- "Similarity helps on the holdout (run 5)" if the B minus A interval is entirely above 0.
- "Text-style features help on the holdout" if the interval of B (run 5) minus B
  (run 4), on the same holdout videos, is entirely above 0.
- If no channel qualifies, no interval is defined and no claim is made.

**The holdout is no longer unseen.** It was scored on 28 Dec 2026, and that result was
known when the text features were chosen. The holdout run 5 is a second look at the same
videos.

**Reporting:** channels anonymized as channel 1..n with the numbering of the original
holdout test. No holdout organization or channel name, channel id, video or text appears
in the docs or on the dashboard, and `test_c1_no_competitor_exposure` keeps passing.

## Order of work

1. This plan is committed before any code computes a text feature.
2. `preprocessing/text_features.py` and its tests on synthetic data.
3. Both text files are checked against their manifests (counts and hashes only).
4. Run 5 tuning on the folds; the chosen settings are saved.
5. The run 5 threshold from the validation week.
6. The run 5 final run scores the test week once; the primary comparison is made.
7. The run 5 results are recorded in `component_1_model_data.md`, with the notes above.
8. The holdout run 5 runs once, and its results are recorded the same way.
9. Dashboard changes are proposed (see below).

Steps 4 to 8 each run once. A failure before a result is written may be fixed and run
again. A change after any result is known goes in "Amendments".

## Dashboard

**Nothing on the dashboard changes until both run 5 results are recorded.** After that,
changes are proposed separately and agreed before they are built:

- Run 5 is shown **beside** run 4, labelled as an added experiment, never in its place.
- The holdout run 5 appears only on the "Holdout validation" page, as aggregates and
  anonymized rows, under the original holdout result.
- "Plan a video" keeps the run 4 models. Using run 5 there would need title and
  description inputs from the planner, which is a separate decision.

## Limitations

- **Upload-day text is assumed, not known** (see above). Edits made after publication and
  deletions can carry later information into the features.
- **The test week is seen a third time, and the holdout a second time.** The decision to
  add text was made after both earlier results were known.
- **Few channels:** 6 counted on the test week and 8 on the holdout. The intervals
  resample videos within those channels, so they do not cover other channels, weeks or
  training data.
- **The script shares count code points by Unicode block.** Sinhala written in Latin
  letters (Tanglish) counts as Latin. The emoji ranges are fixed blocks, not the full
  Unicode emoji list.
- **Several comparisons, no correction.** Only the primary comparison decides the claim;
  the others are described.

## Amendments

| Date | Change | Reason | Made after a result was known? |
|---|---|---|---|
| 29 Dec 2026 | `description_lines` treats a whitespace-only description as empty (0 lines), same as `description_is_empty` | the plan did not define "empty" | No, before any feature was computed |
| 30 Dec 2026 | "Plan a video" gets an optional second estimate from the run 5 models when the planner fills in a title, description or number of tags. The features are computed on the server by a standard-library copy of `text_features.py` (`backend/services/component_1/text_style.py`, checked against it by a parity test); the text is sent in a POST body and is never logged, stored, cached or returned. A field left blank takes the channel's typical values (medians over its run 5 training videos), like the gap. The run 5 estimate is shown with the run 5 track record, labelled as the reused test week. The run 4 estimate stays the default; "How to improve this plan", the top opportunities and the confidence levels stay run 4 | the "Dashboard" section above left text inputs as a separate decision; it was taken on 29 Dec 2026 | Yes, after both run 5 results were recorded. It changes no result and no rule |
