import sqlite3,json,sys,re,unicodedata,collections
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from scipy.sparse import hstack
B=Path(sys.argv[1])
read=lambda p:json.loads(Path(p).read_text())
a=dict(read('snapshot_PRIVATE.json'))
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
y=[a[raw[i]['id']][1]!='No content demand' for i in t]
c=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit([raw[i]['text'] for i in t])
e=np.load(B/'e5.npy');mu=e[t].mean(0)
def features(ids):return hstack([c.transform([raw[i]['text'] for i in ids]),normalize(e[ids]-mu)],format='csr')
score=LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500).fit(features(t),y).decision_function(features(q))
assert np.isfinite(score).all()
print('eligible',len(pool),len(q),'videos',len({raw[i]['video_id'] for i in q}),'calibration video overlap in held partitions',collections.Counter(r['role'] for r in blocked if r['video_id'] in calvid),'labels unreviewed',collections.Counter(r['role'] for r in blocked if r['id'] not in seen))
for ids in [q,q[np.argsort(-score)[:100]]]:print(collections.Counter(raw[i]['genre'] for i in ids),len(set(raw[i]['programme'] for i in ids)))
