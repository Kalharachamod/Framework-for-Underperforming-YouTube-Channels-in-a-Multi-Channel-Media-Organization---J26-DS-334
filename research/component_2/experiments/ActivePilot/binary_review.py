from compare import *
import decisions
from sklearn.metrics import average_precision_score
snap=Path('binary53_PRIVATE.json')
if not snap.exists():
 with sqlite3.connect('file:decisions_PRIVATE.sqlite3?mode=ro',uri=True) as con:
  changes=con.execute('select item,decision,version from history where version in (select max(version) from history group by item) order by item').fetchall()
 assert {k for k,l,v in changes}==set(decisions.items)
 write(snap,changes)
rev=D.copy()
for k,l,v in read(snap):
 i=ids[k];assert i in train and 0<D[i]<4 and K[D[i]]==decisions.items[k]
 rev[i]=K.index(l)
base=np.array([ids[k] for k in a if raw[ids[k]]['role']=='train'])
sets={'seed':base,'active':np.r_[base,extra['active']],'random':np.r_[base,extra['random']],'pooled':alltr}
def fit(tr,te,d,small=False):
 assert not set(V[tr])&set(V[te]) and not {norm(raw[i]) for i in tr}&{norm(raw[i]) for i in te}
 ix=np.r_[tr,te];n=len(tr);y=d[tr]>0;assert max(d[tr])<4
 def tf(key,**kw):
  texts=[raw[i][key] for i in ix]
  return TfidfVectorizer(**kw).fit(texts[:n]).transform(texts)
 c=tf('text',analyzer='char',ngram_range=(2,5),sublinear_tf=True,min_df=2)
 e=csr_matrix(normalize(E[ix]-E[tr].mean(0)));hy=hstack([c,e],format='csr')
 ff={'Char':c,'E5':e,'Hybrid':hy}
 if not small:
  p=tf('programme',token_pattern=r'.+')
  h=tf('title',analyzer='char',ngram_range=(3,5),min_df=2,sublinear_tf=True)
  ff.update(Programme=p,Word=tf('text',token_pattern=r'\S+',ngram_range=(1,2),min_df=2,sublinear_tf=True),Context=hstack([hy,.6*p,.5*h],format='csr'))
 out={}
 for name,x in ff.items():
  for tag,m in [('LR',LogisticRegression(class_weight='balanced',max_iter=1500,random_state=7)),('SVM',LinearSVC(class_weight='balanced',max_iter=4000,random_state=17))]:
   out[name+' '+tag]=m.fit(x[:n],y).decision_function(x[n:])
 if not small:
  for k,m,x in [('NB',ComplementNB(),c),('Forest',RandomForestClassifier(n_estimators=150,class_weight='balanced',random_state=17),e),('Nearest',KNeighborsClassifier(7,weights='distance',metric='cosine'),e)]:
   out[k]=m.fit(x[:n],y).predict_proba(x[n:])[:,1]-.5
 return out
def run():
 results={};preds={}
 for version,d in [('original',D),('revised',rev)]:
  for name,pool in sets.items():
   tr=pool[d[pool]<4];scores=fit(tr,test,d)
   print(version,name,len(tr),np.bincount(d[pool]),flush=True)
   for model,s in scores.items():
    z=s>0;y=D[test]>0
    tn,fp,fn,tp=map(int,confusion_matrix(y,z).ravel())
    key='|'.join([version,name,model])
    preds[key]=z
    results[key]=[len(tr),int(sum(d[tr]>0)),tp,fp,fn,tp/max(tp+fp,1),tp/11,f1_score(y,z),average_precision_score(y,s)]
    if model=='Hybrid LR':print(results[key],flush=True)
 Path('binary_scores.json').write_text(json.dumps(results,indent=1))
 np.savez('binary_predictions_PRIVATE.npz',**preds)
 valid=alltr[rev[alltr]<4]
 out={}
 for _,b in GroupKFold(5,shuffle=True,random_state=20261221).split(valid,groups=V[valid]):
  te=valid[b];bad=set(V[te]);txt={norm(raw[i]) for i in te}
  tr=np.array([i for i in valid if V[i] not in bad and norm(raw[i]) not in txt])
  for k,z in fit(tr,te,rev,True).items():out.setdefault(k,np.zeros(len(valid)))[b]=z
 np.savez('screen_PRIVATE.npz',**out,ix=valid)
if __name__=='__main__':run()
