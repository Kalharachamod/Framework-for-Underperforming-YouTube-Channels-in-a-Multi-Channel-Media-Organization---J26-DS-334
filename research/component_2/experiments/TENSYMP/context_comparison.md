# Context classifier comparison

Exploratory reanalysis of 1,167 comments from 271 videos. Fixed five video-grouped outer folds, seed 17. All models use the same comment character TF-IDF, centred E5-small, programme and title features, balanced class weights and constrained pair decoding. Linear SVM predictions exactly reproduce the stored context predictions. No hyperparameter search or external test.

Primary metric is pooled pair micro-F1. Macro averages 45 pairs. Intervals use 10,000 paired video bootstrap draws of fixed out-of-fold predictions. Differences are relative to Linear SVM.

| Classifier | Target micro | Pair micro | Pair macro | Exact matches | Predicted judges | Predicted actors | Pair micro difference (95% CI) |
|---|---:|---:|---:|---:|---:|---:|---|
| Linear SVM | 0.6801 | 0.5382 | 0.1136 | 548 | 0 | 2 | +0.0000 [+0.0000, +0.0000] |
| Logistic regression | 0.6847 | 0.5382 | 0.1355 | 494 | 2 | 16 | +0.0000 [-0.0136, +0.0137] |
| Ridge | 0.6792 | 0.5404 | 0.1085 | 547 | 0 | 3 | +0.0022 [-0.0057, +0.0100] |
| RBF SVM | 0.6690 | 0.5365 | 0.0895 | 571 | 0 | 1 | -0.0017 [-0.0176, +0.0135] |

The reference includes 12 judging and 27 acting targets. Prediction counts alone do not measure correctness. Results cover new videos from familiar programmes. No inference about unseen shows or demand detection.

Reproduce from TENSYMP by running context_compare.py and then context_scores.py with the absa_2k_v1 directory as the sole argument to each. Requires the existing benchmark.py, annotations, embeddings and oof_PRIVATE.npz. scikit-learn 1.9.1.
