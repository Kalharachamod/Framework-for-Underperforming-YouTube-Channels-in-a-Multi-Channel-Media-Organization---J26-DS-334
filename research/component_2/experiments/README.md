# Component 2 experiments

This archive contains scripts and aggregate reports. Raw comments, annotations, author identifiers, model weights, local review databases and prediction arrays remain outside Git. The early pilots and the later human-labelled benchmark are separate studies.

## Main evaluation

Run from this directory with Python 3.12, NumPy, SciPy, scikit-learn 1.9.1 and threadpoolctl. The local inputs are the original sample.json and e5.npy under the sample directory, plus ActivePilot/train36_PRIVATE.json. The latter is the reviewed 1,167-row training pool. The 176 development and 57 audit comments are outside the five outer folds. Demand scoring excludes ten unclear rows.

```sh
cd TENSYMP
sample=../../feasibility_experiment/outputs/absa_2k_v1
python benchmark.py "$sample"
python benchmark_lr.py "$sample"
python compare_lr.py "$sample"
python transfer.py "$sample"
python context_compare.py "$sample"
python context_scores.py "$sample"
```

[Classifier comparison](TENSYMP/LR-comparison.md) reports pooled predictions and paired video intervals. [Context results](TENSYMP/context_comparison.md) compare classifiers with fixed features. The archived scripts for earlier pilots depend on their own local snapshots and may need extra libraries.

## Local review UI

From this directory run `python C2Review/build.py` with the original private inputs, including thread exports, expanded comments and SVM predictions. Open C2Review/c2-progress.html locally. For local development the React link expects a local copy at frontend/public/c2-progress.html. Keep this private page out of deployed frontend builds. Run `node C2Review/check-reader.cjs` with Playwright and Chrome installed.

## History

For the December backlog the author dates use the last source modification time in each batch. Git committer dates record the actual import. Earlier pilot results reflect their own label revisions and sampling decisions.
