"""Candidate discovery. Inputs are programme buckets, comments and titles only."""
import re,unicodedata,collections,json,sys
from pathlib import Path
from collections import Counter,defaultdict
con=dict(zip('කඛගඝඞඟචඡජඣඤඥඦටඨඩඪණඬතථදධනඳපඵබභමඹයරලවශෂසහළෆ','k kh g gh ng ng ch ch j j ny gn nj t th d dh n nd th th d dh n nd p ph b bh m mb y r l w sh sh s h l f'.split(),strict=True))
ind=dict(zip('අආඇඈඉඊඋඌඍඎඏඐඑඒඓඔඕඖ','a aa ae ae i ii u uu ru ru lu lu e ee ai o oo au'.split(),strict=True))
vow=dict(zip('ාැෑිීුූෘෙේෛොෝෞෟෲෳ','aa ae ae i ii u uu ru e ee ai o oo au lu ru lu'.split(),strict=True));vow['්']=''
def roman(s):
 s=unicodedata.normalize('NFC',s.lower()).replace('\u200d','')
 out=''
 for j,c in enumerate(s):
  if c in con:out+=con[c]+vow.get(s[j+1:j+2],'a')
  elif c not in vow:out+=ind.get(c,{'ං':'ng','ඃ':'h'}.get(c,c))
 return out
def tokens(s):
 return re.findall('[a-zA-Z]+|[\u0d80-\u0dff]+',unicodedata.normalize('NFC',s).replace('\u200d',''))
def key(t):
 s=roman(t)
 s=re.sub('sh','s',s).replace('v','w').replace('th','t').replace('ee','i')
 s=re.sub(r'(.)\1+',r'\1',s)
 return s
def forms(t):
 s=key(t)
 yield s
 for suffix in ['wath','wat','wata','wage','gen','ge','ta','wa','yi','yai','i','wai','wayi','wama','la','lawat','t','gi']:
  if s.endswith(suffix) and len(s)-len(suffix)>=3:yield s[:-len(suffix)]
def prepare():
 B=Path(sys.argv[1])
 raw=json.loads((B/'sample.json').read_text())
 keys={i for i,o,l in json.loads(Path('../training82_PRIVATE.json').read_text()) if l!='Unclear'}
 rows={r['id']:r for r in raw if r['id'] in keys}
 assert len(rows)==1157 and all(r['role']=='train' for r in rows.values())
 blocked={r['comment_id'] for r in raw if r['role']!='train'}
 videos={r['video_id']:r for r in rows.values()}
 docs=defaultdict(dict)
 for vid,r in videos.items():
  f=B/(vid+'.threads.json')
  if f.exists():
   for cid,txt,*_ in json.loads(f.read_text())['rows']:
    if cid not in blocked:docs[r['programme']][cid]=txt
 for r in rows.values():docs[r['programme']][r['comment_id']]=r['text']
 return rows,docs
def build(rows,docs):
 tf={};title=defaultdict(set); examples=defaultdict(Counter)
 for p,comments in docs.items():
  tf[p]=Counter()
  for s in comments.values():
   ts=tokens(s);tf[p].update(set(key(t) for t in ts))
   for t in ts:examples[p,key(t)][t]+=1
 for r in rows.values():
  p=r['programme']
  title[p].update(key(t) for t in tokens(r['title']) if key(t) not in map(key,tokens(p)))
 return tf,title,examples
def discover(rows,docs):
 tf,title,ex=build(rows,docs)
 freq=Counter(k for c in tf.values() for k in c)
 catalog={}
 for p,c in tf.items():
  roots=defaultdict(set)
  for w in c:
   if len(w)<3 or freq[w]>4:continue
   root=max(forms(w),key=lambda k:c[k] if freq[k]<=4 else 0)
   roots[root].add(w)
  scores={}
  for root,variants in roots.items():
   if c[root]<2:continue
   support=sum(c[w] for w in variants)
   scores[root]=round((support+min(5,len(variants)-1))*(1.6 if root in title[p] else 1)/(freq[root]**.5),3)
  catalog[p]=[(k,ex[p,k].most_common(1)[0][0],s) for k,s in sorted(scores.items(),key=lambda v:(-v[1],v[0]))]
 return catalog
if __name__=='__main__':
 rows,docs=prepare()
 for p,items in discover(rows,docs).items():print(p,items[:5])
 print(sum(map(len,docs.values())))
