# Audience demand sampling · Round 1

The two strategies shared 966 clear seed training labels and each acquired 50 additional human decisions. Each batch included 19 drama, 15 music/chat and 16 reality comments, mixed for review. The reviewer discussed selected ambiguous examples with an AI assistant. Selection method and model scores were hidden in the portal.

| Selection | Explicit | Implicit | Change | No demand | Unclear | Demand yield | Median seconds to first save |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random | 2 | 1 | 0 | 47 | 0 | 3/50 | 9.6 |
| Active | 6 | 5 | 4 | 35 | 0 | 15/50 | 15.8 |

The active sample produced 12 more demands at equal comment budget. Time includes pauses and may reset on reload. The fivefold yield concerns comments reviewed, not elapsed time or audience prevalence.

## Binary demand detection

Fixed development sample of 146 comments from 49 videos, including 11 positives. Balanced logistic regression uses character TF-IDF and centered frozen multilingual E5 features. No audit scoring.

| Training | Precision | Recall | Demand F1 | True positives | False positives |
|---|---:|---:|---:|---:|---:|
| Seed | .438 | .636 | .519 | 7 | 9 |
| Seed + random | .412 | .636 | .500 | 7 | 10 |
| Seed + active | .500 | .636 | .560 | 7 | 7 |

Active minus random F1 was +.060 with a paired 95% video bootstrap interval of [0.000, 0.128] over 10,000 resamples. The interval includes zero and does not capture training or sampling variation. No gain in recall. This exploratory result concerns binary demand, not five-class macro F1 or target sentiment.

Round 1 decisions archived in a private snapshot. Round 2 contains 100 different items from 83 videos and 14 programmes. Each strategy uses only its own previous acquisitions. Keep Round 1 unchanged.
