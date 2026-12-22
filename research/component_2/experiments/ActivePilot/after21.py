from binary_review import *
before=D.copy()
snap82=read('training82_PRIVATE.json')
assert {ids[k] for k,_,_ in snap82}==set(alltr)
for k,o,r in snap82:
 assert K[D[ids[k]]]==o
 before[ids[k]]=K.index(r)
second=read('../Reviewer300/second_PRIVATE.json')
expected={int(k) for k,r in second.items() if r['Demand']!=K[before[ids[int(k)]]]}
with sqlite3.connect('file:../Reviewer300/final21_PRIVATE.sqlite3?mode=ro',uri=True) as conn:
 changes=conn.execute('select item, original, decision,version from history where version in (select max(version) from history group by item)').fetchall()
assert len(changes)==21 and expected=={k for k,*_ in changes}
after=before.copy()
for k,o,r,v in changes:
 i=ids[k]
 assert i in alltr and K[before[i]]==o
 after[i]=K.index(r)
snapshot=[[k,o,r,K[after[ids[k]]]] for k,o,r in snap82]
f=Path('after21_PRIVATE.json')
if not f.exists():write(f,snapshot)
assert read(f)==snapshot
y=D[test]>0
assert len(test)==146 and sum(y)==11 and not set(test)&set(alltr)
lines=['# Demand detection after the 21 decisions','',f'{sum(before!=after)} of 21 decisions changed the prior training label. The 300 second reviews were drawn from the existing training set. No new examples were added. Original agreement estimates are unchanged.','']
def run(d):
 tr=alltr[d[alltr]<4]
 lines.append(' • '.join(f'{lab} {sum(d[alltr]==j)}' for j,lab in enumerate(K))+f'. Binary training size {len(tr)}.')
 return fit(tr,test,d)
old=run(before)
new=run(after)
lines+=['','Exploratory results on 146 previously used development comments with 11 demands. Same video-disjoint split and thresholds. F1 refers to the demand class except in the macro column. Audit set not scored.','','|Model|Prior F1|Updated F1|Macro F1|TP|FP|FN|Predictions changed|','|---|---:|---:|---:|---:|---:|---:|---:|']
for k,z in new.items():
 b=old[k]>0
 a=z>0
 tn,fp,fn,tp=confusion_matrix(y,a).ravel()
 lines.append(f'|{k}|{f1_score(y,b):.3f}|{f1_score(y,a):.3f}|{f1_score(y,a,average="macro"):.3f}|{tp}|{fp}|{fn}|{sum(a!=b)}|')
print(*lines,sep='\n')
Path('After21.md').write_text('\n'.join(lines)+'\n')
