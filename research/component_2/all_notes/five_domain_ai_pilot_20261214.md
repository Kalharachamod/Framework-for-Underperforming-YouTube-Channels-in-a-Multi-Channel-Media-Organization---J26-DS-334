# Five-domain AI pilot | 14 December 2026

This exploratory comparison measures agreement with a single assistant's labels. It cannot establish human annotation quality, real-world accuracy or a domain effect. No manual entertainment responses were used. The primary task has eight labels. Channel actionability, secondary signals and separate spam status were outside this pilot.

## Design

Each category contributes 400 training rows and 100 evaluation rows from separate videos. Historical experiment 4E training videos, the mixed batch and manual entertainment batch videos were excluded, along with calibration videos and known 4G video groups. No shared video or comment IDs with the manual entertainment batch. Normalized text duplicates were filtered. Related episodes, authors and paraphrases may overlap. No external organization evaluation.

| Category | Videos | Source | Explicit request references per 100 |
|---|---:|---|---:|
| Education | 73 | Ada Derana Education, title-filtered | 20 |
| Music and interviews | 33 | Ma Nowana Mama, Sparsha, City of Music | 10 |
| Drama | 34 | TV Derana and ITN Sri Lanka | 0 |
| News | 48 | Ada Derana | 0 |
| Reality | 45 | Dream Star, Little Star, Derana 60 Plus | 0 |

The upload windows differ. Music spans 2021–2025, education and reality 2025–2026, and drama and news 2026. Reality uses the historical development pool. Other groups use up to 100 recent public top-level comments per video. Selected at most 25 comments per video and one per known account per video. Quotas and source selection prevent population prevalence estimates.

## Labels and scoring

The assistant assigned evaluation labels from comment text before seeing model predictions. Display normalized repeated characters and some long excerpts were truncated. An E5 and character TF-IDF logistic teacher trained on 1,500 historical AI labels generated 2,000 provisional training labels. The assistant made targeted training revisions after examining candidate requests and other cases. This process was not blind to the evaluation examples. All labels remain AI-only. Frozen multilingual E5 embeddings use the query prefix and a 128-token limit. Student models use balanced logistic regression. TF-IDF combines word and character n-grams. The combined model concatenates both with E5.

| Model | Accuracy | Eight-class macro-F1 | Request recall | Request F1 |
|---|---:|---:|---:|---:|
| Always ordinary reaction | 48.6% | 0.0818 | 0/30 | 0 |
| TF-IDF before training revisions | 65.0% | 0.2985 | 2/30 | 0.1250 |
| TF-IDF after revisions | 69.2% | 0.4556 | 18/30 | 0.7347 |
| E5 after revisions | 66.0% | 0.4041 | 20/30 | 0.6557 |
| Combined after revisions | 68.0% | 0.4650 | 19/30 | 0.7308 |

Combined model found 14 of 20 education requests and 5 of 10 music requests. It missed all 12 programme-change preferences and all 9 unclear references. Spam/irrelevant had only two evaluation cases. Check uncertainty and distinguish requests for new material from preferences about existing programmes. Obtain blind human labels on fresh videos before using these results as evidence. Keep the human entertainment study separate.

Private files under feasibility_experiment/outputs/ai_five_domain_2500_v1 include sample.py, encode.py, teacher.py, measure.py, labels_PRIVATE.json, scores.json and integrity.json. Each class entry in scores.json stores precision, recall, F1 and support. Matrix order follows the class keys. Use a clean private copy of the inputs for reruns. Do not expose raw comments.
