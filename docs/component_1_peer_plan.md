# Component 1 peer comparison plan (pre-registered)

Written on **31 December 2026, before any peer comparison result exists.** No peer profile,
label, model or effect had been computed when this was written. The only facts known about
the peer data were the counts printed by `peer_snapshot.py` (15 channels, 31,779 videos).
Any change made after a result is known goes in "Amendments" at the end, with its date and
reason, and the original text stays.

| Step | What | Status |
|---|---|---|
| Peer snapshot | `peer_snapshot.py`: channels, uploads and videos of the 15 peer channels | done 31 Dec 2026: 15 channels, 31,779 videos |
| Peer comparison | this plan | run once 31 Dec 2026 (commit `e0a4e85`): 7 of 10 targets matched, 19 suggestions. Results in `component_1_model_data.md`, "Peer comparison (31 Dec 2026)". No amendment |

## Question and what it does not change

**Which publishing practices are linked to better results both on Derana and on similar
peer channels?** The comparison adds a second, outside view to the Derana models. It
replaces nothing:

- Run 4 stays the main Derana result, and its models stay those of the dashboard. Run 5
  stays an added experiment.
- The holdout results and their rules are not revisited.
- The peer comparison is **correlational, not causal.** A practice linked to better
  results in the models is not shown to cause them.

## Rules

- **Local files only:**
  - the peer snapshot, read only after its SHA-256 and content hash match its manifest;
  - the verified training freeze through `load_frozen()`;
  - the files of `run5_text/`.
  - No database, no `.env`, no YouTube API.
- **Component 1 files only.** Shared files are not edited.
- **One run.** The comparison writes `results/peer_comparison/` once and refuses to run if
  the folder exists. A failure before a result is written may be fixed and run again.
- **Nothing is tuned.** Every setting, bin and threshold is fixed here.
- **No topics or words.** Only the form of the text is used: the text-style features of
  run 5. No word, word list, topic, embedding or sentiment is used, so the comparison does
  not overlap with Component 2.
- **No holdout data.** The holdout export, its text file and its results are not read.

## Data

| Side | Source | Used for |
|---|---|---|
| Peers | `results/peer_snapshot/peers_2026-12-31.parquet` (git-ignored; 15 channels, 31,779 videos published 1 Oct to 24 Dec 2026 in Asia/Colombo, fetched 31 Dec 2026) and its manifest | profiles, peer labels, peer models, peer effects |
| Derana | `freeze_2026-12-13` through `load_frozen()` | profiles |
| Derana | `run5_text/models/`: the 10 run 5 `similarity_weighted` models and their saved inputs (`inputs_base_train.parquet`, `inputs_base_test.parquet`) | targets, Derana effects |

- **Targets:** every Derana channel with a run 5 `similarity_weighted` model. There are 10
  in `run5_text/models/index.csv`.
- Hours and weekdays are in Asia/Colombo on both sides.
- A peer video with a duration of 0 (a live or scheduled stream) gets a missing duration.
- **Peer text features** are computed with `preprocessing/text_features.py`, the run 5
  definitions unchanged, from the snapshot's title, description and tags.
  `text_missing` is 0 for every peer video, because the snapshot keeps only videos the API
  returned.
- **Peer gap** is the days since the channel's previous video in the snapshot. The first
  video of each peer channel has no earlier upload in the snapshot, so its gap is missing
  (NaN, which XGBoost handles itself).
- The peer data is fetched on one day: its text is that of 31 Dec 2026 and its views are
  views at that date, not at a fixed age.

## Matching: profile v2 on both sides

Profile v2 (`strategies.py`) is used with **identical definitions for Derana and peer
channels**. A feature the snapshot cannot provide is dropped for both sides. No profile
v2 feature needs 7-day views.

| Profile v2 feature | Here | Reason |
|---|---|---|
| log subscribers | kept. Derana: the latest channel snapshot in the freeze. Peers: `subscriber_count` of the snapshot. A hidden count is missing | available on both sides |
| log videos | **dropped for both** | the snapshot did not fetch the channel's video count |
| log views per video | **dropped for both** | needs the channel's total views and video count, which the snapshot did not fetch |
| share of short-form videos (60 s or less) | kept | |
| median log duration | kept | |
| log uploads per week | kept, as videos in the common window divided by its length in weeks, for both sides | the snapshot starts on 1 Oct 2026, so "since the first collected video" would differ between the sides |
| share of each top category | kept; top categories hold at least 10% of the mean share over the 25 channels | |

- **Common window:** content features use videos published from 1 Oct 2026 to the freeze
  cutoff, the same dates for both sides.
- **Similarity:**
  - the 25 profiles (10 targets, 15 peers) are z-scored together;
  - a missing feature counts as the mean (`similarity_matrix`);
  - similarity is the cosine, with negative values clipped to 0.
- **Matches:** each target gets its top 3 peers with similarity at least 0.5. A target with
  none gets **"no similar peer"** and no peer suggestions. A tie keeps the config's order.

## Peer label

The snapshot has no 7-day views, so the peer label is built from views at the fetch time,
within each peer channel and age:

- **Age** of a video = `fetched_at` minus `published_at`, in whole days.
- **Age bins:** 7–13, 14–20, 21–27, … days. Videos younger than 7 days are dropped.
- **`above_peer_baseline`** = 1 if the video's views are **above** the median views of its
  own channel and age bin, else 0. A video at the median is 0.
- A video without a view count is dropped.
- **A channel and bin with fewer than 5 videos is dropped.**

This label is **not the Derana label** (`above_baseline`: 7-day views above the channel's
own prior baseline). The two are compared only through the direction of the effects, never
as numbers on one scale.

## Peer model

One model per target, trained on its matched peers' labelled videos only. No Derana video
is used.

| Setting | Value |
|---|---|
| Algorithm | XGBoost, run 5's chosen `similarity_weighted` settings: `max_depth` 4, `min_child_weight` 5, 200 trees, learning rate 0.1, seed 42, one thread. **No tuning** |
| Weights | run 5's α = 0.25: each video of a matched peer weighs 0.25 + 0.75 × s, where s is that peer's similarity to the target |
| Inputs | duration (`duration_seconds`), publish hour, weekday, gap (`days_since_previous_upload`), `category_id` (encoded as in run 5) and the 20 text features of run 5 |
| Not inputs | channel-history baselines, B\*, size band, subscriber count: anything that describes the channel rather than the video |

**Sanity check, before any effect is computed:**

1. Train the model with the settings above on the matched peers' videos aged 21 days or
   more.
2. Score their videos in the newest two weeks (age 7–13 and 14–20 days).
3. Report the ROC-AUC on those newest videos, pooled over the matched peers.
4. **Below 0.55, the peer evidence is weak and the target gets no peer suggestions.** The
   same happens if fewer than 20 newest videos are scored or they have only one class.
   The check's numbers are still reported.
5. If the check passes, the model used for the effects is trained again with the same
   settings on all of the matched peers' labelled videos.

## Practices compared

| Practice | Values (bins) |
|---|---|
| Length | the target's Refinement 1 length grid: the 5th, 10th, …, 95th percentiles of its training lengths (19 values) |
| Publish hour | 0 to 23 |
| Weekday | Monday to Sunday |
| Gap | the target's Refinement 1 gap grid: the 0th, 10th, …, 90th and 95th percentiles of its training gaps (11 values) |
| Title length (`title_chars`), description length (`description_chars`), description lines, tag count | 5 bins at the quintiles of the target's training values; each bin is set at its median |
| Sinhala share, Latin share, capital share (`title_upper_share_latin`) | 0, 0.25, 0.5, 0.75, 1 |
| Title: question marks, exclamation marks, emoji, separators, hashtags. Description: links, hashtags | 0, 1, 2, 3 |
| Title has a digit, description has timestamps | 0, 1 |

- The grids and bins are those of the target. **The same values are set in both models.**
- When length is set on the Derana model, its derived column `duration_bucket` follows, as
  in "Plan a video". No other column changes.

## Effect of a practice value

For one practice value v and one model:

**effect(v) = mean over the videos of [chance with the practice set to v − chance with
the video's own value]**

- **Derana effect:** the target's run 5 `similarity_weighted` model on the target's own
  freeze videos, its rows in the saved run 5 inputs (training and test).
- **Peer effect:** the target's peer model on its matched peers' labelled videos.
- Effects are differences of predicted chance. They are **not** comparable as numbers
  between the two sides, because the labels differ. Only the classes below combine them.

## Classes

| Class | Rule |
|---|---|
| **Works for both** | Derana effect above +0.02 **and** peer effect above +0.02 |
| **Avoid** | both effects below −0.02 |
| **Peer only** | peer effect above +0.02 and Derana effect 0 or below |
| **Unclear** | anything else |

## Suggestions

A practice value is suggested to a target only if:

- it is **"Works for both"**;
- the target's typical practice is in another bin: its median for length, gap and the
  text features, or its most common value for hour and weekday (a weekday has no median);
- the target has a similar peer and passed the sanity check.

**At most 3 per target, at most one per practice** (the practice's value with the largest
smaller effect). They are ranked by the smaller of the two effects, largest first.

## Outputs

`results/peer_comparison/` (git-ignored), written once:

| File | Content |
|---|---|
| `profiles.csv` | the 25 profiles before and after z-scoring |
| `matches.csv` | per target: its top 3 peers, similarity, matched or not |
| `peer_labels.csv` | per peer channel and age bin: videos, kept or dropped, median views. Counts only, no video |
| `sanity.csv` | per target: training and newest videos, classes, ROC-AUC, weak or not |
| `effects.csv` | per target, practice and value: Derana effect, peer effect, class |
| `suggestions.csv` | per target: up to 3 suggestions |
| `run.json` | settings, input hashes, commit, versions, the notes below |
| `summary.md` | the results in words, with the notes below |

- No video id, title, description or tag is written.
- In the docs and on the dashboard, **peer channels are anonymized as Peer channel A, B, …**
  (letters in the config's order). No peer channel name or id appears there, and
  `test_c1_no_competitor_exposure` keeps passing.
- Every report says:
  - correlational, not causal;
  - the peer label differs from the 7-day label;
  - no topics or words were used.
- The dashboard does not change until the results are recorded. A page or card is then
  proposed separately.

## Order of work

1. This plan is committed before any peer profile, label or model is computed.
2. The comparison script and its tests on synthetic data.
3. The snapshot is checked against its manifest (counts and hashes only).
4. The comparison runs once and writes `results/peer_comparison/`.
5. The results are recorded in `component_1_model_data.md`, with the notes above.
6. Dashboard changes are proposed.

## Limitations

- **Correlational, not causal.** The effects describe the models, which learn from
  past videos. Channels that use a practice may differ in ways the inputs miss.
- **Different labels.** The peer label is views at one date, ranked within channel and age
  bin. The Derana label is 7-day views against the channel's own prior baseline. Age bins
  of 7 days still mix videos up to 6 days apart in age.
- **One snapshot.** Peer text and views are those of 31 Dec 2026. Edits and deletions after
  publication are not seen, and a deleted video is not in the snapshot at all.
- **Different dates for the profiles.** Derana subscribers come from the freeze, peer
  subscribers from 31 Dec 2026. Two profile v2 features are dropped, so the matching is not
  the run 4 or run 5 matching.
- **Few peers.** At most 3 per target, from 15 in total. A target's peer model learns from
  those channels only.
- **One practice at a time.** Setting one feature leaves the related ones unchanged. For
  example, title characters move without title words, and the Sinhala share without the
  Latin share. Gap and weekday are linked in practice but set apart. Some values set this
  way may never occur together on a real video.
- **Fixed cut-offs.** ±0.02, a similarity of 0.5 and a sanity ROC-AUC of 0.55 are choices
  fixed here, not tested. There is no interval and no correction for the many comparisons,
  so the classes are descriptive.
- **The Derana effects use videos the run 5 models were trained on** (and the reused test
  week). They describe the models, not a fresh test.

## Amendments

| Date | Change | Reason | Made after a result was known? |
|---|---|---|---|
