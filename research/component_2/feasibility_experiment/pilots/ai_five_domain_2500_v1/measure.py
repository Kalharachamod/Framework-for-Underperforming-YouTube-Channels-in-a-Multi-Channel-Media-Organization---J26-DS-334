import numpy as np, json,collections
from pathlib import Path
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix
from sklearn.preprocessing import normalize
from scipy.sparse import hstack
D=Path(__file__).resolve().parents[2]/'outputs'/'ai_five_domain_2500_v1'
def read(p):return json.loads(p.read_text())
def save(name,x):
 with (D/name).open('x') as f:json.dump(x,f,ensure_ascii=False,indent=1)
code=dict(zip('ECIQTOSU',read(D.parent/'experiment_4g_xlmr_feasibility/colab_v1/bundle/configuration.json')['labels']))
print(code)
b=read(D/'sample.json')
g=read(D/'train_initial.json')
h=read(D/'eval_labels.json')
rev={}
for edits in read(D/'edits_PRIVATE.json'):
 for lab,ids in edits.items():
  for i in ids.split():
   assert i in g
   rev[i]=lab
assert set(g).isdisjoint(h) and len(g)==2000 and len(h)==500
for r in b:
 k=str(r['id'])
 r['origin']='assistant_eval' if k in h else 'assistant_reviewed' if k in rev else 'historical_teacher'
 r['ai_primary_signal']=code[(h|g|rev)[k]]
 r['human_verified']=False
save('labels_PRIVATE.json',b)
print('review',len(rev))
ix=np.array([r['role']=='train' for r in b])
texts=np.array([r['text'] for r in b])
dom=np.array([r['domain'] for r in b])
y=np.array([(h|g|rev)[str(r['id'])] for r in b])
raw=np.array([(h|g)[str(r['id'])] for r in b])
V=np.load(D/'e5.npy')[1500:]
X=normalize(V-V[ix].mean(axis=0))
F=hstack([TfidfVectorizer(analyzer=an,ngram_range=ng,sublinear_tf=True).fit(texts[ix]).transform(texts) for an,ng in [('word',(1,2)),('char',(2,5))]]).tocsr()
def lr(features,target):
 return LogisticRegression(C=5,class_weight='balanced',max_iter=500).fit(features[ix],target[ix]).predict(features[~ix])
preds={'ordinary':np.repeat('O',500),'TFIDF_raw':lr(F,raw),'TFIDF':lr(F,y),'E5':lr(X,y),'combined':lr(hstack([F,X]).tocsr(),y)}
def metrics(a,b):
 p,r,f,n=precision_recall_fscore_support(a,b,labels=list(code),zero_division=0)
 return dict(accuracy=accuracy_score(a,b),macro_f1=f.mean(),present_macro_f1=f[n>0].mean(),n=int(len(a)),correct=int(sum(a==b)),actual_requests=int(sum(a=='E')),predicted_requests=int(sum(b=='E')),correct_requests=int(sum((a=='E')&(b=='E'))),classes={code[k]:[float(i),float(j),float(l),int(o)] for k,i,j,l,o in zip(code,p,r,f,n)},confusion=confusion_matrix(a,b,labels=list(code)).tolist())
results={}
for name,p in preds.items():
 results[name]={}
 for domain in ['all']+sorted(set(dom)):
  mask=(dom[~ix]==domain) if domain!='all' else np.ones(len(p),dtype=bool)
  res=metrics(y[~ix][mask],p[mask])
  results[name][domain]=res
  if domain=='all' or name=='combined':print(name,domain,res['correct'],round(res['macro_f1'],4),res['actual_requests'],res['predicted_requests'],res['correct_requests'])
save('scores.json',results)
print('train',collections.Counter(y[ix]),'eval',collections.Counter(y[~ix]))
for d in sorted(set(dom)):print(d,collections.Counter(y[dom==d]))
