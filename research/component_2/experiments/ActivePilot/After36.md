# Target and sentiment review

20 of 36 selected decisions changed the annotation. 14 changed the target set and 6 changed only sentiment. No rows added. Original agreement remains unchanged.

Fit on 1167 training comments. Exploratory comparison on 146 development comments from 49 videos with no training video or normalized text overlap. The audit set was not scored.

Target and pair F1 are micro averages. Pair macro averages over target–sentiment combinations present in development. Exact counts require the entire set to match. Invalid rows include conflicting sentiments for one target or Other with another target.

|Model|Target before|After|Pair before|After|Macro before|After|Exact before → after|Invalid after|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Original|0.727|0.718|0.564|0.557|0.215|0.211|80 → 80|1|
|Weighted|0.745|0.739|0.589|0.589|0.207|0.203|79 → 79|3|
|Constrained|0.741|0.735|0.581|0.588|0.204|0.203|80 → 81|0|
|Separate|0.735|0.724|0.549|0.551|0.210|0.220|74 → 74|0|
|Count gate|0.718|0.708|0.545|0.540|0.207|0.209|75 → 75|0|
|Blended|0.735|0.724|0.556|0.557|0.208|0.214|74 → 74|0|
