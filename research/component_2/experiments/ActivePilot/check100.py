from data import *
rows=read('audit100_PRIVATE.json')
decisions=Path('review100_PRIVATE.txt').read_text().splitlines()
assert len(rows)==len(decisions)==100
locations={r['id']:f'{k} #{j}' for k in ['round1','round2'] for j,r in enumerate(read(k+'/comments_PRIVATE.json'),1)}
cases=[]
for j,(r,s) in enumerate(zip(rows,decisions),1):
 i=ids[r['id']];assert i in train and 0<D[i]<4
 h='NEICU'[D[i]];l=s[0];loc=locations.get(r['id'],'seed')
 cases.append((j,r['id'],loc,r['programme'],r['title'],r['text'],h,l,s[2:]))
 if h!=l:print(j,r['id'],loc,h,l,s[2:])
for sub in [cases,[x for x in cases if x[2]=='seed'],[x for x in cases if x[2]!='seed']]:
 print(collections.Counter((x[6],x[7]) for x in sub),sum(x[6]==x[7] for x in sub))
for j,i,loc,pr,ti,txt,h,l,r in cases:
 if h==l:print(j,i,loc,h,r)
from html import escape
assert len(set(x[1] for x in cases))==100
names=dict(E='Explicit',C='Change',I='Implicit',N='No demand',U='Unclear')
groups=['Similar requests','Change boundary','Demand uncertain','Explicit or implicit','Other matches']
def group(x):
 j,i,loc,pr,ti,txt,h,l,r=x
 if j in [24,30,27,50,57,62,76,80,18,16,20,45,97,10]:return 0
 if h==l:return 4
 return 1 if l=='C' else 2 if l in 'UN' else 3
out=['''<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Demand review • Training sample</title><style>body{font:16px/1.6 system-ui;background:#f4f7fa;color:#172942;max-width:880px;margin:36px auto;padding:0 16px}article{background:white;border:1px solid #d5dfea;padding:16px;margin:14px 0;border-radius:12px}small{color:#506783}p{white-space:pre-wrap;overflow-wrap:anywhere}b{color:#11685d}details{border-top:1px solid #e0e8ef;padding-top:8px}summary{cursor:pointer;color:#244c87}select,input{font:inherit;padding:7px;max-width:95%}nav{position:sticky;top:0;background:#f4f7fa;padding:10px 0}</style>
<h1>Demand review · 53 differences</h1>
Only comments where your original label and the AI suggestion differed are shown. Your original labels stay saved.
<p>Read the title and comment before revealing the labels. Consider who can act, whether the viewer specifies a change or asks to preserve something, and whether the request is direct. The proposed interpretation treats a named plot outcome as a change. The existing guide specifically covers keeping a pairing. Extending that to every new pairing needs a human decision.</p>
<nav><select onchange="filter()" id="group"><option value="all">All 53 differences</option>''']
guide=Path('demand_guide.md').read_text().split('## Methods record')[0]
body=''.join('<p>'+escape(line.replace('**','').lstrip('# '))+'</p>' for line in guide.splitlines()[1:] if line)
out[0]=out[0].replace('<nav>', '<details><summary>Demand guide · Updated examples</summary>'+body+'</details><nav>')
for n,name in enumerate(groups[:4]):out.append(f'<option value="{n}">{name}</option>')
out.append('</select> <input id="search" placeholder="Search by ID or words" oninput="filter()"> <span id="number"></span></nav>')
for x in sorted(cases,key=group):
 if x[6]==x[7]:continue
 j,i,loc,pr,ti,txt,h,l,r=x
 out.append(f'<article data-item="{i}" data-original="{K[D[ids[i]]]}" data-group="{group(x)}" data-diff="{int(l!=h)}"><b>Item {i} · {loc}</b> · {escape(pr)}<br><small>{escape(ti)}</small><p>{escape(txt)}</p><details><summary>Show comparison</summary>Original — {names[h]}<br>AI suggestion — {names[l]}<br>{escape(r)}</details></article>')
out.append(Path('decision_ui.html').read_text())
Path('Demand100_PRIVATE.html').write_text(''.join(out))
