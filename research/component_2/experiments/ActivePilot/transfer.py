from compare import *
from scipy.sparse import vstack
from scipy.optimize import minimize
from scipy.special import softmax
def models(tr,te):
 y=D[tr];seq=[raw[i]['text'] for i in np.r_[tr,te]];n=len(y)
 v=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit(seq[:n])
 e=normalize(E[np.r_[tr,te]]-E[tr].mean(0))
 x=hstack([v.transform(seq),e],format='csr');u=x[:n];z=x[n:];res={}
 def lr():return LogisticRegression(class_weight='balanced',max_iter=1000)
 sub=lr().fit(u[y>0],y[y>0]).predict(z)
 for name,m in [('LR',lr()),('SVM',LinearSVC(class_weight='balanced',random_state=17))]:
  res[name]=m.fit(u,y).predict(z)
  res[name+' gate']=m.fit(u,y>0).predict(z)*sub
 res['Gold demand only']=sub
 return res
def augment(tr,te):
 y=D[tr];seq=[raw[i]['text'] for i in np.r_[tr,te]];n=len(y)
 v=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit(seq[:n])
 e=normalize(E[np.r_[tr,te]]-E[tr].mean(0))
 x=hstack([v.transform(seq),e],format='csr');u=x[:n];z=x[n:];res={}
 def lr():return LogisticRegression(class_weight='balanced',max_iter=1000)
 def alter(s):return ' '.join(re.sub(r'([.,!?…❤♥😂😍🥰🙏])',r' \1 ',re.sub(r'([!?.,])\1+',r'\1',s)).split())
 avoid={norm(raw[i]) for i in te}
 aug=[alter(s) for s in seq[:n]]
 ix=[i for i,s in enumerate(aug) if s!=seq[i] and norm({'text':s}) not in avoid]
 for method,mat in [('Duplicate',u[ix]),('Spacing',hstack([v.transform([aug[i] for i in ix]),e[ix]]))]:
  res[method]=lr().fit(vstack([u,mat]),np.r_[y,y[ix]]).predict(z)
 rng=np.random.default_rng(17)
 for method,noise in [('Feature control',0),('Feature noise',.03)]:
  mat=hstack([v.transform(seq[:n]),normalize(e[:n]+noise*rng.standard_normal(e[:n].shape))])
  res[method]=lr().fit(vstack([u,mat]),np.tile(y,2)).predict(z)
 for gamma in [0,2]:
  oh=np.eye(4)[y];wt=1/np.bincount(y)[y]/4
  def fn(theta):
   h=theta.reshape(-1,4);p=softmax(u@h[:-1]+h[-1],axis=1)
   s=p[np.arange(n),y].clip(1e-12,1-1e-12)
   a=wt*(1-s)**gamma
   grad=(p-oh)*(a*(1-gamma*s*np.log(s)/(1-s)))[:,None]
   return -a@np.log(s)+.0005*(h[:-1]**2).sum(),np.vstack([u.T@grad+.001*h[:-1],grad.sum(0)]).ravel()
  opt=minimize(fn,np.zeros((x.shape[1]+1)*4),jac=True,method='L-BFGS-B',options={'maxiter':120,'maxcor':4})
  print(gamma,opt.message)
  h=opt.x.reshape(-1,4);res['Focal '+str(gamma)]=(z@h[:-1]+h[-1]).argmax(1)
 return res
for typ in ['unseen_programme','seed_video','pooled_video']:
 idx=t if typ!='pooled_video' else train
 pr=np.array([raw[i]['programme'] for i in idx])
 folds=[np.where(pr==k)[0] for k in sorted(set(pr))] if typ=='unseen_programme' else [b for _,b in GroupKFold(5,shuffle=True,random_state=20261221).split(idx,groups=V[idx])]
 out={}
 for b in folds:
  te=idx[b];bad=set(V[te]);txt={norm(raw[i]) for i in te}
  tr=np.array([i for i in idx if V[i] not in bad and norm(raw[i]) not in txt])
  for k,z in models(tr,te).items():out.setdefault(k,np.zeros(len(idx),int))[b]=z
 oracle=out.pop('Gold demand only');p=D[idx]>0
 print(typ,'conditional',confusion_matrix(D[idx][p],oracle[p]))
 Path(typ+'_conditional.json').write_text(json.dumps(confusion_matrix(D[idx][p],oracle[p]).tolist()))
 report(typ,idx,out)
report('augmentation',test,augment(train,test))
