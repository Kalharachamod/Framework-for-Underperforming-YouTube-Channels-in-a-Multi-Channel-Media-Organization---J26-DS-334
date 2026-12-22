from pathlib import Path
import numpy as np, json, csv, re, sys,itertools,collections,html,unicodedata
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
B=Path(sys.argv[1])
read=lambda p:json.loads(p.read_text())
labels={k:l for k,o,l in read(Path('../training82_PRIVATE.json')) if l not in ['Unclear','No content demand']}
raw=read(B/'sample.json')
ix=[i for i,r in enumerate(raw) if r['id'] in labels]
rows=[raw[i] for i in ix]
assert len(ix)==len(labels)==91 and all(r['role']=='train' for r in rows)
ids=[r['id'] for r in rows];by=dict(zip(ids,rows))
programmes=collections.defaultdict(list)
meta={}
for i,r in enumerate(rows):
 programmes[r['programme']].append(i)
 f=B/(r['video_id']+'.threads.json')
 if f.exists():
  for cid,t,date,author in read(f)['rows']:
   if cid==r['comment_id']:meta[r['id']]=(date[:10],author)
lookup={r['comment_id']:r['id'] for r in rows if r['id'] not in meta}
with open(B.parent/'experiment_3a/expanded_comments.csv',encoding='utf-8-sig') as file:
 for r in csv.DictReader(file):
  if r['comment_id'] in lookup:meta[lookup[r['comment_id']]]=(r['published_at'][:10],r['author_hash'])
assert len(meta)==91
# Analyst reading, separate from text models. Multiple demands per comment allowed.
themes={
'Invite Chamara Weerasinghe':[419,647,1257,1555,1628],
'Invite Chamara Ranawaka':[419,587,647,1628],
'Invite Damith Asanka':[419,647],
'Invite Karunarathna Divulgane':[1635,1965],
'Keep Dew and Manasi together':[833,1203,1229,1857],
'Recast Vidu':[187,467,900],
'Remove Kavi from the story':[947,996,1023],
'Pair Tehan with Saranya':[197,1423],
'Bring Meesha and Mahi together':[753,860],
'Show Roshan Pilapitiya’s character':[1557,1824],
'Bring Ajith and Sachini together':[1351,1876],
'Show more romantic Adi and Niki scenes':[932,1958],
'Show Adi and Niki getting married':[658,1405]}
# Candidate matching rules written after seeing this sample
patterns=[
['චාමරවීරසිංහ|chamaraweerasingh'],['චාමරරනවක|චාමරණවක|chamararanawaka'],['දමිත්අසන්ක|damithasanka'],['දිවුල්ගනේ|diwlgana'],
['දේව්|දෙව්','මානස|මනස','වෙන්|වෙනකර|එකටඉන්න'],
['විදූ|විදු|widumini','නිළිය|නිලිය|niliyak','වෙන|wena|මාරු'],
['කවී|kawi|kavee','අයින්|ainkar'],['ටෙහාන්','සාරන්‍යා','සෙට්'],
['meesha|mishi','mahi','ekathu'],['roshanpilapitiya','pennann'],
['ajith|අජිත්|අජිත','sachini|සචිනි','ekathu|එකතු'],
['adi','niki','lassana','kotas'],['adi|ආදි','niki|නිකී','wedding|බන්දව']]
def clean(s):return re.sub(r'[^a-z\u0d80-\u0dff]','',unicodedata.normalize('NFC',s.lower()))
matches={}
for (name,keys),pats in zip(themes.items(),patterns,strict=True):
 prog=by[keys[0]]['programme']
 assert all(by[k]['programme']==prog for k in keys)
 matches[name]=[ids[j] for j in programmes[prog] if all(re.search(p,clean(rows[j]['text'])) for p in pats)]
 print(name, matches[name],len({meta[k][1] for k in matches[name]}),len({by[k]['video_id'] for k in matches[name]}))
def pairs(groups):return {tuple(sorted(pair)) for g in groups for pair in itertools.combinations(g,2)}
ref=pairs(themes.values())
def stats(pred):
 n=len(pred&ref)
 return [len(pred),n,len(ref),round(n/max(1,len(pred)),3),round(n/len(ref),3)]
E=normalize(np.load(B/'e5.npy')[ix])
T=[r['text'] for r in rows]
C=TfidfVectorizer(analyzer='char',ngram_range=(2,5),sublinear_tf=True).fit_transform(T)
vector=TfidfVectorizer(token_pattern=r'[^\s.,!?❤]+',ngram_range=(1,2))
W=vector.fit_transform(T)
groups={};results={};kw={}
for name,sim,cuts in [('E5',E@E.T,[.8,.85,.9,.95]),('Character',(C@C.T).toarray(),[.1,.2,.3,.4]),('Hybrid',.5*(E@E.T+(C@C.T).toarray()),[.45,.5,.55,.6])]:
 for cut in cuts:
  key=name+' '+str(cut);groups[key]=[]
  for vals in programmes.values():
   if len(vals)<2:continue
   d=np.clip(1-sim[np.ix_(vals,vals)],0,2);np.fill_diagonal(d,0)
   cl=AgglomerativeClustering(n_clusters=None,metric='precomputed',linkage='average',distance_threshold=1-cut).fit_predict(d)
   for lab in set(cl):
    pos=np.array(vals)[cl==lab]
    if len(pos)<2:continue
    g=[ids[j] for j in pos];groups[key].append(g)
    w=np.asarray(W[pos].mean(axis=0)).ravel()
    kw[tuple(g)]=', '.join(vector.get_feature_names_out()[w.argsort()[::-1][:4]])
  results[key]=stats(pairs(groups[key]))
results['Alias rules']=stats(pairs(matches.values()))
print(results,'source',len(programmes),len(set(r['video_id'] for r in rows)),sum(not a for _,a in meta.values()))
Path('metrics.json').write_text(json.dumps(results,indent=2))
esc=html.escape
out=['''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Audience requests | Pilot</title>
<style>body{font:16px/1.55 system-ui;background:#f3f6fa;color:#182d46;max-width:1030px;margin:auto;padding:24px}header{background:#133354;color:white;padding:23px;border-radius:14px}h1{margin:4px 0}small{color:#486177}details{padding:14px;background:white;border:1px solid #dce4ee;border-radius:10px;margin:8px 0}summary{cursor:pointer}b{color:#08695f}p{white-space:pre-wrap}select{font:inherit;padding:8px;margin:8px;max-width:95%}article{border-top:1px solid #ddd;padding-top:10px;margin-top:10px}</style>
<header>COMPONENT 2 &nbsp; / &nbsp; TRAINING SAMPLE<h1>Recurring audience requests</h1>91 demand comments · 53 videos · 13 programmes</header>
<p>Grouped by AI reading of researcher-labelled demand comments. Open a request to check the evidence. Counts describe this sample only. A comment may request several guests. Accounts are distinct stored author hashes within each group.</p>
<label>Programme <select onchange="for(let d of document.querySelectorAll('details')) d.hidden=!!this.value && d.dataset.prog!==this.value"><option value="">All programmes</option>''']
for p in sorted(programmes):out.append(f'<option>{esc(p)}</option>')
out.append('</select></label>')
def card(title,keys):
 p=by[keys[0]]['programme'];a={};vid=set()
 for k in keys:
  a.setdefault(meta[k][1],len(a)+1);vid.add(by[k]['video_id'])
 out.append(f'<details data-prog="{esc(p)}"><summary><strong>{esc(title)}</strong> · {esc(p)}<br><b>{len(keys)} comments · {len(a)} distinct accounts · {len(vid)} videos</b></summary>')
 for k in sorted(keys,key=lambda k:meta[k][0]):
  r=by[k];date,author=meta[k]
  out.append(f'<article><small>Item {k} · {date} · Account {a[author]} within this group · {esc(labels[k])}<br>{esc(r["title"])}</small><p>{esc(r["text"])}</p></article>')
 out.append('</details>')
for title,keys in sorted(themes.items(),key=lambda x:-len(set(meta[k][1] for k in x[1]))):card(title,keys)
covered=set(itertools.chain.from_iterable(themes.values()))
out.append('<h2>Other requests and uncertain matches</h2>These are outside the selected themes. A first name alone cannot distinguish the two Chamaras.')
for p,indices in programmes.items():
 rest=[ids[j] for j in indices if ids[j] not in covered]
 if rest:card('Review separately',rest)
out.append('<h2>Automatic clustering · diagnostic only</h2>Each expandable cluster shows its TF-IDF keywords. Similar wording can conceal different requests.')
for k in ('E5 0.9','Character 0.2','Hybrid 0.5'):
 for g in groups[k]:card(k+' · '+kw[tuple(g)],g)
Path('Requests_PRIVATE.html').write_text(''.join(out))
lines=['# Recurring audience requests · 22 December 2026','',f'AI contextual review of 91 training positives from 53 videos across 13 programmes identified {len(themes)} candidate themes spanning {len(covered)} distinct comments. Multiple themes may share a comment. Counts are conditional on the sampled and enriched training data. The classifier did not select these positives. No audit scoring.','','| Programme | Request | Comments | Distinct author hashes | Videos | Initial rule hits |','|---|---|---:|---:|---:|---:|']
for name,keys in themes.items():
 lines.append(f"| {by[keys[0]]['programme']} | {name} | {len(keys)} | {len(set(meta[k][1] for k in keys))} | {len(set(by[k]['video_id'] for k in keys))} | {len(matches[name])} |")
lines+=['','## Pair retrieval','', 'Within each programme, average-linkage clustering uses cosine distance on frozen multilingual E5-small, character 2–5 gram TF-IDF or their equally weighted similarities. Keywords use word TF-IDF. Compare pairs sharing a cluster to 32 pairs sharing a proposed theme. Reference themes are selective and unverified. A missing pair need not be wrong. The alias rules were written after reading these comments and are not an independent benchmark.','','| Method and similarity cutoff | Pairs returned | Reference pairs recovered |','|---|---:|---:|']
for key,v in results.items():lines.append(f'| {key} | {v[0]} | {v[1]} / 32 |')
lines+=['','The initial rules missed spelling variants and a joiner-normalisation mismatch. Bare first names were left unresolved. Author hashes are proxies for accounts, not verified people. Video counts need not equal episode counts. The sample cannot establish trends, unmet demand, or effects on views.','', 'Next test on fresh episodes with blind human review of the requested action and entity. Include negative comments, compare detected and missed requests, and check repeated-account effects.']
Path('Results.md').write_text('\n'.join(lines))
