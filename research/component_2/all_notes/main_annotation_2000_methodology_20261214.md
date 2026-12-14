# Component 2 | Main annotation protocol | 14 December 2026

Can we identify and group actionable programme requests in Sinhala, Romanized Sinhala and mixed YouTube comments on unseen videos, while separating discussion, third-party requests and spam?

## Prepared sample

Guide c2.intent-guide.20261214.v2.0 follows 40 separate calibration examples. See feasibility_experiment/outputs/main_2000_v1 for private preparation code, snapshots, exclusions, seed, hashes, batch and split manifest. Use annotation_portal/start_main_2000.command with the same annotator ID for each session. Keep private outputs outside Git.

The upload search window was 20 November through 13 December 2026 in Sri Lanka. Candidates required at least 15 reported comments, with category and sports keyword screening. The retrieval frame covers up to 100 recent public top-level comments per queried video. Channel and YouTube category approximate domain. Ada Derana and Hiru News represent news, TV Derana and Hiru TV entertainment. Each contributes 50 videos with ten comments per video. Each of 20 shuffled work sets has 25 comments per channel. Historical exclusions and normalized exact-text deduplication reduce repeated exposure. These choices favour active videos and distinct wording. Counts cannot estimate population demand or manipulation rates. Latin characters alone cannot identify Singlish.

## Proposed study

1. Record eight-way primary intent, channel actionability and spam separately. For YES capture the requested action, target if identifiable and polarity in the requested-action field. Preserve explicit negative requests. Flag ambiguity. Avoid model suggestions during annotation.
2. Have a second reviewer independently label the 200 preselected IDs blind to initial answers. Report raw agreement, Cohen's kappa and confusion counts separately per field before adjudication. A delayed blind repeat by the same reviewer measures intra-annotator consistency only.
3. Respect split_PRIVATE.json throughout. Train on 1,280 comments and tune on 320. Keep 400 for final testing, grouped by video within channel and date strata. Freeze labels and workflow before final evaluation. Report class support, macro-F1 and actionable precision and recall by script, with uncertainty resampled by video. Check manually identified Singlish separately. This evaluates unseen videos within sampled channels.
4. Compare word and character TF-IDF logistic regression with multilingual E5 logistic regression. Test title context as a separate ablation. Compare grouping by normalized phrase versus E5 similarity for non-spam actionable requests. Keep opposing requests apart. Evaluate top groups against independent human groupings and show supporting examples and rare requests. Test repeated-comment injection separately on private copies.
5. Measure utility with editors through time and correctness of identifying recurring requests compared with manual review. Report limitations if independent validation is unavailable.

See literature_review_20261214.md entries 18, 24, 26, 28, 31 and 37. The sampling quotas are project design choices. Annotation, agreement, model evaluation and utility testing are pending.
