from pathlib import Path
import json,os,sys
os.environ.update(HF_HUB_OFFLINE="1",TOKENIZERS_PARALLELISM="false")
import torch,numpy as np
torch.set_num_threads(3)
from transformers import AutoTokenizer,AutoModel
D=Path(__file__).resolve().parents[2]/'outputs'/'absa_2k_v1'
model=Path.home()/'.cache/huggingface/hub/models--intfloat--multilingual-e5-small/snapshots/614241f622f53c4eeff9890bdc4f31cfecc418b3'
token=AutoTokenizer.from_pretrained(str(model),local_files_only=True)
net=AutoModel.from_pretrained(str(model),local_files_only=True).eval()
B=D.parent
def read(p):return json.loads(p.read_text())
data=read(D/'sample.json')
texts=[x['text'] for x in data]
arr=np.zeros((len(texts),384),dtype='float32')
ix=sorted(range(len(texts)),key=lambda i:len(texts[i]))
with torch.inference_mode():
 for j in range(0,len(ix),32):
  sub=ix[j:j+32]
  x=token(['query: '+texts[i] for i in sub],max_length=128,padding=True,truncation=True,return_tensors='pt')
  y=net(**x).last_hidden_state
  vec=(y*x['attention_mask'].unsqueeze(-1)).sum(1)
  arr[sub]=torch.nn.functional.normalize(vec).numpy()
  if j%800==0:print(j,flush=True)
np.save(D/'e5.npy',arr)
