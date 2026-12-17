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
def fit(a,b):
 assert not set(video[a])&set(video[b])
 a=a[~np.isin(norm[a],norm[b])]
 def tf(key,**kw):
  texts=[r[key] for r in rows]
  return TfidfVectorizer(**kw).fit([texts[i] for i in a]).transform(texts)
 x=hstack([tf('text',analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True),normalize(E-E[a].mean(0)),.6*tf('programme',token_pattern=r'.+'),.5*tf('title',analyzer='char',ngram_range=(3,5),min_df=2)],format='csr')
 xa,xb=x[a],x[b]
 s=np.full((2,len(b),len(tags)),-np.inf)
 for j,y in enumerate(Y[a].T):
  if y.any():
   for k,w in enumerate([None,'balanced']):
    s[k,:,j]=LogisticRegression(class_weight=w,solver='liblinear',max_iter=1000,random_state=17).fit(xa,y).decision_function(xb)
 return s
oof=np.full((2,*Y.shape),np.nan)
for f,(a,b) in enumerate(GroupKFold(5,shuffle=True,random_state=17).split(tr,groups=video[tr])):
 oof[:,tr[b]]=fit(tr[a],tr[b])
 print('fold',f+1,flush=True)
assert not np.isnan(oof[:,tr]).any()
def tune(s):
 p=expit(s[tr]); y=Y[tr]
 grid=np.arange(1,19)/20
 z=p[None,:,:]>=grid[:,None,None]
 fs=2*(z&y).sum(1)/np.maximum(1,z.sum(1)+y.sum(0))
 cut=grid[len(grid)-1-np.argmax(fs[::-1],axis=0)]
 cut[y.sum(0)<5]=.5
 return np.log(cut/(1-cut))
cuts=[tune(o) for o in oof]
scores=fit(tr,dev)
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
models={'Original':decode(scores[0]),'Balanced':decode(scores[1]),'Tuned':decode(scores[0]-cuts[0]),'Balanced + tuned':decode(scores[1]-cuts[1])}
ref=Y[dev]; active=ref.any(0)
old=json.loads(Path('results.json').read_text())['models']['Char + E5 + programme + title']
assert np.isclose(f1_score(ref,models['Original'],average='micro'),old['pair_micro'])
assert np.isclose(f1_score(ref[:,active],models['Original'][:,active],average='macro'),old['pair_macro'])
vs,iv=np.unique(video[dev],return_inverse=True)
w=np.random.default_rng(17).multinomial(len(vs),np.ones(len(vs))/len(vs),3000)[:,iv].astype(float)
r=w@ref
metrics={};per={}
for m,z in models.items():
 tp=w@(ref&z);den=r+w@z
 boot=np.column_stack([(2*tp/np.maximum(1,den))[:,active].mean(1),2*tp.sum(1)/den.sum(1)])
 if m=='Original':base=boot
 per[m]=f1_score(ref,z,average=None,zero_division=0)
 metrics[m]=[per[m][active].mean(),f1_score(ref,z,average='micro'),(ref==z).all(1).mean(),int((per[m]>0).sum()),int(z.sum()),*np.quantile(boot-base,[.025,.975],axis=0).T.flatten()]
 print(m,np.round(metrics[m],4))
print('dev videos, pairs, tags',len(vs),ref.sum(),active.sum())
print('tags, train/dev counts, F1:')
for j,t in enumerate(tags):
 if active[j]:print(t,Y[tr,j].sum(),ref[:,j].sum(),np.round([x[j] for x in per.values()],2))
def table(cols,lines):
 return '| '+' | '.join(cols)+' |\n|'+'---|'*len(cols)+'\n'+''.join('| '+' | '.join(str(x) for x in line)+' |\n' for line in lines)
report="""# Target–sentiment imbalance pilot

AI annotations only. No human files used. The original scores reproduced on the same development split. Each label combines one target with one sentiment. The input combines character TF-IDF, multilingual E5, programme and title. Demand classification is outside this test.

"""+table(['Model','Macro-F1','Micro-F1','Exact rows','Labels with hits','Predicted pairs'],[[m,*[f'{x:.3f}' for x in v[:3]],*v[3:5]] for m,v in metrics.items()])
report+=f"""
Development has {len(vs)} videos, {ref.sum()} reference pairs and {active.sum()} observed labels across 300 comments. Exact rows is the fraction of comments with the whole label set correct. Macro averages only labels present in development, matching the previous experiment. Micro includes all predictions.

## Paired differences from original, 95% intervals

"""+table(['Model','Macro-F1 change','Micro-F1 change'],[[m,f'{v[5]:+.3f} to {v[6]:+.3f}',f'{v[7]:+.3f} to {v[8]:+.3f}'] for m,v in list(metrics.items())[1:]])
report+="""
3,000 paired resamples of development videos, seed 17. Fixed label list with undefined F1 set to zero. Intervals are descriptive and sensitive to sparse labels. They omit training variation and repeated development comparisons.

## Protocol

1,600 training rows, 300 development, 100 audit excluded. Five video-grouped training folds with fold-specific vocabularies and embedding centring. Remove normalized text overlaps from each training partition. Independent logistic regressions with or without inverse-frequency class weighting. Tuned variants maximize each binary label's out-of-fold F1 on scores from 0.05 to 0.90 by 0.05, breaking ties upward. Keep 0.50 for fewer than five training positives. Decode by margin above threshold in log odds, retaining at least one label, at most one sentiment per target, and Unspecified alone. No human accuracy claims.

## Per-pair F1

See [label key](guide.md). Low support makes estimates unstable.

"""+table(['Code','Train','Dev',*models],[[t,Y[tr,j].sum(),ref[:,j].sum(),*[f'{x[j]:.3f}' for x in per.values()]] for j,t in enumerate(tags) if active[j]])
Path('Imbalance.md').write_text(report)
