from pathlib import Path
exec(Path('curve.py').read_text().split('res={')[0])
pr=np.array([r['programme'] for r in rows])
print(set(pr))
j=forms.index('R+')
stars=np.array(['Dream Star' in p or 'Little Star' in p for p in pr])
for p in sorted(set(pr[stars])):
 z=pr==p
 print(p,sum(z),Y[z,j].sum(),sum(z&(Y.sum(1)==1)&(Y[:,j]==1)))
pred=np.zeros_like(Y);base=pred.copy()
for _,b in GroupKFold(5,shuffle=True,random_state=20261216).split(train,groups=V[train]):
 te=train[b];badv=set(V[te]);badt=set(N[te])
 tr=np.array([i for i in fitpool if V[i] not in badv and N[i] not in badt])
 for i in te:
  q=tr[pr[tr]==pr[i]]
  base[i,Y[q if len(q) else tr].sum(0).argmax()]=1
 for task,name,z in fit(tr,te):
  if name=='Weighted context':pred[te]=z
for idx in (train,train[stars[train]],train[~stars[train]]):
 print(len(idx),Y[idx,j].sum(),metrics('pairs',idx,pred[idx]),metrics('pairs',idx,base[idx]))
 print('without R+',f1_score(np.delete(Y[idx],j,1),np.delete(pred[idx],j,1),average='micro'), 'TP', (Y[idx]*pred[idx]).sum(),(Y[idx,j]*pred[idx,j]).sum())
