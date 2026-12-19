"""Local SetFit reproduction. Run from ContextPilot2000 with path to absa_2k_v1."""
import os,sys,json,time
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_PROGRESS_BARS='1')
from pilot_data import *
import torch,transformers,sklearn
import torch.nn.functional as F
from transformers import AutoModel,AutoTokenizer
from sklearn.metrics import confusion_matrix,average_precision_score
torch.set_num_threads(4)
D=np.array([ann[i]['demand'] for i in keep])
train=tr[D[tr]!='Unclear']; test=dev[D[dev]!='Unclear']
y=(D!='No content demand').astype(int)
assert len(train)==1598 and len(test)==299 and y[test].sum()==25
print('positives',y[train].sum(), 'dev',y[test].sum(),torch.__version__,transformers.__version__,sklearn.__version__)
results={}
def evaluate(name,features,ids):
 z=normalize(features-features[ids].mean(0))
 m=LogisticRegression(class_weight='balanced',solver='liblinear',random_state=17,max_iter=1000).fit(z[ids],y[ids])
 pred=m.predict(z[test])
 tn,fp,fn,tp=map(int,confusion_matrix(y[test],pred).ravel())
 stats=dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=tp/max(tp+fp,1),recall=tp/(tp+fn),F1=f1_score(y[test],pred),macro=f1_score(y[test],pred,average='macro'),AP=average_precision_score(y[test],m.decision_function(z[test])))
 print(name,stats,flush=True)
 results[name]=stats
 Path('setfit_demand.json').write_text(json.dumps(results,indent=2))
evaluate('frozen-full',E,train)
assert results['frozen-full']['tp']==20 and results['frozen-full']['fp']==44
path=Path.home()/'.cache/huggingface/hub/models--intfloat--multilingual-e5-small/snapshots/614241f622f53c4eeff9890bdc4f31cfecc418b3'
tok=AutoTokenizer.from_pretrained(str(path),local_files_only=True)
X=tok(['query: '+r['text'] for r in rows],padding=True,truncation=True,max_length=128,return_tensors='pt')
lens=X.attention_mask.sum(1).numpy()
def encode(ids):
 n=int(lens[ids].max())
 mask=X.attention_mask[ids,:n]
 h=net(input_ids=X.input_ids[ids,:n],attention_mask=mask).last_hidden_state
 return F.normalize((h*mask.unsqueeze(-1)).sum(1))
for seed in [17,42,73]:
 start=time.time()
 torch.manual_seed(seed); rng=np.random.default_rng(seed)
 groups=[rng.choice(train[y[train]==v],32,replace=False) for v in [0,1]]
 few=np.concatenate(groups)
 evaluate(f'frozen-32-{seed}',E,few)
 net=AutoModel.from_pretrained(str(path),local_files_only=True,add_pooling_layer=False,attn_implementation='eager')
 net.embeddings.requires_grad_(False)
 opt=torch.optim.AdamW(net.encoder.parameters(),lr=2e-5)
 pairs=[]
 for j in range(5):
  for i in few:
   same=groups[y[i]]
   pairs.extend([(i,rng.choice(same[same!=i]),1),(i,rng.choice(groups[1-y[i]]),0)])
 rng.shuffle(pairs)
 net.train()
 for j,batch in enumerate(np.split(np.array(pairs),40)):
  opt.zero_grad()
  h=encode(batch[:,:2].reshape(-1)).reshape(16,2,-1)
  loss=F.mse_loss((h[:,0]*h[:,1]).sum(1),torch.tensor(batch[:,2],dtype=torch.float32))
  loss.backward()
  torch.nn.utils.clip_grad_norm_(net.parameters(),1)
  opt.step()
  if j%10==0:print(seed,j,round(loss.item(),4),round(time.time()-start))
 net.eval()
 z=np.zeros_like(E)
 with torch.no_grad():
  ids=np.r_[train,test]
  for block in np.array_split(ids[np.argsort(lens[ids])],80):z[block]=encode(block).numpy()
 evaluate(f'setfit-32-{seed}',z,few)
 evaluate(f'setfit-full-head-{seed}',z,train)
 del net,opt,h,loss
