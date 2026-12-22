from binary_review import *
def latest(batch):
 with sqlite3.connect(f'file:decisions{batch}_PRIVATE.sqlite3?mode=ro',uri=True) as con:
  return con.execute('select item,decision,version from history where version in (select max(version) from history group by item) order by item').fetchall()
assert [list(x) for x in latest('')]==read(snap)
r=latest('29')
assert len(r)==29 and {k for k,l,v in r}==set(map(int,re.findall('<b>Item (\\d+)',Path('Check29_PRIVATE.html').read_text())))
d=rev.copy()
for k,l,v in r:
 i=ids[k];assert i in train and D[i]==0
 d[i]=K.index(l)
f=Path('training82_PRIVATE.json')
obj=[[raw[i]['id'],K[D[i]],K[d[i]]] for i in alltr]
if not f.exists():write(f,obj)
assert read(f)==obj
print(np.bincount(d[alltr]))
scores=fit(alltr[d[alltr]<4],test,d)
prev=read('binary_scores.json');p=np.load('binary_predictions_PRIVATE.npz')
lines=['# Demand review checkpoint · 22 December 2026','','Training only. Two selective reviews covered 53 disagreements and 29 earlier negatives. Both the original and revised demand values are retained by item ID. The second review yielded three demands and one unclear item. Its targeted sample cannot estimate the overall error rate.','','Training totals in label order — '+', '.join(f'{k} {int(sum(d[alltr]==i))}' for i,k in enumerate(K))+'. Exclude unclear for binary fitting. No audit scoring. The same 146 development comments contain only 11 positives. Repeated comparisons are exploratory.','','| Binary model | F1 after 53 | F1 after 82 | TP | FP | FN | Predictions changed |','|---|---:|---:|---:|---:|---:|---:|']
for k,s in scores.items():
 key='revised|pooled|'+k
 z=s>0;y=D[test]>0
 tn,fp,fn,tp=confusion_matrix(y,z).ravel()
 lines.append(f'| {k} | {prev[key][7]:.3f} | {f1_score(y,z):.3f} | {tp} | {fp} | {fn} | {sum(z!=p[key])} |')
Path('After82.md').write_text('\n'.join(lines))
print('\n'.join(lines))
