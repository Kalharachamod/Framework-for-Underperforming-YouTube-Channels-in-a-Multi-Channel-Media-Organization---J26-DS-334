from pathlib import Path
src=Path('benchmark.py').read_text().split('allidx=')[0]
exec(src.replace('for x in (p,c,hy,ctx):','for x in (hstack([hy,.6*p],format="csr"),hstack([hy,.5*h],format="csr")):'))
allidx=np.arange(len(a));prog=np.array([r['programme'] for r in rows])
for groups in [list(folds(allidx,5)),[(np.flatnonzero(prog!=p),np.flatnonzero(prog==p)) for p in sorted(set(prog))]]:
 pred=np.zeros((2,len(a)));pair=np.zeros((2,*y.shape),bool)
 for tr,te in groups:
  assert not set(v[te])&set(v[tr]) and not set(norm[tr])&set(norm[te])
  pred[:,te],pair[:,te]=run(tr,te)
 for m,z in zip(pred,pair):print(len(groups),df(allidx,m),pf(allidx,z),flush=True)
