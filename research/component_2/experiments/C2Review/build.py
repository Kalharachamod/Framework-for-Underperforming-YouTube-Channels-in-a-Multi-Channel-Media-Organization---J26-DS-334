from pathlib import Path
import json,glob,os,collections,re
base=Path(__file__).resolve().parents[2]/'feasibility_experiment/outputs/absa_2k_v1'
raw={i['id']:i for i in json.loads((base/'sample.json').read_text())}
ann=json.load(open('ActivePilot/train36_PRIVATE.json'))
import numpy as np,ast,csv
from datetime import datetime,timedelta
ref=np.load('TENSYMP/oof_PRIVATE.npz')
themes=ast.literal_eval(Path('ActivePilot/Discovery/run.py').read_text().split('themes=')[1].split('# Candidate')[0].strip())
ids={raw[j]['comment_id'] for js in themes.values() for j in js}
authors={cid:u for f in base.glob('*.threads.json') for cid,_,_,u in json.loads(f.read_text())['rows'] if cid in ids}
for r in csv.DictReader(open(base.parent/'experiment_3a/expanded_comments.csv',encoding='utf-8-sig')):
 if r['comment_id'] in ids:authors.setdefault(r['comment_id'],r['author_hash'])
def display_text(text):
 return re.sub(r'https?://\S+|www\.\S+|\S+@\S+|@[^\s]+|(?<!\d)\+?\d(?:[ .()-]*\d){8,}', '[redacted]', text, flags=re.I)
videos={}
for i,a in enumerate(ann):
 assert ref['ids'][i]==a['id']
 x=raw[a['id']]
 v=videos.setdefault(x['video_id'],dict(show=x['programme'],title=x['title'],day=str((datetime.fromisoformat(x['date'].replace('Z','+00:00'))+timedelta(hours=5,minutes=30)).date()),rows=[]))
 t=[k for k,js in themes.items() if a['id'] in js and ref['d'][i]==1]
 if t:assert authors[x['comment_id']]
 v['rows'].append([a['demand'],a['pairs'],int(ref['pred'][4,i]>0) if ref['d'][i]>=0 else -1,ref['tags'][ref['pair'][4,i]].tolist(),t,list(authors.values()).index(authors[x['comment_id']]) if t else None,display_text(x["text"])])
data=sorted(videos.values(),key=lambda v:v['day'],reverse=True)
assert len(data)==271 and sum(r[2]==1 for v in data for r in v['rows'])==56
print([(s,sum(len(r[4]) for v in data if v['show']==s for r in v['rows'])) for s in sorted(set(v['show'] for v in data))])
if Path('C2Review/page.html').exists():
 Path('C2Review/c2-progress.html').write_text(Path('C2Review/page.html').read_text().replace('/*DATA*/',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')))
