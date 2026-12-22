import json,collections,zipfile,xml.etree.ElementTree as ET
def read(p):return json.load(open(p))
z=zipfile.ZipFile('Reviewer-300-Completed.xlsx')
ss=[''.join(i.itertext()) for i in ET.fromstring(z.read('xl/sharedStrings.xml'))]
def value(c):
 v=c.findtext('{*}v')
 return ss[int(v)] if c.get('t')=='s' else v
cells={c.get('r'):value(c) for c in ET.fromstring(z.read('xl/worksheets/sheet2.xml')).findall('.//{*}c')}
A=dict(read('../Curve1200/snapshot_PRIVATE.json'))
for n in [1,2]:
 for i,p,d,_ in read(f'../ActivePilot/round{n}/frozen_PRIVATE.json'):A[i]=[json.loads(p),d]
rev={i:(x,y) for i,x,y in read('../ActivePilot/training82_PRIVATE.json')}
B=read('second_PRIVATE.json')
opts=['Praise / support','Criticism','Neutral','Mixed','Unclear']
rows=[]
for j in range(4,304):
 i=int(cells[f'A{j}'])
 r=B[str(i)]
 for c in 'EFGHIJKLMNOPQ':assert (cells.get(c+str(j)) or '')==r.get(cells[c+'3'].split(' (')[0],'')
 p,d=A[i]
 assert d==rev[i][0]
 q=[k+'+-0~?'[opts.index(r[cells[c+'3']])] for c,k in zip('FGHIJKLMNOP','PSCARJVHGMU') if cells[c+'3'] in r]
 rows.append((i,d,rev[i][1],r['Demand'],dict(p),dict(q)))
print(cells['E1'],collections.Counter(cells[f'B{j}'] for j in range(4,304)),sum(bool(r.get('Notes')) for r in B.values()))
def score(pairs):
 a,b=zip(*pairs);n=len(a);c=collections.Counter(a);e=sum(c[k] for k in b)/n;h=sum(x==y for x,y in pairs)
 return f'{h}/{n} = {h/n:.1%}, kappa {(h-e)/(n-e):.3f}'
out=['# Independent review • 300 training comments','Random sample from 1,167 training items, seed 20261222. Agreement before any joint adjudication.']
for j in (1,2):
 pairs=[(r[j],r[3]) for r in rows]
 out.append(('Initial' if j==1 else 'Revised')+' demand, five classes including unclear — '+score(pairs))
 out.append('Binary demand excluding either unclear — '+score([(a!='No content demand',b!='No content demand') for a,b in pairs if 'Unclear' not in (a,b)]))
 print(collections.Counter(pairs))
out+=['Exact target set matches — '+str(sum(p.keys()==q.keys() for *_,p,q in rows))+'/300','Exact target and sentiment matches — '+str(sum(p==q for *_,p,q in rows))+'/300','Sentiment on jointly selected targets only, five classes — '+score([(p[k],q[k]) for *_,p,q in rows for k in p.keys()&q.keys()]),'Cohen’s kappa is unweighted. Joint sentiment excludes missed targets. These are agreement measures, not model accuracy.']
print(*out,sep='\n')
open('Agreement.md','w').write('\n\n'.join(out))
