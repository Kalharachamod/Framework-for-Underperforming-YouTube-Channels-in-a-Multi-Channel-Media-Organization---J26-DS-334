# Audience demand · Two rounds of sampling and model comparison

21 December 2026 · Component 2 · Exploratory development evidence

**Decision.** Keep target sentiment and demand as separate outputs. Use the demand detector to shortlist comments for an editor. Ask the editor to confirm the subtype. The evidence does not justify automated subtype reporting or a claim that meeting requests increases views.

## What changed with the same annotation budget?

| Strategy | Round 1 demand | Round 2 demand | Explicit | Implicit | Change | No demand | Unclear | Median seconds to first save |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random | 3/50 | 2/50 | 3 | 1 | 1 | 94 | 1 | 10.4 |
| Active | 15/50 | 6/50 | 7 | 6 | 8 | 79 | 0 | 12.8 |

Active selection yielded 21 versus 5 demand examples per 100 reviewed, a 4.2-fold difference. Each round mixed 34 high-score and 16 near-boundary selections in the active arm. Both arms used identical genre quotas. The annotator could see programme, title and text. The portal concealed the strategy and model predictions. First-save timing includes pauses and is sensitive to reloads. Label yield does not measure time saved or population prevalence.

The 1,200-record snapshot excludes two other saved records. The 200 new records are distinct training items. The analytical snapshot has 1,400 rows including 1,167 training, 176 development and 57 audit. The main evaluation was fixed earlier at 146 development comments from 49 videos, with 135 no demand, 8 explicit, 2 implicit and 1 change. No audit scoring. Prior exposure to development material and consultation with AI on selected annotation decisions limit independence. No AI pilot predictions entered training.

## Fixed comparison

The preselected detector pairs character TF-IDF and multilingual E5 with balanced logistic regression. A second balanced logistic model classifies detected requests. The acquisition arms learned separately from the same 966 clear training examples. The pooled model below is a separate exploration.

| Training | TP | FP | Precision | Recall | Binary F1 | Correct subtype / 11 | Demand macro over 3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| seed | 7 | 9 | 0.438 | 0.636 | 0.519 | 6 | 0.200 |
| random1 | 7 | 10 | 0.412 | 0.636 | 0.500 | 6 | 0.200 |
| active1 | 7 | 7 | 0.500 | 0.636 | 0.560 | 3 | 0.143 |
| random | 7 | 10 | 0.412 | 0.636 | 0.500 | 6 | 0.200 |
| active | 7 | 10 | 0.412 | 0.636 | 0.500 | 2 | 0.089 |
| pooled | 6 | 8 | 0.429 | 0.545 | 0.480 | 2 | 0.111 |

The active-minus-random binary F1 difference was 0.000 after both rounds. The paired 95% percentile interval was −0.067 to +0.042 across 10,000 development-video resamples. This omits training and pool variability. The first-round advantage did not persist.

Four human Explicit requests were predicted as Change by the active pipeline versus zero by the random pipeline. Some earlier Explicit examples ask to avoid a specific pairing. The current guide gives a particular programme change priority. This is a candidate annotation boundary to investigate, not proof that any individual annotation is wrong. Independently review a blinded mix of similar training cases across batches. Record the requested outcome and the directness of wording separately in that audit. Preserve original annotations and avoid tuning on the development discrepancies.

## Reading the tables

Binary F1 considers any of the three demand categories positive. The three-label macro averages explicit, implicit and change F1 using all comments. A missed request incurs an error. Four-label macro also includes No demand. Exclude the two Unclear training labels except in the five-label diagnostic. Tables report individual configurations, including controls and related variants. They are not independent replications of published papers.

Hybrid combines character 2–5 grams and centred frozen multilingual E5-small. Full includes programme and title. LR denotes logistic regression. SVM denotes a linear support vector machine. Gate variants detect demand first and use LR on positive training comments for subtype. Direct variants predict four labels together. Thresholds for tuned gates come from inner training folds. Feature and duplicate controls reuse training data only.

## Video-grouped comparison before targeted sampling

The 966 clear seed examples include 40 explicit, 23 implicit and 11 change. Five folds keep videos separate and exclude matching normalised text. This is the best comparison here for relative performance across more naturally sampled examples.

The two-stage hybrid LR found 41 of 74 demands and raised 66 false alarms. It got the exact type right for 22 of 74, including 18/40 explicit, 2/23 implicit and 2/11 change. Of the 52 subtype errors, 33 were missed by the first stage and 19 were assigned to the wrong demand category. The remaining 66 false alarms are separate. Even when the second stage receives only known requests, it gets 41/74 types right. Nine of 11 change preferences then become Explicit. [Conditional matrix](seed_video_conditional.json)

A simple Sinhala-to-Latin mapping improved three-type macro from .195 to .216 on the seed folds. This is a heuristic character mapping with unchanged E5 vectors. It does not resolve spelling variants or perform translation. The tiny development set showed no accompanying subtype gain. Check projected duplicates in a fresh sample before interpreting this signal.


| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| roman | 0.453 | 41 | 66 | 0.339 | 0.108 | 0.200 | 0.216 | 0.398 |
| both | 0.459 | 42 | 67 | 0.339 | 0.105 | 0.190 | 0.211 | 0.394 |
| original | 0.453 | 41 | 66 | 0.300 | 0.103 | 0.182 | 0.195 | 0.382 |

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid LR gate | 0.453 | 41 | 66 | 0.300 | 0.103 | 0.182 | 0.195 | 0.382 |
| E5 SVM gate | 0.398 | 39 | 83 | 0.226 | 0.231 | 0.105 | 0.187 | 0.374 |
| Hybrid SVM gate | 0.410 | 24 | 19 | 0.314 | 0.067 | 0.118 | 0.166 | 0.365 |
| Character LR gate | 0.406 | 27 | 32 | 0.458 | 0.000 | 0.000 | 0.153 | 0.353 |
| E5 LR gate | 0.348 | 47 | 149 | 0.207 | 0.179 | 0.069 | 0.152 | 0.337 |
| Hybrid oversampling | 0.376 | 22 | 21 | 0.389 | 0.061 | 0.000 | 0.150 | 0.352 |
| E5 LR | 0.321 | 45 | 161 | 0.225 | 0.154 | 0.048 | 0.142 | 0.328 |
| Hybrid+programme LR gate | 0.473 | 43 | 65 | 0.322 | 0.100 | 0.000 | 0.141 | 0.342 |
| E5 SVM | 0.355 | 22 | 28 | 0.293 | 0.111 | 0.000 | 0.135 | 0.340 |
| Hybrid LR | 0.431 | 31 | 39 | 0.348 | 0.056 | 0.000 | 0.134 | 0.339 |
| Character LR | 0.367 | 20 | 15 | 0.389 | 0.000 | 0.000 | 0.130 | 0.338 |
| Character SVM gate | 0.320 | 16 | 10 | 0.387 | 0.000 | 0.000 | 0.129 | 0.337 |
| Hybrid+programme SVM gate | 0.376 | 22 | 21 | 0.254 | 0.133 | 0.000 | 0.129 | 0.337 |
| Hybrid ensemble | 0.427 | 32 | 44 | 0.323 | 0.057 | 0.000 | 0.127 | 0.333 |
| Hybrid+title LR | 0.418 | 28 | 32 | 0.306 | 0.061 | 0.000 | 0.122 | 0.331 |
| Hybrid+title SVM gate | 0.368 | 21 | 19 | 0.225 | 0.138 | 0.000 | 0.121 | 0.331 |
| Full ensemble | 0.414 | 30 | 41 | 0.298 | 0.057 | 0.000 | 0.118 | 0.327 |
| Hybrid+title LR gate | 0.444 | 38 | 59 | 0.296 | 0.054 | 0.000 | 0.117 | 0.324 |
| Full LR gate | 0.447 | 40 | 65 | 0.278 | 0.051 | 0.000 | 0.110 | 0.318 |
| E5 prototype | 0.220 | 59 | 404 | 0.137 | 0.138 | 0.049 | 0.108 | 0.256 |
| Hybrid SVM | 0.230 | 10 | 3 | 0.240 | 0.077 | 0.000 | 0.106 | 0.320 |
| Full LR | 0.397 | 28 | 39 | 0.244 | 0.061 | 0.000 | 0.102 | 0.314 |
| Hybrid+programme LR | 0.414 | 30 | 41 | 0.244 | 0.054 | 0.000 | 0.099 | 0.313 |
| Full SVM gate | 0.351 | 20 | 20 | 0.229 | 0.069 | 0.000 | 0.099 | 0.314 |
| Hybrid+title SVM | 0.167 | 7 | 3 | 0.240 | 0.000 | 0.000 | 0.080 | 0.301 |
| Full oversampling | 0.273 | 15 | 21 | 0.232 | 0.000 | 0.000 | 0.077 | 0.297 |
| Hybrid+programme SVM | 0.217 | 10 | 8 | 0.214 | 0.000 | 0.000 | 0.071 | 0.294 |
| Word LR | 0.212 | 14 | 44 | 0.213 | 0.000 | 0.000 | 0.071 | 0.289 |
| Character SVM | 0.146 | 6 | 2 | 0.208 | 0.000 | 0.000 | 0.069 | 0.293 |
| Full SVM | 0.161 | 7 | 6 | 0.192 | 0.000 | 0.000 | 0.064 | 0.288 |
| Word SVM gate | 0.217 | 14 | 41 | 0.189 | 0.000 | 0.000 | 0.063 | 0.283 |
| Programme LR | 0.173 | 64 | 600 | 0.087 | 0.039 | 0.044 | 0.057 | 0.165 |
| Word LR gate | 0.201 | 14 | 51 | 0.165 | 0.000 | 0.000 | 0.055 | 0.276 |
| Programme LR gate | 0.144 | 33 | 351 | 0.040 | 0.045 | 0.032 | 0.039 | 0.213 |
| Programme SVM gate | 0.140 | 33 | 366 | 0.040 | 0.040 | 0.032 | 0.037 | 0.208 |
| Word SVM | 0.128 | 6 | 14 | 0.111 | 0.000 | 0.000 | 0.037 | 0.267 |
| E5 nearest | 0.026 | 1 | 3 | 0.047 | 0.000 | 0.000 | 0.016 | 0.251 |
| Majority | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Programme SVM | 0.038 | 2 | 29 | 0.000 | 0.000 | 0.000 | 0.000 | 0.236 |
| Hybrid plain | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Full plain | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Complement NB | 0.000 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| E5 forest | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |

## Hold out each of the 14 programmes in turn on the same seed data

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| LR gate | 0.384 | 34 | 69 | 0.301 | 0.143 | 0.091 | 0.178 | 0.368 |
| LR | 0.301 | 20 | 39 | 0.278 | 0.095 | 0.000 | 0.125 | 0.331 |
| SVM gate | 0.210 | 11 | 20 | 0.169 | 0.062 | 0.000 | 0.077 | 0.297 |
| SVM | 0.145 | 6 | 3 | 0.087 | 0.077 | 0.000 | 0.055 | 0.281 |

## Train on two genres and evaluate on the third, using seed data

Drama contains 46 demand rows, music/chat 22 and reality 6. Reality contains no reference changes. Its change F1 is zero by convention and cannot establish recall.

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| music | 0.333 | 8 | 18 | 0.276 | 0.333 | 0.000 | 0.203 | 0.388 |
| drama | 0.119 | 5 | 33 | 0.133 | 0.067 | 0.000 | 0.067 | 0.274 |
| reality | 0.154 | 1 | 6 | 0.000 | 0.000 | 0.000 | 0.000 | 0.245 |

## Five video folds on the enriched pool

1,165 clear training rows include 50 explicit, 30 implicit and 20 change. Selection used a seed model trained before constructing these folds. The enriched sample changes the evaluation distribution. These scores cannot establish an improvement over the seed.

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SVM gate | 0.488 | 40 | 24 | 0.439 | 0.163 | 0.242 | 0.282 | 0.451 |
| LR gate | 0.515 | 62 | 79 | 0.397 | 0.230 | 0.156 | 0.261 | 0.432 |
| LR | 0.497 | 48 | 45 | 0.442 | 0.122 | 0.150 | 0.238 | 0.417 |
| SVM | 0.388 | 26 | 8 | 0.486 | 0.108 | 0.000 | 0.198 | 0.389 |

## Five-label diagnostic on the enriched pool

Only two Unclear examples are available. Treat this as a support check.

| Direct hybrid | No demand | Explicit | Implicit | Change | Unclear | Macro 5 |
|---|---:|---:|---:|---:|---:|---:|
| LR | 0.952 | 0.414 | 0.154 | 0.174 | 0.000 | 0.339 |
| SVM | 0.962 | 0.486 | 0.108 | 0.000 | 0.000 | 0.311 |

## Pooled training, fixed development comparison

The single Change and two Implicit examples make ranking unstable. Do not select a deployment model by the peak here. XLM-R trains the last encoder layer and head on programme and text. CNN uses character embeddings and 1D convolution. The keyword baseline is exploratory. Focal loss and spacing and feature augmentation adapt earlier trials to demand. SetFit-style training uses 32 positive and 32 negative examples to form contrastive pairs. Full heads use 1,165 examples.

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid SVM | 0.667 | 6 | 1 | 0.769 | 0.000 | 0.000 | 0.256 | 0.437 |
| Hybrid+programme SVM | 0.632 | 6 | 2 | 0.769 | 0.000 | 0.000 | 0.256 | 0.436 |
| Hybrid+title SVM | 0.667 | 6 | 1 | 0.769 | 0.000 | 0.000 | 0.256 | 0.437 |
| Full SVM | 0.632 | 6 | 2 | 0.769 | 0.000 | 0.000 | 0.256 | 0.436 |
| Hybrid LR | 0.571 | 6 | 4 | 0.714 | 0.000 | 0.000 | 0.238 | 0.420 |
| Hybrid oversampling | 0.600 | 6 | 3 | 0.714 | 0.000 | 0.000 | 0.238 | 0.421 |
| Hybrid ensemble | 0.522 | 6 | 6 | 0.714 | 0.000 | 0.000 | 0.238 | 0.418 |
| Hybrid+title LR | 0.545 | 6 | 5 | 0.714 | 0.000 | 0.000 | 0.238 | 0.419 |
| Full oversampling | 0.571 | 6 | 4 | 0.714 | 0.000 | 0.000 | 0.238 | 0.420 |
| Duplicate | 0.571 | 6 | 4 | 0.714 | 0.000 | 0.000 | 0.238 | 0.420 |
| Spacing | 0.571 | 6 | 4 | 0.714 | 0.000 | 0.000 | 0.238 | 0.420 |
| Feature control | 0.571 | 6 | 4 | 0.714 | 0.000 | 0.000 | 0.238 | 0.420 |
| Character LR | 0.632 | 6 | 2 | 0.667 | 0.000 | 0.000 | 0.222 | 0.410 |
| Full ensemble | 0.480 | 6 | 8 | 0.667 | 0.000 | 0.000 | 0.222 | 0.404 |
| Focal 2 | 0.571 | 6 | 4 | 0.667 | 0.000 | 0.000 | 0.222 | 0.408 |
| Feature noise | 0.571 | 6 | 4 | 0.615 | 0.000 | 0.000 | 0.205 | 0.396 |
| Focal 0 | 0.545 | 6 | 5 | 0.615 | 0.000 | 0.000 | 0.205 | 0.395 |
| Hybrid+programme LR | 0.500 | 6 | 7 | 0.571 | 0.000 | 0.000 | 0.190 | 0.382 |
| Full LR | 0.500 | 6 | 7 | 0.571 | 0.000 | 0.000 | 0.190 | 0.382 |
| CNN 17 | 0.500 | 6 | 7 | 0.556 | 0.000 | 0.000 | 0.185 | 0.378 |
| E5 LR | 0.410 | 8 | 20 | 0.545 | 0.000 | 0.000 | 0.182 | 0.364 |
| E5 SVM | 0.455 | 5 | 6 | 0.533 | 0.000 | 0.000 | 0.178 | 0.372 |
| setfit-full-head-17 | 0.471 | 8 | 15 | 0.471 | 0.000 | 0.000 | 0.157 | 0.350 |
| Character LR gate | 0.560 | 7 | 7 | 0.429 | 0.000 | 0.000 | 0.143 | 0.347 |
| Character SVM | 0.400 | 3 | 1 | 0.400 | 0.000 | 0.000 | 0.133 | 0.342 |
| Character SVM gate | 0.556 | 5 | 2 | 0.400 | 0.000 | 0.000 | 0.133 | 0.343 |
| Hybrid SVM gate | 0.632 | 6 | 2 | 0.400 | 0.000 | 0.000 | 0.133 | 0.344 |
| Hybrid plain | 0.308 | 2 | 0 | 0.400 | 0.000 | 0.000 | 0.133 | 0.342 |
| Hybrid+title SVM gate | 0.600 | 6 | 3 | 0.400 | 0.000 | 0.000 | 0.133 | 0.343 |
| Full SVM gate | 0.571 | 6 | 4 | 0.400 | 0.000 | 0.000 | 0.133 | 0.342 |
| Full plain | 0.308 | 2 | 0 | 0.400 | 0.000 | 0.000 | 0.133 | 0.342 |
| Hybrid+programme SVM gate | 0.571 | 6 | 4 | 0.364 | 0.000 | 0.000 | 0.121 | 0.333 |
| Word SVM | 0.471 | 4 | 2 | 0.333 | 0.000 | 0.000 | 0.111 | 0.325 |
| Hybrid LR gate | 0.480 | 6 | 8 | 0.333 | 0.000 | 0.000 | 0.111 | 0.321 |
| Hybrid tuned gate | 0.480 | 6 | 8 | 0.333 | 0.000 | 0.000 | 0.111 | 0.321 |
| setfit-full-head-73 | 0.410 | 8 | 20 | 0.316 | 0.000 | 0.000 | 0.105 | 0.306 |
| Word LR gate | 0.385 | 5 | 10 | 0.286 | 0.000 | 0.000 | 0.095 | 0.306 |
| Hybrid+title LR gate | 0.480 | 6 | 8 | 0.286 | 0.000 | 0.000 | 0.095 | 0.309 |
| Word SVM gate | 0.370 | 5 | 11 | 0.267 | 0.000 | 0.000 | 0.089 | 0.301 |
| Hybrid+programme LR gate | 0.400 | 6 | 13 | 0.267 | 0.000 | 0.000 | 0.089 | 0.299 |
| Full LR gate | 0.444 | 6 | 10 | 0.267 | 0.000 | 0.000 | 0.089 | 0.303 |
| Full tuned gate | 0.444 | 6 | 10 | 0.267 | 0.000 | 0.000 | 0.089 | 0.303 |
| Word LR | 0.345 | 5 | 13 | 0.250 | 0.000 | 0.000 | 0.083 | 0.294 |
| setfit-full-head-42 | 0.419 | 9 | 23 | 0.235 | 0.000 | 0.000 | 0.078 | 0.284 |
| CNN 73 | 0.429 | 3 | 0 | 0.222 | 0.000 | 0.000 | 0.074 | 0.298 |
| CNN 42 | 0.353 | 3 | 3 | 0.182 | 0.000 | 0.000 | 0.061 | 0.285 |
| E5 SVM gate | 0.533 | 8 | 11 | 0.154 | 0.000 | 0.000 | 0.051 | 0.275 |
| E5 LR gate | 0.400 | 7 | 17 | 0.143 | 0.000 | 0.000 | 0.048 | 0.265 |
| frozen-full | 0.400 | 7 | 17 | 0.143 | 0.000 | 0.000 | 0.048 | 0.265 |
| E5 prototype | 0.179 | 7 | 60 | 0.091 | 0.000 | 0.000 | 0.030 | 0.198 |
| Majority | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Programme LR | 0.176 | 8 | 72 | 0.000 | 0.000 | 0.000 | 0.000 | 0.157 |
| Programme LR gate | 0.208 | 8 | 58 | 0.000 | 0.000 | 0.000 | 0.000 | 0.179 |
| Programme SVM | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Programme SVM gate | 0.208 | 8 | 58 | 0.000 | 0.000 | 0.000 | 0.000 | 0.179 |
| Complement NB | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| E5 nearest | 0.286 | 2 | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.241 |
| E5 forest | 0.000 | 0 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.240 |
| Keyword rules | 0.500 | 4 | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.243 |
| XLM-R final layer | 0.000 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.239 |

| Method | Binary F1 | TP | FP | Explicit | Implicit | Change | Macro 3 | Macro 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| original | 0.480 | 6 | 8 | 0.333 | 0.000 | 0.000 | 0.111 | 0.321 |
| roman | 0.560 | 7 | 7 | 0.333 | 0.000 | 0.000 | 0.111 | 0.323 |
| both | 0.560 | 7 | 7 | 0.333 | 0.000 | 0.000 | 0.111 | 0.323 |

## Few-shot binary detection

| Model | Mean binary F1 | Range |
|---|---:|---:|
| frozen-32 | 0.261 | 0.255–0.267 |
| setfit-32 | 0.259 | 0.230–0.297 |
| setfit-full-head | 0.433 | 0.410–0.471 |

Frozen E5 full head F1 was 0.400. Ranges show variation over three seeds.

## Secondary target–sentiment evaluation

The same 146 development rows were scored against 1,167 training rows. Macro includes pairs present in development. Weighted SVM may predict incompatible pairs. Constrained decoding enforces one sentiment per target and exclusive Unspecified.

| Model | Pair micro | Pair macro | Exact comments |
|---|---:|---:|---:|
| Original | 0.564 | 0.215 | 80 |
| Weighted | 0.589 | 0.207 | 79 |
| Constrained | 0.581 | 0.204 | 80 |
| Separate | 0.549 | 0.210 | 74 |
| Count gate | 0.545 | 0.207 | 75 |
| Blended | 0.556 | 0.208 | 74 |
| LR Original | 0.597 | 0.166 | 85 |
| LR Balanced | 0.578 | 0.219 | 72 |
| LR Tuned | 0.547 | 0.241 | 72 |
| LR Balanced + tuned | 0.378 | 0.258 | 37 |
| Balanced target + count | 0.570 | 0.226 | 80 |
| Plain target + count | 0.563 | 0.216 | 80 |

## Scope and reproducibility

The archived Codex pilot, compared separately, matched the presence of demand on 9 of 11 positive development comments, with two false alarms. Six of eight human Explicit rows were marked Change by that pilot. This comparison is exploratory and cannot serve as independent human agreement. See [cross-tabulations](AI_agreement.json). Named-entity attribution, clustering, editorial usefulness, validated transliteration, full-model XLM-R fine-tuning and external validation remain separate work. No outside service received comments in this run.

From ActivePilot run each script with the project Python and the local absa_2k_v1 directory as its argument. Start with data.py, arms.py, compare.py and transfer.py. Then run deep.py before more.py, followed by few.py, diagnostic.py, script_control.py, sentiment.py, tune_pairs.py, count.py and publish_notes.py. Keep local model weights, frozen labels and private outputs out of releases.

[Sampling protocol](Protocol.md) · [Arm comparisons](arms.json) · [Seed matrices](grouped.json) · [Reference tracker](../outputs/C2_research_tracker.md) · [SetFit-style runs](setfit_demand.json)
