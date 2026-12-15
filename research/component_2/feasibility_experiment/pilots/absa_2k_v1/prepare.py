from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os,json,re,collections
os.umask(0o077)
D=Path('research/component_2/feasibility_experiment/outputs/absa_2k_v1')
D.mkdir(exist_ok=True)
def save(f,data):
 with (D/f).open('x') as out:json.dump(data,out,ensure_ascii=False)
def read(f):return json.loads((D/f).read_text())
import random,csv,hashlib,unicodedata
E=D.parent/'entertainment_2000_v1'
B=D.parent
def readp(p):return json.loads(p.read_text())
def metadata(folder):return {v:x for f in sorted(folder.glob("UC*.json")) for v,x in readp(f).items()}
M=metadata(D);prev=metadata(E)
rng=random.Random(20261214)
avoid=readp(E/'batch.json')+read('../main_2000_v1/batch.json')+read('../experiment_4e_ai_training/v1/training_inputs.json')
for p in B.glob('calibration_*/batch.json'):avoid+=readp(p)
blocked={r['video_id'] for r in avoid}

def norm(t):return ' '.join(unicodedata.normalize('NFC',t).casefold().split())
def key(t):return re.sub(r'[\s\u200b\ufe0f]+','',norm(t)).strip('.!?…') or norm(t)
def digest(t):return hashlib.sha256(t.encode()).hexdigest()
p=B/'experiment_4g_xlmr_feasibility/colab_v1/bundle'
ref=readp(p/'training.json')+sum(readp(p/'references.json').values(),[])
bad={r['video_group'] for r in ref}
seen={key(r['text']) for r in ref}|{key(r.get('raw_comment_text',r.get('comment_text',''))) for r in avoid}
seenids={r['comment_id'] for r in avoid}
picks={**read("selected.json"),**read("chat.json")}
pool={}
for domain,vs in picks.items():
 pool[domain]={}
 for v,x in vs.items():
  if (D/(v+'.threads.json')).exists():pool[domain][v]=[x,read(v+'.threads.json')['rows']]
vids={r['video_id']:r for r in csv.DictReader(open(B/'experiment_3a/expanded_videos.csv',encoding='utf-8-sig'))}
real={}
for r in csv.DictReader(open(B/'experiment_3a/expanded_comments.csv',encoding='utf-8-sig')):
 v=r['video_id']
 if r['dataset_role']!='expanded_development_pool' or r['is_reply']!='False' or r['channel_name'] not in ['Dream Star','Derana Little Star','Derana 60 Plus'] or v in blocked or v not in vids: continue
 x=vids[v]
 real.setdefault(v,[dict(channel_name=r['channel_name'],video_title=x['title'],video_date=x['published_at']),[]])[1].append([r['comment_id'],r['raw_comment_text'],r['published_at'],r['author_hash']])
for v,(m,rows) in real.items():pool.setdefault(m["channel_name"],{})[v]=[m,rows]
eligible={}
for domain,groups in pool.items():
 eligible[domain]={}
 for v,(m,rows) in groups.items():
  if v in blocked or digest('video|'+v) in bad:continue
  rng.shuffle(rows);authors=set();g=[]
  for cid,t,dt,a in rows:
   k=key(t)
   if not any(c.isalpha() for c in k) or k in seen or cid in seenids or (a and a in authors): continue
   seen.add(k);seenids.add(cid);authors.add(a)
   g.append(dict(domain=domain,video_id=v,comment_id=cid,channel=m['channel_name'],title=m['video_title'],date=m['video_date'],text=t))
  if len(g)>=3:eligible[domain][v]=g
 print(domain,len(eligible[domain]),[sum(min(len(g),n) for g in eligible[domain].values()) for n in (20,30,40)],flush=True)

batch=[]
for i,(k,g) in enumerate(eligible.items()):
 genre,N=('drama',100) if i<8 else ('music',200) if i<11 else ('reality',200)
 assert list(eligible)[8:11]==['Ma Nowana Mama','ස්පර්ශ - SPARSHA','Chat & Music ITN']
 dates=collections.defaultdict(list)
 for v,rows in g.items(): dates[rows[0]['date'][:10]].extend(rows[:25])
 for a in dates.values():rng.shuffle(a)
 groups=list(dates.values())
 for _ in range(500):
  rng.shuffle(groups)
  z=max(1,len(groups)//8);q=max(1,len(groups)//5)
  parts=[groups[:z],groups[z:z+q],groups[z+q:]]
  if all(sum(map(len,a))>=n for a,n in zip(parts,[N//20,N*15//100,N*8//10])):break
 else:raise ValueError(k)
 import itertools
 for role,a,n in zip(['audit','dev','train'],parts,[N//20,N*15//100,N*8//10]):
  for r in [x for row in itertools.zip_longest(*a) for x in row if x][:n]:
   r.update(programme=k,genre=genre,role=role);batch.append(r)
assert len(set(x['comment_id'] for x in batch))==len(set(key(x['text']) for x in batch))==len(batch)==2000
assert len(set(x['video_id'] for x in batch))==len(set((x['role'],x['video_id']) for x in batch))
rng.shuffle(batch)
for i,r in enumerate(batch,1):r['id']=i
save('sample.json',batch)
save('blind.json',[{k:x[k] for k in ['id','programme','title','text']} for x in batch])
print(len(set(x['video_id'] for x in batch)))
