# Component 3: Pre-registered Forward-in-Time Test

Written on 2026-12-15, **before** the forward-in-time test was run. The design, the methods and the success rules below are fixed. Nothing here is changed after the results are seen. Results are reported in [trust_experiments.md](../architecture/trust_experiments.md), with every deviation from this plan named.

**What had been looked at before writing this:**
- comment counts by date
- the number of new channel links after three possible cut-off dates
- which channels those new links go to

No method had been scored on the split.

## 1. Question

**Does the Audience Bridge Score, computed from earlier comments, predict where commenters appear next?** And does it do this better than simple counting?

Unlike the hidden-link test, this test predicts the future. No information from after the cut-off can reach the scores.

## 2. Data and split

- **Snapshot:** `rs-20261210T171708Z` (18 Derana channels).
- **Cut-off T:** the first midnight (UTC) on or after the 70 % point of comment times, which gives **2026-11-18**. Comments before T are the training data; comments from T on are the outcome.
- **A query:** a commenter with comments both before and after T, who after T comments on a channel they had not used before T. Each new (commenter, channel) link is one query.
- **Candidates:** every channel the commenter had not used before T. When a commenter gains several new channels, the other new channels are removed from that query's candidates.
- **Ranking:** a candidate's score is the mean of the method's scores from the commenter's channels before T. This is the same rule as the hidden-link test.
- **Expected size:** 685 new links from 675 commenters.

## 3. Methods compared

All of them are computed from the training comments only.
- **The fixed Bridge Score 2.1:** ½ PPR + ½ topic, k = 3.
- **The same baselines as the hidden-link test:**
  - Bridge Score 2.0 (full metapath2vec settings)
  - PPR, weighted and unweighted
  - topic similarity
  - metapath2vec
  - Louvain
  - Jaccard
  - shared-commenter count
  - **popularity**: the candidate channel's number of commenters before T

## 4. Candidate variants

These are tested, **not adopted**:

| Variant | Change from 2.1 |
|---|---|
| `bridge_ppr_only` | weights 1 / 0 (no topic) |
| `bridge_topic_quarter` | weights ¾ PPR / ¼ topic |
| `bridge_k20` | k = 20 instead of 3 |
| `bridge_size_corrected` | in the confidence, n is replaced by max(0, n − expected), where `expected` is the shared-commenter count expected from channel sizes alone. It comes from the same Curveball null model as the significance test (999 samples, seed 42), fitted on the training comments only. |

## 5. Metrics

- MRR, Hit@1, Hit@3, NDCG@5 and AUC, as in the hidden-link test. Ties get their expected position.
- Differences: MRR of Bridge Score 2.1 minus MRR of the other method, with a 95 % paired bootstrap interval (2,000 resamples, seed 42).

## 6. Hypotheses and decision rules

| # | Hypothesis | Supported when |
|---|---|---|
| H1 (primary) | 2.1 predicts new links better than the shared-commenter count | MRR difference > 0 and its 95 % interval excludes 0 |
| H2 | 2.1 is better than popularity (channel size) | same rule |
| H3 | 2.1 is better than PPR alone | same rule |
| H4 | 2.1 is better than 2.0 | same rule |
| S1 (secondary) | The same comparisons hold when the two largest channels (Ada Derana and TV Derana) are removed from the candidates | same rule, reported separately |

A hypothesis that is not supported is reported as **not supported**. It is not re-tested with other settings.

**About the variants:** a variant can only be **proposed** for version 2.2, and only if its MRR is higher than 2.1's on **both** the forward-in-time test and the hidden-link test, with the forward interval excluding 0. The final decision still needs newly collected data and the supervisor.

## 7. Known limits, stated in advance

- **Same snapshot.** The test uses the same snapshot on which 2.1 was chosen (but a different question and a later time window). It is not fully independent; only newly collected data is.
- **Few destinations.** About 67 % of the new links go to Ada Derana and TV Derana, so popularity will be a strong baseline. S1 is there for that reason.
- **Uneven coverage.** Channels whose collected videos are older than T get few or no new comments after it.
- **Size of the effect.** New public comments measure co-commenting, not audience migration or growth.

---

## Deviations found after running (added 2026-12-15, after the results)

1. **The cut-off date.** Section 2 said the rule "gives 2026-11-18". That was a calculation mistake in writing this plan, not a change of rule. The 70 % point of comment times is 2026-11-18 17:43 UTC, so the rule gives **2026-11-19**, and that is what the code used. As a result there are **659 new links from 653 commenters**, not 685 from 675.
2. **Baseline added after the results (2026-12-16).** Recent activity (τ = 14 days) was added as a baseline in version 1.1 (`fwd-45d426f91fc0`), after the development runs showed it is strong. It is reported, not tested in any hypothesis. Its MRR is 0.746, against 0.691 for 2.1.
3. **Nothing else changed.** The methods, variants, metrics, hypotheses and decision rules are as written above.

Results: [trust_experiments.md](../architecture/trust_experiments.md), section 5 (`fwd-70b7fc6e6c2c`).

## Development exploration after the test (added 2026-12-15)

These runs are **exploratory**. They used only comments **before** the pre-registered cut-off (2026-11-19), split again at their own 70 % point (development cut-off 2026-11-07; 57,599 training comments; 404 new links). The held-out period after 2026-11-19 was not used. Any method chosen from them must be written down as a new pre-registration and tested on the held-out period and on a later snapshot. Scripts were scratch work, not part of the repository.

1. **Next-channel task, recency.** Weighting comments by recency (half-life about 10 days, τ = 14) improves counting overall (MRR +0.018) and strongly on smaller channels (S1 +0.17). But **recent channel activity alone** is better still: MRR 0.782 against 0.745 for counting; S1 0.537 against 0.352. Adding any audience signal to recent activity changes nothing (between −0.001 and +0.005, intervals include 0). Conclusion: for this task, where a commenter goes next is decided by which channels are busy, not by audience bridges. *Recent activity must be added as a baseline to every forward test.*
2. **Popularity-penalised walks (P3/RP3β).** Penalising popular channels lowers MRR at every β > 0. Rejected.
3. **Pair-growth task.** Over 120 channel pairs (493 new shared commenters, 34 pairs gaining any), activity alone explains 43 % of the variance in log growth, and activity plus today's shared commenters explains 71 %. The best single ranking is shared × √(recent activity product): Spearman 0.706 (interval 0.58–0.81), NDCG@10 0.925. Counting alone: 0.680, NDCG@10 0.913. The bridge score 2.1 has not yet been tested on this task.
4. **k = 20** (from the variant checks, `var-41ca0bd02811`): it passes both pre-set conditions (hidden links +0.010, interval +0.007 to +0.013; forward +0.004, interval +0.0003 to +0.008). It is slightly harder to fake with 1–5 accounts, and 6 of 16 top picks are significant against 5.
