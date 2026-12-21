import os
os.environ.update(OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',OMP_NUM_THREADS='1',TOKENIZERS_PARALLELISM='false',HF_HUB_OFFLINE='1')
from pathlib import Path
exec(Path('report_round1.py').read_text().split('with sqlite3.connect')[0])
times={}; pairs={ids[k]:v[0] for k,v in a.items()}
for rnd,sel in enumerate([one,two],1):
 with sqlite3.connect(f'file:round{rnd}/human_PRIVATE.sqlite3?mode=ro',uri=True) as con:
  data=con.execute('select id,pairs,label,seconds from reviews join demand_reviews using(id) left join elapsed using(id) order by id').fetchall()
 assert len(data)==100 and set(ids[k] for k,*_ in data)==set(sel['order'])
 f=Path(f'round{rnd}/frozen_PRIVATE.json')
 if not f.exists():write(f,data)
 assert read(f)==list(map(list,data))
 for k,p,l,s in data:
  labels[ids[k]]=l;times[ids[k]]=s;pairs[ids[k]]=json.loads(p)
for arm in arms:extra[arm]=one['arms'][arm]+two['arms'][arm]
K=['No content demand','Explicit content request','Implicit content request','Content change preference','Unclear']
alltr=np.array([i for i in labels if raw[i]['role']=='train'])
D=np.array([K.index(labels[i]) if i in labels and raw[i]['role']!='audit' else -1 for i in range(len(raw))])
train=alltr[D[alltr]<4];test=np.array(ev)
assert len(train)==1165 and max(D[test])<4
for key in [norm,lambda r:r['video_id'],lambda r:r['comment_id']]:assert not {key(raw[i]) for i in alltr}&{key(raw[i]) for i in test}
E=embedding
if __name__=='__main__':
 print(np.bincount(D[alltr]),np.bincount(D[test]))
 for arm,ix in extra.items():
  print(arm,np.bincount(D[ix]),np.median([times[i] for i in ix]))
