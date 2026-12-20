"""Use the project venv. From Pilot1000 run python run.py /path/to/absa_2k_v1."""
import os
os.environ.update(OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',OMP_NUM_THREADS='1')
import json,re,unicodedata,sys,collections
from pathlib import Path
import numpy as np, sklearn
from scipy.sparse import hstack,csr_matrix
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import normalize
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits
limits=threadpool_limits(1)
B=Path(sys.argv[1])
read=lambda p:json.loads(Path(p).read_text())
a=dict(read('snapshot_PRIVATE.json'))
old=dict(read('../Pilot405/405_labels_PRIVATE.json'))
assert len(a)==1000 and len(old)==405 and all(a[i][0]==v for i,v in old.items())
assert all(a[i][1]==d for i,d in read('../Pilot405/demand_PRIVATE.json'))
pools={405:set(old),802:set(list(a)[:802]),1000:set(a)}
assert pools[405]<pools[802]<pools[1000]
raw=read(B/'sample.json')
assert len(set(r['comment_id'] for r in raw))==2000
idx=[j for j,r in enumerate(raw) if r['id'] in a and r['role'] in ('train','dev')]
rows=[raw[j] for j in idx]
portal={r['id']:r['text'] for r in read('../MainReview2000/comments_PRIVATE.json')}
assert all(r['text']==portal[r['id']] for r in rows)
E=np.load(B/'e5.npy')[idx]
V=np.array([r['video_id'] for r in rows])
T=[r['text'] for r in rows]
N=np.array([re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',t).casefold()).strip('.!?…') for t in T])
train,dev=[np.array([i for i,r in enumerate(rows) if r['role']==s]) for s in ['train','dev']]
assert not set(V[train])&set(V[dev]) and not set(N[train])&set(N[dev])
assert not set(V)&{r['video_id'] for r in raw if r['role']=='audit'}
pairs,labels=zip(*(a[r['id']] for r in rows))
assert set(labels)=={'Explicit content request','Implicit content request','Content change preference','No content demand'}
d=np.array([int(x!='No content demand') for x in labels])
forms=sorted(set(t for ts in pairs for t in ts))
Y=np.array([[t in ts for t in forms] for ts in pairs],int)
assert all(len(ts)==len(set(t[0] for t in ts)) and ts for ts in pairs)
def aggregate(z):
 return np.column_stack([z[:,[t[0]==c for t in forms]].any(1) for c in sorted(set(t[0] for t in forms))])
def metrics(task,ev,z):
 if task=='demand':
  y=d[ev]
  tp=int((y*z).sum());fp=int(z.sum())-tp;fn=int(y.sum())-tp
  return dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/(tp+fn),F1=f1_score(y,z))
 y=Y[ev];active=y.any(0)
 return dict(target=f1_score(aggregate(y),aggregate(z),average='micro'),F1=f1_score(y,z,average='micro'),macro=f1_score(y[:,active],z[:,active],average='macro',zero_division=0),exact=int((y==z).all(1).sum()),multi=int((z.sum(1)>1).sum()))
from sklearn.metrics import confusion_matrix
names=['No content demand','Explicit content request','Implicit content request','Content change preference']
D=np.array([names.index(x) for x in labels])
targets=sorted(set(t[0] for t in forms))
A=aggregate(Y).astype(int)
assert np.array_equal(A.sum(1),Y.sum(1))
sgn=np.array([t[1] for t in forms])
# Fixed unlabeled pool features from training texts only. No dev texts used for feature fitting.
c=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit([T[i] for i in train]).transform(T)
x=hstack([c,normalize(E-E[train].mean(0))],format='csr')
def model(t):
 return LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500).fit(x[t],d[t])
r=collections.defaultdict(list)
for seed in range(30):
 ids=np.random.default_rng(seed).permutation(train)
 ini,pool=ids[:200],ids[200:]
 score=model(ini).decision_function(x[pool])
 top=pool[np.argsort(-score)]
 uncertain=pool[np.argsort(abs(score))]
 for k,sel in [('half_random',np.r_[top[:50],pool[~np.isin(pool,top[:50])][:50]]),('random',pool[:100]),('uncertain',uncertain[:100]),('likely',top[:100]),('mixed',np.r_[top[:50],uncertain[~np.isin(uncertain,top[:50])][:50]])]:
  assert len(set(sel))==100
  res=metrics('demand',dev,model(np.r_[ini,sel]).predict(x[dev]))
  r[k].append([int(d[sel].sum()),res['F1'],res['precision'],res['recall']])
for k,v in r.items():print(k,np.mean(v,axis=0),np.min(v,axis=0)[0],np.max(v,axis=0)[0])
Path('acquisition.json').write_text(json.dumps(r))
