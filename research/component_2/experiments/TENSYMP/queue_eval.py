import numpy as np
s=np.load('oof_PRIVATE.npz')
d=s["d"];fold=s['fold']
for rate in (.05,.10,.20,.30):
 n=0;expected=0;tp=np.zeros(5,int)
 for j in range(5):
  i=np.flatnonzero((fold==j)&(d>=0))
  k=int(np.ceil(rate*len(i)));n+=k
  expected+=k*np.mean(d[i])
  for l,m in enumerate(s['pred']):
   top=i[np.argsort(-m[i],kind='stable')[:k]]
   tp[l]+=d[top].sum()
 print(rate,n,round(expected,2),tp,round(tp[-1]/97,3),round(tp[-1]/n,3))
import json
base=dict(json.load(open('../Curve1200/snapshot_PRIVATE.json')))
seed=np.isin(s['ids'],list(base))
for subset in [seed,~seed]:
 for rate in (.1,.2):
  n=tp=0;expected=0
  for j in range(5):
   i=np.flatnonzero((fold==j)&(d>=0)&subset)
   k=int(np.ceil(rate*len(i)));n+=k
   expected+=k*np.mean(d[i])
   top=i[np.argsort(-s['pred'][-1,i],kind='stable')[:k]];tp+=d[top].sum()
  print(subset.sum(),sum(subset&(d>=0)),sum(subset&(d==1)),rate,n,tp,expected)
