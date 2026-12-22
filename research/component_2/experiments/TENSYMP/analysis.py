import numpy as np,json,re,sys,collections
from pathlib import Path
s=np.load("oof_PRIVATE.npz")
read=lambda p:json.loads(Path(p).read_text())
raw={r['id']:r for r in read(Path(sys.argv[1])/'sample.json')}
r=[raw[i] for i in s['ids']]
lab=read('../ActivePilot/train36_PRIVATE.json')
v=np.array([x['video_id'] for x in r]);uniq,inv=np.unique(v,return_inverse=True)
d=s['d'];y=s['y'];z=s['pair'];m=s['pred']>0
rng=np.random.default_rng(17)
W=rng.multinomial(len(uniq),np.ones(len(uniq))/len(uniq),5000)
def boot(a,b):
 a=a.reshape(len(v),-1);b=b.reshape(len(v),-1)
 counts=lambda ar:W@np.bincount(inv,weights=ar.sum(1))
 return 2*counts(a&b)/np.maximum(1,counts(a)+counts(b))
def f(a,b):return round(2*(a&b).sum()/max(1,a.sum()+b.sum()),3)
for name,ar in [('demand',[boot(d==1,b&(d>=0)) for b in m]),('pair',[boot(y,b) for b in z])]:
 print(name,'nested CI',np.percentile(ar[4],[2.5,97.5]),'context-hybrid',np.percentile(ar[3]-ar[2],[2.5,97.5]))
for group in ['drama','music','reality']:
 g=np.array([x['genre']==group for x in r]);print(group,g.sum(),sum(g&(d==1)),f(g&(d==1),g&m[-1]&(d>=0)),f(y[g],z[-1,g]))
for label in sorted({x['demand'] for x in lab}):
 g=np.array([x['demand']==label for x in lab]);print(label,g.sum(),m[-1,g].sum())
scripts=np.array([bool(re.search('[a-zA-Z]',x['text']))+2*bool(re.search('[\u0d80-\u0dff]',x['text'])) for x in r])
print('scripts',collections.Counter(scripts))
for a in ['P','S','C','A','R','J','V','H','G','M','U']:
 k=np.array([t[0]==a for t in s['tags']]);u=y[:,k].any(1);p=z[-1,:,k].T.any(1)
 print(a,u.sum(),p.sum(),f(u,p),f(y[:,k],z[-1][:,k]))
print('rare <10',sum(y.sum(0)<10),'zero hits',sum(((y&z[-1]).sum(0))==0))
print('common',sorted(zip(y.sum(0),s['tags']),reverse=True)[:8])
# offline sensitivity of predicted counts to repeating selected flagged rows
ok=(d>=0);flag=ok&m[-1];base=flag.sum()/ok.sum()
for n in (1,5,10):
 print('copies per flagged',n,base,(n+1)*flag.sum()/(ok.sum()+n*flag.sum()))
print('multiple',sum(y.sum(1)>1),sum(z[-1].sum(1)>1))
