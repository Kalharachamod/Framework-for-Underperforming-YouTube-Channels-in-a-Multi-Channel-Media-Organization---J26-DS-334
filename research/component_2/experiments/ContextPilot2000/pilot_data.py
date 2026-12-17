"""Run from ContextPilot2000 with the absa_2k_v1 directory as argument."""
from pathlib import Path
import json,sys,re,unicodedata
import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from scipy.special import expit
B=Path(sys.argv[1])
raw=json.loads((B/'sample.json').read_text())
ann=json.loads(Path('AI_labels_PRIVATE.json').read_text())
assert len(raw)==len(ann)==2000 and all(a['id']==b['id'] and a['role']==b['role'] for a,b in zip(raw,ann))
keep=[i for i,r in enumerate(raw) if r['role'] in ('train','dev')]
E=np.load(B/'e5.npy')[keep]
rows=[raw[i] for i in keep]
tags=sorted(set(t for i in keep for t in ann[i]['pairs']))
Y=np.array([[t in ann[i]['pairs'] for t in tags] for i in keep])
tr,dev=[np.array([i for i,r in enumerate(rows) if r['role']==k]) for k in ('train','dev')]
video=np.array([r['video_id'] for r in rows])
norm=np.array([re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',r['text'].casefold())).strip('.!?…') for r in rows])
assert len(tr)==1600 and len(dev)==300
def decode(s):
 out=np.zeros(s.shape,bool)
 for i,row in enumerate(s):
  seen=set()
  for j in np.argsort(-row):
   if seen and row[j]<0:break
   t=tags[j][0]
   if t in seen or (seen and (t=='U' or 'U' in seen)):continue
   out[i,j]=True;seen.add(t)
 return out
assert not set(video[tr]) & set(video[dev]) and not set(norm[tr]) & set(norm[dev])
def metrics(z):
 ref=Y[dev];active=ref.any(0)
 f=f1_score(ref,z,average=None,zero_division=0)
 return [float(f[active].mean()),float(f1_score(ref,z,average='micro')),float((ref==z).all(1).mean()),int((f>0).sum()),int(z.sum())]
