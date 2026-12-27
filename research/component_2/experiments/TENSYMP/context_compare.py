"""Run from TENSYMP with path to absa_2k_v1. Reuse benchmark loading, folds, features and decoder."""
from pathlib import Path
src=Path('benchmark.py').read_text()
exec(src.split('def run(tr,te):')[0])
exec('def features(tr,te):'+src.split('def run(tr,te):')[1].split(' out=[]')[0]+' return ctx')
exec('def decode(s):\n'+''.join(l[1:]+'\n' for l in src[src.index('  z=np.zeros_like(s,bool)'):src.index('  out.append((m,z))')].splitlines())+' return z')
exec(next(l for l in src.splitlines() if l.startswith('def target(')))
from sklearn.linear_model import LogisticRegression,RidgeClassifier
from sklearn.svm import SVC
from sklearn.metrics.pairwise import rbf_kernel
import warnings
from sklearn.exceptions import ConvergenceWarning
warnings.simplefilter('error',ConvergenceWarning)
ref=np.load('oof_PRIVATE.npz')
assert np.array_equal(y,ref['y']) and list(ref['tags'])==tags and list(ref['ids'])==[r['id'] for r in a]
models={'Linear SVM':LinearSVC(C=1,dual=True,max_iter=4000,random_state=7,class_weight='balanced'),
'Logistic regression':LogisticRegression(C=1,solver='liblinear',max_iter=2000,random_state=7,class_weight='balanced'),
'Ridge':RidgeClassifier(alpha=1,solver='lsqr',tol=1e-5,class_weight='balanced'),
'RBF SVM':SVC(C=1,kernel='precomputed',class_weight='balanced')}
preds={k:np.zeros_like(y) for k in models}
for j,(tr,te) in enumerate(folds(np.arange(len(a)),5)):
 assert np.array_equal(np.sort(te),np.where(ref['fold']==j)[0])
 x=features(tr,te);n=len(tr)
 for name,clf in models.items():
  train,test=x[:n],x[n:]
  if name=='RBF SVM':
   gamma=1/(train.shape[1]*(train.multiply(train).mean()-train.mean()**2))
   K=rbf_kernel(x,train,gamma=gamma);train,test=K[:n],K[n:]
  def score(t):
   if t.min()==t.max():return np.full(len(te),1 if t[0] else -np.inf)
   return clf.fit(train,t).decision_function(test)
  preds[name][te]=decode(np.column_stack([score(t.astype(int)) for t in y[tr].T]))
  print(j,name,f1_score(y[te],preds[name][te],average='micro'),flush=True)
assert np.array_equal(preds['Linear SVM'],ref['pair'][3])
np.savez_compressed('context_compare_PRIVATE.npz',**preds)
