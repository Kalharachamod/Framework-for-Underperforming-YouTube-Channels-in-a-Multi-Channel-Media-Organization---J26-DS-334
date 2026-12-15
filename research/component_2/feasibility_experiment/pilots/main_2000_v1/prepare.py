from pathlib import Path
import json
import os,random,collections,hashlib,unicodedata,datetime,csv,re
D=Path('research/component_2/feasibility_experiment/outputs/main_2000_v1')
os.umask(0o077)
D.mkdir(exist_ok=True)
def save(name,obj):
 with (D/name).open('x') as f:json.dump(obj,f,ensure_ascii=False)
def read(name):return json.loads((D/name).read_text())
def norm(t):return ' '.join(unicodedata.normalize('NFC',t).casefold().split())
ids=['UCCK3OZi788Ok44K97WAhLKQ','UCckltLEhFLv8Xz_lQhYfwmg','UCRDDfbYPHX_GUJ4lcQYTc8A','UCOtYyt7W5PmPnwQjWWF_Z-Q']
names=['Ada Derana','Hiru News','TV Derana','Hiru TV']
B=D.parent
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
seed=20261214
rng=random.Random(seed)
queues=[];split={};stats=[];excluded=collections.Counter();titles=set()
for i,name in enumerate(names):
 m=read(f'videos{i}.json')
 pool=sorted(v for v in m if (D/(v+'.threads.json')).exists())
 rng.shuffle(pool);chosen=[]
 for v in pool:
  title,category,date,count,desc=m[v]
  if v in vids or norm(title) in titles or category!=('25' if i<2 else '24') or re.search('cricket|sports|#sport|ක්‍රිකට්|ක්රිකට්|ක්‍රීඩා',title,re.I):continue
  rr=read(v+'.threads.json')['rows'];rng.shuffle(rr);group=[];seen=set()
  for cid,t,pub,author in rr:
   k=norm(t)
   if not k or k in texts or k in seen or cid in cids:excluded[name]+=1;continue
   group.append(dict(comment_id=cid,video_id=v,channel_id=ids[i],channel_name=name,domain='news' if i<2 else 'entertainment',video_title=title,video_description=desc,video_date=date,published_at=pub,author_hash=author,is_reply=False,raw_comment_text=t,raw_comment_text_sha256=hashlib.sha256(t.encode()).hexdigest()))
   seen.add(k)
   if len(group)==10:break
  if len(group)<10:continue
  texts.update(seen);titles.add(norm(title));vids.add(v);cids.update(r['comment_id'] for r in group)
  chosen.append(group)
  if len(chosen)==50:break
 print(name,len(pool),len(chosen))
 assert len(chosen)==50
 chosen.sort(key=lambda g:g[0]['video_date'])
 for j in range(5):
  roles=['test']*2+['dev']*(2 if j<3 else 1)
  roles+=['train']*(10-len(roles));rng.shuffle(roles)
  for g,s in zip(chosen[j*10:j*10+10],roles):split[g[0]['video_id']]=s
 q=sum(chosen,[]);rng.shuffle(q);queues.append(q)
 stats.append([name,chosen[0][0]['video_date'],chosen[-1][0]['video_date']])
batch=[]
for j in range(20):
 chunk=sum([q[j*25:j*25+25] for q in queues],[]);rng.shuffle(chunk);batch.extend(chunk)
for i,r in enumerate(batch,1):r['review_id']=f'M2-{i:04d}'
assert len(batch)==len(set(r['comment_id'] for r in batch))==len(set(norm(r['raw_comment_text']) for r in batch))==2000
assert collections.Counter(split.values())=={'train':128,'dev':32,'test':40}
print(stats,excluded)
save('batch.json',batch)
save('split_PRIVATE.json',split)
save('overlap_PRIVATE.json',rng.sample([r['review_id'] for r in batch],200))
save('manifest.json',dict(rows=len(batch),batch_sha256=sha(D/'batch.json'),seed=seed,guide_version='c2.intent-guide.20261214.v2.0',guide_sha256=sha(guide),round_id='main_2000_v1',sources=sources,dates=stats,selection='First 100 recent public top-level comments per queried video at most. Recent capped uploads within Nov 20 to Dec 13 2026 Sri Lanka time. Candidate metadata count >=15. News category 25, entertainment 24. Sport keyword exclusions. Random selection with replacements of insufficient videos. Exclude historic IDs/videos and normalized exact texts including within-batch repeats. Channel-balanced, not prevalence data. Video splits by channel and date strata. No labels supplied.',fingerprints={p.name:sha(p) for p in D.glob('*.json')},blocked=excluded))
