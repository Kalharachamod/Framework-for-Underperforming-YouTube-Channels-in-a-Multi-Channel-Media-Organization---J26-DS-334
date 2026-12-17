from pilot_data import *
from sklearn.svm import LinearSVC
from scipy.special import log_expit
import torch
torch.manual_seed(17);torch.set_num_threads(3)
def tf(key,**kw):
 seq=[r[key] for r in rows]
 return TfidfVectorizer(**kw).fit([seq[i] for i in tr]).transform(seq)
text=tf('text',analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True)
other=hstack([normalize(E-E[tr].mean(0)),.6*tf('programme',token_pattern=r'.+'),.5*tf('title',analyzer='char',ngram_range=(3,5),min_df=2)],format='csr')
x=hstack([text,other],format='csr')
def lr(weight='balanced'):return LogisticRegression(class_weight=weight,solver='liblinear',random_state=17,max_iter=1000)
def linear(A,B,yy,wt):
 scores=np.full((B.shape[0],yy.shape[1]),-np.inf)
 for j,t in enumerate(yy.T):
  if t.any():scores[:,j]=lr(wt).fit(A,t).decision_function(B)
 return scores
zz={}
def save(k,z):
 zz[k]=z;print(k,metrics(z),flush=True)
 np.savez('trials_PRIVATE.npz',**zz)
for wt in [None,'balanced']:
 z=decode(linear(x[tr],x[dev],Y[tr],wt))
 save('Balanced' if wt else 'Original',z)
assert np.isclose(metrics(zz['Original'])[0],json.loads(Path('results.json').read_text())['models']['Char + E5 + programme + title']['pair_macro'])
# Drop 20% of character features in training copies; retain original contextual features.
from scipy.sparse import vstack
rng=np.random.default_rng(17)
A=text[tr].copy()
A.data[rng.random(len(A.data))<.2]=0
A.eliminate_zeros()
aug=hstack([normalize(A),other[tr]],format='csr')
for name,extra in [('Duplicate control',x[tr]),('Feature augmentation',aug)]:
 save(name,decode(linear(vstack([x[tr],extra]),x[dev],np.tile(Y[tr],(2,1)),'balanced')))
# Target screen, then local sentiment classifiers or one shared sentiment classifier.
types=sorted(set(t[0] for t in tags))
yt=np.column_stack([Y[:,[t[0]==k for t in tags]].any(1) for k in types])
target=linear(x[tr],x[dev],yt[tr],'balanced')
hits=np.zeros_like(target,dtype=bool)
for i,row in enumerate(target):
 for j in np.argsort(-row):
  if hits[i].any() and (row[j]<0 or types[j]=='U'):continue
  hits[i,j]=True
  if types[j]=='U':break
ix,jx=np.where(Y[tr])
onehot=np.eye(len(types))
sents=np.array([t[1] for t in tags])
from sklearn.linear_model import LogisticRegression as LR
shared=LR(class_weight='balanced',max_iter=400,random_state=17).fit(hstack([x[tr[ix]],onehot[[types.index(tags[j][0]) for j in jx]]]),sents[jx])
for mode in ['Per-target sentiment','Shared sentiment']:
 z=np.zeros_like(Y[dev])
 for j,k in enumerate(types):
  cols=np.flatnonzero([t[0]==k for t in tags])
  a=tr[yt[tr,j]]; b=np.flatnonzero(hits[:,j])
  if not len(b):continue
  true=sents[cols][Y[a][:,cols].argmax(1)]
  if mode.startswith('Per'):
   if len(set(true))==1:pred=[true[0]]*len(b)
   else:pred=LR(class_weight='balanced',max_iter=400,random_state=17).fit(x[a],true).predict(x[dev[b]])
  else:
   allp=shared.predict_proba(hstack([x[dev[b]],np.tile(onehot[j],(len(b),1))]))
   allp[:,~np.isin(shared.classes_,np.unique(true))]=0
   pred=shared.classes_[allp.argmax(1)]
  z[b,[tags.index(k+t) for t in pred]]=True
 save(mode,z)
# Exact dual parameterization of linear head, using the training Gram matrix.
K=torch.tensor((x[tr]@x[tr].T).toarray(),dtype=torch.float32)
Kd=torch.tensor((x[dev]@x[tr].T).toarray(),dtype=torch.float32)
truth=torch.tensor(Y[tr],dtype=torch.float32)
for gamma in [0,2]:
 coef=torch.zeros_like(truth,requires_grad=True)
 bias=torch.zeros(truth.shape[1],requires_grad=True)
 pos=truth.sum(0).clamp(min=1)
 weights=torch.where(truth.bool(),len(tr)/(2*pos),len(tr)/(2*(len(tr)-pos)))
 opt=torch.optim.LBFGS([coef,bias],max_iter=150,line_search_fn='strong_wolfe')
 def closure():
  opt.zero_grad()
  val=K@coef
  margin=(val+bias)*(2*truth-1)
  loss=(weights*torch.nn.functional.softplus(-margin)*torch.sigmoid(-margin)**gamma).sum()+.5*((coef*val).sum()+bias.square().sum())
  loss.backward();return loss
 opt.step(closure)
 s=(Kd@coef+bias).detach().numpy()
 assert np.isfinite(s).all()
 s[:,~Y[tr].any(0)]=-np.inf
 save('BCE control' if not gamma else 'Focal gamma 2',decode(s))
