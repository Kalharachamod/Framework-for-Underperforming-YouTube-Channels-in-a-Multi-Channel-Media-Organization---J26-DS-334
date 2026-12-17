# Component 3: Research Level and Publication Readiness

*Diffusion-Based Cross-Channel Audience Bridge Scoring* · honest self-assessment · updated 2026-12-15 · method version 2.1

This document answers four questions:
1. What level is the component at now?
2. Is it ready for research publication?
3. Is the methodology sound, and what should change?
4. How accurate is it right now?

All numbers come from snapshot `rs-20261210T171708Z` (18 Derana channels, 115,492 comments).

> All planned runs are finished: variant checks `var-41ca0bd02811`, sparse-data test `eval-1ee779e6cae7`, pair growth `pair-fd136e7b19cf`.

---

## 1. Summary

| Question | Short answer |
|---|---|
| Level now | **A strong final-year research project.** The engineering, testing, reproducibility and honesty of reporting are well above typical undergraduate level. The research contribution is moderate. |
| Ready for publication? | **Not as a "new better method" paper.** Two independent tests show the score does not beat simple counting. **It is close to ready as an evaluation paper**, one that compares methods and reports these findings openly. |
| Is the methodology sound? | **Yes, as a pipeline.** Every step is a standard, correctly implemented technique. The problem is that the combined score adds no predictive value over counting on this data. |
| How accurate is it? | It predicts a commenter's next new channel at the first guess **58 %** of the time and within the top 3 **77 %** of the time. Counting shared commenters and guessing the biggest channel do as well or better. |

**The main finding, now confirmed twice:** the full Bridge Score 2.1 is **not better than simply counting shared commenters**. This was found on hidden links (a test of the past) and on a pre-registered forward-in-time test (a test of the future). This is not a failure of the work. It is a real, publishable result, if it is reported as such.

---

## 2. Current level

| Area | Rating | Why |
|---|---|---|
| Problem definition | Good | A clear, practical question with direction and explanation built in |
| Data | Fair | 115,492 real public comments with privacy protection, but **one organisation** and short time windows |
| Methods | Good | Personalized PageRank, multilingual topic similarity, evidence shrinkage, null-model significance test, all correctly implemented |
| Novelty | Moderate | The contribution is the **combination** of known techniques; no individual part is new |
| Evaluation | **Good (improved)** | Hidden-link test, a **pre-registered forward-in-time test**, a significance test and fake-account tests on 8 channel pairs |
| Robustness to manipulation | Fair | Simple bots are stopped; 20 careful fake accounts put a fake bridge first for 7 of 8 pairs |
| Reproducibility | Very good | Fixed snapshots, seeds, write-once results, automated tests, documented commands |
| Literature review | **Weak** | Only a targeted search; the systematic review protocol exists but has not been carried out |
| Honesty of claims | Very good | Limits, negative results and a deviation from the pre-registered plan are all written down |

---

## 3. Is it at publication level?

| Venue type | Ready now? | What is missing |
|---|---|---|
| Student or regional conference, as an **evaluation study** | **Close.** About 3–4 weeks of work | Systematic literature review; the filter accuracy from hand labels |
| International workshop (social media analysis, network science) | **Possible in about 2 months** | Everything above, plus a second snapshot collected later, to repeat the forward test on new data |
| Good journal | **No** | A second organisation, an external outcome (real cross-promotion or growth) and larger data |
| Any venue, as a "new method that works better" | **No** | The evidence currently says it does not work better than counting |

### What a reviewer would say today

**Strengths:**
- **Pre-registered forward-in-time test.** This is rare at student level and makes the results credible.
- **Honest negative results.** The removal of metapath2vec is confirmed (+0.212 MRR), and the score's lack of advantage over counting is stated plainly.
- **Significance test that corrects for channel size.** The pair with the most shared commenters is not significant.
- **Manipulation analysis.** PageRank alone is faked by one account; the score is not.
- **Multilingual data** (Sinhala, Tamil, English), which is under-studied.
- **Full reproducibility.**

**Weaknesses:**
1. **"The combined score does not beat counting."** Forward test: 0.691 against 0.700. Hidden links: 0.671 against 0.695. Without the two largest channels it is clearly worse.
2. **"One organisation, one snapshot."** The forward test uses a later time window, but the same collection.
3. **"No external ground truth."** All outcomes come from public commenting.
4. **"The literature review is not systematic."**
5. **"Most new links go to two channels."** 68 % of new links go to Ada Derana and TV Derana.

---

## 4. Essential changes before any publication

| # | Change | Why | Status |
|---|---|---|---|
| 1 | **Reframe as an evaluation study** (see below) | The claim must match the evidence | To do: decide with the supervisor |
| 2 | **Complete the systematic literature review** | Needed for any claim about what is known | Not started |
| 3 | **Repeat the forward test on newly collected data** with the same fixed settings | Removes the "same snapshot" criticism | Needs a new collection, about 30 days from now |
| 4 | **Hand-label the 300 comments** | Gives the filter a real accuracy figure | Workbook ready |
| 5 | Forward-in-time test | The closest thing to a real outcome | **Done** (pre-registered) |
| 6 | Fake-account test on more channel pairs | One or two pairs were too few | **Done** (8 pairs) |

### The honest framing (recommended)

**Title idea:** *"Is counting enough? Comparing audience-bridge measures for a multi-channel YouTube organisation"*

**Claim:** on multilingual YouTube data, a plain count of shared commenters predicts future cross-channel commenting as well as PageRank and a combined confidence-weighted score, and better than embeddings, communities and topic similarity. The combined score's value lies elsewhere:
- **Resistance to one-account manipulation**, where PageRank alone fails.
- **An explanation** for every result.
- **Pairing with a significance test** that shows when a large overlap only reflects channel size.

This framing is supported by the current results, and it is useful to practitioners.

---

## 5. Methodology review

### Fine as it is

| Step | Verdict |
|---|---|
| Official API, public data only, pseudonymisation | Correct and ethical |
| Immutable snapshots, validation, checksums | Very good practice |
| Heterogeneous graph | Correct and well defined |
| Personalized PageRank (α = 0.85) | Standard; it gives direction, and it carries almost all of the score's predictive power |
| Shrinkage n/(n+3) as a gate | Standard; it is why one fake account cannot reach the top |
| Significance test (Curveball, 999 samples, Benjamini–Hochberg) | Strong; the best-justified statistical part |
| Hidden-link and forward tests with bootstrap intervals | Sound designs |
| Removing metapath2vec (2.0 → 2.1) | **Confirmed by the forward test** (+0.212 MRR) |

### Tested changes and their results

| Change | Result | Decision |
|---|---|---|
| Size-corrected confidence (n minus the number expected by chance) | Forward MRR fell from 0.691 to **0.304** | **Rejected.** Real new links mostly go to large channels; size correction answers a different question, which the significance test already covers |
| k = 20 instead of 3 | Forward MRR +0.004 (+0.0003 to +0.008); hidden links +0.010 (+0.007 to +0.013); slightly harder to fake with 1–5 accounts (rank 5.6 vs 4.8); 6 of 16 top picks significant vs 5 | **Passes both pre-set conditions.** Small gain; adopt only with supervisor approval |
| ¾ PPR + ¼ topic | +0.005, interval includes 0 | Not shown |
| PPR only (no topic) | +0.005, interval includes 0 | Not shown. Topic similarity adds no measurable value to prediction |

### Remaining methodological issues

| Issue | Evidence | Suggested action |
|---|---|---|
| **Topic similarity does not help prediction** | Removing it changes nothing measurable; topic alone has MRR 0.27 | Keep it for explanation, but say plainly that it does not improve prediction |
| **Smaller channels are predicted poorly** | Without the two largest channels: score 0.303, count 0.352, popularity 0.367 | Report this. It is the clearest limit of diffusion-based scoring here |
| **Careful fake accounts are not stopped** | 20 stealthy accounts reach 1st place for 7 of 8 pairs | Report as a limit; future work could cap each account's influence |
| **Significance is not a manipulation defence** | Fake pairs of 5 or more accounts pass it | State clearly |
| **Stability over time not measured for 2.1** | Only one Derana snapshot exists | Needs a second snapshot |
| Sparse-data stability for 2.1 | With half the comments, the ranking keeps Spearman 0.83 with the full-data one (PPR 0.91, counting 0.84, Louvain 0.60). With a quarter, 0.72 | Stable enough. PPR alone is the most stable; the topic and confidence parts make 2.1 react to missing comments like counting does (`eval-1ee779e6cae7`) |

---

## 6. How accurate is the methodology right now?

There is no true list of correct bridges, so accuracy is measured indirectly, in three ways.

### 6.1 Forward-in-time test (pre-registered; predicting the future)
Scores are computed from comments before 19 November 2026. The outcome is the **new channels** commenters used afterwards (659 new links).

| Method | First guess correct | Correct in top 3 | MRR | AUC |
|---|---|---|---|---|
| Recently busy channel (added later) | 59.6 % | 89.8 % | **0.746** | 0.949 |
| Biggest channel (popularity) | 59.5 % | 76.0 % | 0.703 | 0.878 |
| Shared-commenter count | 58.0 % | 76.6 % | 0.700 | 0.903 |
| **Bridge score 2.1** | **58.1 %** | **77.1 %** | **0.691** | **0.886** |
| PageRank alone | 58.0 % | 77.5 % | 0.691 | 0.872 |
| Bridge score 2.0 | 19.1 % | 67.8 % | 0.479 | 0.848 |
| Topic similarity | 12.3 % | 18.4 % | 0.273 | 0.659 |

| Pre-registered hypothesis | Result |
|---|---|
| 2.1 beats counting | Not supported |
| 2.1 beats popularity | Not supported |
| 2.1 beats PageRank | Not supported |
| 2.1 beats 2.0 | **Supported** |
| Same, without the two largest channels | Not supported; 2.1 is **worse** than counting and popularity |

### 6.2 Hidden-link test (recovering a hidden real channel)
| Method | First guess correct | MRR |
|---|---|---|
| Shared-commenter count | 54.8 % | 0.695 |
| **Bridge score 2.1** | **52.7 %** | **0.671** |
| Biggest channel | 52.2 % | 0.667 |
| Bridge score 2.0 | 26.6 % | 0.527 |

**The two tests agree.** That makes the conclusion reliable for this data.

### 6.2a Pair-growth test (pre-registered; which channel pairs gain new shared commenters)
| Predictor | Spearman with growth |
|---|---|
| Channel size product | 0.764 |
| Shared commenters | 0.718 |
| **Bridge score 2.1** | **0.689** |
| Channel activity | 0.635 |

- The shared audience adds to activity (ΔR² 0.21, supported).
- Once channel size is included as well, it adds only +0.02 (exploratory).
- The bridge score does not beat counting.
- Run `pair-fd136e7b19cf`.

### 6.3 Statistical reliability
- 11 of 120 channel pairs share significantly more commenters than their size explains.
- The same 11 appear with 3 random seeds, with 5 and with 6 filter rules. **This is very stable.**

### 6.4 Resistance to fake accounts (8 channel pairs, with the filter)
Each pair starts at about 13th place; rank 1 means the attack worked.

| Attack | Average rank | Pairs where the fake reached 1st |
|---|---|---|
| 1 account, many comments | 4.75 | 0 of 8 (PageRank alone: reaches 1st) |
| Simple bots (5, 20 or 100) | 12.9 (stopped) | 0 of 8 |
| 5 stealthy accounts | 2.75 | 3 of 8 |
| 20 stealthy accounts | 1.5 | 7 of 8 |
| 100 stealthy accounts | 2.0 | 5 of 8 |

### 6.5 Filter accuracy on real comments
**Unknown** until the 300-comment workbook is labelled.

### Overall accuracy verdict

| Part | Confidence |
|---|---|
| The code computes exactly what the equations say | **High** (automated tests) |
| Significant bridges reflect real overlap beyond channel size | **High**, for real accounts |
| The ranking predicts where commenters go next | **Moderate**: 58 % first-guess, 77 % top-3, equal to simple baselines |
| The score adds predictive value beyond counting | **No**: shown twice, including a pre-registered test |
| It resists manipulation | **Partly**: strong against one account and simple bots, weak against small careful groups |
| The filter flags the right comments | **Unknown** |

---

## 7. Improvements that could make the method win (stronger paper)

The current forward test asks *"which channel will this commenter go to next?"* Large channels win that task almost automatically, so popularity and counting are hard to beat. Each idea below must be **pre-registered before it is run**, as the forward test was. Otherwise a reviewer can say that things were tried until one worked.

| # | Improvement | Idea | Chance it helps |
|---|---|---|---|
| 1 | **Personalised prediction** (**tested on development data and rejected:** personalised walks match counting, and recent channel activity beats every audience measure) | Start PageRank from each commenter's own channels | Did not help |
| 2 | **Pair-growth task** (**done:** shared audience adds a little beyond size and activity, +0.02; the bridge score does not beat counting) | Predict which channel *pairs* gain the most shared commenters later. This is closer to a manager's question, and counting cannot simply copy today's overlap | Good |
| 3 | **Per-account cap** (**tested and rejected:** it cannot stop many separate accounts. A "sudden bridge" warning also fails, because real pairs jump just as fast on this data) | Limit how much any one account can add | Did not help; careful fake groups stay a stated limit |
| 4 | Test on smaller channels (**done**, forward test S1: the score is worse than counting there) | Evaluate only on links to non-top channels | Did not help |
| 5 | Time weighting (**done:** it helps only through recent channel activity, which is a baseline, not an audience bridge) | Recent comments count more | Not adopted |

**If one of these wins clearly:** a method paper, such as *"A manipulation-resistant, explainable bridge score that beats counting on X."*
**If none wins:** the evaluation-study paper in Section 4, which is still publishable at a lower tier.

---

## 8. Code-level fixes needed for publication

The code is clean:
- no leftover TODOs;
- no hard-coded personal paths;
- fixed seeds everywhere;
- pinned library versions;
- write-once results;
- 964 automated Python tests and 71 dashboard tests.

The gaps are about **proving where each number came from** and **covering what reviewers will ask**.

| # | Problem | Fix | Priority |
|---|---|---|---|
| 1 | About 60 changed files are not committed | Commit and push | Must |
| 2 | `run.json` does not record which code produced a result | **Done:** git commit, uncommitted-changes flag and package versions saved in every new run | Done |
| 3 | Paper numbers are copied by hand into the documents | **Done:** `python -m research.component_3.reproduce` rebuilds every table, with checksums checked | Done |
| 4 | The filter settings (0.90 similarity, 3 accounts, 24 h) are my own defaults | **Done** (`sens-9e475b9c5eaf`): each setting moved up and down; the significant pairs change by at most one | Done |
| 5 | The k and α sensitivity checks exist only as a scratch script | **Done**: the ranking keeps Spearman ≥ 0.986 for α 0.5–0.95 and k 1–20 | Done |
| 6 | Tests do not run on every push | **Done:** `.github/workflows/component3-tests.yml` | Done |
| 7 | No code for the improvements in Section 7 | **Done:** `pair_growth.py` (pre-registered), the recent-activity baseline in `forward_links.py`, and `sensitivity_checks.py`; the per-account cap was tested and rejected | Done |
| 8 | No data release | Release **aggregate tables only**: the CSVs from `reproduce.py` (channel pairs, scores, significance, test results). Commenter-level data, even hashed, is not released, for privacy and the YouTube API terms | Ready to share once the supervisor agrees |
| 9 | The README described the modules but not how to rebuild the results | **Done:** reproduction guide sections 12a and 12b | Done |

---

## 9. Recommended order of work

| Priority | Task | Who |
|---|---|---|
| 1 | Commit and push everything; back up the `data` folder | You |
| 2 | Code fixes 2–6 (provenance, reproduce script, sensitivity sweeps, test workflow) — **done** | Claude |
| 3 | Show this document to the supervisor; agree on the framing and approve 2.1 | You |
| 4 | Pre-register and run the improvements — **done:** pair growth run; personalised walks and the per-account cap tested and rejected | Claude |
| 5 | Label the 300 comments (ideally with a second labeller, for kappa) | You |
| 6 | Systematic literature review | You (Claude can prepare the search strings and the log) |
| 7 | Collect a new snapshot in about 30 days; repeat the forward test unchanged | You collect; Claude runs it |
| 8 | Write the paper: a method paper if Section 7 wins, otherwise an evaluation study | You, with drafting help |
| Later | A second organisation; an external outcome such as real cross-promotions | Supervisor decision |

## 10. What to tell the panel

> "I built a reproducible framework for ranking audience bridges between channels and tested it in four ways: a significance test, a hidden-link test, a pre-registered forward-in-time test, and simulated fake accounts on eight channel pairs. The honest result is that my combined score predicts new cross-channel commenting about as well as a simple count, not better. What it adds is resistance to a single fake account, which defeats PageRank, an explanation for every result, and a significance check that shows when a large overlap only reflects channel size. Removing metapath2vec was confirmed on future data. Careful groups of about 20 fake accounts can still create a fake bridge, and I report that as a limit."

Related documents: [methodology](component3_final_methodology.md) · [trust experiments](../architecture/trust_experiments.md) · [pre-registration](component3_preregistration.md) · [limitations](component3_limitations.md) · [plan](component3-plan.md)
