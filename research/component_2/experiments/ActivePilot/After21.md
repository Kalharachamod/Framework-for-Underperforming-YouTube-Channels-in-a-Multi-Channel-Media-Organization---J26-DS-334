# Demand detection after the 21 decisions

9 of 21 decisions changed the prior training label. The 300 second reviews were drawn from the existing training set. No new examples were added. Original agreement estimates are unchanged.

No content demand 1066 • Explicit content request 25 • Implicit content request 13 • Content change preference 53 • Unclear 10. Binary training size 1157.
No content demand 1060 • Explicit content request 25 • Implicit content request 14 • Content change preference 58 • Unclear 10. Binary training size 1157.

Exploratory results on 146 previously used development comments with 11 demands. Same video-disjoint split and thresholds. F1 refers to the demand class except in the macro column. Audit set not scored.

|Model|Prior F1|Updated F1|Macro F1|TP|FP|FN|Predictions changed|
|---|---:|---:|---:|---:|---:|---:|---:|
|Char LR|0.417|0.462|0.704|6|9|5|2|
|Char SVM|0.588|0.588|0.781|5|1|6|2|
|E5 LR|0.438|0.452|0.693|7|13|4|5|
|E5 SVM|0.455|0.417|0.682|5|8|6|2|
|Hybrid LR|0.560|0.538|0.747|7|8|4|3|
|Hybrid SVM|0.526|0.556|0.763|5|2|6|1|
|Programme LR|0.176|0.176|0.401|8|72|3|0|
|Programme SVM|0.176|0.176|0.401|8|72|3|0|
|Word LR|0.385|0.357|0.644|5|12|6|2|
|Word SVM|0.417|0.400|0.672|5|9|6|3|
|Context LR|0.435|0.417|0.682|5|8|6|3|
|Context SVM|0.500|0.556|0.763|5|2|6|2|
|NB|0.000|0.000|0.480|0|0|11|0|
|Forest|0.167|0.167|0.565|1|0|10|0|
|Nearest|0.286|0.286|0.625|2|1|9|0|
