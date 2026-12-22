from binary_review import *
screen=np.load('screen_PRIVATE.npz')
ix=screen['ix']
x=np.stack([screen[k] for k in screen.files if k!='ix'])
votes=(x>0).sum(0)
rank=x.argsort(axis=1).argsort(axis=1).mean(0)
neg=np.flatnonzero(D[ix]==0)
assert len(neg)==1065
print(collections.Counter(votes[neg]))
top=sorted(neg,key=lambda j:(votes[j],rank[j]),reverse=True)[:15]
for j in top:
 r=raw[ix[j]];print(r['id'],votes[j],r['programme'],r['text'][:150])
scores={**read('binary_scores.json'),**read('binary_few.json')}
for k,v in scores.items():
 if 'revised|pooled' in k or 'Hybrid LR' in k:print(k,v[:5],round(v[7],3))
from html import escape
flags=neg[votes[neg]>=4]
rng=np.random.default_rng(20261222)
batch=np.r_[flags,rng.choice(np.setdiff1d(neg,flags),10,replace=False)]
rng.shuffle(batch)
assert len(batch)==29
out=['<!doctype html><meta charset="utf-8"><title>Demand check</title><style>body{max-width:800px;margin:2em auto;padding:1em;font:17px/1.6 system-ui;color:#173655}article{border-top:1px solid #aaa;padding:1em}small{color:#566678}p{white-space:pre-wrap}</style><h1>Optional training check · 29 comments</h1>Read-only. Look for a specific content outcome the team can address. Check who the comment addresses. No changes are saved here.']
for j in batch:
 r=raw[ix[j]]
 out.append(f"<article><b>Item {r['id']} · {escape(r['programme'])}</b><br><small>{escape(r['title'])}</small><p>{escape(r['text'])}</p></article>")
Path('Check29_PRIVATE.html').write_text(''.join(out))
pred=np.load('binary_predictions_PRIVATE.npz')
g=np.unique(V[test],return_inverse=True)[1]
w=np.random.default_rng(20261222).multinomial(len(set(g)),np.ones(len(set(g)))/len(set(g)),10000)
def f(k):
 z=pred[k];y=D[test]>0
 c=lambda a:w@np.bincount(g,weights=a)
 return 2*c(z&y)/np.maximum(1,c(z)+c(y))
lo,hi=np.percentile(f('revised|pooled|Hybrid LR')-f('original|pooled|Hybrid LR'),[2.5,97.5])
print(lo,hi)
lines=['''# Binary audience demand · 22 December 2026

The 53 training decisions were joined by item ID. Five initial positives became negative, seven became unclear, 37 switched positive subtype and four kept their label. No originals were overwritten. Reviews were selective and included AI discussion. These are exploratory results.

The four pools start with the training partition of 1,200, then add 100 active or 100 random items separately, or both. The fixed development comparison uses 146 comments across 49 videos with 11 positives. No audit scoring. Subtypes collapse before fitting. Unclear rows are excluded. All models below use binary targets. The SetFit-style comparison shares a single E5 adaptation on 64 stable seed examples across conditions and refits each binary head. It is a single-seed sensitivity check.

Hybrid LR pooled F1 moved from .480 to .583. Paired 95% interval for the difference from 10,000 development-video resamples is '''+f'[{lo:.3f}, {hi:.3f}].'+''' It omits model selection and training variation. The seed-only score decreased. Do not infer a general benefit.

## Optional check

Among 1,065 original training negatives, 19 were predicted positive by at least four of six binary models using five out-of-fold video groups. The models share features. Their agreement is a review hint only. The separate private list mixes these 19 with 10 random remaining negatives. Do not use this targeted list to estimate the error rate or to change evaluation labels.

## Scores

| Labels | Pool | Model | Train | Positives | TP | FP | FN | Precision | Recall | F1 | Average precision |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|''']
for k,v in sorted(scores.items()):
 lines.append('|'+k+'|'+'|'.join(str(n) if j<5 else f'{n:.3f}' for j,n in enumerate(v))+'|')
Path('BinaryResults.md').write_text('\n'.join(lines))
for j in flags:
 if j not in top:print(raw[ix[j]]['id'],raw[ix[j]]['text'][:150])
