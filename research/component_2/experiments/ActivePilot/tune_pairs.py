from compare import *
from scipy.special import expit
keep=list(alltr)+list(test)
E=E[keep];rows=[raw[i] for i in keep];tags=sorted(set(k for i in keep for k in pairs[i]))
Y=np.array([[k in pairs[i] for k in tags] for i in keep])
tr=np.arange(len(alltr));dev=np.arange(len(alltr),len(rows));video=V[keep];norm=np.array([norm(r) for r in rows])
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
res={}
for k,z in models.items():
 res[k]=dict(F1=f1_score(ref,z,average='micro'),macro=f1_score(ref[:,active],z[:,active],average='macro',zero_division=0),exact=int((ref==z).all(1).sum()))
print(res)
Path('pair_tuning.json').write_text(json.dumps(res,indent=2))
