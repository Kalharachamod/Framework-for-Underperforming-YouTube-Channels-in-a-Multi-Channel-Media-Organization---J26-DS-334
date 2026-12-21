from compare import *
for key,ix in [('early',t),('active',extra['active']),('random',extra['random']),('dev',test)]:
 for pat in ['සෙට්|set (?:kar|wen)|එකතු','වෙනස්|wenas|අයින්|ayin']:
  subset=[i for i in ix if D[i] in (1,2,3) and re.search(pat,raw[i]['text'].casefold())]
  print(key,pat,np.bincount(D[subset],minlength=4))
out={}
for a,b in GroupKFold(5,shuffle=True,random_state=20261221).split(alltr,groups=V[alltr]):
 te=alltr[b];bad={norm(raw[i]) for i in te}
 tr=np.array([i for i in alltr[a] if norm(raw[i]) not in bad])
 txt=[raw[i]['text'] for i in np.r_[tr,te]]
 v=TfidfVectorizer(analyzer='char',ngram_range=(2,5),min_df=2,sublinear_tf=True).fit(txt[:len(tr)])
 x=hstack([v.transform(txt),normalize(E[np.r_[tr,te]]-E[tr].mean(0))],format='csr')
 for k,m in [('LR',LogisticRegression(class_weight='balanced',max_iter=1000)),('SVM',LinearSVC(class_weight='balanced',random_state=17))]:
  out.setdefault(k,np.zeros(len(alltr),int))[b]=m.fit(x[:len(tr)],D[tr]).predict(x[len(tr):])
res={}
for k,z in out.items():
 f=f1_score(D[alltr],z,labels=range(5),average=None,zero_division=0)
 res[k]=dict(macro5=f.mean(),f1=f.tolist(),matrix=confusion_matrix(D[alltr],z).tolist())
print(res)
Path('five.json').write_text(json.dumps(res,indent=2))
