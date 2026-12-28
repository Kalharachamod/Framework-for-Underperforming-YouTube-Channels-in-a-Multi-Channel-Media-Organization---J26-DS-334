import os
for key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS']:os.environ[key]='1'
import json,sys,collections,re,unicodedata
from pathlib import Path
import numpy as np, sklearn
from sklearn.metrics import f1_score,confusion_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import normalize
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import hstack,csr_matrix
from threadpoolctl import threadpool_limits
limits=threadpool_limits(1)
B=Path(sys.argv[1])
read=lambda p:json.loads(Path(p).read_text())
raw=read(B/'sample.json')
a=read('../ActivePilot/train36_PRIVATE.json')
ids={r['id']:j for j,r in enumerate(raw)}
ix=[ids[r['id']] for r in a]
rows=[raw[j] for j in ix]
assert len(set(ix))==len(rows)==1167 and all(r['role']=='train' for r in rows)
e=np.load(B/'e5.npy')[ix]
v=np.array([r['video_id'] for r in rows])
norm=np.array([re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',r['text']).casefold()).strip('.!?…') for r in rows])
d=np.array([{'No content demand':0,'Unclear':-1}.get(r['demand'],1) for r in a])
tags=sorted({k for r in a for k in r['pairs']})
y=np.array([[k in r['pairs'] for k in tags] for r in a])
print(sklearn.__version__,len(set(v)),len(tags),collections.Counter(r['programme'] for r in rows),collections.Counter(r['genre'] for r in rows),collections.Counter(r['channel'] for r in rows),flush=True)
def folds(idx,n):
 for t,b in GroupKFold(n,shuffle=True,random_state=17).split(idx,groups=v[idx]):
  tr,te=idx[t],idx[b];tr=tr[~np.isin(norm[tr],norm[te])]
  assert not set(v[tr])&set(v[te]) and not set(norm[tr])&set(norm[te])
  yield tr,te
def run(tr,te):
 idx=np.r_[tr,te];n=len(tr)
 def tf(field,**kw):
  texts=[rows[j][field] for j in idx]
  return TfidfVectorizer(sublinear_tf=True,**kw).fit(texts[:n]).transform(texts)
 c=tf('text',analyzer='char',ngram_range=(2,5),min_df=2)
 p=tf('programme',token_pattern=r'.+')
 h=tf('title',analyzer='char',ngram_range=(3,5),min_df=2)
 hy=hstack([c,normalize(e[idx]-e[tr].mean(0))],format='csr')
 ctx=hstack([hy,.6*p,.5*h],format='csr')
 out=[]
 for x in (p,c,hy,ctx):
  def score(l):
   mask=l>=0
   if len(np.unique(l[mask]))<2:return np.full(len(te),1 if l[mask][0] else -np.inf)
   return LogisticRegression(C=1,class_weight='balanced',random_state=7,max_iter=4000,solver='liblinear',tol=1e-6).fit(x[:n][mask],l[mask]).decision_function(x[n:])
  m=score(d[tr])
  s=np.array([score(col.astype(int)) for col in y[tr].T]).T
  z=np.zeros_like(s,bool)
  for j,u in enumerate(s):
   used=set()
   for k in np.argsort(-u):
    if used and u[k]<0:break
    t=tags[k][0]
    if t in used or (used and ('U' in used or t=='U')):continue
    used.add(t);z[j,k]=True
  out.append((m,z))
 return np.stack([r[0] for r in out]),np.stack([r[1] for r in out])
def df(i,m):
 ok=d[i]>=0
 return f1_score(d[i][ok],m[ok]>0,zero_division=0)
def pf(i,z):return f1_score(y[i],z,average='micro')
allidx=np.arange(len(a));pred=np.zeros((5,len(a)));pair=np.zeros((5,*y.shape),bool);fold=np.full(len(a),-1)
for j,(tr,te) in enumerate(folds(allidx,5)):
 inn=list(folds(tr,3));val=[run(t,b) for t,b in inn]
 q=np.concatenate([b for t,b in inn])
 M,Z=[np.concatenate(r,axis=1) for r in zip(*val)]
 u=np.argmax([df(q,m) for m in M]);w=np.argmax([pf(q,z) for z in Z])
 m,z=run(tr,te);pred[:,te]=np.concatenate([m,m[[u]]]);pair[:,te]=np.concatenate([z,z[[w]]]);fold[te]=j
 print(j,len(tr),len(te),sum(d[te]==1),u,w,df(te,m[u]),pf(te,z[w]),flush=True)
assert min(fold)==0
np.savez('lr_oof_PRIVATE.npz',ids=[r['id'] for r in a],tags=tags,y=y,d=d,fold=fold,pred=pred,pair=pair)
def target(z):return np.column_stack([z[:,[k[0]==t for k in tags]].any(1) for t in sorted(set(k[0] for k in tags))])
for name,m,z in zip(['Programme','Char','Hybrid','Context','Nested'],pred,pair):
 ok=d>=0
 print(name,confusion_matrix(d[ok],m[ok]>0).ravel(),df(allidx,m),f1_score(d[ok],m[ok]>0,average='macro'),f1_score(target(y),target(z),average='micro'),pf(allidx,z),f1_score(y,z,average='macro',zero_division=0),sum((y==z).all(1)))
