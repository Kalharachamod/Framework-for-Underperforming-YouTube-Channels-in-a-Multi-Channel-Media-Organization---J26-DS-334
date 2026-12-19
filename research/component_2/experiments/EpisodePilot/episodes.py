from pathlib import Path
from datetime import datetime,timezone,timedelta
import sys,os,json,re,collections,sqlite3,csv,math
D=Path(__file__).resolve().parent
R=Path(sys.argv[1])
F=R/'research/component_2/feasibility_experiment/outputs'
B=F/'absa_2k_v1'
os.umask(0o077)
def read(f):return json.loads(f.read_text())
def stamp(t):return datetime.fromisoformat(t.replace('Z','+00:00'))
sample=read(B/'sample.json')
drama=[x for x in sample if x['genre']=='drama']
v={x['video_id']:x for x in drama}
catalog={k:x for f in (F/'entertainment_2000_v1').glob('UC*.json') for k,x in read(f).items()}
def episode(x):
 t=x['video_title']
 p=next((p for p in programmes if t.startswith(p+' ')),None)
 n=re.search(r'Episode\s*(\d+)',t,re.I)
 season=re.search(r'Season\s*(\d+)',t,re.I)
 if p and n and x['duration']>=600:return p,int(season[1]) if season else 0,int(n[1])
programmes=sorted({x['programme'] for x in drama})
lookup=collections.defaultdict(list)
for k,x in catalog.items():
 if episode(x):lookup[episode(x)].append(k)
pairs={}
for k,r in v.items():
 p,s,n=episode(catalog[k])
 assert p==r['programme'] and r['date']==catalog[k]['video_date']
 options=lookup[p,s,n+1]
 if len(options)==1:
  nxt=options[0]
  if catalog[k]['channel_id']==catalog[nxt]['channel_id'] and stamp(catalog[nxt]['video_date'])>stamp(r['date']):pairs[k]=nxt
ids=sorted(set(pairs)|set(pairs.values()))
print('source',len(v),'pairs',len(pairs),'ids',len(ids))
db=sqlite3.connect((D.parent/'MainReview2000/human_PRIVATE.sqlite3').as_uri()+'?mode=ro',uri=True)
labels={i:(json.loads(a),b) for i,a,b in db.execute('select id,pairs,label from reviews join demand_reviews using(id)')}
views={x['video_id'] for x in csv.DictReader(open(F/'experiment_3a/expanded_videos.csv',encoding='utf-8-sig')) if x['view_count']}
print(len(labels),len(views&set(ids)),list(labels.items())[:2])
rows=[]
for k,nxt in pairs.items():
 start=stamp(v[k]['date'])
 end=stamp(catalog[nxt]['video_date'])
 raw=read(B/(k+'.threads.json'))
 times={x[0]:stamp(x[2]) for x in raw['rows']}
 matched=[x for x in drama if x['video_id']==k and x['id'] in labels]
 early=[labels[x['id']] for x in matched if start<=times[x['comment_id']]<min(start+timedelta(hours=12),end)]
 rows.append(dict(programme=v[k]['programme'],episode=episode(catalog[k])[2],video_id=k,published=v[k]['date'],next_id=nxt,next_published=catalog[nxt]['video_date'],labelled=len(matched),early=len(early),after_next=sum(times[x['comment_id']]>=end for x in matched),story_criticism=sum('S-' in a for a,b in early),character_criticism_without_story_criticism=sum('C-' in a and 'S-' not in a for a,b in early),demand=sum(b in ('Explicit content request','Implicit content request','Content change preference') for a,b in early)))
with open(D/'episodes.csv','w') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print({k:sum(x[k] for x in rows) for k in list(rows[0])[6:]},collections.Counter(x['early'] for x in rows))
