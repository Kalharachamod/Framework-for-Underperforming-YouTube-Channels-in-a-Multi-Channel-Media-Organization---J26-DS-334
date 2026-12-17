import json,sqlite3,collections
from pathlib import Path
from sklearn.metrics import cohen_kappa_score,f1_score
import numpy as np
import sys
B=Path(sys.argv[1])
rows=json.loads((B/'sample.json').read_text())
p=Path('../MainReview2000')
portal={x['id']:x['text'] for x in json.loads((p/'comments_PRIVATE.json').read_text())}
db=sqlite3.connect((p/'human_PRIVATE.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
human={i:(set(json.loads(tags)),d) for i,tags,d in db.execute('select id,pairs,label from reviews join demand_reviews using(id)')}
db.close()
a=json.loads(Path('AI_labels_PRIVATE.json').read_text())
pairs=[]
for x,y in zip(rows,a):
 i=x['id'];assert i==y['id'] and x['text']==portal[i]
 if i in human and y['role']=='train':
  pairs.append((*human[i],set(y['pairs']),y['demand']))
n=len(pairs)
h,d,g,e=zip(*pairs)
def targets(t):return set(v[0] for v in t)
def stats(f):
 a=[f(x) for x in h];b=[f(x) for x in g]
 return [sum(x==y for x,y in zip(a,b)),2*sum(len(x&y) for x,y in zip(a,b))/sum(len(x)+len(y) for x,y in zip(a,b))]
r=dict(n=n,targets=stats(targets),pairs=stats(set),demand=sum(x==y for x,y in zip(d,e)),kappa=cohen_kappa_score(d,e))
D={'Explicit content request','Implicit content request','Content change preference'}
assert set(d+e)<=D|{'No content demand','Unclear'}
r['binary']=dict(collections.Counter(('yes' if x in D else 'no')+'_'+('yes' if y in D else 'no') for x,y in zip(d,e) if 'Unclear' not in (x,y)))
print(r);Path('agreement.json').write_text(json.dumps(r,indent=2))
