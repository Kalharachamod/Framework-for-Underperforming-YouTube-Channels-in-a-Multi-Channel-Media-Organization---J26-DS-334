from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os,json,re,collections
os.umask(0o077)
D=Path('research/component_2/feasibility_experiment/outputs/entertainment_2000_v1')
D.mkdir(exist_ok=True)
def save(f,data):
 with (D/f).open('x') as out:json.dump(data,out,ensure_ascii=False)
def read(f):return json.loads((D/f).read_text())
import random,hashlib
M={k:v for p in sorted(D.glob('UC*.json')) for k,v in read(p.name).items()}
old=D.parent/'main_2000_v1'
blocked={r['video_id'] for r in json.loads((old/'batch.json').read_text())}
import csv
for p in [D.parent/'experiment_3a/expanded_comments.csv',D.parent/'experiment_3c/annotation_batch1_504.csv']:
 with p.open(encoding='utf-8-sig') as f:blocked.update(r.get('video_id') for r in csv.DictReader(f))
for p in D.parent.glob('calibration_*/batch.json'):blocked.update(r['video_id'] for r in json.loads(p.read_text()))
rng=random.Random(20261214)
picks={}
dramas=['Haadu','Meesha','Sihineka Thaniwela','Irthu','Sanwaraya','Iskole','Sangeethe','Man Adarei','Husmak Lagin','Hathweni Manali']
others=['The Hangout','The Golden Wallet','Champion Stars Unlimited','Dishum Dishum','Funny World','Derana T Party']
for v,x in M.items():
 if v in blocked:continue
 t=x['video_title'];c=x['channel_name']
 if c=='Dream Star' and 'dream star season' in t.lower() and 'live' in t.lower():k=c
 elif c=='Derana Little Star' and 'episode' in t.lower():k=c
 elif c=='Chat & Music ITN':k=c
 else:k=next((k for k in dramas+others if t.lower().startswith(k.lower())),None)
 if not k:continue
 picks.setdefault(k,[]).append(v)
for k,a in picks.items():
 rng.shuffle(a)
 if k in dramas:picks[k]=[v for v in a if M[v]['count']>=16][:7]

import unicodedata
B=D.parent
def norm(t):return ' '.join(unicodedata.normalize('NFC',t).casefold().split())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
guide=B.parent/'annotation_guide_20261214_v2.md'
assert sha(guide)=='e5ba1cb7f5e8a388601b0c9c287acdc2576ddaba5a1d41efb9bfd1e06faa926b'
sources={}
vids=set();cids=set();texts=set()
def block(r):
 vids.add(r.get('video_id',''));cids.add(r.get('comment_id',''))
 texts.add(norm(r.get('raw_comment_text') or r.get('text') or r.get('comment') or r.get('cleaned_text') or ''))
for p in [B/'experiment_3a/expanded_comments.csv',B/'experiment_3c/annotation_batch1_504.csv',B/'experiment_4d_language_domain/v1/news_blind_review_100.csv',B/'experiment_4c_local_intents/v1/evaluation_predictions.csv',B/'experiment_4e_ai_training/v1/analysis/human_verification_60_BLIND.csv',Path('data/raw/component_2/ada_derana_20261119/comments.jsonl'),*B.glob('calibration_2026*/batch.json'),*(B/'experiment_4g_xlmr_feasibility/colab_v1/bundle').glob('*ing.json'),B/'experiment_4g_xlmr_feasibility/colab_v1/bundle/references.json',*(B/'experiment_4b/evaluation_freeze_v2').glob('*input*.json')]:
 sources[str(p)]=sha(p)
 with p.open(encoding='utf-8-sig') as f:
  if p.suffix=='.csv':rr=csv.DictReader(f)
  elif p.suffix=='.jsonl':rr=map(json.loads,f)
  else:
   rr=json.load(f)
   if isinstance(rr,dict):rr=[r for group in rr.values() if isinstance(group,list) for r in group]
  for r in rr:
   if isinstance(r,dict):block(r)
for r in read('../main_2000_v1/batch.json'):block(r)
def fingerprint(t):return re.sub(r'[\s\u200b\ufeff\u2060\ufe0f]+','',norm(t)).strip('.,!?…') or norm(t)
seen={fingerprint(t) for t in texts}
groups={}
episodes=set()
for k,vs in picks.items():
 groups[k]={}
 for v in sorted(vs,key=lambda v:-M[v]['count']):
  if v in vids or not (D/(v+'.threads.json')).exists():continue
  m=M[v];t=m['video_title']
  ep=re.search(r'episode\s*(\d+)',t,re.I)
  date=re.search(r'20\d\d-\d\d-\d\d',t)
  group=(k,ep[1] if ep else date[0] if date else m['video_date'][:10])
  if group in episodes:continue
  episodes.add(group)
  rows=read(v+'.threads.json')['rows'];rng.shuffle(rows)
  pool=[];authors=set()
  for cid,txt,dt,a in rows:
   key=fingerprint(txt)
   if not key or key in seen or cid in cids or (a and a in authors):continue
   if a:authors.add(a)
   seen.add(key);cids.add(cid)
   pool.append(dict(comment_id=cid,video_id=v,domain='entertainment',programme=k,episode_key='|'.join(group),published_at=dt,author_hash=a,is_reply=False,raw_comment_text=txt,raw_comment_text_sha256=hashlib.sha256(txt.encode()).hexdigest(),**m))
  if pool:groups[k][v]=pool

targets={k:([42,9,9] if i<5 else [60,12,12]) for i,k in enumerate(dramas)}
targets.update({'Dream Star':[280,60,60],'Champion Stars Unlimited':[74,23,23],'Dishum Dishum':[31,7,7],'Derana T Party':[15,0,0],'Chat & Music ITN':[224,48,48],'The Hangout':[140,30,30],'The Golden Wallet':[91,19,20],'Funny World':[35,8,7]})
split={};sets=[[] for _ in range(20)];overlap=[]
for k,goals in targets.items():
 gs=list(groups[k].values())
 print(k,len(gs),sum(min(30,len(g)) for g in gs))
 n=round(len(gs)*.15) if goals[1] else 0
 if k=='Dream Star':n=3
 if k=='Dishum Dishum':n=1
 for i in range(5000):
  rng.shuffle(gs)
  parts=[gs[2*n:],gs[:n],gs[n:2*n]]
  if all(sum(min(len(g),30) for g in part)>=goal for part,goal in zip(parts,goals)):break
 else:raise ValueError(k)
 q=[]
 for role,part,goal in zip(('train','dev','test'),parts,goals):
  for j in range(30):
   for g in part:
    if j<len(g) and goal:
     q.append(g[j]);split[g[j]['video_id']]=role;goal-=1
  assert goal==0
 rng.shuffle(q)
 for row in q:
  row['organization']='ITN' if 'ITN' in row['channel_name'] else 'Derana'
  def priority(b):
   return (sum(x['organization']==row['organization'] for x in b),sum(x['programme']==k for x in b),sum(x['video_id']==row['video_id'] for x in b))
  rng.shuffle(sets);min(sets,key=priority).append(row)
batch=[]
for b in sets:
 assert len(b)==100 and sum(r['organization']=='ITN' for r in b)==50
 rng.shuffle(b);batch+=b
for i,r in enumerate(batch,1):r['review_id']=f'ENT-{i:04d}'
for b in sets:overlap.extend(r['review_id'] for r in rng.sample(b,10))
assert len(batch)==len({r['comment_id'] for r in batch})==len({fingerprint(r['raw_comment_text']) for r in batch})==2000
assert len(split)==len({r['episode_key'] for r in batch})
assert collections.Counter(split[r['video_id']] for r in batch)=={'train':1400,'dev':300,'test':300}
print('videos',len(split),'authors',len({r['author_hash'] for r in batch}),min(r['video_date'] for r in batch),max(r['video_date'] for r in batch))

def compact(t):
 return ''.join(c for c in unicodedata.normalize('NFKC',t).casefold() if c.isalnum())
used={compact(r['raw_comment_text']) for r in batch}
for row in batch:
 if row['review_id']=='ENT-0834':
  v=row['video_id']
  extra=next(x for x in groups[row['programme']][v] if len(compact(x['raw_comment_text']))>=8 and compact(x['raw_comment_text']) not in used)
  row.update(extra)
audit=collections.defaultdict(set)
for row in batch:
 key=compact(row['raw_comment_text'])
 if len(key)>=8:audit[key].add(split[row['video_id']])
assert all(len(a)==1 for a in audit.values())
assert len({(x['video_id'],x['author_hash']) for x in batch})==len({x['comment_id'] for x in batch})==2000
def report():
 counts=collections.Counter(r['channel_name'] for r in batch)
 print(counts)
 print(collections.Counter(('S' if re.search('[\u0d80-\u0dff]',r['raw_comment_text']) else '')+('L' if re.search('[a-zA-Z]',r['raw_comment_text']) else '') for r in batch))
 print([sum(r['programme']==k for r in sets[0]) for k in targets])
report()
save('batch.json',batch)
save('split_PRIVATE.json',split)
save('overlap_PRIVATE.json',overlap)
save('manifest.json',dict(rows=2000,round_id='entertainment_2000_v1',seed=20261214,guide_version='c2.intent-guide.20261214.v2.0',guide_sha256=sha(guide),batch_sha256=sha(D/'batch.json'),split_sha256=sha(D/'split_PRIVATE.json'),targets=targets,roles=['train','dev','test'],blocked_sources=sources,prior_batch_sha256=sha(old/'batch.json'),inputs={p.name:sha(p) for p in D.glob('*.json') if p.name.startswith('UC') or p.name.endswith('.threads.json')}))
