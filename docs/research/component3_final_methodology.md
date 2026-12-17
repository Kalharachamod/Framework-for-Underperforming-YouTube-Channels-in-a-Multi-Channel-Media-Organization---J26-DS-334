# Component 3: Final Methodology

This document describes the methodology in academic order. Implementation details are in `docs/architecture/*.md`, and the audit trail is in [component3_methodology_freeze.md](component3_methodology_freeze.md). The current method is **version 2.1**. Version 2.0, which also used metapath2vec inside the score, is kept as a comparison; results dated before 2026-12-13 used it.

## 4.1 Data Source

The data source is the **YouTube Data API v3** (official API, public resources only). The following endpoints are used:
- `channels.list`
- `playlistItems.list`
- `videos.list`
- `commentThreads.list`
- `comments.list`

No private YouTube Studio analytics are used.

## 4.2 Data Collection

| Entity | Collected | Limits used for the research runs |
|---|---|---|
| Channels | metadata and public statistics for the 18 approved Derana channels | — |
| Videos | newest uploads per channel: title, description, publication time, public statistics | up to 50 per channel |
| Comments | public top-level comments and replies | up to 100 threads per video, all replies |
| Commenter identifiers | the public author channel ID, **pseudonymised at parse time** (see 4.4) | — |

Collection is quota-bounded and retried on transient errors. Failures are recorded per item, never silently dropped.

## 4.3 Data Storage

| Layer | Technology | Role |
|---|---|---|
| Shared research database | Supabase PostgreSQL | Team-wide store of collected rows (`shared/database/`) |
| Research snapshots | Parquet + manifest with SHA-256 checksums | Immutable `rs-<UTC time>` copies; each analysis reads exactly one snapshot |
| Analytical engine | DuckDB | SQL validation and preparation over the Parquet files; read-only workspace views |

## 4.4 Data Processing

- **Pseudonymisation:** commenter ID → `anon_` + HMAC-SHA256(secret salt, ID). This is applied before storage. The pipeline fails closed without the salt.
- **Snapshot management:** snapshots are immutable and checksum-verified before every analysis. Results are stored per snapshot and experiment ID, and are write-once.
- **Validation (STEP 12):**
  - required fields
  - duplicates
  - missing values
  - referential integrity (video → channel, comment → video / channel, reply → parent)
  - data-quality warnings (for example, more likes than views, or comments dated before their video)

  A snapshot must be `research_ready` to be analysed.
- **Feature extraction (STEP 14):** described in 4.6, computed **as of** a reference time, so no later data leaks in.

## 4.5 Heterogeneous Graph

| Node type | Meaning |
|---|---|
| `commenter` | a pseudonymous public commenter account |
| `video` | a collected video |
| `channel` | a research channel |
| `topic` | a KMeans cluster of video text embeddings (10 clusters; present only when a topic run is attached) |

| Edge | Direction | Meaning | Weight |
|---|---|---|---|
| `comments` | commenter → video | the commenter wrote public comment(s) on the video | number of comments |
| `belongs_to` | video → channel | the video was published by the channel | structural (1) |
| `participates_in` | commenter → channel | **derived**: the commenter commented on at least one of the channel's videos | number of comments |
| `has_topic` | video → topic | the video's text falls in the topic cluster | 1.0 (hard assignment) |

The graph has no self-loops or duplicate edges, and it carries a fingerprint that every downstream stage checks.

## 4.6 Graph Feature Engineering

These are descriptive features, computed as of the snapshot time:

| Table | Main features |
|---|---|
| `channel_pair_features` | `shared_commenter_count`, unique commenters per channel, `union_commenter_count`, `jaccard_similarity`, `directional_overlap_a_to_b` / `b_to_a`, `overlap_ratio` |
| `commenter_channel_features` | `video_count`, `comment_count`, `reply_count`, first / last interaction, `active_span_days`, `interaction_weight` = ln(1 + comments) |
| `graph_edge_features` | comment / reply / video counts, time span, `interaction_weight`, `channel_share` |
| `graph_node_features` | per-node counts, observed public statistics (views, likes, subscribers as published), activity and recency measures, `collection_coverage`, `interaction_support_count` |

## 4.7 metapath2vec (comparison representation)

- **Role:** learns type-aware node embeddings. The **channel–channel cosine** is compared with the score. It was a component of method 2.0 and is not part of method 2.1.
- **Metapaths** (C = commenter, V = video, Ch = channel, T = topic):
  - `CVC` (co-commenting)
  - `CVChVC`
  - `ChVCVCh` (channel–audience–channel)
  - `VChV`
  - `VTV` (topic)
- **Configuration:**
  - dimension 64
  - 10 walks per node, walk length 40, uniform transitions
  - skip-gram window 5, 5 negative samples, 5 epochs
  - seed 42, 1 worker (deterministic)
- The derived `participates_in` edges are never walked.

## 4.8 HGT (alternative representation)

- **Role:** an alternative, attention-based heterogeneous GNN. Its channel cosine is compared with the score. **It is not part of method 2.1.**
- **Configuration:** hidden 64, 2 layers, 2 heads, dropout 0.2; Adam (lr 0.005, weight decay 1e-4); 50 epochs; 5 negatives per positive; seed 42.
- **Training objective:** link prediction on `commenter → video`.
- **Temporal split:** the newest 20 % of edges are held out, keeping warm nodes only. A random fallback is used if there are fewer than 20 validation edges. Node features are fitted on the training graph only.

## 4.9 Personalized PageRank (directional diffusion)

- **Restart and settings:** a random walk with restart to the **source** channel; damping α = 0.85, tolerance 1e-10, at most 1000 iterations.
- **Edges:** relation-aware edges in both directions, with weight-proportional transitions. Topic edges and derived `participates_in` edges are excluded by default.
- **Score:** `diffusion_score(s → d)` is the stationary probability mass on destination channel `d`.
- **Direction:** the score is directional because the walk restarts at `s`, so PPR(s → d) ≠ PPR(d → s).
- **Output rules:** self pairs are excluded. Unreachable destinations score exactly 0 (`reachable = false`).

## 4.10 Topic Similarity

- **Text:** each video's title plus the first 1000 description characters.
- **Encoder:** `intfloat/multilingual-e5-small`, pinned at revision `614241f6…`, which produces 384-dimensional vectors and covers Sinhala, Tamil and English. Text with fewer than 3 letters is marked `insufficient_text`.
- **Channel profile:** the L2-normalised mean of its usable video vectors.
- **Similarity:** the cosine of two profiles. It is **symmetric**, with a raw range of [-1, 1]. It is NULL when a channel has no profile.
- **Coverage:** `coverage_ratio` is the share of a channel's videos with usable text.

## 4.11 Confidence Weighting

```
evidence_confidence       = n / (n + k)        n = shared public commenters of the pair, k = 3
topic_coverage_confidence = min(coverage(source), coverage(destination))
confidence                = evidence_confidence × topic_coverage_confidence          ∈ [0, 1)
```

- **Confidence is a gate:** with n = 0, confidence is 0, so the score is 0. Content similarity alone can never create a bridge.
- **Prior work:** the form `n/(n+k)` is the established shrinkage family (Bell & Koren 2007).
- **What is not in the confidence:** interaction counts, video coverage and temporal support are reported as **explanation evidence only**.

## 4.12 Audience Bridge Score

**Exact implemented formula (method 2.1):**

```
norm_x(s, d) = (x(s, d) − min_d' x(s, d')) / (max_d' x(s, d') − min_d' x(s, d'))      per source s

base_score(s → d) = ½ · norm_diffusion(s → d) + ½ · norm_topic_similarity(s, d)

AudienceBridgeScore(s → d) = base_score(s → d) × confidence(s, d)
```

| Variable | Meaning |
|---|---|
| ½, ½ | equal weights of the two parts (`w_d = w_t = 0.5`, `w_e = 0` in the code); provisional defaults, not tuned |
| `norm_*` | per-source min-max normalisation. All-zero columns → 0. A constant non-zero column → NULL (no ordering information) |
| `confidence` | see 4.11 |
| ranking | per source, by descending score; ties broken by destination ID, so the order is deterministic |

**Version note.** Method 2.0 had a third part, `norm_embedding_similarity` (metapath2vec), with weights of 1/3 each. An ablation on `rs-20261210T171708Z` showed better hidden-link recovery without it ([trust_experiments.md](../architecture/trust_experiments.md)), so method 2.1 leaves it out. The choice was made after seeing that result and needs confirming on new data. `--method-2-0` reproduces the earlier version.

**Properties:**
- **Range:** the score lies in [0, 1) and can never reach 1.
- **Missing input:** a pair with a missing component gets a NULL score with a `score_status`. It is never silently scored 0.
- **Direction:** only diffusion and per-source normalisation are directional. Topic similarity and confidence are symmetric.

## 4.13 Baselines

| Baseline | Definition | Why it is used |
|---|---|---|
| **Louvain** | Communities on the Jaccard shared-commenter channel projection (resolution 1.0, seed 42). Score = 1 if the destination is in the source's community, else 0 | The established "overlap community" view: are bridges just communities? |
| **node2vec** | Type-agnostic random-walk embeddings (p = q = 1, dimension 64, weighted, seed 42); channel cosine | The established homogeneous-embedding view. It isolates the value of type-aware metapaths and of the full score |
| **Shared commenters** (simple overlap) | Rank destinations by the number of public commenters the pair shares (equivalent, per source, to the directional overlap share) | The simplest possible answer. It tests whether the full score adds anything beyond counting (added in evaluation version 1.2) |

## 4.14 Evaluation

There are no ground-truth relevance labels, so the evaluation measures **consistency, not correctness**:

1. **Method agreement:** per-source Spearman, Kendall τ-b and top-k Jaccard (k = 1, 3, 5) between the score and each baseline and component.
2. **Top-k comparison** of destinations.
3. **Temporal stability:** rank stability between comparable snapshots, meaning the same channel set and a collection-depth ratio ≥ 0.8.
4. **Sparse-data robustness:** seeded comment subsampling; ranking compared with the full-data ranking.
5. **Computational performance:** wall-clock time and Python heap peak for each method.
6. **Sensitivity (STEP 22):** whether the top-1 destination survives component removal and changes to the weights.

7. **Hidden-link prediction:** see 4.17. This is the only test with a known correct answer.

Relevance metrics against human labels (precision@k, NDCG, MRR) are implemented, but they are computed only when a labels file is supplied. None exists. The same metrics are computed on hidden links (4.17), where the answer comes from the data itself.

## 4.15 Statistical Significance of a Bridge

- **Question:** is a pair's shared audience larger than the two channels' sizes alone would produce?
- **Statistic:** the number of commenters the pair shares.
- **Null model:** random commenter–channel participation that keeps every commenter's number of channels and every channel's number of commenters (Curveball sampling, Strona et al. 2014), 999 samples, seed 42.
- **Outputs per pair:** expected count, z-score, one-sided Monte Carlo p-value and Benjamini–Hochberg q-value. A pair is significant when q ≤ 0.05.
- **Justification:** 999 samples allow p-values down to 0.001; the correction controls false discoveries over 120 pair tests.
- **Role:** annotates each bridge; it does not change the score. On `rs-20261210T171708Z`, 11 of 120 pairs are significant, and the pair with the most shared commenters is not (751 observed, 941 expected).

## 4.16 Resilience Against Artificial Manipulation

**Manipulation filter (opt-in preprocessing).** Six documented, untuned rules flag `link_spam`, `repeated_text`, `burst`, `coordinated_text` (character n-gram cosine ≥ 0.90 from 3+ accounts within 24 h), `synchronised` accounts and `same_videos` (3+ accounts whose sets of commented videos across 2+ channels are nearly the same, TF-IDF cosine ≥ 0.90). A flag is a pattern match, not proof of a bot. On `rs-20261210T171708Z` it removes 2.27 % of comments.

**Bot injection.** Fake accounts are added to a temporary copy of the data, linking a target pair that shares no real commenter:

| Attack | Accounts |
|---|---|
| `single_account` | 1 account, 250 comments per channel |
| `naive` | 5, 20, 100 or 5 % of commenters; template text, seconds apart |
| `stealthy` | the same numbers; text built from real comments, random times over 30 days |

Each attack is scored with and without the filter. Reported: the target's rank and score, and the rank correlation of all other pairs.

**Main results (method 2.1):** the filter stops every naive attack; of the stealthy ones it stops only the largest (2,317 accounts), and 20 stealthy accounts still reach 1st place. Accounts that spread over more videos avoid the `same_videos` rule. One account reaches only 5.5th place, against 1st under PPR alone, because of the confidence factor n/(n + 3).

## 4.17 Hidden-Link Prediction

- Commenters active on 2+ channels are split into five folds; in each fold one random channel per commenter is hidden, and every comment-based input is recomputed without it.
- The unknown channels are ranked from the commenter's remaining channels; the hidden one is the correct answer.
- **Metrics:** MRR, Precision@K, Hit@K, NDCG@K, AUC-ROC; ties get the expected position.
- **Protocol:** `k` and the weights are tuned on two folds and reported on three; differences carry a 95 % paired bootstrap interval. Popularity (channel size) is included as a baseline.
- **Result on `rs-20261210T171708Z`:** method 2.1 MRR 0.671, method 2.0 0.527 (difference +0.143, CI 0.124 to 0.161). Method 2.1 is not distinguishable from PPR (0.664) or channel size (0.667) and is slightly below the shared-commenter count (0.695).

Full tables, limits and commands: [trust_experiments.md](../architecture/trust_experiments.md).

## 4.18 Forward-in-Time Test (pre-registered)

- **Plan fixed before the run:** [component3_preregistration.md](component3_preregistration.md).
- **Split:** scores are computed from comments before the cut-off T. T is the first UTC midnight on or after the 70 % point of comment times, 2026-11-19. Topic profiles and clusters use only videos published before T.
- **Outcome:** each new channel a commenter uses from T on (659 links). The other channels the commenter is not known to use are ranked by the mean score from their earlier channels.
- **Metrics:** as in 4.17, with a paired bootstrap over queries. The analysis is repeated without the two largest channels as candidates (S1).
- **Baselines:** counting, popularity and PPR. Recent activity, comments weighted by exp(−age / 14 days), was added after the first results and is reported, not tested.
- **Result:**
  - 2.1 has MRR 0.691, equal to counting (0.700) and popularity (0.703), and not better. Without the two largest channels it is worse than both.
  - 2.0 → 2.1 is confirmed: +0.212.
  - Recent activity is best (0.746).
  - Of the candidate variants, only k = 20 passes both the forward and hidden-link conditions (+0.004 and +0.010). It is not adopted without supervisor approval.

## 4.19 Pair-Growth Test (pre-registered)

- **Plan fixed before the run:** [component3_preregistration_pair_growth.md](component3_preregistration_pair_growth.md).
- **Unit:** an unordered channel pair.
- **Outcome:** commenters who were not shared by the two channels before T but are by the end of the snapshot.
- **Predictors:** all computed before T.
- **Metrics:**
  - Spearman correlation, the primary metric.
  - NDCG@10.
  - The variance a predictor adds (ΔR²) to a least-squares model of log(1 + growth) on log(activity).
  - Bootstrap over pairs.
- **Result (120 pairs, 45 growing):**
  - The shared audience adds to activity (ΔR² 0.21, supported).
  - In an exploratory check it adds only +0.02 once channel size is included.
  - The bridge score does not beat counting (Spearman 0.689 against 0.718).
  - Channel size ranks pair growth best (0.764).

**Reading of 4.17–4.19 together:**
- New co-commenting follows channel size and recent activity.
- The shared audience adds a small, real signal.
- The bridge score's contribution is not predictive accuracy. It lies in:
  - direction and explanation;
  - resistance to a single fake account (4.16);
  - the significance test (4.15), which separates real bridges from size effects.
