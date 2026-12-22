from pathlib import Path
import sys,json,collections,numpy as np,ast,itertools
sys.path.insert(0,'../ActivePilot/Discovery')
from names import find,index,discover
s=np.load('oof_PRIVATE.npz')
raw={r['id']:r for r in json.loads((Path(sys.argv[1])/'sample.json').read_text())}
pred={}
for j in range(5):
 train={i:raw[i] for i in s['ids'][s['fold']!=j]}
 docs=collections.defaultdict(dict)
 for i,r in train.items():docs[r['programme']][i]=r['text']
 cat={p:index(items,docs[p]) for p,items in discover(train,docs).items()}
 for i in s['ids'][s['fold']==j]:
  r=raw[i];p=r['programme']
  pred[int(i)]=[(p,*x) for x in find(r['text'],r['genre'],cat[p])]
code=ast.parse(Path('../ActivePilot/Discovery/run.py').read_text())
themes=ast.literal_eval(next(x.value for x in code.body if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)=='themes'))
def pairs(g):return {pair for ids in g.values() for pair in itertools.combinations(sorted(set(ids)),2)}
for mask in [s['d']==1,(s['pred'][-1]>0)&(s['d']>=0)]:
 groups=collections.defaultdict(list)
 for i in s['ids'][mask]:
  for k in pred[i]:groups[k].append(int(i))
 print(mask.sum(),sum(bool(pred[i]) for i in s['ids'][mask]),len(pairs(groups)&pairs(themes)),len(pairs(themes)),[(k,v) for k,v in groups.items() if len(v)>1])
