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
def lr(x,t,y,q):
 if len(set(y[t]))==1:return np.full(len(q),y[t[0]])
 return LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500).fit(x[t],y[t]).predict(x[q])
def scores(x,t,y,q,balanced=True):
 s=np.full((len(q),y.shape[1]),-np.inf)
 for j,col in enumerate(y[t].T):
  if col.sum()==0:continue
  if col.min()==1:s[:,j]=1;continue
  clf=LinearSVC(class_weight='balanced' if balanced else None,random_state=7,max_iter=3000)
  s[:,j]=clf.fit(x[t],col).decision_function(x[q])
 return s
def fitmore(t,q):
 def tf(seq,**kw):
  return TfidfVectorizer(sublinear_tf=True,**kw).fit([seq[i] for i in t]).transform(seq)
 c=tf(T,analyzer='char',ngram_range=(2,5),min_df=2)
 p=tf([r['programme'] for r in rows],token_pattern=r'.+')
 h=tf([r['title'] for r in rows],analyzer='char',ngram_range=(3,5),min_df=2)
 e=csr_matrix(normalize(E-E[t].mean(0)))
 ep=hstack([e,.35*p],format='csr')
 hy=hstack([c,e],format='csr')
 ctx=hstack([hy,.6*p,.5*h],format='csr')
 gate=lr(hy,t,d,q)
 sub=lr(hy,t[d[t]==1],D,q)
 yield 'Single stage',lr(hy,t,D,q)
 yield 'Two stage',gate*sub
 yield 'Two stage SVM',LinearSVC(class_weight='balanced',random_state=7).fit(hy[t],d[t]).predict(hy[q])*sub
 base=scores(ep,t,Y,q,False)
 z=base>=0
 z[np.arange(len(q)),base.argmax(1)]=True
 yield 'Original',z
 joint=scores(ctx,t,Y,q)
 z=joint>=0
 z[np.arange(len(q)),joint.argmax(1)]=True
 yield 'Weighted',z
 # Factor target detection and sentiment. Learn a pooled sentiment classifier
 # over training pairs, with one hot target identity as extra context.
 ri,ci=np.nonzero(Y[t])
 target_id=np.array([targets.index(forms[j][0]) for j in ci])
 x=hstack([hy[t[ri]],csr_matrix(np.eye(len(targets))[target_id])],format='csr')
 pol=LinearSVC(class_weight='balanced',random_state=7,max_iter=3000).fit(x,sgn[ci])
 pooled=np.full_like(joint,-np.inf)
 for j,k in enumerate(targets):
  xx=hstack([hy[q],csr_matrix(np.eye(len(targets))[[j]*len(q)])],format='csr')
  margins=pol.decision_function(xx)
  for l,b in enumerate(pol.classes_):
   if k+b in forms and Y[t,forms.index(k+b)].sum():pooled[:,forms.index(k+b)]=margins[:,l]
 ta=scores(ctx,t,A,q)
 many=lr(ctx,t,(A.sum(1)>1).astype(int),q)
 for name,s,rule in [('Constrained',joint,'joint'),('Separate',pooled,'targets'),('Count gate',pooled,'count'),('Blended',pooled+joint,'targets')]:
  pred=np.zeros_like(joint,dtype=bool)
  for i in range(len(q)):
   used=set()
   order=np.argsort(-joint[i]) if rule=='joint' else np.argsort(-ta[i])
   for j in order:
    if rule=='joint':
     k=forms[j][0];score=joint[i,j];col=j
    else:
     k=targets[j];score=ta[i,j]
     col=max((l for l,v in enumerate(forms) if v[0]==k),key=lambda l:s[i,l])
    if used and (len(used)>=1+many[i] if rule=='count' else score<0):break
    if k in used or (used and (k=='U' or 'U' in used)):continue
    used.add(k);pred[i,col]=True
  yield name,pred
res={}
for split,ev in [('dev',dev),('grouped',train)]:
 folds=[dev] if split=='dev' else [train[b] for _,b in GroupKFold(5,shuffle=True,random_state=20261216).split(train,groups=V[train])]
 pred={}
 for te in folds:
  tr=train[~np.isin(V[train],V[te]) & ~np.isin(N[train],N[te])]
  for name,z in fitmore(tr,te):
   pred.setdefault(name,np.full_like(d if z.ndim==1 else Y,-1))[te]=z
  print(split,len(tr),flush=True)
 res[split]={}
 for name,z in pred.items():
  z=z[ev];assert z.min()>=0
  if z.ndim==1:
   v=metrics('demand',ev,(z>0).astype(int))
   v.update(per_class=f1_score(D[ev],z,labels=range(4),average=None,zero_division=0).tolist(),confusion=confusion_matrix(D[ev],z,labels=range(4)).tolist())
  else:
   v=metrics('pairs',ev,z)
   m=Y[ev].sum(1)>1
   v.update(multiHits=int(((aggregate(z).sum(1)>1)&m).sum()),multiExact=int((z[m]==Y[ev][m]).all(1).sum()),multiPred=int((aggregate(z).sum(1)>1).sum()),multiF=f1_score(Y[ev][m],z[m],average='micro'),conflict=int(((aggregate(z).sum(1)!=z.sum(1))|((aggregate(z)[:,targets.index('U')])&(z.sum(1)>1))).sum()))
  res[split][name]=v
  print(name,round(v['F1'],3),flush=True)
 prior=read('metrics.json')[split]['models']
 for k,b in [('Two stage','demand Hybrid'),('Original','pairs E5+programme'),('Weighted','pairs Weighted context')]:
  assert abs(res[split][k]['F1']-prior[b]['1000']['F1'])<1e-8
 Path('followup.json').write_text(json.dumps(res,indent=2))
