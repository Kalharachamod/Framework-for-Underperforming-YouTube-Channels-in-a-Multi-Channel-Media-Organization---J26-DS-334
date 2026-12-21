import sqlite3,json,collections,sys,os
from pathlib import Path
os.umask(0o077)
p=Path('../MainReview2000')
db=sqlite3.connect((p/'human_PRIVATE.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
a={i:[json.loads(z),l] for i,z,l in db.execute('select id,pairs,label from reviews join demand_reviews using(id)') if z and json.loads(z) and l}
queue=json.load(open(p/'comments_PRIVATE.json'))
ids=[r['id'] for r in queue[:1200]]
print(len(a),[i+1 for i,k in enumerate(ids) if k not in a])
ids=[r["id"] for r in queue if r["id"] in a][:1200];print([j+1 for j,r in enumerate(queue) if r["id"] in a and r["id"] not in ids],queue[1172]["programme"])
old=dict(json.load(open('../Curve1100/snapshot_PRIVATE.json')))
assert set(old)<=set(ids) and all(a[k]==v for k,v in old.items())
b={k:a[k] for k in list(old)+[i for i in ids if i not in old]}
assert len(b)==1200
raw=json.load(open(Path(sys.argv[1])/'sample.json'))
for role in ['train','dev','audit']:
 rs=[r for r in raw if r['role']==role]
 print(role,collections.Counter(b[r['id']][1] for r in rs if r['id'] in b),sum(r['id'] not in a for r in rs),[r['id'] for r in rs if r['id'] in b and b[r['id']][1]=='Unclear'])
print(collections.Counter(r['genre'] for r in raw if r['id'] in b))
json.dump(list(b.items()),open('snapshot_PRIVATE.json','x'))
