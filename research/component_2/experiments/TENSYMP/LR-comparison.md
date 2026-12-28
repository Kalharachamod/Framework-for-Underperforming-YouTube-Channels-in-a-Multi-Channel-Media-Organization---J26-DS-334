# Logistic regression and linear SVM on the same videos

All 1,167 IDs, human labels, target pairs and outer folds match. Each of 271 videos occurs in only one outer test fold. Binary demand excludes 10 unclear cases. Target sentiment uses all comments. Scores pool out-of-fold predictions.

Both classifiers use balanced class weights and C=1. Logistic regression uses liblinear with tolerance 1e-6. Within each model family the nested row selects features separately for each task using three inner folds. The outer five folds evaluate the selection procedure. This is a retrospective comparison on existing data.

|Features|Classifier|Demand TP|FP|FN|Precision|Recall|Demand F1|Binary macro F1|Target micro F1|Pair micro F1|Pair macro F1|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Programme|SVM|63|516|34|0.109|0.649|0.186|0.425|0.436|0.234|0.083|
|Programme|LR|63|501|34|0.112|0.649|0.191|0.433|0.440|0.233|0.088|
|Character|SVM|33|12|64|0.733|0.340|0.465|0.715|0.478|0.380|0.085|
|Character|LR|46|37|51|0.554|0.474|0.511|0.735|0.479|0.380|0.089|
|Hybrid|SVM|38|18|59|0.679|0.392|0.497|0.731|0.497|0.400|0.093|
|Hybrid|LR|59|72|38|0.450|0.608|0.518|0.732|0.504|0.398|0.106|
|Context|SVM|39|22|58|0.639|0.402|0.494|0.728|0.680|0.538|0.114|
|Context|LR|60|78|37|0.435|0.619|0.511|0.728|0.685|0.538|0.136|
|Nested|SVM|37|19|60|0.661|0.381|0.484|0.724|0.680|0.538|0.114|
|Nested|LR|55|64|42|0.462|0.567|0.509|0.729|0.685|0.538|0.136|

## Paired differences for nested selection

LR minus SVM, 95% percentile intervals from 10,000 paired video resamples of fixed predictions. These intervals exclude retraining variation.

- Demand F1 +0.0256 [-0.0523, +0.1121]
- Pair micro F1 +0.0000 [-0.0136, +0.0137]
