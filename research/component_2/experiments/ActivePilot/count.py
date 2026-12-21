from compare import *
from scipy.special import expit
keep=list(alltr)+list(test)
E=E[keep];rows=[raw[i] for i in keep];tags=sorted(set(k for i in keep for k in pairs[i]))
Y=np.array([[k in pairs[i] for k in tags] for i in keep])
tr=np.arange(len(alltr));dev=np.arange(len(alltr),len(rows));video=V[keep];norm=np.array([norm(r) for r in rows])
def metrics(z):
 ref=Y[dev];active=ref.any(0)
 return dict(F1=f1_score(ref,z,average='micro'),macro=f1_score(ref[:,active],z[:,active],average='macro',zero_division=0),exact=int((ref==z).all(1).sum()))
def tf(key,**kw):
 seq=[r[key] for r in rows]
 return TfidfVectorizer(**kw).fit([seq[i] for i in tr]).transform(seq)
text=tf('text',analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True)
other=hstack([normalize(E-E[tr].mean(0)),.6*tf('programme',token_pattern=r'.+'),.5*tf('title',analyzer='char',ngram_range=(3,5),min_df=2)],format='csr')
x=hstack([text,other],format='csr')
def lr(weight='balanced'):return LogisticRegression(class_weight=weight,solver='liblinear',random_state=17,max_iter=1000)
def linear(A,B,yy,wt):
 scores=np.full((B.shape[0],yy.shape[1]),-np.inf)
 for j,t in enumerate(yy.T):
  if t.any():scores[:,j]=lr(wt).fit(A,t).decision_function(B)
 return scores
zz={}
types=sorted(set(t[0] for t in tags))
yt=np.column_stack([Y[:,[t[0]==k for t in tags]].any(1) for k in types])
target=linear(x[tr],x[dev],yt[tr],'balanced')
ix,jx=np.where(Y[tr])
onehot=np.eye(len(types))
sents=np.array([t[1] for t in tags])
from sklearn.linear_model import LogisticRegression as LR
shared=LR(class_weight='balanced',max_iter=400,random_state=17).fit(hstack([x[tr[ix]],onehot[[types.index(tags[j][0]) for j in jx]]]),sents[jx])
# Bound output count using train-only frequency of multiple targets and a binary classifier.
multiple=yt[tr].sum(1)>1
countScore=lr('balanced').fit(x[tr],multiple).decision_function(x[dev])
typed=np.full((len(dev),len(types)),-1)
for j,k in enumerate(types):
 cols=np.flatnonzero([t[0]==k for t in tags])
 a=tr[yt[tr,j]]
 if not len(a):continue
 true=sents[cols][Y[a][:,cols].argmax(1)]
 allp=shared.predict_proba(hstack([x[dev],np.tile(onehot[j],(len(dev),1))]))
 allp[:,~np.isin(shared.classes_,np.unique(true))]=0
 typed[:,j]=[tags.index(k+t) for t in shared.classes_[allp.argmax(1)]]
out={}
for name,ranking in [('Balanced target + count',target),('Plain target + count',linear(x[tr],x[dev],yt[tr],None))]:
 z=np.zeros_like(Y[dev])
 for i,row in enumerate(ranking):
  for j in np.argsort(-row):
   if z[i].any() and types[j]=='U':continue
   assert typed[i,j]>=0
   z[i,typed[i,j]]=True
   if types[j]=='U' or z[i].sum()>=1+int(countScore[i]>0):break
 print(name,metrics(z))
 out[name]=z
np.savez('count_PRIVATE.npz',**out)
Path('pair_count.json').write_text(json.dumps({k:metrics(z) for k,z in out.items()},indent=2))
