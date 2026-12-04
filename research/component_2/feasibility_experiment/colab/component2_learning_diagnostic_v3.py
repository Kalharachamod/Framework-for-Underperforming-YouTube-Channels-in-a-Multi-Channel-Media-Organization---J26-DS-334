"""Training-only memorization diagnostic. Its accuracy is NOT evaluation accuracy."""
import os
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',WANDB_DISABLED='true')
import collections, csv, gc, hashlib, importlib.util, json, random, shutil, sys, time
from pathlib import Path
import numpy as np
import torch

BASE=Path('/content/component2_bundle')
OUT=Path('/content/component2_learning_diagnostic')
SEED=20261205
MAX_STEPS=150
BATCH_SIZE=4
LABEL_CAP=4

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n');tmp.replace(path)

def select_examples(rows,labels):
    # Only the original fold-0 training side; no fold-0 development or external references.
    pool=[r for r in rows if r['validation_fold']!=0]
    bytext=collections.defaultdict(set)
    for r in pool:bytext[r['text_key']].add(r['label'])
    conflicts={key for key,values in bytext.items() if len(values)>1}
    result=[];seen=set()
    for label in labels:
        candidates=sorted([r for r in pool if r['label']==label and r['text_key'] not in conflicts],key=lambda r:hashlib.sha256(('diagnostic-20261205|'+r['row_id']).encode()).hexdigest())
        count=0
        for r in candidates:
            if r['text_key'] in seen:continue
            result.append(r);seen.add(r['text_key']);count+=1
            if count==LABEL_CAP:break
        if not count:raise ValueError('No eligible diagnostic example for '+label)
    return result,len(pool),len(conflicts)

def tensor_hash(tensor):
    return hashlib.sha256(tensor.detach().cpu().contiguous().numpy().tobytes()).hexdigest()

def frozen_hash(model):
    h=hashlib.sha256()
    for name,p in model.named_parameters():
        if not p.requires_grad:h.update(name.encode());h.update(bytes.fromhex(tensor_hash(p)))
    return h.hexdigest()

def grad_norm(params):
    squared=sum(float(p.grad.detach().float().square().sum()) for p in params if p.grad is not None)
    return squared**.5

def assess(model,encoded,labels,weights):
    model.eval();loss_total=0.;correct=0;counts=collections.Counter()
    with torch.no_grad():
        for start in range(0,len(labels),4):
            batch={k:v[start:start+4].to('cuda') for k,v in encoded.items()};y=labels[start:start+4].to('cuda')
            logits=model(**batch).logits
            loss=torch.nn.functional.cross_entropy(logits,y,weight=weights,reduction='none')
            loss_total+=float(loss.sum());pred=logits.argmax(-1);correct+=int(pred.eq(y).sum());counts.update(pred.cpu().tolist())
    return {'mean_weighted_training_loss':loss_total/len(labels),'training_accuracy':correct/len(labels),'training_prediction_counts':{str(k):v for k,v in counts.items()}}

def condition(name,cfg,runner,encoded,y,head_lr,encoder_lr):
    model=runner.partial_model(cfg)
    initial={n:p.detach().cpu().clone() for n,p in model.named_parameters() if p.requires_grad}
    before_frozen=frozen_hash(model)
    head=[p for n,p in model.named_parameters() if p.requires_grad and n.startswith('classifier.')]
    enc=[p for n,p in model.named_parameters() if p.requires_grad and not n.startswith('classifier.')]
    assert len(head)==4 and len(enc)==32
    opt=torch.optim.AdamW([{'params':enc,'lr':encoder_lr,'name':'encoder'},{'params':head,'lr':head_lr,'name':'head'}],weight_decay=.01)
    counts=torch.bincount(y,minlength=len(cfg['labels'])).float();assert bool((counts>0).all())
    weights=(len(y)/(len(counts)*counts)).to('cuda')
    history=[dict(step=0,**assess(model,encoded,y,weights))];steps=[];rng=np.random.default_rng(SEED);order=[];pointer=0;consecutive=0
    save(OUT/f'{name}_learning_curve.json',history)
    print(name,'initial',history[0],flush=True)
    runner.seed_all(SEED)
    for step in range(1,MAX_STEPS+1):
        if pointer>=len(order):order=rng.permutation(len(y)).tolist();pointer=0
        idx=order[pointer:pointer+BATCH_SIZE];pointer+=len(idx)
        model.train();opt.zero_grad(set_to_none=True)
        batch={k:v[idx].to('cuda') for k,v in encoded.items()};target=y[idx].to('cuda')
        loss=torch.nn.functional.cross_entropy(model(**batch).logits,target,weight=weights,reduction='none').mean()
        if not torch.isfinite(loss):raise RuntimeError('Non-finite loss; diagnostic stopped')
        loss.backward();gn_head=grad_norm(head);gn_enc=grad_norm(enc)
        if not np.isfinite(gn_head+gn_enc):raise RuntimeError('Non-finite gradients; diagnostic stopped')
        torch.nn.utils.clip_grad_norm_(head+enc,1.);opt.step()
        steps.append(dict(step=step,batch_rows=len(idx),batch_weighted_loss=float(loss.detach()),head_gradient_norm_before_clip=gn_head,encoder_gradient_norm_before_clip=gn_enc,head_lr=opt.param_groups[1]['lr'],encoder_lr=opt.param_groups[0]['lr']))
        if step%10==0 or step==MAX_STEPS:
            m=assess(model,encoded,y,weights);history.append(dict(step=step,**m))
            save(OUT/f'{name}_learning_curve.json',history);save(OUT/f'{name}_step_log.json',steps)
            print(f"{name}: step={step}, training loss={m['mean_weighted_training_loss']:.4f}, TRAINING accuracy={m['training_accuracy']:.1%}",flush=True)
            consecutive=consecutive+1 if m['training_accuracy']>=.95 else 0
            if consecutive>=2:break
    changes=[]
    for n,p in model.named_parameters():
        if p.requires_grad:
            final=p.detach().cpu();delta=final-initial[n]
            changes.append(dict(name=n,initial_sha256=tensor_hash(initial[n]),final_sha256=tensor_hash(final),changed_elements=int(delta.ne(0).sum()),elements=delta.numel(),delta_l2=float(torch.linalg.vector_norm(delta)),delta_max_abs=float(delta.abs().max()),all_finite=bool(torch.isfinite(final).all())))
    after_frozen=frozen_hash(model);assert after_frozen==before_frozen,'A supposedly frozen parameter changed'
    assert all(x['changed_elements']>0 and x['all_finite'] for x in changes)
    result=dict(condition=name,head_lr=head_lr,encoder_lr=encoder_lr,optimizer_steps=len(steps),initial=history[0],final=history[-1],frozen_weights_unchanged=True,initial_frozen_sha256=before_frozen,final_frozen_sha256=after_frozen,parameter_changes=changes,interpretation='Training-subset memorization only; not generalization, classifier validation or demand-extraction performance.')
    save(OUT/f'{name}_weight_update_audit.json',result)
    del model,opt,initial;gc.collect();torch.cuda.empty_cache()
    return result

def main():
    if not (BASE/'configuration.json').exists():raise RuntimeError('Original experiment bundle is missing. Re-upload the original bundle and rerun setup/validation only; do not rerun corpus training.')
    if not torch.cuda.is_available():raise RuntimeError('Select a T4 GPU first')
    if OUT.exists():raise RuntimeError('Diagnostic output already exists; download it rather than overwrite it.')
    cfg=json.loads((BASE/'configuration.json').read_text());all_rows=json.loads((BASE/'training.json').read_text());checks=json.loads((BASE/'checksums.json').read_text())
    protected={name:sha(BASE/name) for name in ['configuration.json','training.json','colab_experiment.py']}
    assert all(protected[n]==checks[n] for n in protected)
    spec=importlib.util.spec_from_file_location('original_colab_runner',BASE/'colab_experiment.py');runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
    rows,pool_count,conflicts=select_examples(all_rows,cfg['labels'])
    assert len({r['row_id'] for r in rows})==len(rows)==len({r['text_key'] for r in rows})
    OUT.mkdir()
    protocol=dict(task='TRAINING_ONLY_LEARNING_DIAGNOSTIC_NOT_EVALUATION',seed=SEED,source_pool='original fold 0 training side only',eligible_rows=pool_count,selected_rows=len(rows),excluded_conflicting_text_groups=conflicts,class_counts=dict(collections.Counter(r['label'] for r in rows)),max_optimizer_steps_per_condition=MAX_STEPS,batch_size=BATCH_SIZE,early_stop='At least 95% training accuracy at two consecutive ten-step assessments',conditions={'uniform_low_lr':{'head_lr':2e-5,'encoder_lr':2e-5},'faster_new_head':{'head_lr':1e-3,'encoder_lr':2e-5}},scheduler='None: constant learning rates to isolate optimization behaviour. This does not exactly reproduce the earlier warmup/decay run.',loss='Training-subset-only inverse-frequency weights; unreduced CE before batch mean',no_external_references_loaded=True,no_reference_based_model_selection=True,model_revision=cfg['xlmr_revision'],local_cache_only=True)
    save(OUT/'diagnostic_protocol.json',protocol);save(OUT/'selected_training_rows_PRIVATE.json',[{k:r[k] for k in ['row_id','video_group','text_key','label']} for r in rows])
    from transformers import AutoTokenizer
    from huggingface_hub import hf_hub_download
    local_model=str(Path(hf_hub_download(cfg['xlmr_model'],filename='config.json',revision=cfg['xlmr_revision'],local_files_only=True)).parent)
    if Path(local_model).name!=cfg['xlmr_revision']:raise RuntimeError('Unexpected cached model revision')
    tokenizer=AutoTokenizer.from_pretrained(local_model,use_fast=True,trust_remote_code=False,local_files_only=True)
    runtime_cfg=dict(cfg,xlmr_model=local_model)
    encoded=runner.tokenise(tokenizer,[r['text'] for r in rows],cfg['max_length']);y=torch.tensor([cfg['labels'].index(r['label']) for r in rows],dtype=torch.long)
    print('Diagnostic comments:',len(rows),'classes:',protocol['class_counts'],flush=True)
    print('All reported accuracy is TRAINING accuracy, not evaluation accuracy.',flush=True)
    results=[]
    for name,lr in [('uniform_low_lr',2e-5),('faster_new_head',1e-3)]:results.append(condition(name,runtime_cfg,runner,encoded,y,lr,2e-5))
    assert all(sha(BASE/n)==h for n,h in protected.items()),'Source changed'
    save(OUT/'diagnostic_summary.json',dict(status='COMPLETE_TRAINING_ONLY_DIAGNOSTIC',source_files_unchanged=True,conditions=results,limitations=['At most 29 existing training comments; no new annotation or external-reference scoring.','Memorizing the subset does not prove real-world performance.','Two conditions differ only in head LR, but stochastic/hardware numerical effects remain.','The class scheme and original human decisions are unchanged.']))
    print('Diagnostic complete. Download component2_learning_diagnostic.zip.',flush=True)

if __name__=='__main__':
    try:main()
    finally:
        if OUT.exists():
            archive=shutil.make_archive('/content/component2_learning_diagnostic','zip',root_dir=OUT)
            print('Diagnostic archive:',archive,flush=True)
