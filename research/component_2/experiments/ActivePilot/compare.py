from data import *
from sklearn.model_selection import GroupKFold
from sklearn.metrics import confusion_matrix,f1_score
from sklearn.svm import LinearSVC
from sklearn.naive_bayes import ComplementNB
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
from scipy.sparse import csr_matrix
from threadpoolctl import threadpool_limits
limits=threadpool_limits(1)
V=np.array([r['video_id'] for r in raw])
def predict(tr,te,full):
 ix=np.r_[tr,te]; n=len(tr); y=D[tr];out={}
 def tf(field,lo,hi,word=False):
  vec=TfidfVectorizer(analyzer='word' if word else 'char',ngram_range=(lo,hi),min_df=2,sublinear_tf=True,token_pattern=r'\S+')
  texts=[raw[i][field] for i in ix]
  return vec.fit(texts[:n]).transform(texts)
 c=tf('text',2,5);w=tf('text',1,2,True);p=tf('programme',1,2,True);h=tf('title',3,5)
 e=csr_matrix(normalize(E[ix]-E[tr].mean(0)))
 hy=hstack([c,e],format='csr')
 ff={'Programme':p,'Word':w,'Character':c,'E5':e,'Hybrid':hy,'Hybrid+programme':hstack([hy,.6*p]),'Hybrid+title':hstack([hy,.5*h]),'Full':hstack([hy,.6*p,.5*h])}
 out['Majority']=np.zeros(len(te),int)
 def lr(b='balanced'):return LogisticRegression(class_weight=b,max_iter=1000,random_state=17)
 if isinstance(full,str):
  x=ff[full].tocsr();return lr().fit(x[:n],y>0).decision_function(x[n:])
 for name,x in ff.items():
  x=x.tocsr();u=x[:n];z=x[n:]
  for tag,make in [('LR',lr),('SVM',lambda:LinearSVC(class_weight='balanced',random_state=17,max_iter=4000))]:
   out[name+' '+tag]=make().fit(u,y).predict(z)
   gate=make().fit(u,y>0).predict(z)
   sub=lr().fit(u[y>0],y[y>0]).predict(z)
   out[name+' '+tag+' gate']=gate*sub
  if name in ['Full','Hybrid']:
   out[name+' plain']=lr(None).fit(u,y).predict(z)
   rng=np.random.default_rng(42)
   idx=np.hstack([rng.choice(np.flatnonzero(y==j),sum(y==0),replace=True) if j else np.flatnonzero(y==0) for j in range(4)])
   out[name+' oversampling']=lr(None).fit(u[idx],y[idx]).predict(z)
   out[name+' ensemble']=np.argmax(sum(lr().fit(mat[:n],y).predict_proba(mat[n:]) for mat in (c,e,x)),1)
   if full:
    margins=np.zeros(n)
    for ia,ib in GroupKFold(4).split(tr,groups=V[tr]):
     # Rebuild features inside threshold tuning folds
     margins[ib]=predict(tr[ia],tr[ib],name)
    thresholds=np.arange(-1.5,1.51,.25)
    cut=max(thresholds,key=lambda v:(f1_score(y>0,margins>=v),v))
    out[name+' tuned gate']=sub*(lr().fit(u,y>0).decision_function(z)>=cut)
 for key,m,x in [('Complement NB',ComplementNB(),c),('E5 nearest',KNeighborsClassifier(7,weights='distance',metric='cosine'),e),('E5 forest',RandomForestClassifier(n_estimators=150,random_state=17,class_weight='balanced'),e)]:
  out[key]=m.fit(x[:n],y).predict(x[n:])
 center=normalize(np.stack([np.asarray(e[:n][y==j].mean(0)).ravel() for j in range(4)]))
 out['E5 prototype']=np.asarray(e[n:]@center.T).argmax(1)
 return out
def stats(y,z):
 f=f1_score(y,z,labels=range(4),average=None,zero_division=0)
 b=confusion_matrix(y>0,z>0,labels=[False,True]);tn,fp,fn,tp=b.ravel()
 return dict(binary=f1_score(y>0,z>0),hits=int(tp),fp=int(fp),macro4=f.mean(),demand3=f[1:].mean(),explicit=f[1],implicit=f[2],change=f[3],matrix=confusion_matrix(y,z,labels=range(4)).tolist())
def report(name,idx,results):
 res={k:stats(D[idx],z) for k,z in results.items()}
 Path(name+'.json').write_text(json.dumps(res,indent=1))
 np.savez(name+'_PRIVATE.npz',**results)
 print(name,np.bincount(D[idx]))
 for k in sorted(res,key=lambda k:-res[k]['demand3'])[:6]:print(k,np.round(list(res[k].values())[:-1],3))
if __name__=='__main__':
 report('dev',test,predict(train,test,True))
 out={}
 for j,(_,b) in enumerate(GroupKFold(5,shuffle=True,random_state=20261221).split(t,groups=V[t])):
  te=t[b];bad=set(V[te]);txt={norm(raw[i]) for i in te}
  tr=np.array([i for i in t if V[i] not in bad and norm(raw[i]) not in txt])
  for k,z in predict(tr,te,False).items():out.setdefault(k,np.zeros(len(t),int))[b]=z
  print('fold',j)
 report('grouped',t,out)
