from pathlib import Path
src=Path('benchmark.py').read_text()
exec(src.split('def run(tr,te):')[0])
exec(next(l for l in src.splitlines() if l.startswith('def target(')))
preds=np.load('context_compare_PRIVATE.npz')
ref=np.load('oof_PRIVATE.npz')
assert np.array_equal(preds['Linear SVM'],ref['pair'][3])
vid,group=np.unique(v,return_inverse=True)
w=np.random.default_rng(17).multinomial(len(vid),np.ones(len(vid))/len(vid),size=10000)
def bs(z):
 def totals(arr):return w@np.bincount(group,weights=arr.sum(axis=1))
 return 2*totals(z&y)/(totals(y)+totals(z))
base=bs(preds['Linear SVM'])
lines=['# Context classifier comparison','', 'Exploratory reanalysis of 1,167 comments from 271 videos. Fixed five video-grouped outer folds, seed 17. All models use the same comment character TF-IDF, centred E5-small, programme and title features, balanced class weights and constrained pair decoding. Linear SVM predictions exactly reproduce the stored context predictions. No hyperparameter search or external test.','', 'Primary metric is pooled pair micro-F1. Macro averages 45 pairs. Intervals use 10,000 paired video bootstrap draws of fixed out-of-fold predictions. Differences are relative to Linear SVM.','', '| Classifier | Target micro | Pair micro | Pair macro | Exact matches | Predicted judges | Predicted actors | Pair micro difference (95% CI) |','|---|---:|---:|---:|---:|---:|---:|---|']
for k,z in preds.items():
 f=lambda a,b,avg='micro':f1_score(a,b,average=avg,zero_division=0)
 def count(c):return z[:,[t.startswith(c) for t in tags]].sum()
 lo,hi=np.quantile(bs(z)-base,[.025,.975]);delta=f(y,z)-f(y,preds['Linear SVM'])
 lines.append(f'| {k} | {f(target(y),target(z)):.4f} | {f(y,z):.4f} | {f(y,z,"macro"):.4f} | {(z==y).all(1).sum()} | {count("J")} | {count("A")} | {delta:+.4f} [{lo:+.4f}, {hi:+.4f}] |')
lines+=['','The reference includes 12 judging and 27 acting targets. Prediction counts alone do not measure correctness. Results cover new videos from familiar programmes. No inference about unseen shows or demand detection.','', 'Reproduce from TENSYMP by running context_compare.py and then context_scores.py with the absa_2k_v1 directory as the sole argument to each. Requires the existing benchmark.py, annotations, embeddings and oof_PRIVATE.npz. scikit-learn '+sklearn.__version__+'.']
Path('context_comparison.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines[6:]))
