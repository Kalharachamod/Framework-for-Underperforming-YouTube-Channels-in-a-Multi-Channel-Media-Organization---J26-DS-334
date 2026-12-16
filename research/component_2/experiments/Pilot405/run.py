import sys,json,sqlite3,re,unicodedata,collections,os
from pathlib import Path
import numpy as np,sklearn
from scipy.sparse import hstack,csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.svm import LinearSVC
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import f1_score
os.umask(0o077)
D=Path(__file__).resolve().parent
b,a=map(Path,sys.argv[1:3])
def read(p):return json.loads(p.read_text())
rows=[]; emb=[]
for path,portal,n,file in [(b,D.parent/'MainReview2000',405,'comments_PRIVATE.json'),(a,a,52,'review100.json')]:
 data=read(path/'sample.json');idx={x['id']:j for j,x in enumerate(data)}
 e=np.load(path/'e5.npy');assert e.shape==(len(data),384)
 snapshot=D/(str(n)+'_labels_PRIVATE.json')
 if not snapshot.exists():
  db=sqlite3.connect((portal/'human_PRIVATE.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
  labels={i:json.loads(p) for i,p in db.execute('select id,pairs from reviews')}
  selected=[(x['id'],labels[x['id']]) for x in read(portal/file) if x['id'] in labels][:n]
  assert len(selected)==n
  snapshot.write_text(json.dumps(selected))
 for i,y in read(snapshot):
  j=idx[i];r=data[j];assert y and all(len(z)==2 for z in y)
  rows.append(dict(r,y=y));emb.append(e[j])
assert len(rows)==len(set(r['comment_id'] for r in rows))==457
E=np.array(emb);assert np.isfinite(E).all()
T=[x['text'] for x in rows]
def norm(t):return re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',t).casefold()).strip('.!?…')
V=np.array([r['video_id'] for r in rows])
eligible=np.array([i for i in range(200) if V[i] not in set(V[405:])])
assert len(eligible)==181
portal=D.parent/'MainReview2000'
main=read(portal/'comments_PRIVATE.json')[:405]
assert all(r['id']==x['id'] and r['text']==x['text'] for r,x in zip(rows,main))
assert read(D/'405_labels_PRIVATE.json')[:200]==read(D.parent/'Pilot252/200_labels_PRIVATE.json')
classes=sorted({v for r in rows for v in r['y']})
Y=np.array([[int(z in x['y']) for z in classes] for x in rows])
models=['Most frequent','TF-IDF LR','TF-IDF SVM','E5 LR','E5 SVM','E5 + programme LR','E5 + programme SVM']
pred={(n,k):np.zeros_like(Y) for n in [200,252,405,457] for k in models}
folds=np.zeros(457,int)
for f,(_,ev) in enumerate(GroupKFold(5,shuffle=True,random_state=20261216).split(eligible,groups=V[eligible]),1):
 test=eligible[ev];folds[test]=f
 for n in [200,252,405,457]:
  limit=200 if n in (200,252) else 405
  videos=set(V[test]);texts={norm(T[i]) for i in test}
  train=np.array([i for i in range(limit) if V[i] not in videos and norm(T[i]) not in texts]+(list(range(405,457)) if n in (252,457) else []))
  print(f,n,len(train))
  assert not set(V[test])&set(V[train])
  assert not {norm(T[i]) for i in train}&{norm(T[i]) for i in test}
  y=Y[train]
  pred[n,models[0]][test,y.sum(0).argmax()]=1
  def tf(seq,**kw):
   return TfidfVectorizer(sublinear_tf=True,**kw).fit([seq[i] for i in train]).transform(seq)
  X=hstack([tf(T,token_pattern=r'(?u)\S+',ngram_range=(1,2)),tf(T,analyzer='char',ngram_range=(2,5),min_df=2)],format='csr')
  e=normalize(E-E[train].mean(0))
  pr=tf([r['programme'] for r in rows],token_pattern=r'.+')
  for k,x in zip(['TF-IDF','E5','E5 + programme'],[X,e,hstack([csr_matrix(e),pr*.35],format='csr')]):
   for m in ['LR','SVM']:
    scores=np.full((len(test),len(classes)),-np.inf)
    for j,t in enumerate(y.T):
     if t.sum()==0:continue
     if t.min()==1:scores[:,j]=1;continue
     clf=LogisticRegression(C=1,solver='liblinear',random_state=7,max_iter=1500) if m=='LR' else LinearSVC(C=1,random_state=7,max_iter=3000)
     scores[:,j]=clf.fit(x[train],t).decision_function(x[test])
    out=scores>=0
    out[np.arange(len(test)),scores.argmax(1)]=True
    pred[n,k+' '+m][test]=out
 print(f,len(test),len(train),flush=True)
assert np.array_equal(np.where(folds)[0],eligible)
def assess(ids,z):
 y=Y[ids];p=z[ids];keep=y.sum(0)>0
 micro=lambda y,p:f1_score(y,p,average='micro',zero_division=0)
 def target(t):return np.array([t[:,[a.startswith(v) for a in classes]].any(1) for v in sorted(set(a[0] for a in classes))]).T
 return [round(x,4) for x in [micro(y,p),f1_score(y[:,keep],p[:,keep],average='macro',zero_division=0),micro(target(y),target(p))]]+[int((y==p).all(1).sum()),int((p.sum(1)>1).sum())]
result={}
for n,k in pred:
 s=assess(eligible,pred[n,k]);print(n,k,s);result[str(n)+' '+k]=s
print('gold',Y[eligible].sum(),(Y[eligible].sum(1)>1).sum(),len(set(V[eligible])),dict(zip(classes,Y[eligible].sum(0).tolist())))
print('versions',sklearn.__version__)
(D/'metrics.json').write_text(json.dumps(result,indent=2))
(D/'oof_PRIVATE.json').write_text(json.dumps([dict(id=x['id'],video=x['video_id'],genre=x['genre'],fold=int(folds[i]),truth=x['y'],predictions={str(n)+' '+k:np.array(classes)[z[i]>0].tolist() for (n,k),z in pred.items()} if folds[i] else {}) for i,x in enumerate(rows)],indent=1))


old=read(D.parent/'Pilot252/oof_PRIVATE.json')
assert all(folds[i]==old[i]['fold'] for i in range(200))
assert all(result[k]==v for k,v in read(D.parent/'Pilot252/metrics.json').items())
print('Matched original folds and metrics')
