"""Use the project venv. From Curve1200 run python curve.py /path/to/absa_2k_v1."""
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
assert len(a)==1200 and len(old)==405 and all(a[i][0]==v for i,v in old.items())
assert all(a[i][1]==d for i,d in read('../Pilot405/demand_PRIVATE.json'))
old1000=dict(read('../Pilot1000/snapshot_PRIVATE.json'))
assert all(a[i]==v for i,v in old1000.items())
pools={405:set(old),802:set(list(a)[:802]),1000:set(old1000),1100:set(dict(read('../Curve1100/snapshot_PRIVATE.json'))),1200:set(a)}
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
assert set(labels)=={'Unclear','Explicit content request','Implicit content request','Content change preference','No content demand'}
d=np.array([int(x not in ('No content demand','Unclear')) for x in labels])
forms=sorted(set(t for ts in pairs for t in ts))
Y=np.array([[t in ts for t in forms] for ts in pairs],int)
assert all(len(ts)==len(set(t[0] for t in ts)) and ts for ts in pairs)
def aggregate(z):
 return np.column_stack([z[:,[t[0]==c for t in forms]].any(1) for c in sorted(set(t[0] for t in forms))])
def fit(tr,te):
 def tf(seq,**kw):
  return TfidfVectorizer(sublinear_tf=True,**kw).fit([seq[i] for i in tr]).transform(seq)
 c=tf(T,analyzer='char',ngram_range=(2,5),min_df=2)
 p=tf([r['programme'] for r in rows],token_pattern=r'.+')
 h=tf([r['title'] for r in rows],analyzer='char',ngram_range=(3,5),min_df=2)
 e=csr_matrix(normalize(E-E[tr].mean(0)))
 ep=hstack([e,.35*p],format='csr')
 hy=hstack([c,e],format='csr')
 ctx=hstack([hy,.6*p,.5*h],format='csr')
 for name,x in [('Hybrid',hy)]:
  model=LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500)
  clear=tr[np.array(labels)[tr]!='Unclear']
  assert 'Unclear' not in np.array(labels)[te]
  yield 'demand',name,model.fit(x[clear],d[clear]).predict(x[te])
 for name,x,weight in [('E5+programme',ep,None),('Weighted context',ctx,'balanced')]:
  s=np.full((len(te),len(forms)),-np.inf)
  for j,t in enumerate(Y[tr].T):
   if not t.any():continue
   if t.all():s[:,j]=1;continue
   s[:,j]=LinearSVC(class_weight=weight,random_state=7,max_iter=3000).fit(x[tr],t).decision_function(x[te])
  z=s>=0
  z[np.arange(len(te)),s.argmax(1)]=1
  yield 'pairs',name,z
def metrics(task,ev,z):
 if task=='demand':
  y=d[ev]
  tp=int((y*z).sum());fp=int(z.sum())-tp;fn=int(y.sum())-tp
  return dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/(tp+fn),F1=f1_score(y,z))
 y=Y[ev];active=y.any(0)
 return dict(target=f1_score(aggregate(y),aggregate(z),average='micro'),F1=f1_score(y,z,average='micro'),macro=f1_score(y[:,active],z[:,active],average='macro',zero_division=0),exact=int((y==z).all(1).sum()),multi=int((z.sum(1)>1).sum()))
fixed=lambda ids:np.array([i for i in ids if rows[i]['id'] in old1000])
fitpool=train
train,dev=fixed(train),fixed(dev)
assert len(train)==811 and len(dev)==146
res={'sklearn':sklearn.__version__,'available':{str(n):[len(ids),int(d[ids].sum())] for n,pool in pools.items() for ids in [[j for j in fitpool if rows[j]['id'] in pool]]}}
print(res)
for split,ev in [('dev',dev),('grouped',train)]:
 folds=[dev] if split=='dev' else [train[b] for _,b in GroupKFold(5,shuffle=True,random_state=20261216).split(train,groups=V[train])]
 s=res[split]=dict(n=len(ev),videos=len(set(V[ev])),positive=int(d[ev].sum()),multi=int((Y[ev].sum(1)>1).sum()),active=int(Y[ev].any(0).sum()),models={},delta={})
 print(split,s,flush=True)
 pred={}
 for n,pool in pools.items():
  sizes=[]
  for te in folds:
   badv=set(V[te]);badt=set(N[te])
   tr=np.array([i for i in fitpool if rows[i]['id'] in pool and V[i] not in badv and N[i] not in badt])
   sizes.append(len(tr))
   for task,name,z in fit(tr,te):
    dest=pred.setdefault((task,name,n),np.full_like(d if task=='demand' else Y,-1))
    assert (dest[te]==-1).all()
    dest[te]=z
  s[str(n)]=sizes
  print(n,sizes,flush=True)
 groups,g=np.unique(V[ev],return_inverse=True)
 w=np.random.default_rng(73).multinomial(len(groups),np.ones(len(groups))/len(groups),5000)
 for (task,name,n),z in pred.items():
  out=z[ev];assert out.min()>=0
  key=task+' '+name
  v=s['models'].setdefault(key,{})
  v[str(n)]=metrics(task,ev,out)
  if n!=1200:continue
  y=(d if task=='demand' else Y)[ev].reshape(len(ev),-1)
  def boot(k):
   z=pred[task,name,k][ev].reshape(len(ev),-1)
   numerator=w@np.bincount(g,weights=(2*y*z).sum(1))
   denom=w@np.bincount(g,weights=(y+z).sum(1))
   return numerator/np.where(denom,denom,np.nan)
  latest=boot(1200)
  s['delta'][key]={str(k):np.nanquantile(latest-boot(k),[.025,.975]).tolist() for k in [405,802,1000,1100]}
  print(key,[round(v[str(k)]['F1'],3) for k in pools])
 Path('metrics.json').write_text(json.dumps(res,indent=2))

prior=read('../Curve1100/metrics.json')
for sp in ('dev','grouped'):
 for name,table in res[sp]['models'].items():
  for n in ('405','802','1000','1100'):
   for key,v in table[n].items():
    assert abs(prior[sp]['models'][name][n][key]-v)<1e-7,(sp,name,n,key)
print('Earlier metrics reproduced')
