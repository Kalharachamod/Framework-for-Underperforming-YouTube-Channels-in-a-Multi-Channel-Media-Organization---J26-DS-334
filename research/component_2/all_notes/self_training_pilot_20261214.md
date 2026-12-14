# Component 2 | Self-training pilot | 14 December 2026

Question — does adding high-confidence model predictions improve eight-class intent recognition on the same unseen development videos?

Reproduce from project root with `.venv/bin/python research/component_2/feasibility_experiment/experiment_self_training_pilot.py`. Aggregate results are in feasibility_experiment/outputs/self_training_pilot_20261214/metrics.json.

Historical development data only. The 351 AI-assisted, researcher-reviewed labels (291 + 60) include 20 explicit requests. Both methods used identical two-fold video and duplicate-text groups from experiment 4G. Each row received one out-of-fold prediction. Only expanded development rows on the entertainment channel allowlist were eligible for pseudo-labelling. Excluded matching video, comment and normalized text keys from the bundle training and reference records, calibration batches and existing main batch. Retained 17,426 distinct normalized texts. No external reference scoring. No check for every related episode clip or paraphrase.

Character TF-IDF (3–5 grams) fitted on labelled training rows only, logistic regression C=10. Two rounds at model probability >=0.80, maximum additions per class per round equal to original training support, half weight per pseudo-label. Scores are uncalibrated. This tests the self-training approach, not a replication of the Colombo comedy sentiment model.

| Pooled development metric | Supervised | Self-training |
|---|---:|---:|
| Accuracy | 45.30% | 44.73% |
| Macro-F1 | 0.1911 | 0.1884 |
| Explicit requests detected | 1/20 | 1/20 |
| Explicit request F1 | 0.0952 | 0.0952 |

Only two predictions changed. All additions were ordinary reactions (128 and 130 across separate fits, possibly overlapping). No improvement observed. This small difference does not establish harm. Pseudo-label correctness is unknown. No generated labels were written into the human annotations.

## Follow-up on the proposed 2,000 entertainment comments

Freeze video and episode groups before training. Reserve the test partition and related unlabelled videos. Compare the same supervised estimator with and without self-training. Use training-only grouped predictions to check precision and coverage by class before accepting pseudo-labels. Skip unsupported classes and abstain if only ordinary reactions qualify. Blindly review an audit sample per accepted class. Track macro-F1, explicit request precision, recall, F1 and counts by class. Select on development data and evaluate once on the locked human-labelled test set. External organization evaluation is separate.
