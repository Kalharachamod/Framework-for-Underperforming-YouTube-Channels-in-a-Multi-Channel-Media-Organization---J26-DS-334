from pathlib import Path
import os,sys,json,collections
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent/'ActivePilot'))
os.environ.update(REVIEW_PORT='8579',REVIEW_BATCH='36')
import decisions as app
def read(f):return json.loads((base/f).read_text())
names=dict(zip('PSCARJVHGMU',['Programme / production','Story / pairing','Fictional character','Actor / acting','Contestant / performance','Judges / judging','Voting process','Host','Guest / singer','Song / band / arrangement','Other']))
opts=dict(zip('+-0~?',['Praise / support','Criticism','Neutral','Mixed','Unclear']))
first=dict(read('../Curve1200/snapshot_PRIVATE.json'))
for n in (1,2):
 for i,p,d,_ in read(f'../ActivePilot/round{n}/frozen_PRIVATE.json'):first[i]=[json.loads(p),d]
second=read('second_PRIVATE.json')
pool=[[],[]]
for i,p,t,x in read('rows.json'):
 a=dict(first[i][0]); b=second[str(i)]
 y={k:list(opts)[list(opts.values()).index(b[v])] for k,v in names.items() if v in b}
 if a==y:continue
 g=int(a.keys()==y.keys())
 pool[g].append(dict(id=i,p=p,t=t,x=x,a=a,b=y,n=b.get('Notes',''),g=['Target','Sentiment'][g]))
assert list(map(len,pool))==[100,33]
selected=[]
for group,count in zip(pool,[26,10]):
 def signature(r):
  a,b=r['a'],r['b']
  return tuple(sorted(a.keys()^b.keys())) or tuple(sorted(k+''.join(sorted([a[k],b[k]])) for k in a if a[k]!=b[k]))
 freq=collections.Counter(map(signature,group)); used=collections.Counter()
 for j in range(count):
  def score(r):
   key=signature(r)
   return (freq[key]**.55/(1+used[key])**1.5)*(1.6 if r['p'] not in [z['p'] for z in selected] else 1)
  r=max(group,key=score);group.remove(r);used[signature(r)]+=1;selected.append(r)
def enc(a):return ','.join(k+a[k] for k in names if k in a)
class Valid:
 def __contains__(self,d):
  if not isinstance(d,str) or not d:return False
  fields=d.split(',')
  if any(len(x)!=2 or x[0] not in names or x[1] not in opts for x in fields):return False
  a=dict(fields)
  return len(a)==len(fields) and ('U' not in a or len(a)==1) and enc(a)==d
app.choices=Valid()
app.items={r['id']:enc(r['a']) for r in selected}
assert len(app.items)==36 and all(enc(r[k]) in app.choices for r in selected for k in ('a','b'))
app.db=base/'targets36_PRIVATE.sqlite3'
page=(base/'targets.html').read_text()
app.html=page.replace('DATA_HERE',json.dumps([selected,names,opts]).replace('<',r'\u003c'))
if __name__=='__main__':
 app.init()
 app.ThreadingHTTPServer(('127.0.0.1',app.port),app.Handler).serve_forever()
