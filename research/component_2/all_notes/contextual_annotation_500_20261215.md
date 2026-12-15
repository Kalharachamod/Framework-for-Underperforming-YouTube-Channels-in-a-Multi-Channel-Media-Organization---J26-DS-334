# Contextual annotation of 500 entertainment comments

15 December 2026. This is an AI-referenced pilot, with no human accuracy claim.

The earlier 200 contextual labels were retained. The assistant read 300 more training comments in programme groups before seeing their rule labels. Runs of four or more identical characters were shortened for display. The combined 500 cover 189 videos and 14 programmes, with 200 drama, 150 reality and 150 music/chat comments. Context means programme and comment text. It does not include watching the videos. The assistant read the new reference batch before the additional training batch. Prior pilot results were known.

The 100 new reference comments (40 drama, 30 reality, 30 music/chat) are outside the original 2,000. They came from 37 development videos distinct from training and the old audit. IDs and normalized text were checked against the original sample. These videos contributed other comments to prior development. This is neither an unseen-programme test nor independent human validation. The same assistant generated contextual training and reference labels, so shared judgements may favour contextual training. Predictions were generated before scoring against these new labels.

Rule and contextual labels agreed exactly on 175/500 comments. Unspecified targets fell from 231 to 76. That can reflect improved coverage or overinterpretation. For example, one comment praised the story and criticised casting. The rule matched story, acting and character and assigned mixed sentiment to all three. Contextual coding assigned positive story and negative acting/casting. Roles inferred from names remain uncertain.

## Fixed comparison

All variants use the same reference. Fusion combines word and character TF-IDF, frozen E5 and genre. Keep previous cutoffs of -0.3 for linear SVM and 0.5 for logistic regression, with top-one fallback. Micro-F1 below scores target and polarity together. Macro-F1 averages the 23 pair classes present in this reference.

| Method | Training labels | Micro-F1 | Macro-F1 | Exact /100 |
|---|---|---:|---:|---:|
| Direct rules | None | .457 | .274 | 38 |
| Fusion SVM | 200 contextual | .478 | .166 | 37 |
| Fusion SVM | 500 rules | .355 | .115 | 24 |
| Fusion SVM | 500 contextual | .512 | .210 | 42 |
| Fusion logistic regression | 500 rules | .329 | .101 | 27 |
| Fusion logistic regression | 500 contextual | .486 | .178 | 43 |
| Character SVM | 500 rules | .318 | .152 | 25 |
| Character SVM | 500 contextual | .341 | .116 | 30 |
| E5 SVM | 500 rules | .293 | .132 | 23 |
| E5 SVM | 500 contextual | .409 | .175 | 31 |

Fusion SVM with contextual labels scored .670 for targets and .713 for polarity separately. Exact matches versus direct rules were 8 vs 11 in drama, 19 vs 22 in reality and 15 vs 5 in music/chat. The net exact-match advantage was driven by music/chat.

Paired video bootstrap intervals for the fusion SVM contextual 500 micro-F1 difference (95%, 5,000 resamples, seed 17) were [+0.065, +0.254] versus rule-trained 500, [-0.047, +0.123] versus contextual 200 and [-0.063, +0.181] versus direct rules. Shared annotation bias and training variability are outside these intervals. Evidence for a benefit from changing label source is stronger than for increasing the sample size.

The private context_500_v1 folder contains separate labels, scripts and predictions. Use review.py for a blind human review and score_human.py after 100 decisions. Retain original predictions. Reserve entirely new episodes and independent reviewers for publication.
