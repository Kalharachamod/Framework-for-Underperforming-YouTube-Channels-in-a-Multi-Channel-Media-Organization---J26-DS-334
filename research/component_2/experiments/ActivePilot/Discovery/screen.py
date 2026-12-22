from pathlib import Path
import sys,json,re,unicodedata
import numpy as np
from scipy.sparse import hstack
from sklearn.preprocessing import normalize
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
threadpool_limits(1)
B=Path(sys.argv[1])
data=json.loads((B/'sample.json').read_text())
lab={k:l for k,o,l in json.loads(Path('../training82_PRIVATE.json').read_text()) if l!='Unclear'}
ix=[i for i,r in enumerate(data) if r['id'] in lab]
rows=[data[i] for i in ix]
assert len(ix)==1157 and all(r['role']=='train' for r in rows)
y=np.array([lab[r['id']]!='No content demand' for r in rows])
e=np.load(B/'e5.npy')[ix]
text=[r['text'] for r in rows]
v=np.array([r['video_id'] for r in rows])
n=np.array([re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',s).casefold()).strip('.!?…') for s in text])
scores={}
for train,test in GroupKFold(5,shuffle=True,random_state=20261221).split(y,groups=v):
 train=train[~np.isin(n[train],n[test])]
 assert not set(v[train])&set(v[test])
 c=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit([text[i] for i in train])
 x=hstack([c.transform(text),normalize(e-e[train].mean(0))],format='csr')
 m=LogisticRegression(class_weight='balanced',max_iter=1500,random_state=7).fit(x[train],y[train])
 scores.update({rows[i]['id']:float(s) for i,s in zip(test,m.decision_function(x[test]))})
assert len(scores)==1157
Path('scores_PRIVATE.json').write_text(json.dumps(scores))
print(sum(s>0 for s in scores.values()),sum(s>0 and lab[i]!='No content demand' for i,s in scores.items()))
