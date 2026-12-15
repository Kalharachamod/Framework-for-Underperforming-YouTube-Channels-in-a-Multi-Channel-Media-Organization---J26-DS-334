from pathlib import Path
import json,collections,numpy as np,re
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import hstack,csr_matrix
D=Path(__file__).resolve().parents[2]/'outputs'/'ai_five_domain_2500_v1'
A=D.parent/'experiment_4e_ai_training/v1'
def read(p):return json.loads(p.read_text())
def save(name,x):
 with (D/name).open('x') as f:json.dump(x,f,ensure_ascii=False,indent=1)
code=dict(zip('ECIQTOSU',read(D.parent/'experiment_4g_xlmr_feasibility/colab_v1/bundle/configuration.json')['labels']))
assert code['E']=='EXPLICIT_CONTENT_REQUEST' and code['O']=='ORDINARY_REACTION'
b=read(D/'sample.json')
old=read(A/'training_inputs.json')
labs={r['ai_row_id']:r['ai_primary_signal'] for f in A.glob('ai_labels_*.json') for r in read(f)}
y=[labs[x['ai_row_id']] for x in old]
assert not set(x['video_id'] for x in old)&set(x['video_id'] for x in b)
V=np.load(D/'e5.npy')
n=len(old)
X=normalize(V-V[:n].mean(axis=0))
vec=TfidfVectorizer(analyzer='char',ngram_range=(2,5),sublinear_tf=True)
Z=vec.fit_transform([r['comment_text'] for r in old])
M=vec.transform([r['text'] for r in b])
model=LogisticRegression(C=6,max_iter=600,class_weight='balanced')
model.fit(hstack([csr_matrix(X[:n]),Z]),y)
P=model.predict_proba(hstack([csr_matrix(X[n:]),M]))
guess=[list(code)[list(code.values()).index(model.classes_[j])] for j in P.argmax(axis=1)]
save('train_initial.json',{str(r['id']):g for r,g in zip(b,guess) if r['role']=='train'})
for domain in sorted(set(r['domain'] for r in b)):
 print(domain,collections.Counter(g for r,g in zip(b,guess) if r['role']=='train' and r['domain']==domain))
