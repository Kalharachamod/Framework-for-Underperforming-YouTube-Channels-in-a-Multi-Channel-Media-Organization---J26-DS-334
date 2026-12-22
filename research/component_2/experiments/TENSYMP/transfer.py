from pathlib import Path
exec(Path('benchmark.py').read_text().split('allidx=')[0])
programmes=np.array([r['programme'] for r in rows])
m=np.zeros((4,len(a)));z=np.zeros((4,*y.shape),bool)
for p in sorted(set(programmes)):
 te=np.flatnonzero(programmes==p)
 tr=np.flatnonzero((programmes!=p)&~np.isin(norm,norm[te]))
 assert not set(v[te])&set(v[tr])
 m[:,te],z[:,te]=run(tr,te)
 print(p,len(te),pf(te,z[2,te]),pf(te,z[3,te]),flush=True)
for b,c in zip(m,z):print(df(np.arange(len(a)),b),pf(np.arange(len(a)),c),f1_score(y,c,average='macro',zero_division=0))
np.savez('transfer_PRIVATE.npz',pred=m,pair=z)
