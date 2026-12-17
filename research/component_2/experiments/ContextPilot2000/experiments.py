"""Run inside ContextPilot2000. Only uses input text, AI annotations and cached metadata."""
from check import parse
from pathlib import Path
import numpy as np, sys,json,re,unicodedata,collections,os,sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.metrics import f1_score, precision_recall_fscore_support
from sklearn.linear_model import LogisticRegression
from scipy.sparse import hstack
from datetime import datetime,timezone,timedelta
os.umask(0o077)
B=Path(sys.argv[1])
def read(f):return json.loads(f.read_text())
a=read(B/'sample.json')
labels={k:v for b in range(1,21) for k,v in parse(b).items()}
assert len(a)==len(labels)==len(set(x['comment_id'] for x in a))==2000
for b in range(20):
 last=None;lines=[]
 for x in a[b*100:b*100+100]:
  if last!=x['video_id']:
   lines.append(' '.join(['##',x['genre'],x['programme'],x['title']]));last=x['video_id']
  lines.append(str(x['id'])+' '+' '.join(x['text'].split()))
 assert '\n'.join(lines)+'\n'==Path(f'b{b+1:02}.txt').read_text()
dmap=dict(N='No content demand',E='Explicit content request',I='Implicit content request',C='Content change preference',X='Unclear')
out=[dict(id=r['id'],role=r['role'],source='Codex AI pilot only',pairs=labels[r['id']][0],demand=dmap[labels[r['id']][1]]) for r in a]
Path('AI_labels_PRIVATE.json').write_text(json.dumps(out,indent=1))
tr,dev,audit=[np.array([i for i,r in enumerate(a) if r['role']==s]) for s in ('train','dev','audit')]
for k in ['video_id','comment_id','text']:
 assert len(set(x[k] for x in a))==sum(len(set(a[i][k] for i in ids)) for ids in (tr,dev,audit))
T=[x['text'] for x in a]
n=[re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',t).casefold()).strip('.!?…') for t in T]
seen={n[i] for i in dev};tr=np.array([i for i in tr if n[i] not in seen])
D=np.array([labels[r['id']][1] for r in a])
print(sklearn.__version__, len(tr),len(dev),len(audit),collections.Counter(D),collections.Counter(D[dev]))
def tf(strings,**kw):
 v=TfidfVectorizer(**kw).fit([strings[i] for i in tr])
 return v.transform(strings)
X=tf(T,analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True)
e=np.load(B/'e5.npy');E=normalize(e-e[tr].mean(0))
P=tf([r['programme'] for r in a],token_pattern=r'.+')
H=tf([r['title'] for r in a],analyzer='char',ngram_range=(3,5),min_df=2)
hy=hstack([X,E],format='csr')
context=hstack([hy,.6*P,.5*H],format='csr')
models={'Programme only':P,'Char TF-IDF':X,'E5':E,'Char + E5':hy,'Char + E5 + programme':hstack([hy,.6*P],format='csr'),'Char + E5 + programme + title':context}
tags=sorted({z for r in out for z in r['pairs'] if r['role']!='audit'})
Y=np.array([[z in r['pairs'] for z in tags] for r in out])
def targets(y):return np.column_stack([y[:,[z[0]==t for z in tags]].any(1) for t in sorted({z[0] for z in tags})])
results={}
for name,x in models.items():
 scores=np.full((len(dev),len(tags)),-np.inf)
 for j,y in enumerate(Y.T):
  if y[tr].any():scores[:,j]=LogisticRegression(solver='liblinear',random_state=17,max_iter=1000).fit(x[tr],y[tr]).decision_function(x[dev])
 preds=np.zeros_like(scores,dtype=bool)
 for i,row in enumerate(scores):
  used=set()
  for j in np.argsort(-row):
   z=tags[j][0]
   if used and row[j]<0:break
   if z not in used and (not used or ('U' not in used and z!='U')):
    used.add(z);preds[i,j]=True
 ref=Y[dev];active=ref.any(0)
 res=dict(target_micro=f1_score(targets(ref),targets(preds),average='micro'),pair_micro=f1_score(ref,preds,average='micro'),pair_macro=f1_score(ref[:,active],preds[:,active],average='macro',zero_division=0))
 binary=np.isin(D,['E','I','C'])
 t=tr[D[tr]!='X'];q=dev[D[dev]!='X']
 yp=LogisticRegression(class_weight='balanced',solver='liblinear',random_state=17,max_iter=1000).fit(x[t],binary[t]).predict(x[q])
 pr,rec,f,_=precision_recall_fscore_support(binary[q],yp,average='binary',zero_division=0)
 res.update(precision=pr,recall=rec,demand_F1=f,selected=int(yp.sum()),hits=int((binary[q]&yp).sum()))
 results[name]=res
 print(name,*[round(float(v),3) for v in res.values()])
print('demand denominators',len(t),len(q),sum(binary[q]),'pair types',sum(active))
# Two-name demonstration on the 1,900 non-audit comments. Never infer from first name alone.
patterns={'Chamara Ranawaka':r'චාමර\s*ර[ණන]වක|chamara\s*ranawaka','Chamara Weerasinghe':r'චාමර\s*වීරසි(?:ං|න්)හ|chamara\s*(?:weerasingh[ae]|wirasinha)'}
hits=[]
for i in sorted([*tr,*dev]):
 r=a[i]
 if not (r['programme'].endswith('SPARSHA') and D[i] in ('E','I') and any(z.startswith('G') for z in out[i]['pairs'])): continue
 for guest,pattern in patterns.items():
  if not re.search(pattern,T[i],re.I):continue
  [(cid,txt,dt,u)]=[x for x in read(B/(r['video_id']+'.threads.json'))['rows'] if x[0]==r['comment_id']]
  assert u and txt==T[i]
  month=datetime.fromisoformat(dt.replace('Z','+00:00')).astimezone(timezone(timedelta(hours=5,minutes=30))).strftime('%Y-%m')
  hits.append((guest,r['id'],r['video_id'],u,month,D[i]))
gstats={}
for name in patterns:
 lines=[l for l in hits if l[0]==name]
 gstats[name]=dict(comments=len(lines),videos=len(set(l[2] for l in lines)),accounts=len(set(l[3] for l in lines)),months=dict(sorted(collections.Counter(l[4] for l in lines).items())),types=collections.Counter(l[5] for l in lines))
 print(name,gstats[name])
print('Unique across both',len(set(l[1] for l in hits)),len(set(l[3] for l in hits)))
Path('results.json').write_text(json.dumps(dict(models=results,guest_demo=gstats),indent=2))
