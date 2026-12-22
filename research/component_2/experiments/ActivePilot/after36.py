"""Run from ActivePilot, passing the ABSA sample directory. No audit scoring."""
from compare import *
with sqlite3.connect('file:../Reviewer300/targets36_PRIVATE.sqlite3?mode=ro',uri=True) as db36:
 decisions36=db36.execute('select item,original,decision from history where version in (select max(version) from history group by item)').fetchall()
assert len(decisions36)==36
new=pairs.copy()
for k,o,d in decisions36:
 i=ids[k]
 assert i in alltr and set(o.split(','))==set(pairs[i])
 new[i]=d.split(',')
 assert len(dict(new[i]))==len(new[i]) and ('U' not in dict(new[i]) or len(new[i])==1)
demand={k:z for k,_,_,z in read('after21_PRIVATE.json')}
assert set(demand)=={raw[i]['id'] for i in alltr}
f=Path('train36_PRIVATE.json')
combined=[dict(id=raw[i]['id'],pairs=new[i],demand=demand[raw[i]['id']]) for i in alltr]
if not f.exists():write(f,combined)
assert read(f)==combined
diff=sum(set(pairs[i])!=set(new[i]) for i in alltr)
tdiff=sum(dict(pairs[i]).keys()!=dict(new[i]).keys() for i in alltr)
audit=[i for i,r in enumerate(raw) if r['role']=='audit']
for key in [norm,lambda r:r['video_id'],lambda r:r['comment_id']]:
 print('audit overlap with training + dev:',len({key(raw[i]) for i in audit}&{key(raw[i]) for i in pairs if raw[i]['role']!='audit'}))
print('early 200 overlap',len({raw[i]['id'] for i in audit}&set(dict(read('../Pilot252/200_labels_PRIVATE.json')))))
assert len(test)==146 and not set(V[alltr])&set(V[test])
assert not {norm(raw[i]) for i in alltr}&{norm(raw[i]) for i in test}
# Use the same previous definitions without their script's output writes.
source=Path('sentiment.py').read_text().split('res={}')[0].replace('from compare import *','')
def run(mapping):
 env=dict(globals(),pairs=mapping)
 exec(source,env)
 result={}
 for name,z in env['fitmore'](env['train'],env['dev']):
  m=env['metrics']('pairs',env['dev'],z)
  violations=sum(len({t[0] for t in tt})!=len(tt) or (len(tt)>1 and any(t.startswith('U') for t in tt)) for tt in [[t for t,yes in zip(env['forms'],row) if yes] for row in z])
  result[name]=dict(m,invalid=violations)
 return result
old=run(pairs)
assert old=={k:dict(v,invalid=old[k]['invalid']) for k,v in read('sentiment.json').items()}
updated=run(new)
lines=['# Target and sentiment review','',f'{diff} of 36 selected decisions changed the annotation. {tdiff} changed the target set and {diff-tdiff} changed only sentiment. No rows added. Original agreement remains unchanged.','',f'Fit on {len(alltr)} training comments. Exploratory comparison on 146 development comments from {len(set(V[test]))} videos with no training video or normalized text overlap. The audit set was not scored.','', 'Target and pair F1 are micro averages. Pair macro averages over target–sentiment combinations present in development. Exact counts require the entire set to match. Invalid rows include conflicting sentiments for one target or Other with another target.','', '|Model|Target before|After|Pair before|After|Macro before|After|Exact before → after|Invalid after|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for name,a0 in old.items():
 b0=updated[name]
 lines.append('|'+name+'|'+''.join(f'{m[k]:.3f}|' for k in ('target','F1','macro') for m in (a0,b0))+f"{a0['exact']} → {b0['exact']}|{b0['invalid']}|")
print(*lines,sep='\n')
Path('After36.md').write_text('\n'.join(lines)+'\n')
