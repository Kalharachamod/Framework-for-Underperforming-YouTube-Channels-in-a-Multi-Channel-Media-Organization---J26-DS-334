"""Local exploratory screen. Pass the absa_2k_v1 cache directory."""
from pathlib import Path
import json,sys,sqlite3,os,unicodedata,re,html,collections
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import normalize
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support
from sklearn.cluster import AgglomerativeClustering
from scipy.sparse import hstack
os.umask(0o077)
D=Path(__file__).resolve().parent
B=Path(sys.argv[1])
P=D.parent/'MainReview2000'
def read(p): return json.loads(p.read_text())
sample=read(B/'sample.json')
idx={x['id']:i for i,x in enumerate(sample)}
snap=D/'snapshot_PRIVATE.json'
if not snap.exists():
 db=sqlite3.connect((P/'human_PRIVATE.sqlite3').as_uri()+'?mode=ro',uri=True)
 labels={i:[json.loads(a),b] for i,a,b in db.execute('select id,pairs,label from reviews join demand_reviews using(id)')}
 db.close()
 ordered=[]
 for pos,x in enumerate(read(P/'comments_PRIVATE.json'),1):
  k=x['id']
  if k in labels:
   r=sample[idx[k]]
   assert x['text']==r['text'] and x['programme']==r['programme']
   if r['role'] in ('train','dev'): ordered.append([pos,k,*labels[k]])
 snap.write_text(json.dumps(ordered))
rows=[dict(sample[idx[k]],pos=p,tags=t,demand=d) for p,k,t,d in read(snap)]
assert all(r['role'] in ('train','dev') for r in rows)
E=np.load(B/'e5.npy')[[idx[r['id']] for r in rows]]
assert np.allclose(np.linalg.norm(E,axis=1),1)
V=np.array([r['video_id'] for r in rows])
T=[r['text'] for r in rows]
def norm(t):return re.sub(r'[\s\u200b\ufe0f]+','',unicodedata.normalize('NFC',t).casefold()).strip('.!?…')
N=np.array(list(map(norm,T)))
train,dev=[np.array([i for i,r in enumerate(rows) if r['role']==s]) for s in ('train','dev')]
assert len(set(r['comment_id'] for r in rows))==len(rows)
assert not set(V)&{x['video_id'] for x in sample if x['role']=='audit'}
demand=np.array([r['demand'] in ['Explicit content request','Implicit content request','Content change preference'] for r in rows])
neg=np.array([any(t[-1] in '-~' for t in r['tags']) for r in rows])
y=demand|neg
modes=['Text','E5','Hybrid','Two heads']
pred={m:np.zeros(len(rows)) for m in modes}
splits=[(train[a],train[b]) for a,b in GroupKFold(5,shuffle=True,random_state=17).split(train,groups=V[train])]+[(train,dev)]
for a,b in splits:
 a=a[~np.isin(N[a],N[b])]
 assert not set(V[a])&set(V[b]) and not set(N[a])&set(N[b])
 text=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit([T[i] for i in a]).transform(T)
 e=normalize(E-E[a].mean(0))
 x=hstack([text,e],format='csr')
 def score(features,target):
  return LogisticRegression(class_weight='balanced',max_iter=1000,random_state=17).fit(features[a],target[a]).predict_proba(features[b])[:,1]
 for m,f in zip(modes,[text,e,x]):pred[m][b]=score(f,y)
 pred[modes[-1]][b]=np.maximum(score(x,demand),score(x,neg))
register=(D.parent/'EditorialPilot200/Register.md').read_text().split('## Borderline')[0]
leads=set(map(int,re.findall(r'^\| \d+ \| (\d+) \|',register,re.M)))
assert len(leads)==19
old=np.array([r['pos']<=200 for r in rows])
lead=np.array([r['id'] in leads for r in rows])
screens={'Human':y,**{m:z>=.5 for m,z in pred.items()}}
log=[]
def report(s):log.append(s);print(s)
report(f'{len(rows)} eligible • {len(set(V))} videos • {sum(demand)} demand • {sum(neg)} criticism/mixed • {sum(y)} union • {sum(old)} previously screened including {sum(lead)} exploratory leads')
for name,ids in [('Train OOF',train),('Dev',dev)]:
 report(f'{name} • {len(ids)} rows • {y[ids].sum()} reference candidates')
 for m,z in screens.items():
  if m=='Human':continue
  p,r,f,_=precision_recall_fscore_support(y[ids],z[ids],average='binary',zero_division=0)
  report(f'{m:10} selected {z[ids].sum():3} • matched {(z[ids]&y[ids]).sum():3} • precision {p:.3f} recall {r:.3f} F1 {f:.3f}')
for m,z in screens.items():report(f'{m}: earlier subset • read {sum(z&old)} • surfaced {sum(z&lead)} leads')
X=normalize(E-E[train].mean(0))
def cluster(z,threshold):
 groups=[]
 for show in sorted(set(r['programme'] for r in rows)):
  ids=[i for i,r in enumerate(rows) if z[i] and r['programme']==show]
  ids=list({N[i]:i for i in ids}.values())
  if len(ids)<2:continue
  labels=AgglomerativeClustering(metric='cosine',linkage='complete',n_clusters=None,distance_threshold=1-threshold).fit_predict(X[ids])
  for k in sorted(set(labels)):
   g=[i for i,l in zip(ids,labels) if l==k]
   if len(g)>1:groups.append((float((X[g]@X[g].T).min()),g))
 return sorted(groups,reverse=True)
for m in ('Human','Hybrid'):
 for cut in (.35,.45,.55):
  gg=cluster(screens[m],cut)
  report(f'{m} cosine > {cut}: {len(gg)} groups • {sum(len(g) for _,g in gg)} texts • {sum(len(set(V[g]))>1 for _,g in gg)} multi-video groups')
  if cut==.35:
   (D/(m+'_PRIVATE.txt')).write_text('\n'.join(f"{s:.2f} {rows[g[0]]['programme']} {len(set(V[g]))} videos "+' | '.join(f"{rows[i]['pos']} {T[i][:115]}" for i in g) for s,g in gg))
(D/'metrics.txt').write_text('\n'.join(log)+'\n')
author={}
for k in set(V):
 path=B/(k+'.threads.json')
 if path.exists():
  for cid,txt,ts,user in read(path)['rows']:author[cid]=user
def users(g):
 keys=[author.get(rows[i]['comment_id']) for i in g]
 return len(set(keys)) if all(keys) else '?'
# Alternative discovery: one model seed, search all non-audit texts within show.
lex=TfidfVectorizer(analyzer="char_wb",ngram_range=(2,4),sublinear_tf=True).fit_transform(T)
cos=X@X.T
sim=.65*cos+.35*(lex@lex.T).toarray()
shows=np.array([r['programme'] for r in rows])
sim[(shows[:,None]!=shows)|(N[:,None]==N)]=-1
nn=sim.argmax(1)
pairs=[(float(sim[i,j]),[i,int(j)]) for i,j in enumerate(nn) if i<j and nn[j]==i and max(screens['Hybrid'][i],screens['Hybrid'][j]) and sim[i,j]>.30]
pairs.sort(reverse=True)
report(f'Expanded search: {len(pairs)} pairs • {sum(len(set(V[g]))>1 for _,g in pairs)} multi-video • {sum(not all(screens["Hybrid"][g]) for _,g in pairs)} with one unscreened neighbour')
(D/'metrics.txt').write_text('\n'.join(log)+'\n')
esc=html.escape
def card(s,g,mode):
 body=''
 for i in g:
  r=rows[i]
  badge='Selected' if screens['Hybrid'][i] else 'Outside hybrid screen'
  body+=f"""<section><small>#{r['pos']} · Item {r['id']} · {badge}</small><p>{esc(T[i])}</p><small>{esc(r['title'])}</small><aside hidden>{esc(r['demand'])} · {esc(', '.join(r['tags']))}</aside></section>"""
 return f"""<article data-mode="{mode}" data-show="{esc(shows[g[0]])}"><b>{esc(shows[g[0]])}</b> <small> · {len(set(V[g]))} video(s) · {users(g)} distinct account(s) · similarity {s:.3f}</small>{body}</article>"""
page="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Audience feedback • Pilot review</title>
<style>body{font:16px/1.6 system-ui;color:#183449;background:#f2f6f6;margin:4% auto;padding:0 4%;max-width:940px}h1{letter-spacing:-1px;line-height:1.15}small{color:#486575}article,header{background:white;padding:22px;border-radius:14px;margin:14px 0;border:1px solid #d5e3e3}section{border-top:1px solid #dfebeb;padding:12px 0;margin-top:10px}section p{white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0}select{padding:9px;max-width:100%;border:1px solid #8ea5ac;border-radius:6px;background:white;color:#183449;font:inherit;margin:4px 0}aside,b{color:#076456}nav{position:sticky;top:0;background:#f2f6f6;padding:8px 0}summary{cursor:pointer}pre{overflow:auto;font-size:13px}</style>
<small>COMPONENT 2 &nbsp; / &nbsp; PRIVATE RESEARCH PREVIEW</small><h1>Do these viewers want the same thing?</h1>
<header>489 comments · 14 programmes · 213 videos<br>Review candidate groups against both comments. A shared name or topic can hide opposite opinions. A question mark means account data is incomplete.
<details><summary>How to read the results</summary>Expanded search pairs a model selection with its mutual nearest neighbour using text and E5. The other two views group only selected comments using E5. Similarities differ between methods. These scores are not confidence or prevalence. The saved labels describe demand and sentiment, not whether two comments share an editorial issue.
<p>P programme · S story · C character · A acting · R contestant · J judging · V voting · H host · G guest · M music · U other. + support, − criticism, ~ mixed, 0 neutral, ? unclear.</p><pre>METRICS</pre></details></header>
<nav><select id="mode" aria-label="Method"><option value="expanded">Expanded search</option><option value="model">Hybrid model + E5 groups</option><option value="human">Human filter + E5 groups</option></select> <select id="show" aria-label="Programme"><option value="">All programmes</option></select> <label><input type="checkbox" id="labels"> Show saved labels</label><div id="count"></div></nav>""".replace('METRICS',esc('\n'.join(log)))
for mode,gg in [('expanded',pairs),('model',cluster(screens['Hybrid'],.35)),('human',cluster(y,.35))]:
 page+=''.join(card(s,g,mode) for s,g in gg)
page+="""<script>
const by=id=>document.getElementById(id), cards=[...document.querySelectorAll('article')];
for(const s of [...new Set(cards.map(x=>x.dataset.show))].sort()) by('show').add(new Option(s,s));
function refresh(){let n=0;for(const c of cards){c.hidden=c.dataset.mode!==by('mode').value||!!by('show').value&&by('show').value!==c.dataset.show;if(!c.hidden)n++}
for(const a of document.querySelectorAll('aside')) a.hidden=!by('labels').checked;
by('count').textContent=n+' candidate groups · check the original wording';}
document.addEventListener('change',refresh);refresh()</script></html>"""
(D/'Review_PRIVATE.html').write_text(page)
