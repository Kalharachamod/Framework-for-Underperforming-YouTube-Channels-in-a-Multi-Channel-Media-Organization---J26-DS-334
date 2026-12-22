from pathlib import Path
from collections import Counter
import json,sqlite3
root=Path('../ActivePilot')
def read(p):return json.loads(Path(p).read_text())
def reviews(db):
 with sqlite3.connect('file:'+str(db)+'?mode=ro',uri=True) as c:return {k for k, in c.execute('select distinct item from history')}
flag=reviews(root/'decisions_PRIVATE.sqlite3')|reviews(root/'decisions29_PRIVATE.sqlite3')
second=reviews(Path('../Reviewer300/final21_PRIVATE.sqlite3'))
print('selective',len(flag),'adjudication',len(second),'unique',len(flag|second))
A={r['id']:r['demand'] for r in read('../ContextPilot2000/AI_labels_PRIVATE.json')}
data=read(root/'after21_PRIVATE.json')
def metrics(label,items):
 for j in (1,2,3):
  counts=Counter((r[j]!='No content demand',A[r[0]] not in ['No content demand','Unclear']) for r in items if r[j]!='Unclear')
  tn,fp,fn,tp=[counts[i,k] for i in (0,1) for k in (0,1)]
  print(label,j,sum(counts.values()),tn,fp,fn,tp,round(2*tp/(2*tp+fp+fn),3))
metrics('all',data)
metrics('excluding reviews',[r for r in data if r[0] not in flag|second])
metrics('reviewed',[r for r in data if r[0] in flag|second])
other=read('../Reviewer300/second_PRIVATE.json')
metrics('second human',[(int(k),)+(v['Demand'],)*3 for k,v in other.items()])
print('final reference vs AI',Counter((r[3],A[r[0]]) for r in data if r[3]!='No content demand'))
