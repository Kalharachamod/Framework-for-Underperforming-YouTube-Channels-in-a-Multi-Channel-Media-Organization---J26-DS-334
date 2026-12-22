from shared import *
import copy
D=d; tags=[0,1];used=set(range(len(d)))
import os,time
os.environ.update(TOKENIZERS_PARALLELISM='false',HF_HUB_OFFLINE='1')
import torch
from torch import nn
from transformers import AutoModel,AutoTokenizer
torch.manual_seed(17);torch.set_num_threads(4)
tok=AutoTokenizer.from_pretrained('../ContextPilot2000/xlmr_base',local_files_only=True)
model=AutoModel.from_pretrained('../ContextPilot2000/xlmr_base',local_files_only=True,add_pooling_layer=False,attn_implementation='eager').eval()
# Cache outputs from frozen first eleven layers. Last layer stays trainable.
layer=model.encoder.layer[-1]
model.encoder.layer=nn.ModuleList(list(model.encoder.layer)[:-1])
texts=[r['programme']+' | '+r['text'] if i in used else "" for i,r in enumerate(rows)]
X=tok(texts,truncation=True,max_length=80,padding=True,return_tensors='pt')
mask=X['attention_mask'];lens=mask.sum(1)
H=torch.zeros((len(texts),mask.size(1),768),dtype=torch.float32)
start=time.time()
with torch.no_grad():
 for j,ids in enumerate(lens.argsort().split(24)):
  n=int(lens[ids].max())
  H[ids,:n]=model(input_ids=X.input_ids[ids,:n],attention_mask=mask[ids,:n]).last_hidden_state
  if j%20==0:print('encoding',j,round(time.time()-start),flush=True)
del model
base=layer
scores=np.full(len(d),np.nan)
for j,(tr,dev) in enumerate(splits):
 print('fold',j)
 torch.manual_seed(17)
 layer=copy.deepcopy(base)
 head=nn.Sequential(nn.LayerNorm(768),nn.Dropout(.15),nn.Linear(768,len(tags)))
 opt=torch.optim.AdamW([dict(params=layer.parameters(),lr=3e-5),dict(params=head.parameters(),lr=.002)],weight_decay=.01)
 def logits(ids):
  n=int(lens[ids].max());m=mask[ids,:n].float()
  h=layer(H[ids,:n],attention_mask=(1-m[:,None,None,:])*-10000)
  if isinstance(h,tuple):h=h[0]
  return head((h*m[:,:,None]).sum(1)/m.sum(1,keepdim=True))
 target=torch.tensor(D,dtype=torch.long)
 loss=nn.CrossEntropyLoss(weight=torch.tensor((len(tr)/np.bincount(D[tr]))**.5,dtype=torch.float32))
 for epoch in range(4):
  layer.train();head.train()
  for ids in torch.tensor(tr)[torch.randperm(len(tr))].split(32):
   opt.zero_grad();l=loss(logits(ids),target[ids]);l.backward()
   torch.nn.utils.clip_grad_norm_(list(layer.parameters())+list(head.parameters()),1.)
   opt.step()
  print('epoch',epoch+1,round(time.time()-start),flush=True)
 layer.eval();head.eval()
 with torch.no_grad():
  s=torch.cat([logits(ids) for ids in torch.tensor(dev).split(32)]).numpy()
 assert np.isfinite(s).all()
 scores[dev]=s[:,1]-s[:,0]
save('xlmr',scores)
