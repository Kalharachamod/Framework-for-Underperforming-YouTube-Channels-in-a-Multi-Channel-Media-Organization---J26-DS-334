import sqlite3,json,sys,re,unicodedata,collections
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from scipy.sparse import hstack
B=Path(sys.argv[1])
read=lambda p:json.loads(Path(p).read_text())
a=dict(read('../Curve1200/snapshot_PRIVATE.json'))
raw=read(B/'sample.json')
db=sqlite3.connect('file:../MainReview2000/human_PRIVATE.sqlite3?mode=ro',uri=True)
seen={i for i, in db.execute('select id from reviews union select id from demand_reviews')}
assert set(a)<=seen
cal=dict(read('../Pilot405/52_labels_PRIVATE.json'))
calvid={r['video_id'] for r in read(B.parent/'context_500_v1/sample.json') if r['id'] in cal}
norm=lambda r:re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',r['text']).casefold()).strip('.!?…')
blocked=[r for r in raw if r['role']!='train']
vid={r['video_id'] for r in blocked}
texts={norm(r) for r in raw if r['role']!='train' or r['id'] in seen}
pool=[i for i,r in enumerate(raw) if r['role']=='train' and r['id'] not in seen]
clean=[i for i in pool if raw[i]['video_id'] not in vid|calvid and norm(raw[i]) not in texts]
q=np.array(list({norm(raw[i]):i for i in clean}.values()))
t=np.array([i for i,r in enumerate(raw) if r['role']=='train' and r['id'] in a and a[r['id']][1]!='Unclear'])
assert len(t)==966 and not vid & {raw[i]['video_id'] for i in t}
import random,hashlib
from sklearn.metrics import precision_recall_fscore_support
def write(path,obj):
 with Path(path).open('x') as f:json.dump(obj,f,ensure_ascii=False)
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
rng=random.Random(20261221)
ids={r['id']:i for i,r in enumerate(raw)}
embedding=np.load(B/'e5.npy')
check=[digest(p) for p in [B/'sample.json',B/'e5.npy','../Curve1200/snapshot_PRIVATE.json','../Pilot1000/snapshot_PRIVATE.json']]
arms=['random','active']
quota={'drama':19,'music':15,'reality':16}
f=Path('design_PRIVATE.json')
if not f.exists():
 assert len(q)==632
 pools=[[],[]]
 for g in quota:
  group=[int(i) for i in q if raw[i]['genre']==g]
  rng.shuffle(group)
  pools[0].extend(group[::2]);pools[1].extend(group[1::2])
 rng.shuffle(pools)
 write(f,dict(check=check,pools=dict(zip(arms,pools)),seed=20261221))
design=read(f)
assert design['check']==check
pools=design['pools']
assert not set(pools['random'])&set(pools['active'])
old=dict(read('../Pilot1000/snapshot_PRIVATE.json'))
ev=[i for i,r in enumerate(raw) if r['role']=='dev' and r['id'] in old]
assert len(ev)==146
labels={ids[k]:v[1] for k,v in a.items()}
pos=lambda l:l not in ('Unclear','No content demand')
def score(extra,candidates):
 train=list(t)+[i for i in extra if labels[i]!='Unclear']
 assert all(raw[i]['role']=='train' for i in train)
 c=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit([raw[i]['text'] for i in train])
 mu=embedding[train].mean(0)
 def x(idx):return hstack([c.transform([raw[i]['text'] for i in idx]),normalize(embedding[idx]-mu)],format='csr')
 m=LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500).fit(x(train),[pos(labels[i]) for i in train])
 z=m.predict(x(ev));y=np.array([pos(labels[i]) for i in ev])
 p,r,h,_=precision_recall_fscore_support(y,z,average='binary',zero_division=0)
 print('dev',len(train),'precision recall F1',np.round([p,r,h],3),'FP',sum(z&~y))
 return dict(zip(candidates,m.decision_function(x(candidates))))
extra={arm:[] for arm in arms}
score([],ev)
for rnd in (1,2):
 d=Path('round'+str(rnd));d.mkdir(exist_ok=True)
 path=d/'selection_PRIVATE.json'
 if not path.exists():
  rng=random.Random(20261221+rnd)
  selected={}
  for arm in arms:
   pool=[i for i in pools[arm] if i not in extra[arm]]
   assert set(pool)<=set(q),'Main queue changed. Reconcile before proceeding.'
   s=score(extra[arm],pool)
   picks=[]
   for g,n in quota.items():
    group=[i for i in pool if raw[i]['genre']==g]
    if arm=='random':chosen=rng.sample(group,n)
    else:
     k=round(.7*n)
     ranked=sorted(group,key=s.get,reverse=True)
     chosen=ranked[:k]+sorted(ranked[k:],key=lambda i:abs(s[i]))[:n-k]
    picks.extend(chosen)
   selected[arm]=picks
  order=selected['active']+selected['random']
  rng.shuffle(order)
  assert len(set(order))==100
  write(path,dict(order=order,arms=selected))
 sel=read(path)
 queue=[{k:raw[i][k] for k in ('id','programme','title','text')} for i in sel['order']]
 dest=d/'comments_PRIVATE.json'
 if not dest.exists():write(dest,queue)
 assert read(dest)==queue
 print(d,len(queue),'items',len({raw[i]['video_id'] for i in sel['order']}),'videos',len({x['programme'] for x in queue}),'programmes')
 database=d/'human_PRIVATE.sqlite3'
 if not database.exists():break
 with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as con:
  saved=dict(con.execute('select id,label from demand_reviews join reviews using(id)'))
  if len(saved)<100:
   print('Saved',len(saved));break
  assert set(saved)=={x['id'] for x in queue}
  for arm in arms:
   extra[arm]+=sel['arms'][arm]
   for i in sel['arms'][arm]:labels[i]=saved[raw[i]['id']]
   print(arm,collections.Counter(labels[i] for i in extra[arm]))
   score(extra[arm],ev)
