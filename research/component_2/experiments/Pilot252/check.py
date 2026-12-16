import json,collections,numpy as np
from pathlib import Path
d=Path(__file__).resolve().parent
a=json.loads((d/'oof_PRIVATE.json').read_text());r=[x for x in a if x['fold']]
assert len(r)==181 and all(not x['fold'] for x in a[200:])
assert all(len({x['fold'] for x in a if x['video']==v})==1 for v in set(x['video'] for x in a))
k='252 E5 + programme SVM'
def stats(x,key):
 y=set(x['truth']);p=set(x['predictions'][key]);return [2*len(y&p),len(y)+len(p)]
def score(v):return v[...,0]/v[...,1]
v=sorted(set(x['video'] for x in r))
w=np.random.default_rng(16).multinomial(len(v),[1/len(v)]*len(v),5000)
def sample(key):return score(w@np.array([np.sum([stats(x,key) for x in r if x['video']==g],0) for g in v]))
for b in ['200 E5 + programme SVM','252 E5 SVM']:
 print(b,np.quantile(sample(k)-sample(b),[.025,.975]))
for g in ['drama','reality','music','all']:
 q=[x for x in r if g=='all' or x['genre']==g];print(g,len(q),score(np.sum([stats(x,k) for x in q],0)),sum(set(x['truth'])==set(x['predictions'][k]) for x in q))
print([x['predictions'][k] for x in r if len(x['predictions'][k])>1])
print(len(set(z for x in r for z in x['truth'])))
