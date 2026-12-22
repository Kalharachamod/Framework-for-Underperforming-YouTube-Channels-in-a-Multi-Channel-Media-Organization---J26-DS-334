import os,sys
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_PROGRESS_BARS='1')
exec(Path('benchmark.py').read_text().split('allidx=')[0])
cache=np.load('oof_PRIVATE.npz')
assert list(cache['ids'])==[r['id'] for r in a] and np.array_equal(cache['d'],d)
splits=[]
for j,(tr,te) in enumerate(folds(np.arange(len(d)),5)):
 assert np.array_equal(te,np.flatnonzero(cache['fold']==j))
 splits.append((tr[d[tr]>=0],te[d[te]>=0]))
ok=d>=0
assert ok.sum()==1157 and d[ok].sum()==97
def save(name,p):
 assert np.isfinite(p[ok]).all()
 np.save(Path(__file__).parent/(name+'_PRIVATE.npy'),p)
 print(name,confusion_matrix(d[ok],p[ok]>0).ravel(),f1_score(d[ok],p[ok]>0))
