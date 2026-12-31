# Component 1 dashboard: collection status, portfolio, predictions, holdout validation and peer comparison

The Component 1 pages in the shared UI (`/c1/*`) show only the owned Derana
channels. Data Collection and Channel Portfolio show live data from the `c1`
schema. Predictions shows the saved results of the final model run (run 4,
XGBoost, `similarity_weighted`) and needs no database. Holdout validation shows the
saved holdout test (Refinement 3) on unseen channels: aggregate results and channels by
number only, also without a database. Peer comparison shows the saved peer comparison
of 31 Dec 2026: Derana channels by name, peer channels only as "Peer channel A, B, ...",
also without a database.

| Page | Route | Data |
|---|---|---|
| Data Collection | `/c1/collection` | Last nightly run (start, end, status), next run "02:00 Asia/Colombo (planned)", Derana channels and videos tracked, snapshots per collection day |
| Channel Portfolio | `/c1/portfolio` | Per Derana channel: latest subscribers, total views, video count, views per subscriber, change since the previous snapshot, 60-day trend line |
| Predictions | `/c1/predictions` | Final test results, test videos with class, confidence, reasons and normalized indicators, SHAP importance, top opportunities, and "Plan a video" (all run 4), and a run 5 card beside them (added experiment, both warnings). "Plan a video" also takes an optional title, description and number of tags; when one is filled, a run 5 line is added under the run 4 estimate. With `peers.json`, "Plan a video" also shows the channel's suggestions from similar channels and a "Peers agree" badge in "How to improve this plan" (display only, see "Suggestions from similar channels"). Exported files, see below |
| Model & Methodology | `/c1/methodology` | Static description of the method (including the run 5 text-style step, no numbers) and the project timeline, with a link to Predictions, from the run 5 timeline item to Predictions, from the holdout and holdout run 5 timeline items to Holdout validation, and from the 31 Dec 2026 peer comparison item to Peer comparison |
| Holdout validation | `/c1/holdout` | The holdout test on 15 unseen channels: primary metric with its interval next to the Derana test, overall ROC-AUC, similarity-weighted against traditional pooling, the two pre-registered rules, classes against the majority baseline, anonymized per-channel rows and limitations. Below them, once exported, the holdout run 5 as a secondary second look (see "Holdout run 5 block"). Exported file, see below |
| Peer comparison | `/c1/peers` | The four notes in bold; per Derana channel (selector): matched peers with similarity, the peer model check, up to 3 suggestions in plain words with both effects in percentage points, a "Works for both" badge and the exploratory note where one applies, the four class counts and every compared value; an overview table of all channels; limitations. Exported file, see "Peer comparison page" |

Every number on the first two pages carries "As of <time> Asia/Colombo · YouTube Data API v3 · collected
nightly". The old mock-up paths redirect: `/c1/growth-prediction` (and
`/growth-prediction`) to Predictions, `/c1/growth-evaluation`, `/c1/niche-pooling`
(and `/growth-evaluation`) to Model & Methodology.

**Sidebar.** `C1_NAV` in the shared `frontend/src/routes/AppRoutes.tsx` lists Data
Collection, Channel Portfolio, Predictions (icon `neural`), Model & Methodology and
Holdout validation (icon `evaluation`). The two new entries were added on 28 Dec 2026
with the team leader's approval; nothing else in that file changed. On 31 Dec 2026 one
more line was added, also approved by the team leader: Peer comparison (`/c1/peers`, icon
`venn`); nothing else in that file changed.

## Predictions page

```
run4_final + verified freeze ── research/component_1/modeling/export_dashboard.py ──▶
backend/services/component_1/artifacts/ (committed) ── PredictionStore ──▶ /api/v1/component-1/predictions*
```

| File in `artifacts/` | Content |
|---|---|
| `predictions.json` | summary metrics and intervals, SHAP importance, track record of the probabilities, class threshold with its test metrics, median indicators per channel, and the 634 test videos with probability, class, confidence, result, views, indicators and top 3 reasons |
| `plan.json` | per offered channel: its state at the freeze cutoff, what its training videos look like, and the length and gap grid of "How to improve this plan" |
| `opportunities.json` | per offered channel: the best of a fixed grid of planned videos |
| `models/<channel_id>.json` | the 8 saved `similarity_weighted` XGBoost models |
| `holdout.json` | the holdout test for the Holdout validation page (see below); written only if `run4_final/holdout/` exists. With `run5_text/holdout/` beside it, also `run5` (see "Holdout run 5 block"); without it the file is byte for byte as before |
| `run5.json` | run 5 (text-style features) for the card beside the run 4 results (see "Run 5 card"); written only if `run5_text/run.json` exists next to `run4_final/` |
| `run5_models/<channel_id>.json` | with run 5: the 8 saved run 5 `similarity_weighted` XGBoost models of the offered channels, for the run 5 estimate of "Plan a video" (see "Plan a video with text"); `plan.json` then also holds `run5` (the 42 run 5 columns in their saved order, the run 5 threshold, each channel's model path, each channel's median text features for a blank field, and the run 5 track record on the reused test week) |
| `peers.json` | the peer comparison for the Peer comparison page (see "Peer comparison page"); written only if `results/peer_comparison/run.json` exists. Without it every other file is byte for byte as before |
| `manifest.json` | freeze id, run and SHA-256 checksums; the backend refuses files that do not match |

The export writes a fixed list of fields: no secrets, no organization, only owned
channels. It trains nothing and stops if the models do not reproduce the saved test
scores.

**Refresh.** The nightly collection does not change this page. After a new freeze
and final run:

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/classification.py     # threshold and validation scores
.venv\Scripts\python.exe -I -B research/component_1/modeling/confidence.py         # accuracy by confidence level
.venv\Scripts\python.exe -I -B research/component_1/modeling/export_dashboard.py   # under a minute
```

Then run the tests, commit `artifacts/`, and restart the backend, which reads the
files once. `artifacts/.gitattributes` turns off line-ending conversion, because it
would change the checksums.

## Holdout validation page

The holdout test of Refinement 3 (`docs/component_1_refinement_plan.md`, "Holdout test:
pre-registered"; results in `docs/component_1_model_data.md`, "Holdout test
(Refinement 3)") ran once on 28 Dec 2026. The page reports it as pre-registered: only
aggregate results and anonymized per-channel rows. It never names the other network or
its channels and shows no channel id, video or observation. The neighbour column shows
the Derana channel whose saved model scored the channel.

```
run4_final/holdout/{summary.md, metrics.csv, classification.csv, channels.csv, run.json}
── export_dashboard.py holdout() ──▶ artifacts/holdout.json ── PredictionStore.holdout() ──▶ /api/v1/component-1/holdout
```

- The export reads those five files only, never `run4_final/holdout/predictions.csv`
  (video ids and the key to the channel numbers). It writes the rounded aggregates,
  the two rules with `met` from `run.json`, the classes (undefined precision as null) and
  one row per channel: `channel` (1..n), videos, above baseline, counted, ROC-AUC of
  both models, PR-AUC, neighbour and similarity. Its checksum is in `manifest.json`
  like every other file. Exporting it again changed no other artifact byte.
- The backend loads `holdout.json` only if the manifest lists it; without it the
  endpoint answers 404 and the other pages are unaffected. The response schema has no
  field for a channel id, name or video, so a changed file cannot pass one through.
  XGBoost is not needed.
- Shown: an intro ("tested on 15 channels of another media network the models never
  saw"); the primary metric 0.555 with its 95% interval 0.480 to 0.619 next to the
  Derana test week 0.702 (described, not tested); overall ROC-AUC 0.641; similarity-weighted
  minus traditional pooling +0.003 (−0.072 to +0.079); both rules with "Not met"; the
  models table; classes at the existing threshold 0.432 against the majority class; the
  per-channel table; that the rules were fixed and pushed to GitHub before any holdout
  data was read; limitations. Every number comes from `holdout.json`.
- Nothing is recomputed: the page and the endpoint show the saved results of the single
  run. `holdout.py` is never run again.

### Holdout run 5 block

The holdout test repeated with the run 5 models (`docs/component_1_run5_plan.md`,
"Holdout run 5 (secondary)"; results in `docs/component_1_model_data.md`). It is a second
look at videos already seen, so the original result above stays primary: its badge,
rules and text do not change.

```
run5_text/holdout/{summary.md, metrics.csv, classification.csv, channels.csv, run.json}
── export_dashboard.py holdout_run5() ──▶ holdout.json "run5" ── PredictionStore.holdout() ──▶ /api/v1/component-1/holdout
```

- The export reads those five files only, never either `predictions.csv` (of
  `run4_final/holdout/` or `run5_text/holdout/`) and never `text_missing.csv`. It
  stops unless the files agree with the original holdout result:
  - the same freeze and holdout export, and the plan section above;
  - run 4 recomputed equal to the recorded result;
  - the same videos, channel rows, counted channels and neighbours. The names are
    compared but not written.
  - It also stops unless the decisions follow the three rules and match the rule lines
    of `summary.md`, the run 5 minus run 4 difference equals the mean of the counted
    channel rows, and the classes use the run 5 threshold.
- It writes:
  - the plan and section, the run commit and both warnings;
  - the three rules with their 95% intervals;
  - B's overall ROC-AUC and primary metric with run 5 and run 4;
  - B's classes at the run 5 threshold against the majority class;
  - one row per channel by number only: videos, counted, ROC-AUC of B with run 5 and
    with run 4, and of A with run 5. There is no neighbour field (`same_neighbours:
    true`), and the schema has none, so a changed file cannot pass one through.
- `small_channel` is exploratory and not pre-registered. It is computed from
  `channels.csv`: the counted channel whose change moves the mean most, its share of
  the change (its change divided by the number of counted channels), and the mean of
  the other counted channels with each run.
- Shown under the limitations, as the card "Second look with text-style features (run 5,
  secondary)":
  - the badge "The result above stays primary" and both warnings in bold;
  - the three rules, with values and intervals:
    - B generalizes (run 5): 0.606 (0.523 to 0.680), met. Since the original rule is
      not met, the page says this second look does not overturn the original "not met".
    - B minus A: +0.054 (−0.021 to +0.131), not met.
    - Text-style features (B run 5 minus B run 4): +0.051 (−0.043 to +0.145), not met.
  - exploratory notes: the overall ROC-AUC fell from 0.641 to 0.579 while the primary
    metric rose. At the run 5 threshold, 75% of the videos are predicted above, with
    accuracy 0.500 against the majority class's 0.520.
  - the per-channel table (channel, videos, counted, B run 5, B run 4, A run 5), with
    "Same neighbours as above";
  - the small-channel note, also exploratory: channel 3 (12 videos) went from 0.000 to
    0.500, which alone moves the mean by +0.063 of the +0.051 change. The other 7
    counted channels average 0.621 with run 5 and 0.635 with run 4.
- Without `run5_text/holdout/`, `holdout.json` has no `run5`, the endpoint has no
  `run5` key and the page shows no block.

### Results

- The primary metric is the mean per-channel ROC-AUC. The page shows both 95%
  intervals and says that the differences are not statistically significant while
  they include zero. It also says that run 1 had already seen the test period.
- A channel with fewer than 10 test videos, or only one kind of result, gets no
  ROC-AUC and is marked as too few to judge.
- Reasons are SHAP values from XGBoost itself (`pred_contribs`), the same numbers as
  in `run4_final/shap/`. Related inputs are added up into one reason, for example the
  three own baselines into "the channel's usual views". The importance chart is the
  mean absolute value of these sums, so a grouped bar is not the sum of the single
  features' bars in the SHAP figures.
- The freeze holds no video titles, so a video is shown by its publish time, with a
  link to YouTube.

### Run 5 card

Run 5 (`docs/component_1_run5_plan.md`; results in `docs/component_1_model_data.md`,
"Run 5: text-style features") is an added experiment. Its card sits below the run 4
results and above "How to read this page", and never replaces a run 4 number. The
summary cards, videos, reasons, track record, top opportunities and "Plan a video" stay
run 4; the card says that "Plan a video" adds a run 5 line when a title, description or
number of tags is filled.

```
run5_text/{primary_comparison.json, test_metrics.csv, bootstrap_intervals.csv,
           shap/shap_importance_similarity_weighted.csv, run.json}
── export_dashboard.py run5() ──▶ artifacts/run5.json ── PredictionStore.run5() ──▶ /api/v1/component-1/predictions/run5
```

- The export reads those five files only, never a run 5 model, score, prediction or any
  title, description or tag. It stops if run 5 was made on another freeze than run 4,
  if `primary_comparison.json` does not match both `test_metrics.csv` files, if its
  `text_helps` does not follow the rule (lower end above 0), if the SHAP table has
  other features than the 35 known inputs, or if the SHAP share of the 20 text columns
  recomputed from that table differs from the saved one.
- Shown: both warnings in bold, copied from `run5_text/run.json` (the test week is reused,
  so this is not a fresh test; the text is assumed to be that of the upload day); run 5
  and run 4 similarity-weighted with the difference and its paired 95% interval; the
  pre-registered rule "Text-style features help" with Met or Not met and the reminder
  of the reused test week; a table of run 5 beside run 4 for the three strategies; the
  two paired comparisons against traditional pooling and channel-only (described, not
  tested); the SHAP share of the text columns and the 10 largest inputs with their
  kind; a note that SHAP describes the model, not causes.
- The card is hidden while loading and when the export has no `run5.json` (404); any
  other error shows inside the card and leaves the rest of the page as it is.

### Class and confidence

- **Predicted class:** "predicted above" if the chance is at least 0.432, the threshold
  with the highest F1 on the validation period (`classification_metrics.csv`). The page
  shows its test accuracy next to that of always saying "not above".
- **Confidence:** High, Medium or Low by the channel's number of training videos and
  whether the video is inside its usual range. The rule, its check on the validation
  period and its limits are in `component_1_model_data.md`, "Confidence level". The level
  says how much evidence there is, not how likely the prediction is to be right; the page
  says so and shows the validation accuracy per level.
- The track record line and table stay on the test videos and are labelled so.

### Top opportunities

The export scores a fixed grid for each offered channel with its saved model: lengths
45 s, 3 min, 10 min, 22 min 30 s and 45 min (one per band), every hour and weekday, the
channel's own categories, its typical gap, and its state at the freeze cutoff. That is
840 plans per category.

- Listed are plans predicted above baseline, one row per length, hour and category with
  its best weekday: up to 10 inside the channel's usual range and up to 5 marked as
  outside it. Plans outside are always Low confidence.
- Reasons name the three strongest choices among length, hour, weekday and category.
- A list can be short: Ada Derana Education has 3 plans inside its usual range, Ada
  Derana News Channel 8 and Pulse.lk none.
- The lists repeat themselves, because the models mostly prefer longer videos and evening
  hours, and several hours can get the same chance. The chance also varies within a
  length band, so the exact length is shown.
- "Topic" means only the YouTube category: no title or subject is a model input. These
  are patterns in past videos, not causes.

### Normalized indicators

Views per subscriber, views per day, likes and comments per 1,000 views, at the same 7-day
snapshot as the result (views per day divides by the snapshot's exact age). Per test video,
and as medians per channel over all 6,070 videos with a 7-day snapshot (13 channels).

- **Descriptive only:** they are known only after publication and are not model inputs.
- A missing count is a dash, never 0: Ada Derana News Channel | English has no comment
  counts. Likes and comments per 1,000 views of a video without views are a dash too.
- YouTube rounds subscriber counts, rates of videos with few views are unstable, and five
  channels have fewer than 20 videos here.

### Plan a video

The user chooses a channel, length, weekday, hour (Asia/Colombo), category and,
optionally, the time since the previous upload. The backend scores that one made-up
video with the channel's saved model. Nothing is stored.

| Model input | Value |
|---|---|
| Length, weekday, hour, category | the user's choice |
| Time since previous upload | the user's choice; filled in with the median gap of the channel's training videos |
| Own baselines at 7, 14 and 30 days, size band | the channel's state at the freeze cutoff |
| `n_prior_7`, `n_prior_14`, `n_prior_30` (earlier videos) | the count at the freeze cutoff, **capped at the highest count among the channel's own training videos** |

- **Why the cap:** a channel keeps publishing, so its counts at the cutoff are beyond
  the range its model was trained on (Ada Derana: 2,671 videos with 30-day views
  against a training maximum of 371). The cap keeps the estimate inside that range.
  The test results are not capped; they are the saved scores of run 4.
- **Channels:** the 8 with a saved model and at least 20 training videos. The others
  are listed as "not enough history".
- **Categories:** only those the channel used in training. Seven of the eight
  channels have used only one, and category barely affects the result (mean |SHAP|
  0.01).
- **Warnings:** the length is outside the middle 90% of the channel's training
  videos, fewer than 5 of them were published at that hour, or the gap is longer than
  95% of theirs.
- **Track record:** every estimate is shown with how often test videos in the same
  range of probabilities really were above baseline. The probabilities are too high
  in the middle: of the videos at 60% to 80%, 55% were.
- The estimate describes patterns in past videos. It does not show that changing the
  hour or the length would cause more views.

### Plan a video with text (run 5, backend)

An optional second estimate from the run 5 models (amendment of 30 Dec 2026 in
`docs/component_1_run5_plan.md`). The run 4 estimate above stays the default; "How to
improve this plan", the top opportunities and the confidence levels stay run 4.

- **Inputs:** the plan above plus a title (up to 100 characters), a description (up to
  5,000) and a number of tags (0 to 500), in the body of
  `POST /api/v1/component-1/predictions/plan/run5`. At least one must be filled. A field
  left blank (a title or description of white space only, or no tag count) takes the
  channel's typical values, like the gap: the medians of that group's features over the
  channel's run 5 training videos with text, exported in `plan.json` (numbers only).
  Only the fields the planner fills are computed from the text. A tag count of 0 means
  no tags. A planned video always has its text, so `text_missing` is 0.
- **Features:** the 20 text-style features of run 5, computed on the server by
  `backend/services/component_1/text_style.py`, a standard-library copy of
  `research/component_1/preprocessing/text_features.py`. `test_c1_text_style.py`
  checks that both give the same values on invented Sinhala, Tamil, English and mixed
  text with emoji, joiners, chapters, links and empty fields, and on seeded random
  strings.
- **Model:** the channel's saved run 5 `similarity_weighted` model on the run 4 inputs of
  the plan (the same row as the run 4 estimate, counts of earlier videos capped) plus the
  20 features. The class uses the run 5 threshold (0.372, the highest F1 on the
  validation week), not the run 4 one. The export checks that the saved run 5 models
  reproduce every saved run 5 test score before it copies them.
- **Reasons:** three groups of the model's SHAP values: title style, description style
  and number of tags. Their texts give counts only (characters, words, lines, links,
  tags) and the feature with the largest push, never any part of the text. A reason for
  a blank field is marked `typical` and says that the channel's typical value was used.
- **Track record:** how often run 5 test videos in the same range of probabilities were
  above baseline (the bands of the run 4 track record, from the saved run 5
  `similarity_weighted` test scores), with a note that these are the videos of the reused
  test week, not a fresh test.
- **What the text never does:** it is sent in the request body, so it is in no URL and no
  access log. The backend turns it into the 20 numbers and drops it. It is never
  logged, printed, written to a file, kept in memory between requests or returned; the
  response schema has no field for it, validation errors name the field only, and
  the answer carries `Cache-Control: no-store`. `test_c1_predictions_api.py` checks all
  of this with a marker text, including that no file is opened for writing.

### Plan a video with text (run 5, page)

- **Fields:** Title, Description and Number of tags sit inside the "Plan a video" form,
  with the other inputs and the same Estimate button, under "Text of the video
  (optional)". The hint reads "Optional. A blank field uses this channel's typical
  value." The title takes up to 100 characters, the description up to 5,000, the tags
  a whole number from 0 to 500 (anything else disables Estimate).
- **When run 5 is asked:** only when at least one field is filled (a title or
  description of white space only counts as blank). The run 4 estimate is asked as
  before, with GET and the same parameters. Run 5 is a POST with a JSON body: the run 4
  inputs plus `title`, `description` and, only when filled, `tag_count`. The POST helper
  lives in the C1 `api.ts` only (the shared `apiClient.ts` is GET only and unchanged);
  it sends `cache: "no-store"`, no credentials and no referrer, and does not dedupe or
  log.
- **Where run 5 shows:** inside the same result box, under the run 4 lines and reasons.
  The heading reads "Run 5 (added experiment, text-style features); confidence checked
  for run 4 only". Then the run 5 probability, the class at the run 5 threshold, the
  text reasons (title style, description style, number of tags; a reason that used the
  channel's typical value carries a "Typical value" badge), the run 5 track record with
  its reused-test-week note, and one warning in bold: run 5 was tested on a reused test
  week, and on the holdout the text-style features did not meet their rule. There is no
  confidence level for run 5.
- **Run 4 stays as it was:** the run 4 estimate, its confidence, track record, warnings
  and reasons are unchanged, and "How to improve this plan" stays run 4, under the box.
- **When run 5 cannot answer:** a 404 (run 5 not exported, or no run 5 model for the
  channel) shows nothing extra. Any other error shows only inside the run 5 line, with
  the run 4 estimate and "How to improve this plan" still shown.
- **The text is never kept:** it lives only in the form's state and the POST body, never
  in localStorage, sessionStorage or the URL. A change of any field clears the shown
  estimate, and a change of channel clears the three fields (the form is mounted anew).

### How to improve this plan

A box under the estimate of "Plan a video". It uses the rules of Refinement 1, method
`usual_range` (`research/component_1/modeling/counterfactuals.py`, settings in
`component_1_refinement_plan.md`), on the plan the user entered: the same model inputs as
the estimate, with the channel's state at the freeze cutoff (the counts of earlier
videos capped as in "Plan a video", and the channel's typical gap filled in when none is
entered).

| Rule | Value |
|---|---|
| What may change | length, publish hour, weekday, time since the previous upload; category and the channel's history never change |
| Values tried | the channel's 5th to 95th length percentiles and 0th to 95th gap percentiles (in `plan.json` as `suggestion_grid`, made by `counterfactuals.channel_range()`), every hour and weekday, each with the plan's own value added: at most 40,320 plans |
| Feasible | the whole changed plan inside the channel's usual range (the confidence rule); a value of the plan outside it has to change |
| Order | fewest changes, then the largest gain, then the smallest change (proximity), then the smaller values; a plan is skipped if a chosen one changes the same set of features; up to 3 |
| Reaches | a probability of at least the class threshold, 0.432139 |

- **Shown:** each suggestion as old → new value of what changes, the new estimate, its
  difference from the plan's estimate in points, and its confidence level (High or Medium: a suggestion is
  inside the usual range by construction).
- **Plan at or above the threshold and inside the usual range:** "This plan is already
  above the channel's usual level." **Below the threshold, no feasible change reaches
  it:** says so and shows the best reachable estimate.
- **Plan at or above the threshold but outside the usual range** (Low confidence): "The
  estimate is above the usual level, but this plan is outside the channel's usual range,
  so the estimate is less reliable. Plans inside the usual range that also reach the
  usual level:", then up to 3 plans from the same search, feasibility and order. The
  values outside the range have to change, and those changes count. Such a plan can have
  a lower estimate than the one entered (shown as negative points). If none reaches the
  threshold: "… No plan inside the usual range reaches the usual level." and the best
  reachable estimate. **This case is a dashboard addition and is not part of the
  evaluated Refinement 1**, which searched only for videos below the threshold. The
  parity test covers only plans below the threshold.
- **Fewer than 20 training videos:** "Not enough history to suggest changes." No channel
  offered in "Plan a video" has fewer than 20, so this case is there for the rule and its
  tests.
- **Always shown:** "These are the model's what-if suggestions, not a guarantee.
  Probabilities above 60% tend to be optimistic."
- The results of Refinement 1 (`component_1_model_data.md`, "Actionable
  recommendations") are of real test videos with their own history. The box uses the
  same rules, but its starting plan is entered by the user with the channel's state at
  the freeze, so those evaluation numbers do not describe it and are not shown here.
- The rules take the largest gain among the fewest changes, so the first suggestion is
  the strongest change among the fewest changes, not the smallest sufficient change. In
  Refinement 1, 339 of 425 first suggestions on the test week changed the length only.
  Ranking by the smallest sufficient change is possible future work; the Refinement 1
  ranking is unchanged here.
- `test_c1_plan_improvement.py` checks on the 8 committed models that the backend and
  `counterfactuals.py` give the same suggestions; the backend cannot load the research
  code, so `predictions.improvement()` is a port of it.

**XGBoost is optional.** It is not in the shared `requirements.txt`. Without it the
results still work, and "Plan a video" says "unavailable: install
research/component_1/requirements-modeling.txt". To enable it on a server:

```powershell
.venv\Scripts\python.exe -m pip install -r research/component_1/requirements-modeling.txt
```

Restart the backend afterwards. The file pins xgboost 3.2.0, the version that trained
the models. It also installs LightGBM, scikit-learn and SHAP, which the backend does
not use.

### Suggestions from similar channels (peer comparison in Plan a video)

Added 31 Dec 2026. Display only: it reads `peers.json` (see "Peer comparison page") and
changes no estimate, threshold, reason or "How to improve this plan" suggestion. The
page asks `GET /predictions/peers` once. If it is not exported, cannot be read, or does
not cover the chosen channel, nothing extra is shown and there is no error. The channel
is matched by its name in `peers.json` and `plan.json`; both come from the same names in
local config.

**Inside the result box**, right under the estimate lines (after the warnings, before
"Your choices"), the section "Suggestions from similar channels":
- "Matched peers: Peer channel E, Peer channel G, ..." (the matched peers only, by letter).
- Up to 3 suggestions, each with:
  - its "Works for both" badge and plain sentence;
  - the plan's own value beside it: "Your plan already does this" when that value is
    in the suggested bin, otherwise "Your plan: <value>, consider <suggested value>";
  - its exploratory note, if it has one.
- One line, the causal note of `peers.json` ("Correlational, not causal: ..."), and a link
  to the Peer comparison page.
- A channel with no similar peer, or with weak peer evidence, gets one line instead:
  "Suggestions from similar channels: none, as no similar channel was found for this
  channel." or "... none, as the evidence from similar channels is weak for this channel
  (<reason>)."

**The plan's own value.**
- Length, hour and weekday are the values asked for. The gap is the one the estimate
  used, so the channel's typical gap when the field was not changed.
- Text-style practices compare with the typed title, description and number of tags. If
  that field was left blank (white space only), the line says so: "the title was left
  blank, so the channel's typical value was used (about <typical>); consider <value>".
- The typed text is turned into its form features in the browser by
  `frontend/src/features/component_1/textStyle.ts`, a copy of `text_style.py`. Only
  counts come out, and the text is not sent anywhere for this.
- `frontend/tests/c1_text_style_cases.json` holds the Python values for 169 invented
  titles and 173 invented descriptions. Both `test_c1_text_style.py` and the frontend
  tests check them, so the two copies agree.
- A title with no letters to count for a share gets "the title has no (Latin) letters to
  count".

**The bins** are those of `peer_comparison.py` (`Practice.bin_of()`):
- Title and description length, description lines and tags use quintile bins. A value
  is in bin b when b of the channel's `quintile_edges` are at or below it.
- Every other practice uses the nearest compared value of the channel's `effects`
  (clipped to their range; the first on a tie). This is the Refinement 1 grid for length
  and gap.
- A `peers.json` exported before `quintile_edges` existed has no edges. A quintile
  suggestion then shows "Your plan: <value> (suggested: <value>)" without a verdict,
  until the export is run again.

**"Peers agree"** in "How to improve this plan":
- A badge on each change whose practice (length, hour, weekday or gap) and new value are
  "Works for both" in the channel's `effects`. The match is by practice and value on the
  same Refinement 1 grid, to 6 decimals.
- Only for a channel whose peer check passed. On 31 Dec 2026 the length and gap values of
  `effects` were checked to equal `plan.json`'s `suggestion_grid` for all 7 compared
  channels.
- The suggestions, their order and their estimates are unchanged.

## Peer comparison page

`/c1/peers` shows the pre-registered peer comparison of 31 Dec 2026 (plan:
`docs/component_1_peer_plan.md`; results: "Peer comparison (31 Dec 2026)" in
`docs/component_1_model_data.md`). It is correlational, not causal.

```
results/peer_comparison/ ──> export_dashboard.py (you run it) ──> artifacts/peers.json
  ──> GET /api/v1/component-1/predictions/peers ──> /c1/peers
```

**Files read.** `peers()` in `export_dashboard.py` reads only `summary.md`, `run.json`,
`sanity.csv`, `matches.csv`, `classes.csv`, `suggestions.csv` and `effects.csv`. It never
opens `peer_key.csv` or the peer snapshot. Derana channels are named from the cohort
names in local config; peers appear only as "Peer channel A, B, ...", with no channel
id, title or name. For the quintile edges (see "Fields") it also reads four columns
(`title_chars`, `description_chars`, `description_lines`, `tag_count`) and
`text_missing` of the run 5 training inputs, `run5_text/models/inputs_base_train.parquet`.

**Checks.** The export stops with an error, and writes nothing, if:
- the run was not made under its plan, on another freeze than run 4 or with other run 5
  models;
- the four bold notes or the expected count lines are missing from `summary.md`, or a
  Derana channel has no row there;
- a peer is not named "Peer channel X";
- counts differ from `run.json`, or targets differ between the files, or a target has no
  Derana channel name;
- `classes.csv` does not match the classes counted from `effects.csv`, or `effects.csv`
  has an unknown class or practice;
- the matched peers in `matches.csv` differ from `sanity.csv`;
- a channel without a passed peer check has effects or suggestions;
- a suggestion is not a "Works for both" row outside the typical bin with the same
  effects;
- the run 5 training inputs are missing, a row of them has no channel, or the redrawn
  quintile bins do not give back every bin value of `effects.csv` and every typical
  value of `suggestions.csv`;
- the output would hold a channel id.

**Fields.** `plan`, `run_git_commit`, `freeze_id`, `notes` (the four notes: causal,
label, text, peers), `counts` (targets, matched, compared, peers, labelled peer videos,
suggestions), `settings` (top peers, minimum similarity 0.5, weak below, minimum newest
videos, margin 0.02, at most 3 suggestions) and `channels`. Each channel has
`channel_name`, `status` (`compared`, `weak` or `no_similar_peer`), `candidates` (rank,
peer letter, similarity, matched), `check` (train and newest videos, newest above,
ROC-AUC, weak, reason), `classes` (the four counts, or null without a check),
`suggestions`, `effects` (every compared practice value with both effects and its
class) and `quintile_edges`. A suggestion holds its practice, label, value and typical
value (as numbers and as text), a plain sentence, the Derana and peer effects, the
verdict "Works for both" and an optional note.

`quintile_edges` gives, for each compared channel, the edges of the comparison's quintile
bins for the four text practices in its `effects`, for "Plan a video". They are redrawn
exactly as `peer_comparison.practices()` draws them, from the channel's run 5 training
rows with text. This is not a new analysis: the export stops unless they give back the
comparison's own bin values and typical values. They hold numbers only and are empty for
the other channels. On the real results (checked in memory on 31 Dec 2026, nothing
written), every bin value and typical value of the 7 compared channels came back.

**Plain sentences.** The export writes each suggestion as one sentence, for example
"Add one emoji to the title", "Publish at 19:00–19:59 instead of 17:00–17:59", "Make
the video about <length> long instead of about <length>" (lengths written as on the
Predictions page, such as "35 min 0 s") or "Use no links in the description instead of
about 2". An unknown practice stops the export.

**Exploratory notes** (not pre-registered, set by fixed rules in the export, shown next
to the suggestion they affect):
- content type: a length suggestion of at least 1,800 s and at least twice the typical
  length. The note says length acts partly as a proxy for content type (full programmes
  against clips). On the real results it applies to Ada Derana, TV Derana and Ada Derana
  News Channel | English, not to FM Derana.
- near typical: a quintile suggestion whose value is within 1% of the typical value. The
  note says the value is practically the typical value, an artifact of the quintile bin
  edge. On the real results it applies to Dream Star's description length (1,925 against
  1,919 characters).

**What the page shows.**
- An introduction and the four notes in bold.
- The headline: Derana channels, channels with a similar peer ("7 of 10"), peer
  channels, labelled peer videos and suggestions.
- A "Derana channel" selector (first compared channel by default), then for that
  channel:
  - "Matched peers" with similarity, and those below 0.5; or "No similar peer" with the
    closest candidates;
  - "Peer model check": ROC-AUC, newest and older videos, and why it is weak where it
    is; "Not run" without a similar peer;
  - "Suggestions": up to 3, each with a "Works for both" badge, the sentence, the Derana
    and peer effects in percentage points, and its exploratory note;
  - "Classes of the compared values": the counts of Works for both, Peer only, Avoid
    and Unclear, and a collapsed table of every compared value.
- "All Derana channels": a table with, per channel, the matched peers (similarity), the
  peer model ROC-AUC, the status, the "Works for both" count and the number of
  suggestions.
- Limitations: one practice changed at a time while the others stay fixed, few peers,
  fixed cut-offs, one snapshot.

The page never uses the word for rival organizations and names no other organization.

**Refresh.** Run the export yourself; it writes `peers.json` only if
`results/peer_comparison/run.json` exists, and leaves every other file unchanged:

```powershell
.venv\Scripts\python.exe -I -B research/component_1/modeling/export_dashboard.py
```

Without `peers.json` the endpoint returns 404 and the page says "Component 1 peer
comparison: not available".

## Data path and access control

```
browser ──VITE_API_URL──▶ FastAPI /api/v1/component-1/{collection,channels}
          Component1Service ── C1_DASHBOARD_DB_URL (login c1_dashboard_reader) ──▶
          c1.dashboard_channel_latest · c1.dashboard_channel_daily · c1.dashboard_collection_runs
```

- `research/component_1/sql/006_dashboard_reader.sql` creates the login role
  `c1_dashboard_reader` (no superuser, create, inherit, replication or RLS-bypass
  rights; connection limit 5) and three views owned by `c1_owner`. The views are
  `security_barrier = true, security_invoker = false`, like the model views, so
  the reader needs SELECT on the views only and never on a base table.
- Each view starts from the same `owned` filter: the channel is `owned` in an
  approved cohort, has no other role in any cohort, and its organization is not
  holdout. No channel name or id is written in the SQL.
- The reader is granted `USAGE ON SCHEMA c1`, `SELECT` on the three views and
  `CONNECT`. Nothing else: no base table, no `training_observations` or
  `evaluation_observations`, no run summary or failure code.
- The backend uses `C1_DASHBOARD_DB_URL`, never `SUPABASE_DB_URL`. It accepts only
  the user `c1_dashboard_reader` (or the pooler form
  `c1_dashboard_reader.<project-ref>`) with `sslmode=require` or `verify-full` and
  no other URL options. Each request runs in one read-only transaction with
  `statement_timeout = 5s`, checks `current_user`, and rolls back. Results are
  cached for 5 minutes. Without the variable both endpoints answer
  `configured: false` and the pages say so. Database errors become a 503 with a
  generic message; driver messages are never returned or logged.

## Endpoints (read-only)

`GET /api/v1/component-1/collection`

```json
{"configured": true, "message": null, "as_of": "<timestamp>", "source": "YouTube Data API v3 · collected nightly",
 "schedule": {"local_time": "02:00", "timezone": "Asia/Colombo", "label": "02:00 Asia/Colombo (planned)",
              "next_run_at": "<timestamp>", "basis": "planned"},
 "last_run": {"collection_date": "<date>", "scheduled_for": "<ts>", "started_at": "<ts>", "ended_at": "<ts|null>", "status": "complete"},
 "totals": {"owned_channels": 0, "owned_videos_tracked": 0},
 "days": [{"collection_date": "<date>", "status": "complete", "channel_snapshots": 0, "video_snapshots": 0}]}
```

`GET /api/v1/component-1/channels`

```json
{"configured": true, "message": null, "as_of": "<timestamp>", "source": "YouTube Data API v3 · collected nightly",
 "channels": [{"channel_id": "UC…", "channel_name": "…", "observed_at": "<ts>", "subscribers": 0, "total_views": 0,
               "video_count": 0, "views_per_subscriber": 0.0, "previous_observed_at": "<ts>",
               "subscribers_change": 0, "views_change": 0, "videos_tracked": 0,
               "trend": [{"day": "<date>", "subscribers": 0, "views": 0}]}]}
```

`GET /api/v1/component-1/predictions`: summary, class threshold and its test metrics,
accuracy by confidence level on the validation period, median indicators per channel,
importance, track record, channels, and the options of "Plan a video" (`plan.available`, `plan.message`).

`GET /api/v1/component-1/predictions/videos?channel_id=UC…`: the channel's test
videos, newest first.

`GET /api/v1/component-1/predictions/opportunities?channel_id=UC…`: the channel's best
planned videos, `inside` (up to 10) and `outside` (up to 5) its usual range. 404 for a
channel without an estimate. Scored in the export, so XGBoost is not needed.

`GET /api/v1/component-1/predictions/plan?channel_id=UC…&duration_seconds=600&category_id=25&publish_weekday=0&publish_hour=18`
(0 = Monday; optional `days_since_previous_upload`): probability, views to beat, top
5 reasons, class, confidence, track record, warnings and `improvement` ("How to improve
this plan": `status` `suggestions`, `already_above`, `not_enough_history`,
`none_reach`, or for a plan above the threshold but outside the usual range
`outside_suggestions` or `outside_none_reach`, `message`, `threshold`, `best_probability` and up to 3 `suggestions`, each
with its changes as old and new text, probability, gain, confidence and the changed
plan). 404 for a channel without an estimate, 422 for an invalid choice, 503 if the files
cannot be read or XGBoost is missing.

`GET /api/v1/component-1/holdout`: the exported holdout test. Period, channels in the
export, scored and counted, videos, threshold, resamples and seed; `primary` (estimate,
low, high), `derana_test`, `difference` (against `traditional_pooled`), `rules` (label,
criterion, `met`), `strategies`, `classification`, `f1_all_positive` and `channels`
(by number only), and `run5` only if exported (the holdout run 5: plan, warnings,
three rules with intervals, `overall`, `classes`, `channels` by number without
neighbour, `small_channel`). 404 if the export has no `holdout.json`, 503 if the files
cannot be read. No XGBoost needed.

`GET /api/v1/component-1/predictions/run5`: the exported run 5 results beside run 4.
Freeze, run commit, plan, train and test videos, number of text features, both
`warnings`, `primary` (run 5, run 4, difference, low, high, channels, videos, resamples,
seed, `met`), `strategies` (run 5 and run 4 metrics), `comparisons` and `shap`
(text share and the largest inputs). No video, score or text. 404 if the export has no
`run5.json`, 503 if the files cannot be read. No XGBoost needed.

`POST /api/v1/component-1/predictions/plan/run5`: the run 5 estimate of a planned video.
JSON body: `channel_id`, `duration_seconds`, `category_id`, `publish_weekday`,
`publish_hour`, optional `days_since_previous_upload` (as for `/predictions/plan`), and
`title`, `description`, optional `tag_count` (a blank field takes the channel's typical
values). Answer: `channel_id`, `probability`, `predicted_above` (at the run 5 threshold),
`threshold`, `days_since_previous_upload`, `reasons` (`title`, `description`, `tags`,
strongest first, each with `typical`), `track_record` (run 5) and `track_record_note`
(the reused test week). No field for the text.
404 if the export has no run 5 models or the channel has none, 422 for an invalid field
(named by its location only) or an unused category, 503 if the files cannot be read or
XGBoost is missing. Every answer from the route carries `Cache-Control: no-store`.

`GET /api/v1/component-1/predictions/peers`: the exported peer comparison (see "Peer
comparison page"): plan, run commit, freeze, the four notes, counts, settings and
`channels` (Derana channel name, status, candidates by peer letter with similarity,
peer model check, class counts, up to 3 suggestions with both effects and an optional
exploratory note, every compared value, and `quintile_edges` for "Plan a video"). The
schema refuses unknown fields, a peer not named "Peer channel X", more than 3
suggestions, a note marked pre-registered, an unknown practice and edges of another
practice. A file exported before `quintile_edges` is served with empty edges. 404 if the export has no `peers.json`, 503 if the files cannot be read.
No XGBoost needed.

The next run time is computed from the planned 02:00 Asia/Colombo schedule
(`basis: "planned"`); the real scheduler is outside the `c1` schema.

## Run order (you run each step yourself)

State on 2026-10-21: 000–004 applied in Supabase on 20 Oct 2026, cohort
`component_1_derana_vs_cm` 0.3.0 approved and enabled, first nightly run on
21 Oct 2026, 005 not run (so `postgres` can still `SET ROLE c1_owner`).

1. **Apply 006.** In the Supabase SQL Editor (as `postgres`) run
   `research/component_1/sql/006_dashboard_reader.sql`. It runs three
   transactions: role, views and grants as `c1_owner`, CONNECT. It fails if the
   role or a view already exists; do not edit it to work around that.
2. **Create a password in a private file outside the repository** (PowerShell):

   ```powershell
   $bytes = New-Object byte[] 32
   [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
   -join ($bytes | ForEach-Object { $_.ToString('x2') }) | Set-Content -NoNewline -Encoding ascii C:\Users\acer\c1_dashboard_pw.txt
   ```

   This is 64 lowercase hex characters, so it needs no URL encoding.
3. **Compute a SCRAM-SHA-256 verifier locally** with the Python standard library
   (from the repository root). Only the verifier is printed; the password never
   leaves the file:

   ```powershell
   $env:C1_PW_FILE = 'C:\Users\acer\c1_dashboard_pw.txt'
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
   ALTER ROLE c1_dashboard_reader PASSWORD 'SCRAM-SHA-256$4096:…';
   ```

   The server stores the verifier as given; the plain password is never sent.
5. **Test the login through the session pooler** with Docker psql, running the
   read-only verify script as the reader:

   ```powershell
   $env:PGPASSWORD = (Get-Content -Raw C:\Users\acer\c1_dashboard_pw.txt).Trim()
   $verify = (Resolve-Path research/component_1/sql/006_verify_dashboard_reader.sql).Path
   try {
     docker run --rm -e PGPASSWORD --mount "type=bind,source=$verify,target=/check/006_verify_dashboard_reader.sql,readonly" postgres:17 `
       psql "host=aws-0-ap-southeast-1.pooler.supabase.com port=5432 dbname=postgres user=c1_dashboard_reader.kbukuimdsnlcmtkozzuh sslmode=require" `
       -v ON_ERROR_STOP=1 -x -f /check/006_verify_dashboard_reader.sql
   } finally {
     Remove-Item Env:PGPASSWORD
   }
   ```

   Expect `login_role = c1_dashboard_reader`, `c1_usage_expected_true = t`,
   `c1_create_expected_false = f`, `db_create_expected_false = f`,
   `c1_selectable_expected_dashboard_views_only` listing exactly the three
   `dashboard_*` views, `c1_writable_expected_0 = 0`, and `owned_channels = 18`.
   Review `db_temp_review` (PUBLIC TEMP, a known platform default) and
   `other_schemas_readable_review` (any schema readable through PUBLIC grants).
6. **Configure the backend.** Add this line to your local root `.env` yourself:

   ```text
   C1_DASHBOARD_DB_URL=postgresql://c1_dashboard_reader.kbukuimdsnlcmtkozzuh:<password>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```

7. Start the API (`.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000`)
   and the frontend (`cd frontend; npm run dev`), then open
   `http://localhost:5173/c1/collection`.
8. Optional, later: `005_revoke_owner_membership.sql` removes `postgres`'s
   `c1_owner` membership; re-grant it with `002a1` before any later C1 change.

## Validation (2026-10-21)

- Offline: `tests/component_1/test_c1_dashboard_sql_static.py` (006 text checks,
  including the owned rule applied to the 004 seed: exactly the 18 owned channels),
  `tests/component_1/test_c1_dashboard_api.py` (fake connection; psycopg.connect
  blocked), `tests/component_1/test_c1_no_competitor_exposure.py` (dashboard
  source names no non-owned channel), and `frontend/tests/component1.test.tsx`
  (mocked API).
- Disposable PostgreSQL 17.11 (`--network none`, no published port), Supabase-like
  non-superuser `postgres`: 000–004, cohort approve/enable, 006, password set
  from a stdlib SCRAM verifier, synthetic history for one owned and one non-owned
  channel (`tests/component_1/edge_collection/integration/dashboard_reader_seed.sql`).
  Logged in as `c1_dashboard_reader` over TLS (non-TLS and wrong-password logins
  refused), `dashboard_reader_checks.sql` confirmed: SELECT denied on
  `c1.channels`, `organizations`, `cohort_channels`, `videos`,
  `channel_stats_history`, `video_stats_history`, `collection_runs`,
  `collection_work`, `training_observations`, `evaluation_observations`; the
  views return the 18 owned channels with only the owned channel observed, the
  correct change since the previous snapshot, and run counts of owned snapshots
  only. `006_verify_dashboard_reader.sql` listed exactly the three views as
  selectable and nothing writable. The container was removed.

## Validation of the Predictions page (2026-12-14, extended 2026-12-15)

- `test_c1_export_dashboard.py`: the export on a synthetic run (saved scores, reasons,
  the cap, the offered channels, identical second export) and the committed files
  (checksums, allowed fields, no other channel or organization).
- `test_c1_predictions_api.py`: the endpoints with a tiny model trained in the test;
  missing XGBoost, damaged files and invalid choices; psycopg.connect blocked.
- `frontend/tests/component1.test.tsx`: the page with a mocked API.
- Checked by hand in a browser with the real exported files.

## Validation of the Holdout validation page (2026-12-28)

- `test_c1_export_dashboard.py`: `holdout()` on made-up result files (a planted
  `predictions.csv` is never read; Colombo days; nulls; channel numbers), the export
  with and without a holdout folder, and the committed `holdout.json` (fields, the
  documented values, no channel id or video).
- `test_c1_predictions_api.py`: `/holdout` served as exported without XGBoost, 404
  without the file, 503 for a damaged file, a channel id or video id refused by the
  schema, and the committed results.
- `test_c1_no_competitor_exposure.py` now also scans `holdout.json` and checks that the
  page, `api.ts`, the backend files and `holdout.json` are among the scanned files.
- `frontend/tests/component1.test.tsx`: the page with a mocked API (numbers, rules,
  tables, errors) and the timeline link from Model & Methodology.

## Validation of the run 5 card (2026-12-29)

- `test_c1_export_dashboard.py`: `run5()` on made-up result files (a planted
  prediction file and model with an invented title are never read; values, rule, both
  warnings, SHAP share and largest inputs; the text labels are the 20 features of
  `text_features.py`; another freeze, a mismatched primary, a broken rule, a wrong
  share and an unknown feature stop the export), the export with and without a
  `run5_text/` folder (run 4 files unchanged byte for byte), and the committed
  `run5.json` once exported (the documented 0.782, 0.702, +0.081, 0.007 to 0.159, met,
  text share 0.462; skipped until then).
- `test_c1_predictions_api.py`: `/predictions/run5` served as exported without XGBoost,
  404 without the file while the rest still works, 503 for a damaged file without paths,
  a video or text field refused by the schema, and the committed results once exported.
- `frontend/tests/component1.test.tsx`: the card with a mocked API (both warnings in
  bold, numbers, Met and Not met, tables, run 4 cards unchanged), hidden on 404, an error
  inside the card; Model & Methodology with the text-style step and the two new
  timeline items (no numbers, two links).

## Validation of Plan a video with text, backend (2026-12-30)

- `test_c1_text_style.py`: parity with `text_features.py` on 19 invented titles x 21
  descriptions and 1,500 seeded random strings, the character classes on every code
  point used, standard-library imports only, every combination of blank fields taking
  its group of medians, and the reason texts (counts only, no part of the text; blank
  fields say the typical value was used).
- `test_c1_export_dashboard.py`: `run5_plan()` on tiny run 5 models trained in the test
  (columns in their saved order, threshold, one model per offered channel, the medians
  of each channel's training rows with text, the run 5 track record from the run 5 test
  scores, the run 5 estimate equal to the saved model's score with and without blank
  fields); changed scores, a missing model, other columns or a training row without a
  channel stop the export; without `run5_text/` every file but `manifest.json` is byte
  for byte as before (`plan.json` included) and writing removes old run 5 models; the
  committed run 5 part once exported.
- `test_c1_predictions_api.py`: the endpoint as the run 5 model's score, blank fields
  with the channel's typical values, the run 5 track record, 404 without run 5 models
  or for a channel without one, 422 cases naming the field only, a body that is not
  JSON, GET refused, the schema refusing a text field, and the privacy check (no marker
  text in answers, headers, logs, stdout, stderr, the store's memory or any exported
  file; no file opened for writing). A throwaway mutation run confirmed that the
  privacy check fails when the store logs, prints or writes the text.
- Checked on the real files without writing the artifacts: the saved run 5 models
  reproduce every saved run 5 test score, `plan.json` without run 5 gives the committed
  bytes, every offered channel has all 20 medians (none null), and the run 5 track
  record covers the same 634 test videos as run 4.

## Validation of Plan a video with text, page (2026-12-30)

- `frontend/tests/component1.test.tsx`, with a mocked API and invented text:
  - the three fields and the hint inside the form, one Estimate button, the limits
    (100 and 5,000 characters, a whole number of tags from 0 to 500);
  - no POST when all three are blank or the title is white space only;
  - the POST: method, path without a query, JSON body with the run 4 inputs, title,
    description and `tag_count` (left out when blank), an empty title when only the
    description is filled; no text in any URL; run 4 asked with GET as before;
  - the run 5 line inside the same result box after the run 4 lines: label,
    probability, class, run 5 threshold, no confidence, the three reasons with one
    "Typical value" badge, the run 5 track record and note, the warning in bold;
    "How to improve this plan" outside the box and still run 4;
  - a 404 shows nothing extra and no alert; a 503 shows its alert only inside the run 5
    line, with run 4 and "How to improve this plan" still shown;
  - a channel change clears the three fields and the run 5 line; no `setItem` call on
    localStorage or sessionStorage, neither holds the text, and the route stays
    `/c1/predictions`.
- `npx tsc -b` passes; the full frontend suite passes.

## Validation of the holdout run 5 block (2026-12-30)

- `test_c1_export_dashboard.py`:
  - `holdout_run5()` on made-up files consistent with the original made-up holdout:
    - a planted `predictions.csv` and `text_missing.csv` hold secrets, and the
      export still works when both are replaced by folders, so neither is opened;
    - no neighbour name or field in the block;
    - the plan, warnings, three rules, overall, classes, channels and small-channel
      note;
    - the original part is unchanged.
  - `largest_contribution()`: a rise, a fall, and no counted channel.
  - 23 ways the files can disagree, each of which stops the export (a lower end of
    exactly 0 does not meet "entirely above 0").
  - The full export with the run 5 folder. Without it, or without `run5_text/`,
    `holdout.json` is the original result byte for byte.
  - The committed block once exported, against the documented values (skipped until
    then).
- `test_c1_predictions_api.py`:
  - the block served as exported, and no `run5` key without it;
  - a neighbour, similarity, channel id or video in a channel row, an extra field,
    `same_neighbours: false`, a pre-registered small-channel note or an unknown rule,
    each refused by the schema;
  - the committed block once exported.
- `test_c1_no_competitor_exposure.py`: the committed block, once exported, has no
  neighbour field or name.
- `frontend/tests/component1.test.tsx`, with a mocked API:
  - the block after the per-channel table and limitations, with its badge and both
    warnings in bold;
  - the original badge and rules unchanged;
  - the three rules with values and intervals, and the "does not overturn" text, shown
    only when the original rule is not met;
  - both exploratory notes;
  - the six-column table by number, with no neighbour;
  - "Same neighbours as above" and the small-channel note, and the block without that
    note;
  - a block of the wrong shape refused;
  - no block without `run5`;
  - the Methodology "Holdout run 5" timeline link to `/c1/holdout`.
- The export was not run here. On the real files, `holdout()` without the run 5 folder
  gave the committed bytes, and with it every other key was unchanged.

## Validation of the Peer comparison page (2026-12-31)

- `test_c1_export_dashboard.py`:
  - `peers()` on made-up files:
    - a planted `peer_key.csv` holds a secret peer id and title, and the export still
      works when it is replaced by a folder, so it is never opened;
    - peers by letter only, Derana channels by name;
    - status, candidates and the peer check of a compared, a weak and an unmatched
      channel;
    - suggestions with their sentences and notes, and a sentence for every practice;
    - both exploratory note rules, on values that do and do not qualify (including a
      long length that is not twice the typical length, and a practice that is not a
      quintile);
  - 13 ways the files can disagree, a missing Derana name and an id in a peer name, each
    of which stops the export.
  - The full export with the peer folder adds only `peers.json` (and its manifest
    entry); every other file is unchanged.
  - The committed file once exported, against the values in
    `docs/component_1_model_data.md` (skipped until then).
- `test_c1_predictions_api.py`: the file served as exported, 404 without it, 503 for a
  damaged file; a channel id, a peer name, an unknown field, 4 suggestions, a
  pre-registered note and an unknown practice each refused by the schema; the committed
  file once exported (skipped until then).
- `test_c1_no_competitor_exposure.py`: the page, its route, API code and tests are
  scanned; none holds a peer channel id from config; the page names peers only as "Peer
  channel X"; the committed file, once exported, holds no channel id (skipped until
  then).
- `frontend/tests/component1.test.tsx`, with a mocked API: the four notes in bold; the
  headline; matched peers with similarity; the peer check, weak and not run; up to 3
  suggestions with the badge, both effects in pp and the exploratory notes; the class
  counts and the table of compared values; the overview table; switching channels; a
  response of the wrong shape refused; 404 shown as "not available"; the Methodology
  31 Dec 2026 timeline link to `/c1/peers`.
- Results: C1 Python suite 569 passed, 3 skipped (the committed `peers.json` checks);
  frontend 115 passed; `npx tsc -b` passes.
- The export was not run here, so the page has not yet been seen with the real results.

## Validation of the peer suggestions in Plan a video (2026-12-31)

- `test_c1_export_dashboard.py`:
  - `quintile_edges` from made-up run 5 training inputs: the expected edges. A row
    without text and another channel's rows would move them, so neither is used.
  - Three more ways the files can disagree, each of which stops the export: a changed
    bin value, a bin that does not exist, a changed typical value. Also stopped: missing
    training inputs, and a training row without a channel.
  - The full export with the peer folder: the edges of the made-up inputs.
  - The committed file: edges for every quintile practice of each compared channel and
    none for the others.
- `test_c1_predictions_api.py`: edges of another practice or of the wrong type refused;
  a file exported before the field served with empty edges.
- `test_c1_text_style.py`: the frontend case file holds exactly the `text_style.py` values.
- `test_c1_no_competitor_exposure.py`: `PeerPlan.tsx`, `PlanVideo.tsx` and `textStyle.ts`
  are scanned, and the peer block names peers only by letter.
- `frontend/tests/component1.test.tsx`, with a mocked API:
  - the block inside the result box, after the estimate lines and before "Your choices";
  - matched peers by letter only; three suggestions with the badge;
  - "Your plan: ..., consider ..." and the typical-value line for a blank title;
  - the exploratory note next to its suggestion, the causal line and the link;
  - after typing a title with one emoji and choosing 19:00, "Your plan already does
    this" twice;
  - "Peers agree" on exactly the changes with a "Works for both" value. The estimate, the
    request, the suggestions, their order and their estimates are the same as without
    `peers.json`;
  - the one-line no-peer and weak cases, with no badge;
  - nothing extra, and no error, when `peers.json` is not exported, unreadable or
    without the channel;
  - the logic: bins by edges and by nearest value (ties, clipping, NaN, missing edges),
    the blank-field and nothing-to-count cases, "Peers agree" matching to 6 decimals;
  - `textStyle.ts` against the 342 Python cases.
- Results: the touched Python files pass except
  `CommittedFilesTests::test_the_peer_file_has_the_documented_results_and_peers_by_letter_only`,
  which fails because the committed `peers.json` was exported before `quintile_edges`.
  It passes once the export is run again. Frontend 126 passed; `npx tsc -b` passes.

## Limits

- `sslmode=require` encrypts but does not verify the server certificate.
  Future improvement: `sslmode=verify-full` with the Supabase CA certificate
  (the backend already accepts it).
- The reader still receives anything granted to PUBLIC elsewhere, such as
  PUBLIC TEMP; see `db_temp_review` and `other_schemas_readable_review`.
- Static text tests do not prove PostgreSQL behaviour; the container check does,
  for PostgreSQL 17.11, not for the live Supabase pooler.
- YouTube rounds public subscriber counts, so subscriber changes are often 0 or
  step-like. A change is measured against the previous snapshot, which is not
  always the previous day. "Videos tracked" counts videos admitted by the
  collector, not each channel's full catalogue.
- Run status describes the whole nightly run. Snapshot counts cover owned
  channels only.
