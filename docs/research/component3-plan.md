# Component 3 Plan: Diffusion-Based Cross-Channel Audience Bridge Scoring

| | |
|---|---|
| Project | J26-DS-334 Growth Intelligence |
| Component | 3: Diffusion-Based Cross-Channel Audience Bridge Scoring |
| Student | IT23200760 |
| Method version | **2.1** (adopted 2026-12-13, awaiting supervisor confirmation); 2.0 kept for comparison |
| Main test data | 18 Derana channels, snapshot `rs-20261210T171708Z` |
| Status | Built and tested: 964 Python tests and 71 dashboard tests pass |

---

## 1. Problem and goal

A media company runs many YouTube channels. For each channel, we want to know: **which of our other channels is the best place to send this audience?**

For every source channel *s*, the component ranks every other channel *d* by an **Audience Bridge Score**. It does this using only public data (videos, comments and pseudonymous commenter IDs), and it explains each ranking.

**Why it is hard:**
- We can only see people who comment, not everyone who watches.
- The data is sparse: many channel pairs share few or no commenters.
- Big channels look connected to everything just because they are big.
- Fake accounts could create a bridge that is not real.

## 2. Answer to the PP1 panel comments

| Panel comment | What was done | Where |
|---|---|---|
| Resilience against artificial manipulation | Manipulation filter + bot-injection experiment (1 to 2,317 fake accounts) | Sections 6.3, 7.4 |
| Justify the statistical measures of bridge scores and channels | Significance test with a null model, hidden-link test with confidence intervals, confidence weighting justified from prior work | Sections 5, 7 |
| Justify your work | Compared against 8 baselines and against the old version 2.0 | Section 7 |
| Poor time management | Timeline with weekly milestones | Section 10 |

---

## 3. Methodology (version 2.1)

```
YouTube Data API v3 (public data)
  → collection → pseudonymisation → Supabase → immutable Parquet snapshot → validation
  → heterogeneous graph (commenter, video, channel, topic)
  → Personalized PageRank (diffusion)         ┐
  → multilingual topic similarity (E5)        ├→ Audience Bridge Score 2.1 → ranking + explanation
  → confidence (evidence × text coverage)     ┘
  → evaluation: baselines, significance, manipulation, hidden links
  → API (FastAPI) → dashboard (React)
```

### 3.1 Data
- **Source:** YouTube Data API v3, public resources only (`channels`, `playlistItems`, `videos`, `commentThreads`, `comments`). No YouTube Studio data.
- **Scope:** the 18 approved Derana channels; up to 50 newest videos per channel; up to 100 comment threads per video with all replies.
- **Privacy:** commenter ID → `anon_` + HMAC-SHA256(secret salt, ID), applied before storage. The pipeline stops if the salt is missing. Only aggregates leave the system.

### 3.2 Storage and processing
- Supabase PostgreSQL (shared team store) → **immutable snapshot** `rs-<UTC time>` in Parquet with SHA-256 checksums → DuckDB for SQL checks.
- **Validation:** required fields, duplicates, missing values, links between tables, and quality warnings. Only a `research_ready` snapshot is analysed.
- Every result is saved under its snapshot and a content-based experiment ID and is never overwritten.

### 3.3 Heterogeneous graph

| Node | Meaning |
|---|---|
| commenter | a pseudonymous public commenter |
| video | a collected video |
| channel | a research channel |
| topic | one of 10 KMeans clusters of video text |

| Edge | Meaning | Weight |
|---|---|---|
| commenter → video (`comments`) | wrote comment(s) on the video | number of comments |
| video → channel (`belongs_to`) | published by the channel | 1 |
| commenter → channel (`participates_in`) | derived; used for features only | number of comments |
| video → topic (`has_topic`) | video text is in that cluster | 1 |

### 3.4 Components of the score
1. **Personalized PageRank (PPR):** how much of a random walk that keeps restarting at *s* ends up at *d*. This is the "diffusion" part and the only directional part.
2. **Topic similarity:** how similar the two channels' video text is (multilingual E5, works for Sinhala, Tamil and English).
3. **Confidence:** how much evidence supports the pair (shared commenters) and how much usable text both channels have.

### 3.5 What changed from version 2.0
- **Version 2.0:** ⅓ PPR + ⅓ metapath2vec + ⅓ topic.
- **Version 2.1:** ½ PPR + ½ topic. metapath2vec and HGT are kept as **comparison methods** only.
- **Reason:** in the hidden-link test, metapath2vec scored worse than random (AUC 0.351) and pulled version 2.0 down (MRR 0.527 vs 0.671).
- **Honest note:** 2.1 was chosen after seeing that result, so it must be confirmed on newly collected data.

---

## 4. Equations

Notation: *s* = source channel, *d* = destination channel, *C(x)* = set of public commenters of channel *x*.

### 4.1 Shared evidence
```math
n(s,d) = |C(s) \cap C(d)|
```
The number of public commenters the two channels share.

### 4.2 Personalized PageRank (diffusion)
```math
\pi_s = (1-\alpha)\, e_s + \alpha\, P^{\top} \pi_s, \qquad \alpha = 0.85
```
```math
\text{PPR}(s \to d) = \pi_s(d)
```
- $e_s$ = restart vector (all mass on *s*); $P$ = transition matrix built from the graph edges, weighted by comment counts.
- Topic edges and derived edges are not walked. Tolerance $10^{-10}$, at most 1,000 iterations.
- Directional: $\text{PPR}(s \to d) \neq \text{PPR}(d \to s)$. Unreachable channels get exactly 0.

### 4.3 Topic similarity
```math
\mathbf{p}_x = \frac{\sum_{v \in V(x)} \mathbf{e}_v}{\left\lVert \sum_{v \in V(x)} \mathbf{e}_v \right\rVert}, \qquad
\text{Topic}(s,d) = \mathbf{p}_s \cdot \mathbf{p}_d
```
- $\mathbf{e}_v$ = 384-dimensional E5 vector of a video's title + first 1,000 description characters (model `intfloat/multilingual-e5-small`, fixed revision).
- Symmetric, raw range [-1, 1].

### 4.4 Per-source normalisation
```math
\text{norm}_x(s,d) = \frac{x(s,d) - \min_{d'} x(s,d')}{\max_{d'} x(s,d') - \min_{d'} x(s,d')}
```
Applied separately for each source, so the two parts are on the same 0–1 scale. If all values are 0 → 0; if all are equal and non-zero → no score (NULL).

### 4.5 Confidence
```math
\text{evidence}(s,d) = \frac{n}{n + k}, \quad k = 3
```
```math
\text{coverage}(s,d) = \min\big(q_s, q_d\big)
```
```math
\text{confidence}(s,d) = \frac{n}{n+3} \cdot \min(q_s, q_d)
```
- $q_x$ = share of channel *x*'s videos with usable text.
- $n/(n+k)$ is the standard shrinkage form (Bell & Koren 2007): 1 shared commenter → 0.25, 3 → 0.5, 30 → 0.91.
- **It acts as a gate:** if $n = 0$, the score is 0. Similar content alone can never create a bridge.

### 4.6 Audience Bridge Score 2.1
```math
\text{Base}(s \to d) = \tfrac{1}{2}\,\text{norm}_{\text{PPR}}(s \to d) + \tfrac{1}{2}\,\text{norm}_{\text{Topic}}(s,d)
```
```math
\boxed{\text{BridgeScore}(s \to d) = \frac{n}{n+3} \cdot \min(q_s, q_d) \cdot \tfrac{1}{2}\big[\text{norm}_{\text{PPR}}(s \to d) + \text{norm}_{\text{Topic}}(s,d)\big]}
```
- **Range:** [0, 1); it can never reach 1.
- **Ranking:** per source, highest score first; ties broken by channel ID so the order is always the same.
- **Missing input:** NULL with a reason, never silently 0.
- **Weights ½ / ½:** equal defaults, not tuned (tuning collapsed the score into counting; see 7.5).

### 4.7 Version 2.0 (comparison only)
```math
\text{BridgeScore}_{2.0} = \frac{n}{n+3} \cdot \min(q_s, q_d) \cdot \tfrac{1}{3}\big[\text{norm}_{\text{PPR}} + \text{norm}_{\text{metapath2vec}} + \text{norm}_{\text{Topic}}\big]
```

### 4.8 Significance test
```math
z(s,d) = \frac{n_{\text{obs}} - \mathbb{E}_0[n]}{\sigma_0[n]}, \qquad
p = \frac{1 + \#\{\,n_0 \ge n_{\text{obs}}\,\}}{1 + 999}
```
- $\mathbb{E}_0$, $\sigma_0$ = mean and spread over 999 random versions of the data in which every commenter keeps their number of channels and every channel keeps its number of commenters (Curveball, Strona et al. 2014).
- p-values are corrected with Benjamini–Hochberg (q-value). Significant when $q \le 0.05$.

### 4.9 Evaluation metrics
```math
\text{MRR} = \frac{1}{|Q|}\sum_{i=1}^{|Q|}\frac{1}{\text{rank}_i}, \qquad
\text{Hit@}K = \frac{1}{|Q|}\sum_i \mathbb{1}[\text{rank}_i \le K], \qquad
\text{NDCG@}K = \frac{1}{|Q|}\sum_i \frac{\mathbb{1}[\text{rank}_i \le K]}{\log_2(\text{rank}_i + 1)}
```
Agreement between two rankings uses Spearman's ρ, Kendall's τ-b and top-k Jaccard, averaged over source channels.

---

## 5. Why each part of the equation is justified

| Part | Why it is there | Evidence |
|---|---|---|
| PPR | Captures indirect paths through shared videos and commenters, and gives direction | Agrees 0.82 with the score; recovers hidden links (MRR 0.664) |
| Topic similarity | Adds content fit, which commenter data alone misses | Agrees only 0.39 with the score (PPR 0.82), so it brings information PPR lacks |
| n/(n+3) | Stops a pair with one or two shared commenters from looking strong | One fake account reaches only 5.5th place, against 1st under PPR alone |
| min(q_s, q_d) | Topic similarity is not trusted when a channel has little usable text | Low coverage lowers confidence instead of giving a false value |
| Per-source normalisation | Puts the parts on one scale, and the ranking is per source anyway | Same scale for all sources |
| No metapath2vec | It made results worse | AUC 0.351 (worse than random); 2.0 MRR 0.527 vs 2.1 0.671 |

---

## 6. How the equation is checked: correctness

### 6.1 Mathematical properties (automated tests)
The test suite checks that the code does what the equation says:
- The score is always in [0, 1), and is 0 when n = 0.
- PPR is directional; topic similarity and confidence are symmetric.
- Normalisation rules: all zeros → 0; constant non-zero → NULL.
- Ranking is deterministic, and ties are broken by ID.
- Version 2.0 is still reproduced exactly with `--method-2-0`.
- An embedding with weight 0 is rejected, so a component cannot be counted by mistake.
- **Result:** 964 of 964 Python tests pass.

### 6.2 Reproducibility
- Fixed seeds (42), a pinned E5 model revision and pinned package versions.
- The evaluation's stored top-k scores equal the scoring run exactly (max difference 0).

### 6.3 Data integrity
- Checksums are verified before every analysis.
- The graph fingerprint is checked by every downstream stage.
- Results are write-once, so a new run cannot overwrite an old result.

---

## 7. How the equation is evaluated: does it give good answers?

There are no human labels saying which bridges are "true", so several independent tests are used. Each answers a different question.

### 7.1 Hidden-link prediction (the main test with a known answer)
- **How:** for 20 % of commenters active on 2+ channels, hide one channel they use. Recompute everything without that link. Rank the channels they are not known to use; the hidden one is the correct answer. Five folds; tune on 2, report on 3; 95 % bootstrap intervals.
- **Result (1,219 hidden links on the reporting folds):**

| Method | MRR | Hit@1 | AUC |
|---|---|---|---|
| Shared-commenter count | 0.695 | 54.8 % | 0.910 |
| Bridge score, tuned | 0.693 | 54.6 % | 0.909 |
| **Bridge score 2.1** | **0.671** | **52.7 %** | **0.890** |
| Channel size (popularity) | 0.667 | 52.2 % | 0.891 |
| PPR | 0.664 | 52.3 % | 0.882 |
| Jaccard | 0.643 | 47.3 % | 0.895 |
| Bridge score 2.0 | 0.527 | 26.6 % | 0.868 |
| Topic similarity | 0.296 | 13.4 % | 0.682 |
| Louvain | 0.282 | 9.8 % | 0.662 |
| metapath2vec | 0.215 | 10.8 % | 0.351 |

- **What it shows:** 2.1 is clearly better than 2.0 (+0.143, CI 0.124 to 0.161), Jaccard, topic, Louvain and metapath2vec. It is **not** better than PPR or channel size, and is slightly below simple counting.
- **Limit:** this test rewards big channels (channel size alone scores 0.667), so it is read together with 7.2.

### 7.2 Significance test (are bridges real or just size?)
- **Result:** 11 of 120 pairs are significant. The same 11 appear with seeds 42, 7 and 99, and after the manipulation filter.
- **Key example:** Ada Derana – TV Derana share the most commenters (751), but 941 are expected from their size alone (z = −8.8). Simple counting would call this the strongest bridge; the test shows it is not.
- **Cost of 2.1:** its top bridge is significant for 5 of 16 channels (2.0: 9 of 16). Ada Derana is the top pick for 11 channels (2.0: 8). So **every top bridge is shown together with its significance result.**

### 7.3 Agreement with baselines
Spearman agreement between 2.1 and each method, averaged over source channels:

| Method | Agreement |
|---|---|
| Shared commenters | 0.977 (0.91 on pairs with evidence) |
| PPR | 0.82 |
| Topic similarity | 0.39 |
| Louvain | 0.34 |
| metapath2vec | 0.05 |
| HGT | 0.03 |
| node2vec | −0.25 |

The top pick matches simple counting for 13 of 16 channels and PPR for 15 of 16. **Expected panel question: "Is it just counting?"** Answer: the top picks are similar, but one fake account puts a fake bridge first under PPR but only fifth or sixth under the score, and every bridge carries a significance test that corrects for channel size.

### 7.4 Resilience against manipulation (bot injection)
Fake accounts link two channels that share no real commenter. Starting rank: 14th of 17. Rank 1 = attack fully worked.

| Attack | Accounts | 2.1, no filter | 2.1, with filter | PPR alone |
|---|---|---|---|---|
| single account | 1 | 5.5 | 5.5 | 1 |
| naive (template text, seconds apart) | 5 / 20 / 100 / 2,317 | 4.5 / 3.5 / 4 / 4.5 | **14 (stopped)** | — |
| stealthy (real-looking text, spread over 30 days) | 5 / 20 / 100 / 2,317 | 3 / 1 / 1 / 4 | 3 / 1 / 1.5 / **14 (stopped)** | 1 / 1 / 1 / 5 |

- The filter stops **every** naive attack.
- Of the stealthy attacks, the filter stops only the largest (2,317 accounts). 20 stealthy accounts still reach 1st place. This is reported as a limitation.
- The `same_videos` rule removes 92 % of 100 stealthy accounts, but the 8 or 9 left are still enough for 1st or 2nd place. It catches only 3–6 % when the 100 accounts spread over 20 videos per channel instead of 5.
- The significance test does not catch fake bridges either: with the filter on, 5, 20 and 100 stealthy accounts all give a significant pair (q about 0.01). Only the single account does not.
- Other pairs barely move (rank correlation ≥ 0.97).

### 7.5 Sensitivity and ablation
- Each part is removed in turn, and the weights are changed, to see whether the top pick survives.
- **Ablation:** removing metapath2vec raised hidden-link MRR from 0.527 to 0.671, which led to 2.1.
- **Tuning:** the best tuned setting (topic weight 1, k = 100) is close to simple counting, so the untuned ½ / ½, k = 3 defaults are kept.
- **Sensitivity** (`sens-9e475b9c5eaf`):
  - The ranking keeps Spearman ≥ 0.986 with the default for α 0.5–0.95 and k 1–20.
  - Moving any filter threshold down or up changes the significant pairs by at most one.

### 7.6 Stability, sparse data and speed
- **Temporal stability:** rankings compared between comparable snapshots (same channels, collection depth ratio ≥ 0.8).
- **Sparse data:** comments randomly removed with fixed seeds; ranking compared with the full-data ranking.
- **Speed and memory:** wall-clock time and memory per method.
- October results (version 2.0, `rs-20261010T081534Z`): stability 0.946; Spearman 0.814 at 50 % of comments, more stable than both baselines.
- **Sparse data, version 2.1** (`eval-1ee779e6cae7`, December snapshot, 3 seeds per level). Spearman with the full-data ranking:

  | Comments kept | Bridge 2.1 | PPR | Counting | Louvain |
  |---|---|---|---|---|
  | 75 % | 0.941 | 0.950 | 0.948 | 0.77 |
  | 50 % | 0.830 | 0.906 | 0.844 | 0.60 |
  | 25 % | 0.723 | 0.845 | 0.744 | 0.47 |

  2.1 is about as stable as counting, less stable than PPR alone, and far more stable than Louvain. node2vec and metapath2vec were left out of this run because they are not part of 2.1 and take hours per simulation. **Temporal stability for 2.1 still needs a second comparable snapshot** (Section 10).

### 7.7 Forward-in-time test (pre-registered)
- **Design:** scores are built from comments before 2026-11-19. They predict which new channel each commenter uses afterwards (659 new links). The plan was written before the run: [component3_preregistration.md](component3_preregistration.md).
- **Result:** 2.1 has MRR 0.691, first guess 58 %, top 3 77 %. That is equal to counting (0.700) and popularity (0.703), and not better. Without the two largest channels it is worse than both. 2.0 → 2.1 is confirmed (+0.212).
- **Variants** (results in `var-41ca0bd02811`):
  - **k = 20 passes both conditions:** forward +0.004, hidden links +0.010, and it is slightly harder to fake. Adopting it needs supervisor approval.
  - The size-corrected variant is rejected (MRR 0.304).
  - Topic weight changes nothing measurable.
- **Exploratory (not confirmatory):**
  - Recent channel activity predicts the next channel better than any audience measure.
  - Pair growth, by contrast, depends strongly on the shared audience (R² 0.43 → 0.71).
  - Pair growth was then pre-registered and run (`pair-fd136e7b19cf`). The shared audience adds to activity (H1 supported, ΔR² 0.21), but after channel size it adds only +0.02. The bridge score does not beat counting (H3 and H4 not supported).

---

## 8. Other features

### 8.1 Manipulation filter (optional preprocessing)

| Rule | Flags |
|---|---|
| `link_spam` | links outside YouTube, WhatsApp / Telegram contacts |
| `repeated_text` | the same account repeating the same text |
| `burst` | 3+ comments by one account, each within 10 s |
| `coordinated_text` | near-identical text from 3+ accounts within 24 h |
| `synchronised` | 3+ accounts commenting within 60 s of each other across 2+ channels |
| `same_videos` | 3+ accounts commenting on nearly the same set of videos across 2+ channels, at any time |

It removes 2.27 % of comments on the Derana snapshot. Unicode handling keeps Sinhala and Tamil vowel signs. A flag is a pattern, not proof of a bot.

### 8.2 Explainability
Every pair shows its parts (PPR, topic, confidence), the number of shared commenters, plain-language reasons, and whether its top pick is sensitive to each part. A pair with no shared commenters shows "No bridge evidence" instead of a rank.

### 8.3 Comparison methods
metapath2vec, HGT, node2vec, Louvain, Jaccard, shared count, channel size, PPR alone, and the first-draft hybrid formula (MRR 0.663; one fake account puts a fake bridge first).

### 8.4 API (FastAPI, `/api/v1/component-3`)
- Status, channels and channel pairs
- Bridge rankings per source, single pair details, all pairs, compare
- Evaluation runs and tables
- Dashboard summaries, graph summary, topics, neural models
- `/trust` for significance, manipulation, bot-injection and hidden-link results

### 8.5 Dashboard (React)

| Page | Shows |
|---|---|
| Dashboard / Overview | Key numbers, top bridges, channel performance |
| Bridges | Ranked destinations per source, with parts |
| Channels | One channel's pairs and details |
| Evaluation | Agreement, stability, sparse data, speed |
| **Trust & Robustness** | Significance, filter, bot injection, hidden links (2.1 and 2.0) |
| Explainability | Why a pair ranks where it does |
| Pipeline | The steps of the method |
| Graph / Neural / Topics | Graph, embedding and topic views |
| Experiments / Status | Stored runs and system status |
| Analyze | Start a new analysis |
| Live | Nightly results |

### 8.6 Nightly live results (extension)
A GitHub Actions job runs at 00:00 Sri Lanka time. It collects new public data for the 18 channels, scores a rolling 90-day window and publishes aggregates only. First run: 0 failures, 14,323 new comments, 622 of 10,000 quota units, about 19 minutes. After merging to `main`, the job uses version 2.1. Live results are monitoring, not thesis results.

---

## 9. Limitations

- Only public commenters are visible, not all viewers.
- One organisation (18 Derana channels).
- Sparse evidence: many pairs share no commenters.
- No human labels; hidden links are the closest substitute.
- Version 2.1 was chosen after seeing the results, so it needs confirmation on new data.
- 2.1 favours big channels more than 2.0 (top bridge significant for 5 of 16 vs 9 of 16).
- Small stealthy attacks are not stopped by the filter, and large ones can avoid it by using many different videos.
- Weights and filter thresholds are documented defaults, not tuned.
- HGT channel embeddings collapse (negative result).
- The October thesis snapshot results are still version 2.0.

## 10. Timeline (answer to "poor time management")

Fill in real dates from the module calendar.

| Week | Task | Output | Done when |
|---|---|---|---|
| 1 | Show 2.1 to the supervisor, including its cost (5/16 vs 9/16 significant); get a decision on the 30-day data rule | Supervisor decision recorded | Written approval |
| 1 | Back up the `data` folder (not on GitHub) | Backup copy | Copy verified |
| 1–2 | Label the 300 comments in `comments_to_label.xlsx`, then run `filter_labels score` | Filter precision with a 95 % interval | All rows labelled |
| 2 | Collect a new snapshot | New `rs-…` snapshot, `research_ready` | Validation passes |
| 2–3 | Re-run scoring, evaluation, significance, hidden links and bot injection on the new snapshot | Experiment IDs | All results stored |
| 3 | Compare 2.1 vs 2.0 on new data | Table for thesis | Confirms or rejects 2.1 |
| 4 | Update thesis methodology and results chapters from this plan and `component3_equations.docx` | Thesis chapters | Supervisor review |
| 4 | Merge `component-3` to `main` (only after approval) | Live job on 2.1 | Nightly run succeeds |
| 5 | Prepare viva: slides, demo, expected questions | Slides + demo script | Practice run done |

Weekly check: compare progress against this table every Monday and move any late task forward with a new date.

## 11. Still open

| Item | Blocked by |
|---|---|
| Supervisor confirmation of 2.1 | Supervisor meeting |
| 30-day data retention and purge | Supervisor decision on the rule |
| Check against real past cross-promotions | Records from Derana |
| Repeat on newly collected data | New snapshot (Week 2) |
| Filter accuracy on real comments | Hand labels (workbook is ready) |

## 12. References to project files
All paths start from the project folder `J26-DS-334-Growth-Intelligence/`.

| What | Where to find it | Open it when |
|---|---|---|
| Full methodology (sections 4.1–4.17) | [docs/research/component3_final_methodology.md](component3_final_methodology.md) | Writing the thesis methodology chapter |
| Trust experiments: full tables, commands, limits | [docs/architecture/trust_experiments.md](../architecture/trust_experiments.md) | Answering manipulation or statistics questions |
| Equations as editable Word equations | [docs/research/component3_equations.docx](component3_equations.docx) | Copying equations into the report or slides |
| Limitations | [docs/research/component3_limitations.md](component3_limitations.md) | Writing the limitations section |
| Expected viva questions and answers | [docs/research/component3_viva_questions.md](component3_viva_questions.md) | Preparing for the viva |
| Method change record (2.0 → 2.1) | [docs/research/component3_methodology_freeze.md](component3_methodology_freeze.md) | Showing the supervisor what changed and why |
| Score code | [research/component_3/model/audience_bridge.py](../../research/component_3/model/audience_bridge.py) | Showing where the equation is implemented |
| Equation tests | [tests/component_3/test_audience_bridge.py](../../tests/component_3/test_audience_bridge.py) | Showing how correctness is checked |
| Dashboard Trust page | `http://localhost:5173/trust` (after starting the backend and frontend) | Live demo |
