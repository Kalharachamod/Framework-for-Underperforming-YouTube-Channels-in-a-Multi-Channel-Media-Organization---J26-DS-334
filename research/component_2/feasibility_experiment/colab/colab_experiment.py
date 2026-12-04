"""Private bounded XLM-R comparison. No repository, API keys or DB access needed."""
import os
os.environ.update(HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',WANDB_DISABLED='true')
import argparse, collections, gc, hashlib, json, math, random, shutil, time
from pathlib import Path
import numpy as np
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

def dump(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');tmp.replace(path)

def verify_bundle(base):
    h=json.loads((base/'checksums.json').read_text())
    for name,value in h.items():
        if Path(name).name!=name:raise ValueError('Unsafe bundle path')
        if hashlib.sha256((base/name).read_bytes()).hexdigest()!=value:raise ValueError('Bundle integrity failure: '+name)
    cfg=json.loads((base/'configuration.json').read_text())
    train=json.loads((base/'training.json').read_text());refs=json.loads((base/'references.json').read_text())
    if len(train)!=351 or len({r['row_id'] for r in train})!=351:raise ValueError('Expected 351 unique training rows')
    for r in train:
        if r['label'] not in cfg['labels']:raise ValueError('Invalid training label')
    for fold in (0,1):
        a=[r for r in train if r['validation_fold']!=fold];b=[r for r in train if r['validation_fold']==fold]
        for field in ('row_id','video_group','text_key','cv_group'):
            if {r[field] for r in a}&{r[field] for r in b}:raise ValueError('CV leakage: '+field)
        if set(r['label'] for r in a)!=set(cfg['labels']):raise ValueError('Missing training class')
    for name,ref in refs.items():
        for field in ('row_id','video_group','text_key'):
            if {r[field] for r in train}&{r[field] for r in ref}:raise ValueError('Reference leakage: '+name+' '+field)
    return cfg,train,refs

def stats(y,p,labels):
    cm=confusion_matrix(y,p,labels=labels);per={}
    for i,label in enumerate(labels):
        tp=int(cm[i,i]);support=int(cm[i].sum());pred=int(cm[:,i].sum())
        per[label]=dict(support=support,predicted=pred,precision=tp/pred if pred else None,recall=tp/support if support else None,f1=2*tp/(support+pred) if support+pred else None)
    return dict(n=len(y),accuracy=float(accuracy_score(y,p)),macro_f1_fixed_eight=float(f1_score(y,p,labels=labels,average='macro',zero_division=0)),macro_f1_supported=float(f1_score(y,p,labels=sorted(set(y)),average='macro',zero_division=0)),labels=labels,confusion_matrix_human_rows=cm.tolist(),per_class=per)

def seed_all(seed):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
    if torch.cuda.is_available():torch.cuda.manual_seed_all(seed)

def make_tfidf():
    return Pipeline([('features',FeatureUnion([('word',TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,min_df=1)),('char',TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True,min_df=2))])),('classifier',LogisticRegression(C=.5,class_weight='balanced',max_iter=2000,random_state=11))])

def partial_model(cfg):
    from transformers import AutoModelForSequenceClassification
    seed_all(cfg['seed'])
    m=AutoModelForSequenceClassification.from_pretrained(cfg['xlmr_model'],revision=cfg['xlmr_revision'],num_labels=len(cfg['labels']),id2label=dict(enumerate(cfg['labels'])),label2id={v:i for i,v in enumerate(cfg['labels'])},trust_remote_code=False,use_safetensors=True)
    for p in m.parameters():p.requires_grad=False
    for layer in m.roberta.encoder.layer[-2:]:
        for p in layer.parameters():p.requires_grad=True
    for p in m.classifier.parameters():p.requires_grad=True
    return m.to('cuda')

def tokenise(tokenizer,texts,length):
    return tokenizer(texts,max_length=length,truncation=True,padding='max_length',return_tensors='pt')

def predict(m,encoded,batch_size=8):
    m.eval();out=[]
    with torch.no_grad():
        for i in range(0,len(encoded['input_ids']),batch_size):
            batch={k:v[i:i+batch_size].to('cuda') for k,v in encoded.items()}
            out.extend(m(**batch).logits.argmax(dim=1).cpu().tolist())
    return out

def train_epochs(m,encoded,y,epochs,cfg,path,on_epoch=None):
    from transformers import get_linear_schedule_with_warmup
    params=[p for p in m.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=cfg['learning_rate'],weight_decay=.01)
    accum=cfg['gradient_accumulation_steps'];steps=math.ceil(len(y)/accum)
    scheduler=get_linear_schedule_with_warmup(opt,math.ceil(epochs*steps*.1),epochs*steps)
    counts=np.bincount(y,minlength=len(cfg['labels']))
    if (counts==0).any():raise ValueError('Cannot train with an absent class')
    weights=torch.tensor(len(y)/(len(counts)*counts),dtype=torch.float32,device='cuda')
    y_tensor=torch.tensor(y,dtype=torch.long)
    begin=1
    if path.exists():
        # Only this runner's own checkpoint, never an untrusted uploaded pickle.
        state=torch.load(path,map_location='cuda',weights_only=False)
        m.load_state_dict(state['trainable_state'],strict=False);opt.load_state_dict(state['optimizer']);scheduler.load_state_dict(state['scheduler']);begin=state['epoch']+1
        torch.set_rng_state(state['torch_rng'].cpu());torch.cuda.set_rng_state_all([s.cpu() for s in state['cuda_rng']]);random.setstate(state['python_rng']);np.random.set_state(state['numpy_rng'])
        print('Resuming',path.name,'after epoch',state['epoch'],flush=True)
    for epoch in range(begin,epochs+1):
        m.train();opt.zero_grad(set_to_none=True);order=np.random.default_rng(cfg['seed']+epoch).permutation(len(y));losses=[]
        start=time.monotonic()
        for position,index in enumerate(order):
            group_size=min(accum,len(y)-(position//accum)*accum)
            batch={k:v[index:index+1].to('cuda') for k,v in encoded.items()}
            logits=m(**batch).logits
            # reduction='none' is deliberate: mean weighted CE at batch size 1 cancels class weights.
            loss=torch.nn.functional.cross_entropy(logits,y_tensor[index:index+1].to('cuda'),weight=weights,reduction='none').mean()
            if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss; stopping')
            losses.append(float(loss.detach()));(loss/group_size).backward()
            if (position+1)%accum==0 or position+1==len(y):
                torch.nn.utils.clip_grad_norm_(params,1.);opt.step();scheduler.step();opt.zero_grad(set_to_none=True)
        if on_epoch:on_epoch(epoch,m)
        trainable={name:p.detach().cpu() for name,p in m.named_parameters() if p.requires_grad}
        state=dict(epoch=epoch,trainable_state=trainable,optimizer=opt.state_dict(),scheduler=scheduler.state_dict(),torch_rng=torch.get_rng_state(),cuda_rng=torch.cuda.get_rng_state_all(),python_rng=random.getstate(),numpy_rng=np.random.get_state())
        tmp=path.with_suffix('.tmp');torch.save(state,tmp);tmp.replace(path)
        print(f'{path.stem}: epoch {epoch}/{epochs}, mean weighted loss={np.mean(losses):.4f}, seconds={time.monotonic()-start:.1f}',flush=True)

def gpu_smoke(cfg,tokenizer,out):
    m=partial_model(cfg);opt=torch.optim.AdamW([p for p in m.parameters() if p.requires_grad],lr=cfg['learning_rate'])
    encoded=tokenise(tokenizer,['සිංහල Singlish English compatibility check'],cfg['max_length'])
    # Pad exactly to the production maximum to exercise real pretrained backward memory.
    torch.cuda.reset_peak_memory_stats();start=time.monotonic();m.train()
    loss=m(**{k:v.to('cuda') for k,v in encoded.items()},labels=torch.tensor([0],device='cuda')).loss
    loss.backward();opt.step();torch.cuda.synchronize()
    result=dict(gpu=torch.cuda.get_device_name(0),gpu_total_GiB=torch.cuda.get_device_properties(0).total_memory/2**30,peak_allocated_GiB=torch.cuda.max_memory_allocated()/2**30,step_seconds=time.monotonic()-start,trainable_parameters=sum(p.numel() for p in m.parameters() if p.requires_grad),total_parameters=sum(p.numel() for p in m.parameters()))
    dump(out/'pretrained_gpu_smoke.json',result);print('Pretrained GPU smoke passed:',result,flush=True)
    del m,opt;gc.collect();torch.cuda.empty_cache()

def execute(base,out):
    cfg,train,refs=verify_bundle(base)
    if not torch.cuda.is_available():raise RuntimeError('No CUDA GPU. Select the free T4 runtime; CPU training is not started.')
    if out.exists() and (out/'completion.json').exists():raise RuntimeError('Completed outputs already exist. Download them; do not rerun or overwrite.')
    out.mkdir(exist_ok=True,parents=True)
    fingerprint=hashlib.sha256((base/'checksums.json').read_bytes()).hexdigest()
    if (out/'input_lock.json').exists():
        if json.loads((out/'input_lock.json').read_text())['bundle_sha256']!=fingerprint:raise ValueError('Different input bundle at existing output path')
    else:dump(out/'input_lock.json',dict(bundle_sha256=fingerprint,configuration=cfg))
    import importlib.metadata as metadata
    dump(out/'environment.json',{p:metadata.version(p) for p in ['torch','transformers','sentence-transformers','scikit-learn','numpy']})
    from transformers import AutoTokenizer
    tokenizer=AutoTokenizer.from_pretrained(cfg['xlmr_model'],revision=cfg['xlmr_revision'],use_fast=True,trust_remote_code=False)
    labels=cfg['labels'];label_id={v:i for i,v in enumerate(labels)}
    texts=[r['text'] for r in train];y=[label_id[r['label']] for r in train]
    if not (out/'pretrained_gpu_smoke.json').exists():gpu_smoke(cfg,tokenizer,out)
    encoded=tokenise(tokenizer,texts,cfg['max_length'])
    lengths=tokenizer(texts,truncation=False)['input_ids']
    dump(out/'tokenization_audit.json',dict(max_length=cfg['max_length'],training_rows_truncated=sum(len(x)>cfg['max_length'] for x in lengths),training_rows=len(train)))
    cv_records=[];cv_preds=[]
    # E5 uses the exact pinned encoder from prior experiments, downloaded by Colab if absent.
    from sentence_transformers import SentenceTransformer
    e5=SentenceTransformer(cfg['e5_model'],revision=cfg['e5_revision'],device='cuda',trust_remote_code=False)
    embedding=e5.encode(['query: '+t for t in texts],batch_size=16,normalize_embeddings=True,show_progress_bar=True)
    del e5;gc.collect();torch.cuda.empty_cache()
    for fold in (0,1):
        a=np.array([i for i,r in enumerate(train) if r['validation_fold']!=fold]);b=np.array([i for i,r in enumerate(train) if r['validation_fold']==fold])
        ya=np.array(y)[a];yb=np.array(y)[b]
        for family in ['majority','tfidf_logreg','e5_logreg']:
            if family=='majority':pred=np.repeat(collections.Counter(ya).most_common(1)[0][0],len(b))
            elif family=='tfidf_logreg':
                model=make_tfidf().fit([texts[i] for i in a],ya);pred=model.predict([texts[i] for i in b])
            else:
                model=LogisticRegression(C=1.,class_weight='balanced',max_iter=2000,random_state=11).fit(embedding[a],ya);pred=model.predict(embedding[b])
            m=stats([labels[i] for i in yb],[labels[i] for i in pred],labels)
            cv_records.append(dict(family=family,fold=fold,epoch=0,metrics=m))
        fpath=out/f'fold_{fold}_scores.json'
        scores=json.loads(fpath.read_text()) if fpath.exists() else []
        m=partial_model(cfg)
        def on_epoch(epoch,model):
            pred=predict(model,{k:v[b] for k,v in encoded.items()})
            result=dict(family='xlmr_partial',fold=fold,epoch=epoch,metrics=stats([labels[i] for i in yb],[labels[i] for i in pred],labels),predictions=pred,validation_row_ids=[train[i]['row_id'] for i in b])
            scores[:]=[s for s in scores if s['epoch']!=epoch]
            scores.append(result);scores.sort(key=lambda s:s['epoch']);dump(fpath,scores)
        seed_all(cfg['seed']+fold)
        train_epochs(m,{k:v[a] for k,v in encoded.items()},ya,cfg['max_epochs'],cfg,out/f'fold_{fold}_resume.pt',on_epoch)
        cv_records.extend(scores);del m;gc.collect();torch.cuda.empty_cache()
    dump(out/'development_cv.json',cv_records)
    def mean_score(family,epoch):return float(np.mean([r['metrics']['macro_f1_fixed_eight'] for r in cv_records if r['family']==family and r['epoch']==epoch]))
    best_epoch=min(range(1,cfg['max_epochs']+1),key=lambda epoch:(-mean_score('xlmr_partial',epoch),epoch))
    summary={family:mean_score(family,best_epoch if family=='xlmr_partial' else 0) for family in ['majority','tfidf_logreg','e5_logreg','xlmr_partial']}
    preferred=min(summary,key=lambda k:(-summary[k],k))
    lock=dict(xlmr_epoch=best_epoch,mean_development_macro_f1=summary,preferred_family=preferred,evaluation_used_for_selection=False,interpretation='Selected development scores are not unbiased final-test estimates.')
    dump(out/'selection_lock.json',lock);print('Training/development selection:',lock,flush=True)
    # Only now predict the already-inspected external diagnostic references.
    reference_names=list(refs);flat=[r for name in reference_names for r in refs[name]]
    reftexts=[r['text'] for r in flat]
    e5=SentenceTransformer(cfg['e5_model'],revision=cfg['e5_revision'],device='cuda',trust_remote_code=False)
    refvec=e5.encode(['query: '+t for t in reftexts],batch_size=16,normalize_embeddings=True,show_progress_bar=True)
    del e5;gc.collect();torch.cuda.empty_cache()
    tfidf=make_tfidf().fit(texts,y);linear=LogisticRegression(C=1.,class_weight='balanced',max_iter=2000,random_state=11).fit(embedding,y)
    predictions={'tfidf_logreg':tfidf.predict(reftexts).tolist(),'e5_logreg':linear.predict(refvec).tolist(),'majority':[collections.Counter(y).most_common(1)[0][0]]*len(flat)}
    m=partial_model(cfg);seed_all(cfg['seed'])
    train_epochs(m,encoded,y,best_epoch,cfg,out/'final_resume.pt')
    predictions['xlmr_partial']=predict(m,tokenise(tokenizer,reftexts,cfg['max_length']))
    torch.save({k:p.detach().cpu() for k,p in m.named_parameters() if p.requires_grad},out/'final_trainable_parameters.pt')
    tokenizer.save_pretrained(out/'tokenizer')
    results={};audit=[];offset=0
    for name in reference_names:
        frame=refs[name];n=len(frame);results[name]={}
        for family,pred in predictions.items():
            names=[labels[i] for i in pred[offset:offset+n]];truth=[r['label'] for r in frame]
            results[name][family]=stats(truth,names,labels)
            audit.extend(dict(reference=name,row_id=r['row_id'],family=family,reviewed_label=r['label'],prediction=z) for r,z in zip(frame,names))
        offset+=n
    dump(out/'external_diagnostic_results.json',results);dump(out/'predictions_PRIVATE.json',audit)
    dump(out/'completion.json',dict(status='COMPLETED_EXPLORATORY_NOT_FINAL_VALIDATION',original_annotations_modified=False,task='eight-intent classification, not binary actionability',encoder_training='last two XLM-R encoder layers and classifier only',data_provenance='Researcher-reviewed with AI assistance; no AI adjudication overwrites',limitations=['Previously inspected 200-comment reference; not fresh final test.','Legacy news/sports labels are old-policy transfer diagnostics, not verified demand validation.','Only two spam training examples.','Context, target, stance and JSD correctness are not evaluated by this intent experiment.']))
    for name,families in results.items():
        print(name,flush=True)
        for family,value in families.items():print(f"  {family}: accuracy={value['accuracy']:.3f}, macro-F1={value['macro_f1_fixed_eight']:.3f}",flush=True)
    archive_results(out)

def archive_results(out):
    # Include all recoverable files, including epoch checkpoints. Notebook/runtime must stay private.
    archive=shutil.make_archive(str(out.parent/'component2_xlmr_results'),'zip',root_dir=out)
    print('Download results:',archive,flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--bundle',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--validate-only',action='store_true');args=parser.parse_args()
    if args.validate_only:
        cfg,train,refs=verify_bundle(args.bundle);print('Validated',len(train),'training rows; references:',{n:len(f) for n,f in refs.items()});return
    try:execute(args.bundle,args.out)
    except BaseException:
        if args.out.exists():archive_results(args.out)
        raise

if __name__=='__main__':main()
