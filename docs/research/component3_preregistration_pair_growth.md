# Component 3: Pre-registered Pair-Growth Test

Written on 2026-12-16, **before** the test was run on the held-out period. The decision rules below must not change after the results are seen. Any deviation goes in a "Deviations" section at the end, with the reason.

| | |
|---|---|
| Snapshot | `rs-20261210T171708Z` (18 Derana channels) |
| Code | `research/component_3/evaluation/pair_growth.py` |
| Related | [component3_preregistration.md](component3_preregistration.md) (forward-in-time test, next-channel task) |

## 1. Question

Does the **shared audience** of two channels predict how many **new shared commenters** the pair gains later, beyond what channel activity alone predicts? Does the bridge score 2.1 predict this better than plain counting?

Why this task: the forward test (next-channel task) showed that *where one commenter goes next* is decided by which channels are busy. A bridge is a claim about a **pair** of channels, so it is tested at pair level.

## 2. Data and split

- The cut-off T is the same as in the forward test: the first UTC midnight on or after the 70 % point of comment times, **2026-11-19**.
- All predictors are computed from comments before T. Topic similarity uses only videos published before T. This is the same base as the forward test.
- Outcome period: T to the end of the snapshot.
- **Unit:** an unordered channel pair. Both channels must have at least one commenter before T.
- **Outcome y:** the number of commenters who had not commented on both channels before T, and who have commented on both by the end of the snapshot.

## 3. Predictors (all from before T)

| Name | Definition |
|---|---|
| `activity` (baseline) | Product of the two channels' **recent activity**, where activity = Σ over comments of exp(−age / 14 days), with age measured at T |
| `size_product` | Product of the two channels' commenter counts (the size baseline) |
| `shared` | Shared commenters before T |
| `bridge` | Score 2.1, made symmetric: the mean of A→B and B→A |
| `bridge_k20` | The k = 20 variant, made symmetric |
| `ppr` | PPR, made symmetric |
| `topic` | Topic similarity, made symmetric |
| `shared_x_activity` | shared × √activity |
| `bridge_x_activity` | bridge × √activity |

## 4. Metrics

- **Primary: Spearman correlation** between each predictor and y over all pairs.
- **NDCG@10:** are the 10 highest-ranked pairs the ones that gain the most?
- **Added explained variance (ΔR²):** an ordinary least-squares model of log(1 + y) on log(activity), with and without the predictor's percentile rank. The rank transform puts all predictors on one scale.
- **Uncertainty:** paired bootstrap over pairs, 2,000 draws, seed 42, 95 % percentile intervals.

## 5. Hypotheses and decision rules

A hypothesis is **supported** only if the lower end of its 95 % interval is above 0.

| | Hypothesis | Test |
|---|---|---|
| H1 | The shared audience adds to activity | ΔR² of `shared` over activity |
| H2 | Audience times activity ranks better than activity alone | Spearman(`shared_x_activity`) − Spearman(`activity`) |
| H3 | The bridge score ranks pair growth better than counting | Spearman(`bridge`) − Spearman(`shared`) |
| H4 | The bridge score times activity beats counting times activity | Spearman(`bridge_x_activity`) − Spearman(`shared_x_activity`) |
| H5 | The bridge score adds beyond activity and counting together | ΔR² of `bridge` over activity + `shared` |

**How the result will be reported:**
- H1 or H2 supported: "the shared audience predicts pair growth beyond activity".
- H3, H4 or H5 supported: "the bridge score adds beyond counting at pair level".
- If neither group is supported, that is reported as it is.

## 6. What was seen before this was written

- **Development data:** comments before T, split at their own 70 % point (2026-11-07). On those, activity alone gave R² 0.43, and activity plus log(shared) gave 0.71. `shared_x_activity` had the best Spearman (0.706). `shared_x_activity` and τ = 14 days were chosen there. Recorded in [component3_preregistration.md](component3_preregistration.md), "Development exploration".
- **The held-out period after T** was used by the forward test (next-channel task). Its total new links per channel were seen (Ada Derana 274, TV Derana 171). The pair outcome y was **not** computed or seen.
- The bridge score and PPR have **not** been tested on pair growth on any data.

## 7. Known limits, stated in advance

- Only about 120 pairs, and most gain few or no new shared commenters, so the intervals will be wide.
- The outcome period is short, about 3–4 weeks.
- One organisation and one snapshot. The test must be repeated unchanged on a later snapshot.
- New shared commenters are public co-commenting, not proof of audience movement or growth.

## Results (added 2026-12-16, after the run)

Run `pair-fd136e7b19cf`. Nothing in sections 1–7 was changed. There are 120 pairs; 45 of them gained new shared commenters, 867 in total. One pair alone (Ada Derana – TV Derana) gained 324 of them.

| Predictor | Spearman (95 % CI) | NDCG@10 | ΔR² over activity |
|---|---|---|---|
| `size_product` | **0.764** (0.680–0.828) | 0.859 | 0.229 |
| `shared_x_activity` | 0.741 (0.618–0.839) | **0.972** | 0.199 |
| `bridge_x_activity` | 0.729 (0.605–0.825) | 0.942 | 0.179 |
| `shared` | 0.718 (0.590–0.818) | 0.914 | 0.213 |
| `bridge_k20` | 0.702 (0.573–0.806) | 0.867 | 0.201 |
| `bridge` (2.1) | 0.689 (0.557–0.795) | 0.832 | 0.189 |
| `activity` | 0.635 (0.509–0.735) | 0.950 | — |
| `ppr` | 0.612 (0.482–0.720) | 0.366 | 0.145 |
| `topic` | 0.111 (−0.076–0.294) | 0.090 | 0.001 |

| Hypothesis | Value (95 % CI) | Result |
|---|---|---|
| H1: the shared audience adds to activity (ΔR²) | 0.213 (0.137–0.307) | **Supported** |
| H2: shared × activity beats activity (Spearman) | +0.106 (−0.001–+0.208) | Not supported (just) |
| H3: the bridge score beats counting (Spearman) | −0.029 (−0.053 to −0.009) | Not supported; the bridge score is slightly **worse** |
| H4: bridge × activity beats shared × activity | −0.012 (−0.027 to −0.003) | Not supported; slightly worse |
| H5: the bridge score adds beyond activity + counting (ΔR²) | 0.019 (0.000–0.060) | Supported by the rule, but the lower end is 0.000. **Treated as no reliable effect.** |

### Exploratory check (not pre-registered)

Channel size was not among the pre-registered references, but it ranked best. So the extra explained variance was also measured over activity **and** size (log size product), with a bootstrap over pairs:

| Model | R² |
|---|---|
| Activity | 0.415 |
| Activity + size | 0.657 |

| Added to activity + size | ΔR² (95 % CI) |
|---|---|
| Shared commenters | 0.020 (0.001–0.059) |
| Bridge k = 20 | 0.017 (0.001–0.055) |
| Bridge 2.1 | 0.014 (0.000–0.052) |
| PPR | 0.001 (0.000–0.020) |
| Topic | 0.001 (0.000–0.021) |

### Conclusion

- Which channel pairs gain new shared commenters is mostly explained by **how big and how active the two channels are** (R² 0.66).
- **Today's shared audience adds a small but real amount** beyond that: +0.02, with an interval above 0.
- **The bridge score 2.1 does not beat plain counting.** k = 20 comes closest.
- Topic similarity and PPR add nothing to prediction.
- The result rests on 45 growing pairs and is dominated by one large pair. It must be repeated on a later snapshot.
