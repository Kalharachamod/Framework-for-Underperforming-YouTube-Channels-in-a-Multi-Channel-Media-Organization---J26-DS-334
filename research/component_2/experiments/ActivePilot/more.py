from compare import *
import torch
from torch import nn
torch.set_num_threads(2)
ai={r['id']:r for r in read('../ContextPilot2000/AI_labels_PRIVATE.json') if r['role'] in ['train','dev']}
audit={}
for name,idx in [('seed',t),('dev',test)]:
 pred=np.array([K.index(ai[raw[i]['id']]['demand']) for i in idx])
 conf=confusion_matrix(D[idx],pred,labels=range(5))
 audit[name]=conf.tolist()
 print(name,conf)
Path('AI_agreement.json').write_text(json.dumps(audit))
def cnn(tr,te,seed):
 torch.manual_seed(seed)
 chars=collections.Counter(''.join(raw[i]['text'].casefold() for i in tr))
 dic={c:j+2 for j,c in enumerate(sorted(c for c,n in chars.items() if n>=2))}
 X=torch.tensor([[dic.get(ch,1) for ch in raw[i]['text'].casefold()[:200]]+[0]*max(0,200-len(raw[i]['text'].casefold())) for i in np.r_[tr,te]])
 net=nn.Sequential(nn.Embedding(len(dic)+2,48,padding_idx=0))
 conv=nn.Sequential(nn.Conv1d(48,96,5),nn.ReLU(),nn.AdaptiveMaxPool1d(1),nn.Flatten(),nn.Dropout(.35),nn.Linear(96,4))
 opt=torch.optim.AdamW([*net.parameters(),*conv.parameters()],lr=.003)
 y=torch.LongTensor(D[tr])
 criterion=nn.CrossEntropyLoss(weight=torch.Tensor(len(tr)/np.bincount(D[tr])))
 for ep in range(12):
  for ix in torch.randperm(len(tr)).split(48):
   opt.zero_grad();loss=criterion(conv(net(X[ix]).transpose(1,2)),y[ix]);loss.backward();opt.step()
 conv.eval()
 with torch.no_grad():return conv(net(X[len(tr):]).transpose(1,2)).numpy()
def rule(i):
 s=raw[i]['text'].casefold()
 for j,pattern in [(3,r'වෙනස් කරන්න|වෙනස් කරන්|වෙනස් කල|වෙනස් කරලා|wenas kar|අයින් කර|අයින්කර|ayin kar|සෙට් (කර|වෙ)|කරන්න එපා|කරන්ඩ එපා|karanna epa'),(2,r'උනොත්|වුනොත්|තිබුණා නම්|හිටියනම්|පුළුවන්නම්|පුලුවන්නම්|puluwan nam|puluwannam|thibuna nam|hitiyanam'),(1,r'ගෙන්න|ගෙනෙන්න|ගේන්න|දෙන්නකෝ|දාන්න|පෙන්වන්න|පෙන්නන්න|genn|dennako|dannako|pennann|please|plz')]:
  if re.search(pattern,s):return j
 return 0
out={}
for seed in [17,42,73]:
 a=cnn(train,test,seed);out['CNN '+str(seed)]=a.argmax(1)
out['Keyword rules']=np.array([rule(i) for i in test])
out['XLM-R final layer']=np.load('xlmr_PRIVATE.npy')
report('more',test,out)
genre=np.array([raw[i]['genre'] for i in t])
for name in sorted(set(genre)):
 te=t[genre==name];tr=t[genre!=name]
 tr=np.array([i for i in tr if norm(raw[i]) not in {norm(raw[j]) for j in te} and V[i] not in set(V[te])])
 assert len(set(D[tr]))==4
 text=[raw[i]['text'] for i in np.r_[tr,te]]
 vec=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit(text[:len(tr)])
 x=hstack([vec.transform(text),normalize(E[np.r_[tr,te]]-E[tr].mean(0))],format='csr')
 u=x[:len(tr)];z=x[len(tr):];y=D[tr]
 def fit(mask,b):return LogisticRegression(class_weight='balanced',max_iter=1000).fit(u[mask],b[mask]).predict(z)
 report('held_'+name,te,{'Hybrid LR gate':fit(y>=0,y>0)*fit(y>0,y)})
