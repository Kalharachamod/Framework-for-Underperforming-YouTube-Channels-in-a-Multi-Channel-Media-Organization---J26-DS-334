from shared import *
import csv
from sklearn.metrics import average_precision_score
root=Path(__file__).parent
pilot=read('../ContextPilot2000/AI_labels_PRIVATE.json')
lookup={r['id']:r['demand'] for r in pilot}
assert len(lookup)==len(pilot)==2000
ai=np.array([{'No content demand':0,'Unclear':-1,'Explicit content request':1,'Implicit content request':1,'Content change preference':1}[lookup[r['id']]] for r in a])
print('archived abstentions on clear set:',sum(ai[ok]<0),'counted as no flag')
scores=dict(zip(['Programme','Characters','Hybrid','Context','Nested'],cache['pred']))
for m in ['frozen-full','frozen-32-17','setfit-32-17','setfit-full-head-17','xlmr']:
 path=root/(m+'_PRIVATE.npy')
 if path.exists():scores[m]=np.load(path)
scores['Archived Codex']=ai
with (root/'comparison.csv').open('w') as out:
 w=csv.writer(out);w.writerow('model tn fp fn tp precision recall F1 macroF1 requests_at_118 mean_fold_AP'.split())
 for name,h in scores.items():
  assert np.isfinite(h[ok]).all()
  flag=h[ok]>0
  tn,fp,fn,tp=confusion_matrix(d[ok],flag).ravel()
  found=sum(d[i[np.argsort(-h[i],kind='stable')[:int(np.ceil(.1*len(i)))]]].sum() for _,i in splits)
  ap=np.mean([average_precision_score(d[i],h[i]) for _,i in splits])
  stats=[name,tn,fp,fn,tp,*[round(float(q),3) for q in (tp/max(1,tp+fp),tp/(tp+fn),f1_score(d[ok],flag),f1_score(d[ok],flag,average='macro'))]]
  if name!='Archived Codex':stats.extend([found,round(float(ap),3)])
  else:stats.extend(['NA','NA'])
  w.writerow(stats)
assert len(scores)==11, "complete both runs before reporting"
uniq,inv=np.unique(v,return_inverse=True)
weights=np.random.default_rng(17).multinomial(len(uniq),np.ones(len(uniq))/len(uniq),5000)
def count(mask):return weights@np.bincount(inv,weights=mask.astype(float))
truth=count(d==1)
def boot(p):
 f=(p>0)&ok
 return 2*count(f&(d==1))/np.maximum(1,truth+count(f))
b={k:boot(p) for k,p in scores.items()}
with open(root/'intervals.csv','w') as out:
 w=csv.writer(out)
 w.writerow(['model','F1_low','F1_high','delta_vs_nested_low','delta_vs_nested_high'])
 for k,z in b.items():
  w.writerow([k,*np.round(np.quantile(z,[.025,.975]),4),*np.round(np.quantile(z-b['Nested'],[.025,.975]),4)])
with open(root/'folds.csv','w') as out:
 w=csv.writer(out);w.writerow(['model','fold','n','support','tn','fp','fn','tp','F1'])
 for name,h in scores.items():
  for j,(_,ix) in enumerate(splits):
   w.writerow([name,j,len(ix),sum(d[ix]),*confusion_matrix(d[ix],h[ix]>0).ravel(),round(f1_score(d[ix],h[ix]>0),4)])
