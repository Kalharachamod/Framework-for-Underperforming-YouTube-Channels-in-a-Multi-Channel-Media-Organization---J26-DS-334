import os,sys,json,collections
from pathlib import Path
D=Path(__file__).resolve().parents[2]/'outputs'/'absa_2k_v1'
sys.path.insert(0,str(D/'local_lib'))
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import MultiLabelBinarizer,normalize
from sklearn.svm import LinearSVC
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import f1_score
from scipy.sparse import hstack,csr_matrix
import numpy as np
a=json.loads((D/'labels_PRIVATE.json').read_text())
tr,dv,au=[np.array([i for i,r in enumerate(a) if r['role']==s]) for s in ['train','dev','audit']]
assert list(map(len,[tr,dv,au]))==[1600,300,100]
X=[r['text'] for r in a]
def tf(x,**kw):
 v=TfidfVectorizer(sublinear_tf=True,**kw).fit([x[i] for i in tr])
 return v.transform(x)
w=tf(X,token_pattern=r'(?u)\S+',ngram_range=(1,2),min_df=2)
c=tf(X,analyzer='char',ngram_range=(2,5),min_df=2,max_features=40000)
g=tf([r['genre'] for r in a])
e=np.load(D/'e5.npy')
e=normalize(e-e[tr].mean(0))
b=hstack([w,c],format='csr')
f=hstack([b,csr_matrix(e),g*.35],format='csr')
ml=MultiLabelBinarizer().fit([a[i]['pairs'] for i in tr])
Y=ml.transform([a[i]['pairs'] for i in tr])
def fit(m,x):
 p=[]
 for y in Y.T:
  m.fit(x[tr],y)
  p.append(m.decision_function(x) if hasattr(m,'decision_function') else m.predict_proba(x)[:,1])
 return np.array(p).T
def decode(z,t):
 return [list(ml.classes_[s>=t]) or [ml.classes_[s.argmax()]] for s in z]
def metrics(idx,p):
 r={}
 for key,fun in [('pairs',lambda s:s),('target',lambda s:s[0]),('polarity',lambda s:s[1])]:
  y,z=[[{fun(u) for u in v} for v in h] for h in [[a[i]['pairs'] for i in idx],[p[i] for i in idx]]]
  enc=MultiLabelBinarizer().fit(y+z)
  yy,zz=enc.transform(y),enc.transform(z)
  for avg in ['micro','macro']:
   r[key+'_'+avg]=round(float(f1_score(yy,zz,labels=np.flatnonzero(yy.sum(0)),average=avg,zero_division=0) if avg=='macro' else f1_score(yy,zz,average=avg)),4)
  if key=='pairs':r['exact']=float(np.mean([i==j for i,j in zip(y,z)]))
 return r
results={};pred={}
def record(name,z,steps):
 vals=[(metrics(dv,decode(z,t))['pairs_micro'],t) for t in steps]
 score,t=max(vals)
 pred[name]=decode(z,t)
 results[name]={'threshold':t,'dev_micro':score}
 print(name,score,flush=True)
prob=[.2,.3,.4,.5,.6,.7]
sv=[-.7,-.5,-.3,-.1,0,.1]
lr=LogisticRegression(C=8,max_iter=500,solver='liblinear',random_state=17)
s=LinearSVC(random_state=17)
record('majority',np.tile(np.eye(Y.shape[1])[Y.sum(0).argmax()],(len(a),1)),[.5])
for name,m,x,steps in [('word NB',ComplementNB(),w,prob),('word LR',lr,w,prob),('char LR',lr,c,prob),('char SVM',s,c,sv),('word+char SVM',s,b,sv),('E5 LR',lr,e,prob),('E5 SVM',s,e,sv),('fusion LR',lr,f,prob),('fusion SVM',s,f,sv)]:
 record(name,fit(m,x),steps)
for name,m in [('E5 trees',ExtraTreesClassifier(n_estimators=120,random_state=17,n_jobs=2)),('E5 MLP',MLPClassifier(hidden_layer_sizes=(96,),random_state=17,max_iter=180))]:
 m.fit(e[tr],Y)
 z=m.predict_proba(e)
 if isinstance(z,list):z=np.array([h[:,1] for h in z]).T
 record(name,z,prob)
try:
 from xgboost import XGBClassifier
 record('E5 XGBoost',fit(XGBClassifier(n_estimators=35,max_depth=3,n_jobs=2,tree_method='hist',max_bin=32,random_state=17),e),prob)
except Exception as er: print(str(er)[:200])
record('vote',np.mean([ml.transform(pred[k]) for k in ('word+char SVM','E5 LR','fusion LR')],axis=0),[.33,.5,.99])
winner=max(results,key=lambda k:results[k]['dev_micro'])
for k,p in pred.items():results[k]['audit']=metrics(au,p)
(D/'scores.json').write_text(json.dumps(dict(chosen=winner,results=results),indent=2))
(D/'audit_predictions_PRIVATE.json').write_text(json.dumps({str(a[i]['id']):{k:p[i] for k,p in pred.items()} for i in au}))
print(winner,results[winner])
