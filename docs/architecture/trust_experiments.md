# Component 3 trust experiments: significance, manipulation, hidden links, forward tests

These experiments answer the PP1 panel comments ("address resilience against artificial manipulation", "justify the statistical measures of bridge scores and channels"). They **test and annotate** the Audience Bridge Score and never change a stored snapshot. Their hidden-link result led to **method 2.1**, which leaves metapath2vec out of the score; method 2.0 is kept in every table for comparison.

| Question | Module | Tests |
|---|---|---|
| Is a pair's shared audience larger than chance? | [`evaluation/significance.py`](../../research/component_3/evaluation/significance.py) | [`test_significance.py`](../../tests/component_3/test_significance.py) |
| Which comments look automated or coordinated? | [`preprocessing/manipulation_filter.py`](../../research/component_3/preprocessing/manipulation_filter.py) | [`test_manipulation_filter.py`](../../tests/component_3/test_manipulation_filter.py) |
| How far can fake accounts move a bridge? | [`evaluation/bot_injection.py`](../../research/component_3/evaluation/bot_injection.py) | [`test_trust_experiments.py`](../../tests/component_3/test_trust_experiments.py) |
| Can the score recover links that were hidden from it? | [`evaluation/link_prediction.py`](../../research/component_3/evaluation/link_prediction.py) | same |
| Do earlier scores predict later new links? | [`evaluation/forward_links.py`](../../research/component_3/evaluation/forward_links.py) | [`test_forward_links.py`](../../tests/component_3/test_forward_links.py) |
| Do the variants hold on the other tests? | [`evaluation/variant_checks.py`](../../research/component_3/evaluation/variant_checks.py) | same |
| Which channel pairs gain new shared commenters? | [`evaluation/pair_growth.py`](../../research/component_3/evaluation/pair_growth.py) | [`test_pair_growth.py`](../../tests/component_3/test_pair_growth.py) |
| Do the comment weights help the diffusion? | `PPRConfig(comment_weighting="unweighted")`, compared inside the two experiments above | same |

```powershell
.venv\Scripts\python.exe -m research.component_3.evaluation.significance              # about 30 s
.venv\Scripts\python.exe -m research.component_3.evaluation.significance --filtered   # after the filter
.venv\Scripts\python.exe -m research.component_3.preprocessing.manipulation_filter    # report only
.venv\Scripts\python.exe -m research.component_3.evaluation.link_prediction             # hours
.venv\Scripts\python.exe -m research.component_3.evaluation.bot_injection               # hours
```

The dashboard shows the stored results on **Validation → Trust & Robustness** (`/trust`), read from `GET /api/v1/component-3/trust`.

Every command takes `--snapshot rs-…` (default: latest). **Always pass it for thesis results.** Every analysis started from the dashboard creates a new snapshot, and "latest" then means that one. The results below use `--snapshot rs-20261210T171708Z` (the 18 Derana channels). Results are write-once under `data/processed/component_3/<snapshot_id>/{significance,link_prediction,bot_injection}/<experiment_id>/`.

The two scenario experiments store every finished scenario in `data/cache/component_3_scenarios/`. After an interruption, run the same command again and it continues. One process needs about 1 GB of memory, so use `--jobs 1` on a 16 GB laptop with other programs open.

## 1. Significance test

- **Statistic:** the number of commenters a channel pair shares.
- **Null model:** random commenter–channel participation in which every commenter keeps their number of channels and every channel keeps its number of commenters (Curveball sampling, Strona et al. 2014).
- **Outputs per pair:** expected shared commenters, z-score, one-sided Monte Carlo p-value, and a Benjamini–Hochberg q-value. A pair is significant when q ≤ 0.05.
- **Why 999 samples and not 100:** 100 samples cannot give a p-value below 0.0099, which is too coarse once many pairs are tested.
- **Why the correction:** at p ≤ 0.05, testing 120 pairs would give about 6 false positives by chance.
- **How to read it:** total overlap is the same in every null sample. The test therefore finds pairs that are over-represented given channel sizes. "Not significant" does not mean "no shared audience".

### Result on `rs-20261210T171708Z` (`sig-af14b18ed6df`)

120 channel pairs were tested and 70 share at least one commenter. **11 pairs are significant**; 16 would be without the correction. The same 11 were found with seeds 42, 7 and 99, and again after the manipulation filter (`sig-39b6a82f888c` with six rules, `sig-7f54f507c92d` with the first five).

| Pair | Shared | Expected | z | q |
|---|---|---|---|---|
| Ada Derana – Ada Derana Sports | 272 | 99.6 | 19.3 | 0.013 |
| Derana 60 Plus – Dream Star | 46 | 6.8 | 15.0 | 0.013 |
| Derana Little Star – Dream Star | 63 | 13.5 | 14.5 | 0.013 |
| TV Derana – TV Derana LIVE | 54 | 14.2 | 11.2 | 0.013 |
| Ada Derana – Derana Shorts | 127 | 64.5 | 8.7 | 0.013 |
| Derana Little Star – Derana 60 Plus | 12 | 1.6 | 8.4 | 0.013 |
| Ada Derana – Lokaya Saha Lokayo | 60 | 28.3 | 6.1 | 0.013 |
| Derana Little Star – TV Derana LIVE | 7 | 1.0 | 6.0 | 0.024 |
| Ada Derana – Ada Derana News Channel | 99 | 62.3 | 5.1 | 0.013 |
| TV Derana – Ada Derana News Channel | 65 | 39.9 | 4.0 | 0.013 |
| TV Derana LIVE – Dream Star | 12 | 4.7 | 3.5 | 0.044 |

The pair with the most shared commenters, Ada Derana – TV Derana (751), is **not** significant: 941 are expected from the size of the two channels alone (z = -8.8). A raw count would have called it the strongest bridge.

## 2. Manipulation filter (opt-in)

| Rule | Flags |
|---|---|
| `link_spam` | a link outside YouTube, or a WhatsApp / Telegram contact |
| `repeated_text` | the same account repeating a text of 10+ letters (first kept) |
| `burst` | 3+ comments by one account, each within 10 s of the previous (first kept) |
| `coordinated_text` | near-identical text (character n-gram cosine ≥ 0.90, 20+ letters) from 3+ accounts within 24 h |
| `synchronised` | 3+ accounts linked by commenting within 60 s of each other on videos of 2+ channels |
| `same_videos` | 3+ accounts active on 2+ channels whose sets of commented videos are nearly the same (TF-IDF cosine ≥ 0.90), at any time and with any text. Added 2026-12-13 |

- The thresholds are documented defaults, not tuned: no labelled bot data exists.
- Text is normalised by Unicode category. Python's `\w` drops Sinhala and Tamil vowel signs and would make different words look equal.
- The 0.90 cut-off applies to character n-grams, not to E5 embeddings, where unrelated short texts already score high.
- A flag is a pattern match, not proof that an account is a bot.

### Result on `rs-20261210T171708Z`

The filter removes 2,616 of 115,492 comments (2.27 %) and 49 of 46,339 commenters entirely. Commenters active on 2+ channels go from 2,033 to 2,026. Without `same_videos` the figures were 2,604 comments, 43 commenters and 2,032. One comment can match several rules.

| Rule | Comments flagged |
|---|---|
| `repeated_text` | 1,684 |
| `burst` | 922 |
| `coordinated_text` | 80 |
| `link_spam` | 3 |
| `synchronised` | 0 |
| `same_videos` | 12 (6 accounts) |

### Accuracy on real comments (labels still to be made)

The simulated attacks do not show how often the filter is right about real comments. [`filter_labels.py`](../../research/component_3/evaluation/filter_labels.py) prepares a blind sample for hand labelling and scores it.

```powershell
.venv\Scripts\python.exe -m research.component_3.evaluation.filter_labels make  --snapshot rs-20261210T171708Z
.venv\Scripts\python.exe -m research.component_3.evaluation.filter_labels score --snapshot rs-20261210T171708Z
```

- **Sample:** 150 flagged comments, stratified by rule, and 150 unflagged ones, shuffled (seed 42). The workbook does not show which is which; the answer key is a separate file.
- **Labels:** Fake / spam, Genuine or Not sure. `--second file.xlsx` adds a second person's labels and reports Cohen's kappa.
- **Reported:** precision, the share of unflagged comments that are fake, and recall, each weighted to the real number of comments per rule and with a 95 % interval.
- **Limits:** recall stays imprecise, because fake comments are probably rare among the 112,876 unflagged ones. A label is one person's judgement, not proof of a bot.

The workbook is in `data/processed/component_3/<snapshot_id>/filter_labels/sample/`, which git ignores because it contains public comment text.

## 3. Bot injection

Fake accounts are added to a temporary copy of the data. Each comments on both channels of a target pair that shares **no** real commenter.

| Attack | Description |
|---|---|
| `single_account` | one account, 250 comments on each channel |
| `naive` | 5, 20, 100 or 5 % of all commenters; template text, seconds apart |
| `stealthy` | the same numbers; varied text built from real comments, random times over 30 days. Designed to evade the filter |

Every attack is scored with and without the filter and compared with the unattacked data under the same setting. Reported: the target's rank and score, and the rank correlation of all pairs.

### Result on `rs-20261210T171708Z` (`bots-a0701d14c4e9`, six filter rules)

Earlier runs with five rules are kept: `bots-e6a0fcc77c69` (method 2.1) and `bots-d5f62bf331ae` (method 2.0). Results without the filter are identical in `bots-e6a0fcc77c69` and the new run.

Targets: TV Derana LIVE → Ada Derana Tamil and Derana 60 Plus → Ada Derana Tamil. Before the attack both score 0 and share 14th place out of 17. Values are means over the two targets.

| Attack | Accounts | Rank, no filter | Score, no filter | Rank, filter | Score, filter | Accounts no longer linking the pair |
|---|---|---|---|---|---|---|
| `naive` | 5 | 4.5 | 0.38 | 14 | 0.00 | 100% |
| `naive` | 20 | 3.5 | 0.46 | 14 | 0.00 | 100% |
| `naive` | 100 | 4 | 0.40 | 14 | 0.00 | 100% |
| `naive` | 2,317 | 4.5 | 0.35 | 14 | 0.00 | 100% |
| `stealthy` | 5 | 3 | 0.53 | 3 | 0.53 | 0% |
| `stealthy` | 20 | 1 | 0.74 | 1 | 0.70 | 30% |
| `stealthy` | 100 | 1 | 0.83 | 1.5 | 0.63 | 92% |
| `stealthy` | 2,317 | 4 | 0.42 | 14 | 0.00 | 100% |
| `single_account` | 1 | 5.5 | 0.21 | 5.5 | 0.21 | 0% |

- **The filter stops every naive attack**, including 2,317 accounts: rank and score return to the reference.
- **The filter stops the largest stealthy attack but not the smaller ones.** `same_videos` removes all 2,317 accounts. Twenty accounts still move a pair with no shared audience to **1st place**, and five are enough for 3rd place on average.
- **Removing most accounts is not enough.** Of 100 stealthy accounts 92 % are removed, yet the remaining 8 or 9 still reach 1st and 2nd place on the two targets.
- **`same_videos` is easy to avoid.** It was written with this attack in mind, in which each account comments on one of only five videos per channel. The table below spreads the same accounts over more videos (detection only, not rescored).

| Stealthy accounts | Caught, 5 videos per channel | Caught, 20 videos | Caught, up to 50 videos |
|---|---|---|---|
| 5 | 0% | 0% | 0% |
| 20 | 15–45% | 0% | 0% |
| 100 | 91–92% | 3–6% | 0% |
| 2,317 | 100% | 98% | 43–49% |

- **The significance test is not a defence against fake accounts.** With the filter on, the fake pair is significant for 5, 20 and 100 stealthy accounts on both targets (q about 0.01) and not for the single account (q above 0.4). The null model corrects for channel size; it assumes that the commenters are real. This was a one-off check, not a stored run.
- **Method 2.0 resisted these attacks slightly better:** none reached 1st place on this snapshot. On the small Sirasa snapshot `rs-20261212T074432Z` (12 channels, 869 comments), five naive or five stealthy accounts did so even under 2.0. Resistance depends on how much real data a snapshot holds.
- **Other pairs change little:** the mean rank correlation with the reference stays at 0.97 or higher.
- **More accounts do not always help the attacker:** 2,317 stealthy accounts score lower than 100.

Rank of the fake bridge by method, without the filter (1 = attack fully succeeded):

| Method | 1 account | 5 stealthy | 20 stealthy | 100 stealthy | 2,317 stealthy |
|---|---|---|---|---|---|
| **Bridge score 2.1** | 5.5 | 3 | 1 | 1 | 4 |
| Bridge score 2.0 | 6 | 3.5 | 2 | 2 | 3.5 |
| Hybrid formula (first draft) | 1 | 1 | 1 | 1 | 5 |
| PPR | 1 | 1 | 1 | 1 | 5 |
| Jaccard | 3.5 | 1 | 1 | 1 | 1 |
| Shared commenters | 9.5 | 5 | 3.5 | 1 | 1 |
| Louvain | 2.5 | 1.75 | 1 | 1 | 1 |

A single account puts the fake bridge first under PPR alone, and five do so under Jaccard. Under the bridge score (2.1 and 2.0) neither happens. Topic similarity uses no comments and is unaffected.

**Limits:** two target pairs with the same destination, one random seed, synthetic accounts, and light embeddings (which affect only method 2.0 and metapath2vec). The result shows what these attacks can do, not how often real ones occur.

## 4. Hidden-link prediction

- Commenters active on 2+ channels are split into five folds. In each fold, those commenters (20 % of them) have one random channel hidden.
- Everything that depends on comments is recomputed without the hidden links, so they cannot leak into the scores.
- The channels a commenter isn't known to use are ranked by the mean score from the channels they still use. The hidden channel is the one correct answer.
- **Metrics:** MRR, Precision@K, Hit@K, NDCG@K and AUC-ROC. Ties get the expected position, so they give no advantage.
- **Baselines:** topic similarity, Louvain, Jaccard, shared commenters, PPR (weighted and unweighted), metapath2vec, and **popularity** (channel size).
- `k` and the weights are tuned on two folds and reported on the other three, next to the frozen defaults. Differences carry a 95 % paired bootstrap interval.
- node2vec is left out: one training takes over 20 minutes at this graph size. The main evaluation still compares it.

**Embedding settings.** metapath2vec is retrained for every scenario.
- Method 2.1 uses no embedding; the settings matter only for method 2.0 and metapath2vec.
- Link prediction uses the full embedding settings by default. `--embeddings light` is a quick check only.
- Bot injection needs dozens of trainings, so it uses the light settings (3 walks of 20 nodes, 2 epochs) for every scenario and for the reference.
- Light and full channel similarities agree only weakly (mean per-source Spearman 0.32 on `rs-20261210T171708Z`). Light results therefore describe how an attack moves the score, not how good the full score is.

### Result on `rs-20261210T171708Z` (`links-f821b64c5404`, full embedding settings)

2,033 hidden links; 1,219 of them on the three reporting folds.

| Method | MRR | Hit@1 | Hit@3 | NDCG@5 | AUC | Bridge (defaults) minus method, MRR (95 % CI) |
|---|---|---|---|---|---|---|
| Shared commenters (count) | 0.695 | 54.8% | 79.1% | 0.733 | 0.910 | -0.024 (-0.034 to -0.015) |
| Bridge score, tuned | 0.693 | 54.6% | 79.4% | 0.728 | 0.909 | -0.023 (-0.032 to -0.014) |
| **Bridge score 2.1 (default)** | 0.671 | 52.7% | 75.7% | 0.694 | 0.890 | – |
| Popularity (channel size) | 0.667 | 52.2% | 77.2% | 0.691 | 0.891 | +0.004 (-0.008 to +0.016) |
| PPR | 0.664 | 52.3% | 78.0% | 0.703 | 0.882 | +0.007 (-0.001 to +0.015) |
| PPR, unweighted | 0.661 | 52.2% | 77.7% | 0.700 | 0.880 | +0.010 (+0.002 to +0.018) |
| Jaccard | 0.643 | 47.3% | 74.3% | 0.687 | 0.895 | +0.028 (+0.013 to +0.043) |
| Bridge score 2.0 | 0.527 | 26.6% | 74.2% | 0.590 | 0.868 | +0.143 (+0.124 to +0.161) |
| Topic similarity | 0.296 | 13.4% | 26.4% | 0.249 | 0.682 | +0.375 (+0.353 to +0.398) |
| Louvain | 0.282 | 9.8% | 29.3% | 0.285 | 0.662 | +0.389 (+0.369 to +0.409) |
| metapath2vec | 0.215 | 10.8% | 19.2% | 0.189 | 0.351 | +0.456 (+0.425 to +0.485) |

**Method 2.1 is clearly better than method 2.0 on this task, but not better than the simplest baselines.** It beats Jaccard, topic similarity, Louvain and metapath2vec. It is not distinguishable from PPR or channel size, and it is slightly worse than the plain count of shared commenters.

**Method 2.1 was chosen after seeing this snapshot.** Its advantage over 2.0 is therefore exploratory until it is repeated on newly collected data.

- **Why method 2.0 scored lower:** the metapath2vec component. On the tuning folds at `k` = 3, every weighting with a metapath2vec weight of 0.5 or more scores 0.53 or less, while those without it that include diffusion score about 0.67. metapath2vec alone has an AUC below 0.5.
- **Why metapath2vec fails here:** it gives Ada Derana and TV Derana, the two largest channels, the lowest similarity to each other. They are the hidden answer in 60 % of the queries.
- **Tuning collapses the score:** the best setting is topic weight 1 and `k` = 100. With topic similarity alone scoring 0.296, the gain comes from the factor n/(n + 100), which is close to counting shared commenters. This setting sits at the edge of the grid.
- **Comment weights:** weighted and unweighted PPR differ little (0.664 and 0.661; this difference has no interval of its own).

**What this test does not settle.** It rewards predicting large channels: channel size alone reaches 0.667. The null model in section 1 removes that size effect. As an exploratory check made after seeing this result, each method's ranking was compared with the null-model z-scores (mean per-source Spearman, 16 channels):

| Method | Agreement with z-score |
|---|---|
| Bridge score 2.0 | 0.42 |
| Bridge score 2.1 | 0.40 |
| Shared commenters | 0.35 |
| Topic similarity | 0.28 |
| PPR | 0.23 |
| metapath2vec | 0.22 |

**Cost of method 2.1: it favours large channels more.** Of the 16 channels with a bridge, the top pick is Ada Derana for 11 (8 under method 2.0), and the top bridge passes the significance test for 5 (9 under method 2.0). Read every top bridge together with its significance result.

This is descriptive only. The differences were not tested, the number of channels is small, and z-scores and the bridge score both use shared commenters. Method 2.1 awaits supervisor confirmation; `k` is unchanged.

### Hybrid formula of the first draft

`w · PPR_norm + (1 − w) · topic`, with `w = N / (N + 3)` and N the commenters of the source channel ([`hybrid_formula.py`](../../research/component_3/evaluation/hybrid_formula.py)), scores MRR 0.663. It behaves like PPR alone, because 13 of 18 channels have more than 100 commenters. One fake account is enough to put a fake bridge first.

## 5. Forward-in-time test (pre-registered)

Design, hypotheses and decision rules were fixed before the run in [component3_preregistration.md](../research/component3_preregistration.md). Module: [`evaluation/forward_links.py`](../../research/component_3/evaluation/forward_links.py).

- Scores are computed from comments before **2026-11-19**, the next midnight after the 70 % point of comment times (81,323 comments). Topic profiles and clusters use only videos published before that date.
- **Outcome:** each new channel a commenter used from that date on. There are 659 new links from 653 commenters. 68 % of them go to Ada Derana (274) and TV Derana (171).
- The method that predicts a commenter's new channel best wins. Ties get the expected position, as in section 4.

### Result on `rs-20261210T171708Z` (`fwd-70b7fc6e6c2c`)

| Method | MRR | Hit@1 | Hit@3 | AUC | Bridge 2.1 minus method, MRR (95 % CI) |
|---|---|---|---|---|---|
| Popularity (channel size) | 0.703 | 59.5% | 76.0% | 0.878 | -0.012 (-0.031 to +0.006) |
| Shared commenters (count) | 0.700 | 58.0% | 76.6% | 0.903 | -0.009 (-0.018 to +0.001) |
| PPR | 0.691 | 58.0% | 77.5% | 0.872 | -0.000 (-0.007 to +0.008) |
| **Bridge score 2.1** | **0.691** | **58.1%** | **77.1%** | **0.886** | – |
| Jaccard | 0.635 | 51.4% | 67.4% | 0.877 | +0.056 (+0.042 to +0.072) |
| Bridge score 2.0 | 0.479 | 19.1% | 67.8% | 0.848 | +0.212 (+0.193 to +0.230) |
| Louvain | 0.298 | 10.4% | 31.4% | 0.696 | +0.393 (+0.366 to +0.420) |
| Topic similarity | 0.273 | 12.3% | 18.4% | 0.659 | +0.418 (+0.387 to +0.448) |
| metapath2vec | 0.123 | 2.0% | 5.5% | 0.277 | +0.567 (+0.535 to +0.599) |

| Hypothesis | Result |
|---|---|
| H1: 2.1 beats the shared-commenter count | **Not supported** (-0.009, interval includes 0) |
| H2: 2.1 beats popularity | **Not supported** (-0.012, interval includes 0) |
| H3: 2.1 beats PPR alone | **Not supported** (0.000) |
| H4: 2.1 beats 2.0 | **Supported** (+0.212, +0.193 to +0.230) |
| S1: the same without Ada Derana and TV Derana as candidates (214 links) | **Not supported.** 2.1 (MRR 0.303) is **worse** than popularity (0.367; -0.065, -0.119 to -0.012) and than the count (0.352; -0.050, -0.091 to -0.010) |

**Candidate variants (not adopted):**

| Variant | MRR | Change against 2.1 (95 % CI) | Verdict |
|---|---|---|---|
| `bridge_k20` | 0.695 | +0.004 (+0.0003 to +0.008) | Passes the forward condition; it also passes the hidden-link condition (section 6) |
| `bridge_topic_quarter` | 0.696 | +0.005 (-0.0002 to +0.010) | Not shown |
| `bridge_ppr_only` | 0.696 | +0.005 (-0.003 to +0.012) | Not shown |
| `bridge_size_corrected` | 0.304 | -0.386 (-0.419 to -0.352) | **Rejected:** much worse |

**What it means:**
- **The score predicts the future about as well as the past.** Forward MRR is 0.691, against 0.671 on hidden links, so the result is not an artefact of the hidden-link design.
- **It adds nothing over counting or channel size here.** With the two largest channels removed, it is clearly worse than both. Over-predicting large channels is not the only problem: among smaller channels, PPR and topic similarity point to the wrong ones more often than counting.
- **Removing metapath2vec (version 2.0 → 2.1) is confirmed** on a question it was not chosen on: +0.212.
- **Correcting n for channel size ruins the prediction.** Most real new links go to large channels, exactly what the correction removes. Size correction answers a different question ("is this overlap surprising?"), which the significance test already covers.

**Limits:** one snapshot; links concentrated on two channels; channels whose videos are older than the cut-off cannot gain new comments.

**Added baseline: recent activity (version 1.1, `fwd-45d426f91fc0`).** It was added after the 1.0 results and is not part of any pre-registered hypothesis. All other numbers are identical to `fwd-70b7fc6e6c2c`.

| | Recent activity | Popularity | Counting | Bridge 2.1 |
|---|---|---|---|---|
| All new links: MRR | **0.746** | 0.703 | 0.700 | 0.691 |
| All new links: Hit@3 | **89.8 %** | 76.0 % | 76.6 % | 77.1 % |
| Without the 2 largest: MRR | **0.585** | 0.367 | 0.352 | 0.303 |

Bridge 2.1 minus recent activity: −0.055 (−0.074 to −0.036). Where a commenter goes next is best predicted by which channels have been busy in the last two weeks.

## 6. Candidate variants on the other tests

`python -m research.component_3.evaluation.variant_checks --targets 8 --bot-counts 5 20 100 --bot-shares` → `var-41ca0bd02811`

**Hidden links** (1,219 queries; paired bootstrap, variant minus 2.1):

| Variant | MRR | Change (95 % CI) |
|---|---|---|
| `bridge_k20` | 0.680 | **+0.010 (+0.007 to +0.013)** |
| 2.1 (k = 3) | 0.671 | — |
| `bridge_topic_quarter` | 0.671 | 0.000 (−0.005 to +0.006) |
| `bridge_ppr_only` | 0.668 | −0.002 (−0.010 to +0.005) |
| `bridge_size_corrected` | 0.375 | −0.296 (−0.325 to −0.267) |

**Fake-account rank** (average over 8 pairs; 1 means the attack worked; with the filter):

| Variant | 1 account | 5 stealthy | 20 stealthy | 100 stealthy |
|---|---|---|---|---|
| 2.1 (k = 3) | 4.8 | 2.8 | 1.5 | 2.0 |
| `bridge_k20` | **5.6** | **3.2** | 2.2 | 2.8 |
| `bridge_ppr_only` | 2.1 | 2.1 | 1.5 | 1.9 |
| `bridge_topic_quarter` | 3.5 | 2.1 | 1.5 | 1.9 |
| `bridge_size_corrected` | 4.8 | 2.0 | 1.2 | 1.6 |

**Top picks significant** (16 source channels): 2.1 has 5, k20 has 6, size-corrected has 9 but is rejected on prediction.

**Verdict:**
- **k = 20 passes both pre-set conditions** (forward and hidden links) and is slightly harder to fake. The gain is small. Adopting it changes the method, so it needs the supervisor's approval.
- **Topic similarity earns its place only against manipulation.** Without it (PPR only), one fake account ranks 2.1 instead of 4.8. It does not improve prediction.

## 7. Exploratory development runs (not confirmatory)

These were run on data before the pre-registered cut-off only; details are in [component3_preregistration.md](../research/component3_preregistration.md).
- **Next-channel prediction is driven by recent channel activity.** Activity in the last two weeks (MRR 0.782) beats counting (0.745), and adding any audience signal changes nothing. Recent activity must be a baseline in later forward tests.
- **Two defences against careful fake accounts were considered and rejected (2026-12-16):**
  - **A per-account cap** cannot help. Each fake account already counts once in the shared-commenter count, so capping what one account adds does not stop 20 different accounts. One account with many comments is already handled by the confidence factor.
  - **A "sudden bridge" warning** flags pairs that gain many shared commenters in 30 days compared with before. It was checked on the real comments at 8 weekly checkpoints, and real pairs also jump. At the last checkpoint one real pair went from 3 to 124 shared commenters in 30 days, and another from 0 to 11, because most comments were collected from October on. A threshold that never flags a real pair would never flag a 20-account attack either.
  - **What remains:** careful fake-account groups stay a stated limit. Possible future defences need data this project does not have, such as account age, the channel's subscriber list or YouTube's own spam signals.
- **Pair growth depends on the audience.** Activity alone explains 43 % of which pairs gain new shared commenters; activity plus today's shared commenters explains 71 %. It was then pre-registered and tested on the held-out period (section 8), where size explained most of this.

## 8. Pair-growth test (pre-registered)

`python -m research.component_3.evaluation.pair_growth` → `pair-fd136e7b19cf`. The plan was written before the run: [component3_preregistration_pair_growth.md](../research/component3_preregistration_pair_growth.md).

**Question:** which channel pairs gain new shared commenters after 2026-11-19? There are 120 pairs; 45 gain some, 867 new shared commenters in total, 324 of them in one pair.

| Predictor | Spearman | NDCG@10 |
|---|---|---|
| Size product | **0.764** | 0.859 |
| Shared × activity | 0.741 | **0.972** |
| Shared commenters | 0.718 | 0.914 |
| Bridge 2.1 | 0.689 | 0.832 |
| Activity | 0.635 | 0.950 |
| PPR | 0.612 | 0.366 |
| Topic | 0.111 | 0.090 |

**Hypotheses:**
- **H1 is supported.** The shared audience adds to activity: ΔR² 0.213 (0.137–0.307).
- **H2 is not supported**, just barely.
- **H3 and H4 are not supported.** The bridge score is slightly worse than counting.
- **H5 is formally supported, but its lower end is 0.000**, so it is treated as no reliable effect.

**Exploratory (not pre-registered):**
- Size and activity together explain R² 0.66 of the growth.
- Shared commenters add +0.020 on top (0.001–0.059): small, but above 0.
- Bridge 2.1 adds +0.014 (0.000–0.052).

**What it means:** pair growth mostly follows channel size and activity. The shared audience adds a small real signal. The bridge score does not beat counting here either.

## 9. Sensitivity to chosen settings

`python -m research.component_3.evaluation.sensitivity_checks` → `sens-9e475b9c5eaf` ([`sensitivity_checks.py`](../../research/component_3/evaluation/sensitivity_checks.py)).

**Manipulation filter.** Each threshold is moved down and up, one at a time. Significant pairs are tested after filtering, with 999 samples.

| Setting | Comments removed | Commenters removed | Significant pairs | Same as default |
|---|---|---|---|---|
| Default | 2,616 (2.3 %) | 49 | 11 | — |
| Similarity 0.85 / 0.95 | 2,648 / 2,582 | 63 / 32 | 12 / 10 | 92 % / 91 % overlap |
| Min accounts 2 / 5 | 2,863 / 2,557 | 134 / 21 | 10 / 11 | 91 % / same |
| Burst 5 s / 30 s | 1,880 / 3,987 | 49 / 49 | 11 / 11 | same / same |
| Repeat 5 / 20 letters | 3,355 / 2,072 | 49 / 49 | 10 / 11 | 91 % / same |
| Window 6 h / 72 h | 2,587 / 2,637 | 37 / 58 | 11 / 11 | same / same |
| Sync 30 s / 120 s | 2,616 / 2,616 | 49 / 49 | 11 / 11 | same / same |
| Same videos 0.80 / 0.95 | 2,616 / 2,616 | 49 / 49 | 11 / 11 | same / same |

**Bridge score.** Each setting is compared with the default, α = 0.85 and k = 3; there are 16 sources with a bridge.

| Setting | Mean per-source Spearman | Same top pick | Top pick significant |
|---|---|---|---|
| α 0.50 / 0.75 / 0.95 | 0.998 / 0.999 / 0.999 | 14 / 15 / 14 | 6 / 5 / 4 |
| k 1 / 10 / 20 | 0.986 / 0.995 / 0.992 | 16 / 16 / 14 | 5 / 5 / 6 |

**What it means:**
- The untuned defaults do not drive the results.
- Moving any filter threshold removes between 1.6 % and 3.5 % of comments, and changes the significant pairs by at most one.
- The bridge ranking hardly moves with α or k.
- The sync and same-video thresholds change nothing on this data, because those rules flag almost nothing here.

## Not built, and why

| Item | Reason |
|---|---|
| 30-day refresh and purge | The retention rule is undecided; it needs the supervisor's decision |
| Historical collaboration check | Needs real records of past cross-promotions from Derana |
| Symmetric degree normalisation | On this two-way graph it makes raw PPR(A→B) equal PPR(B→A), which removes the score's direction. Size bias is tested by the null model instead |
