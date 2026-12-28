from pathlib import Path
import numpy as np,json,sys
from sklearn.metrics import f1_score,confusion_matrix
sv,lr=[np.load(x+'oof_PRIVATE.npz') for x in ('','lr_')]
for key in ['ids','tags','y','d','fold']:np.testing.assert_array_equal(sv[key],lr[key])
raw={r['id']:r['video_id'] for r in json.loads((Path(sys.argv[1])/'sample.json').read_text())}
videos,g=np.unique([raw[i] for i in sv['ids']],return_inverse=True)
assert len(videos)==271 and all(len(set(sv['fold'][g==j]))==1 for j in range(271))
d,y=sv['d'],sv['y']
ok=d>=0
tags=sv['tags']
def targets(z):return np.column_stack([z[:,[k[0]==t for k in tags]].any(1) for t in sorted(set(k[0] for k in tags))])
print('''# Logistic regression and linear SVM on the same videos

All 1,167 IDs, human labels, target pairs and outer folds match. Each of 271 videos occurs in only one outer test fold. Binary demand excludes 10 unclear cases. Target sentiment uses all comments. Scores pool out-of-fold predictions.

Both classifiers use balanced class weights and C=1. Logistic regression uses liblinear with tolerance 1e-6. Within each model family the nested row selects features separately for each task using three inner folds. The outer five folds evaluate the selection procedure. This is a retrospective comparison on existing data.

|Features|Classifier|Demand TP|FP|FN|Precision|Recall|Demand F1|Binary macro F1|Target micro F1|Pair micro F1|Pair macro F1|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|''')
for i,name in enumerate(['Programme','Character','Hybrid','Context','Nested']):
 for lab,z in [('SVM',sv),('LR',lr)]:
  p=z['pred'][i,ok]>0
  q=z['pair'][i]
  tn,fp,fn,tp=confusion_matrix(d[ok],p).ravel()
  vals=[tp/max(tp+fp,1),tp/(tp+fn),f1_score(d[ok],p),f1_score(d[ok],p,average='macro'),f1_score(targets(y),targets(q),average='micro'),f1_score(y,q,average='micro'),f1_score(y,q,average='macro',zero_division=0)]
  print(f'|{name}|{lab}|{tp}|{fp}|{fn}|'+''.join(f'{v:.3f}|' for v in vals))
print('\n## Paired differences for nested selection\n\nLR minus SVM, 95% percentile intervals from 10,000 paired video resamples of fixed predictions. These intervals exclude retraining variation.\n')
w=np.random.default_rng(17).multinomial(271,np.ones(271)/271,10000)
for key in ['Demand F1','Pair micro F1']:
 def estimate(z):
  a,b=(d[:,None]==1,(z['pred'][4,:,None]>0)&ok[:,None]) if key=='Demand F1' else (y,z['pair'][4])
  def total(m):return np.bincount(g,weights=m.sum(1))
  num=2*total(a&b);den=total(a)+total(b)
  return np.r_[num.sum()/den.sum(),(w@num)/(w@den)]
 delta=estimate(lr)-estimate(sv)
 lo,hi=np.quantile(delta[1:],[.025,.975])
 print(f'- {key} {delta[0]:+.4f} [{lo:+.4f}, {hi:+.4f}]')
