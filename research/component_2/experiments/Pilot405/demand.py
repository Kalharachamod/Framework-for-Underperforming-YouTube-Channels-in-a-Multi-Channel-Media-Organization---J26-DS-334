from pathlib import Path
import json,sqlite3,os,sys,collections,re,unicodedata
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from sklearn.metrics import confusion_matrix,precision_recall_fscore_support
os.umask(0o077)
d=Path(__file__).resolve().parent
b=Path(sys.argv[1])
read=lambda f:json.loads(f.read_text())
idx={r['id']:i for i,r in enumerate(read(b/'sample.json'))}
o=read(d/'oof_PRIVATE.json')[:405]
v=np.array([r['video'] for r in o])
e=np.load(b/'e5.npy')[[idx[r['id']] for r in o]]
p=d/'demand_PRIVATE.json'
if not p.exists():
 db=sqlite3.connect((d.parent/'MainReview2000/human_PRIVATE.sqlite3').as_uri()+'?mode=ro',uri=True)
 labels=dict(db.execute('select id,label from demand_reviews'))
 p.write_text(json.dumps([[r['id'],labels[r['id']]] for r in o]))
pairs=read(p)
assert [i for i,l in pairs]==[r['id'] for r in o]
print(collections.Counter(l for i,l in pairs))
assert all(l in ['No content demand','Explicit content request','Implicit content request','Content change preference'] for i,l in pairs)
y=np.array([int(l!='No content demand') for i,l in pairs])
pred=np.full(405,-1)
t=[re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',r['text']).casefold()).strip('.!?…') for r in read(d.parent/'MainReview2000/comments_PRIVATE.json')[:405]]
for a,b in GroupKFold(5,shuffle=True,random_state=20261216).split(e,groups=v):
 assert not set(v[a])&set(v[b])
 testtext={t[i] for i in b}
 a=np.array([i for i in a if t[i] not in testtext])
 x=normalize(e-e[a].mean(0))
 pred[b]=LogisticRegression(class_weight='balanced',C=1,random_state=7).fit(x[a],y[a]).predict(x[b])
assert pred.min()>=0
print(confusion_matrix(y,pred),precision_recall_fscore_support(y,pred,average='binary'),len(set(v)))
(d/'demand_oof_PRIVATE.json').write_text(json.dumps(pred.tolist()))
q=[r for r in o if r['fold']]
vs=sorted(set(r['video'] for r in q))
w=np.random.default_rng(16).multinomial(len(vs),[1/len(vs)]*len(vs),5000)
def boot(n):
 stats=np.zeros((len(vs),2))
 for r in q:
  z=set(r['predictions'][str(n)+' E5 + programme SVM']);a=set(r['truth'])
  stats[vs.index(r['video'])]+=[2*len(z&a),len(z)+len(a)]
 s=w@stats
 return s[:,0]/s[:,1]
print(np.quantile(boot(405)-boot(200),[.025,.975]),np.quantile(boot(457)-boot(252),[.025,.975]))
