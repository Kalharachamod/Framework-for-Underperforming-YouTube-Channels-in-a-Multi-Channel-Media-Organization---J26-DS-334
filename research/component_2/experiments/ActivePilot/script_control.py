"""Exploratory Sinhala-to-Latin character mapping, no dictionary or external services."""
from compare import *
con=dict(zip('කඛගඝඞඟචඡජඣඤඥඦටඨඩඪණඬතථදධනඳපඵබභමඹයරලවශෂසහළෆ','k kh g gh ng ng ch ch j j ny gn nj t th d dh n nd th th d dh n nd p ph b bh m mb y r l w sh sh s h l f'.split(),strict=True))
ind=dict(zip('අආඇඈඉඊඋඌඍඎඏඐඑඒඓඔඕඖ','a aa ae ae i ii u uu ru ru lu lu e ee ai o oo au'.split(),strict=True))
vow=dict(zip('ාැෑිීුූෘෙේෛොෝෞෟෲෳ','aa ae ae i ii u uu ru e ee ai o oo au lu ru lu'.split(),strict=True));vow['්']=''
def roman(s):
 s=unicodedata.normalize('NFC',s.lower()).replace('\u200d','')
 out=''
 for j,c in enumerate(s):
  if c in con:out+=con[c]+vow.get(s[j+1:j+2],'a')
  elif c not in vow:out+=ind.get(c,{'ං':'ng','ඃ':'h'}.get(c,c))
 return out
def model(tr,te):
 texts=[raw[i]['text'] for i in np.r_[tr,te]]
 mapped=list(map(roman,texts));n=len(tr)
 def tf(x):return TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit(x[:n]).transform(x)
 e=normalize(E[np.r_[tr,te]]-E[tr].mean(0))
 c=tf(texts);r=tf(mapped);res={}
 for k,x in [('original',[c,e]),('roman',[r,e]),('both',[.707*c,.707*r,e])]:
  x=hstack(x,format='csr');y=D[tr]
  def classify(ix,label):return LogisticRegression(class_weight='balanced',max_iter=1000).fit(x[:n][ix],label[ix]).predict(x[n:])
  res[k]=classify(y>=0,y>0)*classify(y>0,y)
 return res
out={}
for _,b in GroupKFold(5,shuffle=True,random_state=20261221).split(t,groups=V[t]):
 te=t[b];bad=set(V[te]);txt={norm(raw[i]) for i in te}
 tr=np.array([i for i in t if V[i] not in bad and norm(raw[i]) not in txt])
 for k,z in model(tr,te).items():out.setdefault(k,np.zeros(len(t),int))[b]=z
assert np.array_equal(out['original'],np.load('grouped_PRIVATE.npz')['Hybrid LR gate'])
report('script_seed',t,out)
report('script_dev',test,model(train,test))
