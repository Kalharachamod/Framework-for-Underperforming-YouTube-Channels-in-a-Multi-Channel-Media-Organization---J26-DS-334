from shared import *
import csv
from sklearn.metrics import average_precision_score
root=Path(__file__).parent
scores={'Selected-SVM':cache['pred'][-1]}
for name in ['setfit-32-17','setfit-full-head-17']:
 scores[name]=np.load(root.parent/'compare10'/(name+'_PRIVATE.npy'))
for key in ['small','full']:
 h=np.full(len(d),np.nan)
 for j,(_,te) in enumerate(splits):
  data=np.load(root/f'fold{j}_PRIVATE.npz')
  assert np.array_equal(data['te'],te) and np.array_equal(data['labels'],d[te])
  h[te]=data[key]
 scores['official-'+key]=h
uniq,inv=np.unique(v,return_inverse=True)
weights=np.random.default_rng(17).multinomial(len(uniq),np.ones(len(uniq))/len(uniq),5000)
def counts(m):return weights@np.bincount(inv,weights=m.astype(float))
T=counts(d==1)
boots={}
with open(root/'results.csv','w') as out,open(root/'folds.csv','w') as ff:
 w=csv.writer(out);wf=csv.writer(ff)
 w.writerow('model tn fp fn tp precision recall F1 macroF1 hits_at_118 mean_fold_AP'.split())
 wf.writerow('model fold n support tn fp fn tp F1 hits_at_budget'.split())
 for name,h in scores.items():
  assert np.isfinite(h[ok]).all()
  hits=0;aps=[]
  for j,(_,te) in enumerate(splits):
   pred=h[te]>0
   found=d[te[np.argsort(-h[te],kind='stable')[:int(np.ceil(.1*len(te)))]]].sum()
   hits+=found;aps.append(average_precision_score(d[te],h[te]))
   wf.writerow([name,j,len(te),d[te].sum(),*confusion_matrix(d[te],pred).ravel(),round(f1_score(d[te],pred),4),found])
  z=(h>0)&ok
  tn,fp,fn,tp=confusion_matrix(d[ok],z[ok]).ravel()
  w.writerow([name,tn,fp,fn,tp,*[round(float(q),4) for q in [tp/max(1,tp+fp),tp/(tp+fn),f1_score(d[ok],z[ok]),f1_score(d[ok],z[ok],average='macro'),hits,np.mean(aps)]]])
  boots[name]=2*counts(z&(d==1))/np.maximum(1,T+counts(z))
for model,base in [('official-small','setfit-32-17'),('official-full','setfit-full-head-17'),('official-full','Selected-SVM')]:
 print(model,'minus',base,'paired video bootstrap 95%',np.quantile(boots[model]-boots[base],[.025,.975]))
