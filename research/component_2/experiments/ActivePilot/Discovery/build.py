from extract import extract
from pathlib import Path
import json,sys,csv,collections,html,itertools
from sklearn.preprocessing import normalize
import numpy as np
B=Path(sys.argv[1])
read=lambda p:json.loads(Path(p).read_text())
raw=read(B/'sample.json')
scores={int(i):s for i,s in read('scores_PRIVATE.json').items()}
labels={i:l for i,o,l in read('../training82_PRIVATE.json') if l!='Unclear'}
assert set(scores)==set(labels)
allrows={r['id']:r for r in raw if r['id'] in scores}
truth={k for k,l in labels.items() if l!='No content demand'}
screen={k for k,s in scores.items() if s>0}
pool=truth|screen
rows=[allrows[k] for k in sorted(pool)]
meta={}
for i,r in enumerate(rows):
 f=B/(r['video_id']+'.threads.json')
 if f.exists():
  for cid,t,date,author in read(f)['rows']:
   if cid==r['comment_id']:meta[r['id']]=(date[:10],author)
lookup={r['comment_id']:r['id'] for r in rows if r['id'] not in meta}
with open(B.parent/'experiment_3a/expanded_comments.csv',encoding='utf-8-sig') as file:
 for r in csv.DictReader(file):
  if r['comment_id'] in lookup:meta[lookup[r['comment_id']]]=(r['published_at'][:10],r['author_hash'])
assert len(meta)==len(rows)
actions={k:extract(allrows[k]['programme'],allrows[k]['text']) for k in scores}
def group(keys):
 out=collections.defaultdict(list)
 for k in sorted(keys):
  for action,target in actions[k]:out[allrows[k]['programme'],action,target].append(k)
 return out
for name,keys in [('label',truth),('pipeline',screen)]:
 print(name,len(keys),sum(bool(actions[k]) for k in keys))
 for g,ks in group(keys).items():
  if len(ks)>1:print(g,ks)
print('check',[(k,actions[k]) for k in screen-truth if actions[k]])
print('missed',sorted(k for k in truth if not actions[k]))
from extract import review_hint
vec=normalize(np.load(B/'e5.npy'))
index={r['id']:i for i,r in enumerate(raw)}
def similar(k,resolved):
 options=[j for j in resolved if allrows[k]['programme']==allrows[j]['programme']]
 if not options:return ''
 sim,j=max((vec[index[k]]@vec[index[j]],j) for j in options)
 return f'Closest extracted comment · #{j} · cosine {sim:.2f} · '+', '.join(' '.join(a) for a in actions[j])
esc=html.escape
def evidence(ks):
 out=''
 for k in sorted(ks,key=lambda i:meta[i][0]):
  r=allrows[k]
  out+=f'<section><small>#{k} · {esc(meta[k][0])} · {esc(r["title"])}</small><p>{esc(r["text"])}</p></section>'
 return out
def card(prog,title,ks,tag,sub=''):
 acc={meta[i][1] for i in ks if meta[i][1]}
 videos={allrows[i]['video_id'] for i in ks}
 info=f'{len(ks)} comments · {len(acc)} accounts · {len(videos)} videos' if len(ks)>1 else '1 comment'
 return f'<details data-p="{esc(prog)}" data-tag="{tag}"><summary><b>{esc(title)}</b> <em>{esc(prog)}</em><div>{info}</div></summary>{esc(sub)}{evidence(ks)}</details>'
page=['''<!doctype html><html lang="en"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Audience requests · C2</title><style>
body{font:16px/1.55 system-ui;color:#1b3549;background:#f2f6f7;max-width:980px;margin:auto;padding:20px}header{padding:24px;background:#102f40;color:#fff;border-radius:14px}h1{margin:0}details{background:white;margin:9px 0;border:1px solid #dae5ea;padding:16px;border-radius:10px}summary{cursor:pointer}em{font-size:14px;color:#536477;font-style:normal;float:right}summary div{color:#006e62;font-size:14px}section{border-top:1px solid #ddd;margin-top:12px;padding-top:10px}p{white-space:pre-wrap}select{font:inherit;max-width:100%;padding:7px;border:1px solid #bacbd4;border-radius:6px;margin:4px}nav{background:#f2f6f7;padding:10px 0;position:sticky;top:0}small{color:#50677c}@media(max-width:620px){em{float:none;display:block}nav{position:static}}</style>
<header>COMPONENT 2 &nbsp; / &nbsp; TRAINING PILOT<h1>Audience requests</h1>Compare automatic screening with extraction from reviewer-labelled requests.</header>
<p>Sample counts only. Accounts use stored author hashes. A single comment can request several guests. Open any row to inspect the source. Similarity hints never add votes.</p>
<nav><select id="mode"><option value="auto">Automatic screening</option><option value="known">Reviewer-labelled demand</option></select><select id="prog"><option value="">All programmes</option>''']
for name in sorted(set(allrows[i]['programme'] for i in pool)):page.append(f'<option>{esc(name)}</option>')
page.append('''</select><select id="scope"><option value="repeat">Repeated requests</option><option value="single">Single mentions</option><option value="review">Needs review</option><option value="miss">Missed by detector</option></select><div id="count"></div></nav>''')
report=['# Programme request extraction · Training pilot','', 'Binary screen uses balanced logistic regression with fold-specific character TF-IDF and centred multilingual E5. Five folds separate videos and remove normalised text overlaps. Training labels were previously enriched and reviewed. No development or audit scoring. The screen has out-of-fold predictions, but vocabulary and extraction patterns were designed after inspecting this sample. There is no independent action or entity accuracy estimate.', '',f'Screening 1,157 clear training items returned {len(screen)} candidates, including {len(screen&truth)} of 91 labelled demands. There were {len(screen-truth)} false alarms and {len(truth-screen)} misses.','', 'Exact programme, action and target determine a group. Ranking uses distinct stored author hashes, then video count and comment count. E5 nearest neighbours suggest possible matches for review only. A single account across several videos is still one account. Surnames disambiguate guests. Missing names, unknown aliases, sarcasm and mixed requests require review. Partial extraction may omit additional requests.','','| Programme | Action | Target | Labelled input comments | Accounts | Screened comments | Accounts |','|---|---|---|---:|---:|---:|---:|']
def size(ks):return len({meta[k][1] for k in ks if meta[k][1]})
for (p,a,t),ks in group(truth).items():
 if len(ks)>1:
  ss=group(screen).get((p,a,t),[])
  report.append(f'| {p} | {a} | {t} | {len(ks)} | {size(ks)} | {len(ss)} | {size(ss)} |')
for mode,keys in [('auto',screen),('known',truth)]:
 resolved=[i for i in sorted(keys) if actions[i]]
 groups=group(keys)
 line=f'{len(keys)} input comments · {len(resolved)} with an action and target · {len(keys)-len(resolved)} unresolved · {sum(len(ks)>1 for ks in groups.values())} repeated groups'
 report.append('\n'+mode+' — '+line)
 page.append(f'<main id="{mode}"><small>All programmes · {line}</small>')
 for (p,a,t),ks in sorted(groups.items(),key=lambda item:(-size(item[1]),-len(set(allrows[i]['video_id'] for i in item[1])),-len(item[1]),item[0])):
  page.append(card(p,a+' · '+t,ks,'repeat' if len(ks)>1 else 'single'))
 for k in sorted(keys-set(resolved)):
  r=allrows[k];page.append(card(r['programme'],review_hint(r['programme'],r['text']),[k],'review',similar(k,resolved)))
 for k in sorted(truth-screen):
  r=allrows[k];page.append(card(r['programme'],' / '.join(' '.join(a) for a in actions[k]) or 'Unresolved demand',[k],'miss'))
 page.append('</main>')
page.append('''<script>function update(){let p=document.querySelector('#prog').value,m=document.querySelector('#mode').value,s=document.querySelector('#scope').value,n=0;for(let a of document.querySelectorAll('main')){a.hidden=a.id!==m;for(let d of a.querySelectorAll('details')){d.hidden=d.dataset.tag!==s||(p&&p!==d.dataset.p);if(!a.hidden&&!d.hidden)n++}}document.querySelector('#count').textContent=n?n+' rows · open for evidence':'No matching rows. Try another filter.'}document.querySelector('nav').onchange=update;update()</script></html>''')
Path('Automatic_PRIVATE.html').write_text(''.join(page))
Path('Automatic.md').write_text('\n'.join(report)+'\n\nRun screen.py then build.py from this directory with the absa_2k_v1 cache path as argument. Keep all private artifacts local. No live fetch or unfulfilled-demand inference.\n')
