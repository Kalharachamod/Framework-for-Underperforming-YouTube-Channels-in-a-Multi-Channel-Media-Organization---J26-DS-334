# Does contextual AI annotation change target and sentiment predictions?

15 December 2026. Exploratory comparison with an AI reference. No human accuracy estimate.

From the original ABSA pilot training partition, shuffle each programme in sorted programme order with Python Random(20261215), retaining the first eighth of each group. The 200 comments cover 116 videos, with 80 drama, 60 music/chat and 60 reality comments. The assistant read text grouped by programme, with long character repetitions shortened for display and selected titles checked. Existing row labels were hidden during reading. Historical audit results and examples were known. Original human labels were untouched.

The two annotation sources agreed exactly on 77/200 pair sets. Unspecified targets fell from 94 to 37 and multi-target rows rose from 10 to 23. Neither change establishes correctness. There were no host labels in either training subset.

Use identical rows, training-only TF-IDF fits and frozen E5 features within each comparison. Thresholds were fixed at -0.3 for SVM and 0.5 for logistic regression, with top-one fallback. The 100 historical AI-coded audit comments span 35 different videos and share no training video, comment ID or exact comment text. These are repeated diagnostic comparisons.

| Method on 200 | Rule-trained pair micro-F1 | Context-trained pair micro-F1 |
|---|---:|---:|
| Fusion SVM | 0.3229 | 0.5000 |
| Fusion logistic regression | 0.2897 | 0.4651 |
| Character SVM | 0.3084 | 0.3721 |
| E5 SVM | 0.3139 | 0.3874 |

Fusion SVM reference-present macro-F1 over 25 pair types changed from 0.138 to 0.248. Exact matches changed from 25 to 40, including drama 5 to 13 of 40, music/chat 8 to 11 of 30 and reality 12 to 16 of 30. The paired video bootstrap interval for the micro-F1 difference was +0.067 to +0.294 (95%, 5,000 draws, seed 17). This excludes label-source uncertainty and variability from resampling training data.

With all 1,600 training comments, replacing just 200 rule labels increased fusion SVM micro-F1 from 0.4017 to 0.4351. Applying the original rules directly without training scored 0.5130 and 45 exact matches in the earlier comparison. Context-trained SVM did not beat that baseline. The shared AI source may favour contextual agreement. Compare all three approaches against independent human labels on new episode groups before drawing conclusions.

Private artifacts under feasibility_experiment/outputs/context_200_v1 include compare.py, the separate contextual labels, blind rows, predictions and metrics. In metrics.json, context on 1,600 means 200 contextual plus 1,400 rule labels. Each score tuple holds micro-F1 and exact-match count.
