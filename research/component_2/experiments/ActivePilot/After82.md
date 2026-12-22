# Demand review checkpoint · 22 December 2026

Training only. Two selective reviews covered 53 disagreements and 29 earlier negatives. Both the original and revised demand values are retained by item ID. The second review yielded three demands and one unclear item. Its targeted sample cannot estimate the overall error rate.

Training totals in label order — No content demand 1066, Explicit content request 25, Implicit content request 13, Content change preference 53, Unclear 10. Exclude unclear for binary fitting. No audit scoring. The same 146 development comments contain only 11 positives. Repeated comparisons are exploratory.

| Binary model | F1 after 53 | F1 after 82 | TP | FP | FN | Predictions changed |
|---|---:|---:|---:|---:|---:|---:|
| Char LR | 0.545 | 0.417 | 5 | 8 | 6 | 4 |
| Char SVM | 0.667 | 0.588 | 5 | 1 | 6 | 1 |
| E5 LR | 0.467 | 0.438 | 7 | 14 | 4 | 2 |
| E5 SVM | 0.522 | 0.455 | 5 | 6 | 6 | 1 |
| Hybrid LR | 0.583 | 0.560 | 7 | 7 | 4 | 1 |
| Hybrid SVM | 0.571 | 0.526 | 5 | 3 | 6 | 2 |
| Programme LR | 0.176 | 0.176 | 8 | 72 | 3 | 0 |
| Programme SVM | 0.176 | 0.176 | 8 | 72 | 3 | 0 |
| Word LR | 0.417 | 0.385 | 5 | 10 | 6 | 2 |
| Word SVM | 0.400 | 0.417 | 5 | 8 | 6 | 1 |
| Context LR | 0.500 | 0.435 | 5 | 7 | 6 | 1 |
| Context SVM | 0.500 | 0.500 | 5 | 4 | 6 | 0 |
| NB | 0.000 | 0.000 | 0 | 0 | 11 | 0 |
| Forest | 0.167 | 0.167 | 1 | 0 | 10 | 0 |
| Nearest | 0.286 | 0.286 | 2 | 1 | 9 | 0 |
