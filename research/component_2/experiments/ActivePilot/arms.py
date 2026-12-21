from compare import *
v,g=np.unique(V[test],return_inverse=True)
w=np.random.default_rng(20261221).multinomial(len(v),np.ones(len(v))/len(v),10000)
y=D[test]>0
boot={};res={}
for arm,ix in [('seed',[]),('random1',one['arms']['random']),('active1',one['arms']['active']),*extra.items(),('pooled',sum(extra.values(),[]))]:
 tr=np.r_[t,np.array([i for i in ix if D[i]!=4],dtype=int)]
 out=predict(tr,test,False)
 z=out['Hybrid LR gate']>0
 assert np.array_equal(z,np.array(list(score(ix,ev).values()))>=0)
 count=lambda a:w@np.bincount(g,weights=a,minlength=len(v))
 b=count(y)+count(z)
 boot[arm]=2*count(y&z)/np.where(b,b,np.nan)
 res[arm]={key:stats(D[test],out[key]) for key in ('Hybrid LR','Hybrid LR gate','Hybrid SVM gate')}
 print(arm,res[arm]['Hybrid LR gate'])
for arm in ['random','seed']:
 res['delta '+arm]=np.nanpercentile(boot['active']-boot[arm],[2.5,97.5]).tolist()
 print(arm,res['delta '+arm])
Path('arms.json').write_text(json.dumps(res,indent=2))
