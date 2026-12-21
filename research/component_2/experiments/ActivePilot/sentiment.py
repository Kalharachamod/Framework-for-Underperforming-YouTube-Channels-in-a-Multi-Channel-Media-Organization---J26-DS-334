from compare import *
idx=list(alltr)+list(test)
rows=[raw[i] for i in idx]
T=[r['text'] for r in rows]
E=E[idx]
train=np.arange(len(alltr));dev=np.arange(len(alltr),len(idx))
D=D[idx];d=(D>0).astype(int)
forms=sorted({k for i in idx for k in pairs[i]})
Y=np.array([[int(k in pairs[i]) for k in forms] for i in idx])
def aggregate(z):
 return np.column_stack([z[:,[t[0]==c for t in forms]].any(1) for c in sorted(set(t[0] for t in forms))])
def metrics(task,ev,z):
 if task=='demand':
  y=d[ev]
  tp=int((y*z).sum());fp=int(z.sum())-tp;fn=int(y.sum())-tp
  return dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/(tp+fn),F1=f1_score(y,z))
 y=Y[ev];active=y.any(0)
 return dict(target=f1_score(aggregate(y),aggregate(z),average='micro'),F1=f1_score(y,z,average='micro'),macro=f1_score(y[:,active],z[:,active],average='macro',zero_division=0),exact=int((y==z).all(1).sum()),multi=int((z.sum(1)>1).sum()))
targets=sorted(set(t[0] for t in forms))
A=aggregate(Y).astype(int)
assert np.array_equal(A.sum(1),Y.sum(1))
sgn=np.array([t[1] for t in forms])
def lr(x,t,y,q):
 if len(set(y[t]))==1:return np.full(len(q),y[t[0]])
 return LogisticRegression(class_weight='balanced',random_state=7,max_iter=1500).fit(x[t],y[t]).predict(x[q])
def scores(x,t,y,q,balanced=True):
 s=np.full((len(q),y.shape[1]),-np.inf)
 for j,col in enumerate(y[t].T):
  if col.sum()==0:continue
  if col.min()==1:s[:,j]=1;continue
  clf=LinearSVC(class_weight='balanced' if balanced else None,random_state=7,max_iter=3000)
  s[:,j]=clf.fit(x[t],col).decision_function(x[q])
 return s
def fitmore(t,q):
 def tf(seq,**kw):
  return TfidfVectorizer(sublinear_tf=True,**kw).fit([seq[i] for i in t]).transform(seq)
 c=tf(T,analyzer='char',ngram_range=(2,5),min_df=2)
 p=tf([r['programme'] for r in rows],token_pattern=r'.+')
 h=tf([r['title'] for r in rows],analyzer='char',ngram_range=(3,5),min_df=2)
 e=csr_matrix(normalize(E-E[t].mean(0)))
 ep=hstack([e,.35*p],format='csr')
 hy=hstack([c,e],format='csr')
 ctx=hstack([hy,.6*p,.5*h],format='csr')
 base=scores(ep,t,Y,q,False)
 z=base>=0
 z[np.arange(len(q)),base.argmax(1)]=True
 yield 'Original',z
 joint=scores(ctx,t,Y,q)
 z=joint>=0
 z[np.arange(len(q)),joint.argmax(1)]=True
 yield 'Weighted',z
 # Factor target detection and sentiment. Learn a pooled sentiment classifier
 # over training pairs, with one hot target identity as extra context.
 ri,ci=np.nonzero(Y[t])
 target_id=np.array([targets.index(forms[j][0]) for j in ci])
 x=hstack([hy[t[ri]],csr_matrix(np.eye(len(targets))[target_id])],format='csr')
 pol=LinearSVC(class_weight='balanced',random_state=7,max_iter=3000).fit(x,sgn[ci])
 pooled=np.full_like(joint,-np.inf)
 for j,k in enumerate(targets):
  xx=hstack([hy[q],csr_matrix(np.eye(len(targets))[[j]*len(q)])],format='csr')
  margins=pol.decision_function(xx)
  for l,b in enumerate(pol.classes_):
   if k+b in forms and Y[t,forms.index(k+b)].sum():pooled[:,forms.index(k+b)]=margins[:,l]
 ta=scores(ctx,t,A,q)
 many=lr(ctx,t,(A.sum(1)>1).astype(int),q)
 for name,s,rule in [('Constrained',joint,'joint'),('Separate',pooled,'targets'),('Count gate',pooled,'count'),('Blended',pooled+joint,'targets')]:
  pred=np.zeros_like(joint,dtype=bool)
  for i in range(len(q)):
   used=set()
   order=np.argsort(-joint[i]) if rule=='joint' else np.argsort(-ta[i])
   for j in order:
    if rule=='joint':
     k=forms[j][0];score=joint[i,j];col=j
    else:
     k=targets[j];score=ta[i,j]
     col=max((l for l,v in enumerate(forms) if v[0]==k),key=lambda l:s[i,l])
    if used and (len(used)>=1+many[i] if rule=='count' else score<0):break
    if k in used or (used and (k=='U' or 'U' in used)):continue
    used.add(k);pred[i,col]=True
  yield name,pred

res={}
for key,z in fitmore(train,dev):
 if z.ndim<2:continue
 res[key]=metrics('pairs',dev,z)
 print(key,res[key])
Path('sentiment.json').write_text(json.dumps(res,indent=2))
