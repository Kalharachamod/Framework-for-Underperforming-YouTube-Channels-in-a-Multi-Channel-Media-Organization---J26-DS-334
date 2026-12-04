"""One bounded corrective comparison. Original bundle, labels and outputs are immutable."""
import os
os.environ.pop('HF_HUB_OFFLINE',None)
os.environ.pop('TRANSFORMERS_OFFLINE',None)
os.environ.update(HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',WANDB_DISABLED='true')
import collections,gc,hashlib,importlib.util,json,math,random,shutil,sys,time
from pathlib import Path
import numpy as np
import torch

BASE=Path('/content/component2_bundle')
OUT=Path('/content/component2_corrective_results')
ARCHIVE='/content/component2_xlmr_corrective_results'
HEAD_LR=1e-3
ENCODER_LR=2e-5
MAX_EPOCHS=6

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n');temp.replace(path)

def tensor_sha(t):return hashlib.sha256(t.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
def frozen_sha(model):
    h=hashlib.sha256()
    for n,p in model.named_parameters():
        if not p.requires_grad:h.update(n.encode());h.update(bytes.fromhex(tensor_sha(p)))
    return h.hexdigest()

def norm(parameters):
    return math.sqrt(sum(float(p.grad.detach().float().square().sum()) for p in parameters if p.grad is not None))

def assess_training(model,encoded,y,weights):
    model.eval();loss=0.;correct=0
    with torch.no_grad():
        for i in range(0,len(y),8):
            x={k:v[i:i+8].to('cuda') for k,v in encoded.items()};target=torch.tensor(y[i:i+8],dtype=torch.long,device='cuda')
            logits=model(**x).logits
            loss+=float(torch.nn.functional.cross_entropy(logits,target,weight=weights,reduction='none').sum());correct+=int(logits.argmax(-1).eq(target).sum())
    return dict(mean_weighted_training_loss=loss/len(y),training_accuracy=correct/len(y))

def corrected_train_epochs(model,encoded,y,epochs,cfg,path,on_epoch=None):
    from transformers import get_linear_schedule_with_warmup
    head=[p for n,p in model.named_parameters() if p.requires_grad and n.startswith('classifier.')]
    encoder=[p for n,p in model.named_parameters() if p.requires_grad and not n.startswith('classifier.')]
    assert len(head)==4 and len(encoder)==32
    initial={n:p.detach().cpu().clone() for n,p in model.named_parameters() if p.requires_grad}
    frozen_before=frozen_sha(model)
    optimizer=torch.optim.AdamW([{'params':encoder,'lr':ENCODER_LR,'name':'encoder'},{'params':head,'lr':HEAD_LR,'name':'classifier_head'}],weight_decay=.01)
    accum=cfg['gradient_accumulation_steps'];updates_per_epoch=math.ceil(len(y)/accum);total=epochs*updates_per_epoch
    scheduler=get_linear_schedule_with_warmup(optimizer,math.ceil(total*.1),total)
    counts=np.bincount(y,minlength=len(cfg['labels']))
    if (counts==0).any():raise ValueError('A training class is missing')
    weights=torch.tensor(len(y)/(len(counts)*counts),dtype=torch.float32,device='cuda')
    curve_path=path.with_name(path.stem+'_learning_curve.json');steps_path=path.with_name(path.stem+'_optimizer_steps.json');audit_path=path.with_name(path.stem+'_weight_audit.json')
    curve=[];step_records=[];begin=1
    if path.exists():
        # Only this script's own checkpoint; never load an unrelated uploaded pickle.
        state=torch.load(path,map_location='cuda',weights_only=False)
        model.load_state_dict(state['trainable_state'],strict=False);optimizer.load_state_dict(state['optimizer']);scheduler.load_state_dict(state['scheduler']);begin=state['epoch']+1
        initial={k:v.cpu() for k,v in state['initial_trainable_state'].items()}
        assert frozen_before==state['frozen_initial_sha256']
        torch.set_rng_state(state['torch_rng'].cpu());torch.cuda.set_rng_state_all([v.cpu() for v in state['cuda_rng']]);random.setstate(state['python_rng']);np.random.set_state(state['numpy_rng'])
        curve=json.loads(curve_path.read_text());step_records=json.loads(steps_path.read_text());del state
        curve=[r for r in curve if r['epoch']<begin]
        step_records=[r for r in step_records if r['epoch']<begin]
        print('Resuming',path.name,'after epoch',begin-1,flush=True)
    else:
        curve.append(dict(epoch=0,**assess_training(model,encoded,y,weights)));save(curve_path,curve)
    for epoch in range(begin,epochs+1):
        model.train();optimizer.zero_grad(set_to_none=True);start=time.monotonic();order=np.random.default_rng(cfg['seed']+epoch).permutation(len(y));gradient_examples=0
        for position,index in enumerate(order):
            group_size=min(accum,len(y)-(position//accum)*accum)
            x={k:v[index:index+1].to('cuda') for k,v in encoded.items()};target=torch.tensor([int(y[index])],dtype=torch.long,device='cuda')
            loss=torch.nn.functional.cross_entropy(model(**x).logits,target,weight=weights,reduction='none').mean()
            if not torch.isfinite(loss):raise RuntimeError('Non-finite loss; stopped')
            (loss/group_size).backward();gradient_examples+=1
            if (position+1)%accum==0 or position+1==len(y):
                ghead=norm(head);genc=norm(encoder)
                if not math.isfinite(ghead+genc):raise RuntimeError('Non-finite gradient; stopped')
                step_records.append(dict(epoch=epoch,optimizer_step=len(step_records)+1,batch_rows=gradient_examples,head_lr=optimizer.param_groups[1]['lr'],encoder_lr=optimizer.param_groups[0]['lr'],head_gradient_norm_before_clip=ghead,encoder_gradient_norm_before_clip=genc))
                torch.nn.utils.clip_grad_norm_(head+encoder,1.);optimizer.step();scheduler.step();optimizer.zero_grad(set_to_none=True);gradient_examples=0
        measurement=assess_training(model,encoded,y,weights)
        curve.append(dict(epoch=epoch,optimizer_steps=len(step_records),seconds=time.monotonic()-start,**measurement))
        save(curve_path,curve);save(steps_path,step_records)
        if on_epoch:on_epoch(epoch,model)
        state=dict(epoch=epoch,trainable_state={n:p.detach().cpu() for n,p in model.named_parameters() if p.requires_grad},initial_trainable_state=initial,frozen_initial_sha256=frozen_before,optimizer=optimizer.state_dict(),scheduler=scheduler.state_dict(),torch_rng=torch.get_rng_state(),cuda_rng=torch.cuda.get_rng_state_all(),python_rng=random.getstate(),numpy_rng=np.random.get_state())
        temp=path.with_suffix('.tmp');torch.save(state,temp);temp.replace(path);del state
        print(f"{path.stem}: epoch={epoch}/{epochs}, TRAIN loss={measurement['mean_weighted_training_loss']:.4f}, TRAIN accuracy={measurement['training_accuracy']:.1%}, optimizer steps={len(step_records)}",flush=True)
    frozen_after=frozen_sha(model)
    if frozen_before!=frozen_after:raise RuntimeError('Frozen weights changed')
    changes=[]
    for n,p in model.named_parameters():
        if p.requires_grad:
            final=p.detach().cpu();delta=final-initial[n]
            if not torch.isfinite(final).all():raise RuntimeError('Invalid final weights')
            changes.append(dict(name=n,initial_sha256=tensor_sha(initial[n]),final_sha256=tensor_sha(final),changed_elements=int(delta.ne(0).sum()),delta_l2=float(torch.linalg.vector_norm(delta)),max_abs_change=float(delta.abs().max())))
    if not all(r['changed_elements'] for r in changes):raise RuntimeError('Some intended trainable tensors did not update')
    save(audit_path,dict(trainable_tensors=len(changes),trainable_parameters=sum(p.numel() for p in model.parameters() if p.requires_grad),frozen_initial_sha256=frozen_before,frozen_final_sha256=frozen_after,frozen_unchanged=True,changes=changes))

def archive_results(out):
    archive=shutil.make_archive(ARCHIVE,'zip',root_dir=out)
    print('Corrective results ZIP:',archive,flush=True)

def local_snapshot(model,revision,required,patterns):
    from huggingface_hub import hf_hub_download,snapshot_download
    try:
        config=hf_hub_download(model,filename='config.json',revision=revision,local_files_only=True)
        folder=Path(config).parent
        ready=all((folder/name).is_file() for name in required)
    except Exception:
        ready=False
    if not ready:
        print('Restoring required public model assets:',model,flush=True)
        folder=Path(snapshot_download(model,revision=revision,allow_patterns=patterns,local_files_only=False))
    if folder.name!=revision:raise ValueError('Unexpected cached revision')
    if not all((folder/name).is_file() for name in required):raise ValueError('Required model asset missing after download')
    return str(folder)

def main():
    if not (BASE/'training.json').is_file():raise RuntimeError('Original bundle missing: restore the experiment ZIP and dependency setup first.')
    if not torch.cuda.is_available():raise RuntimeError('Select a free T4 GPU first')
    if OUT.exists():raise RuntimeError('Corrective output folder already exists. Download existing results instead of overwriting; request resume guidance if interrupted.')
    checks=json.loads((BASE/'checksums.json').read_text())
    for name,value in checks.items():
        if Path(name).name!=name or sha(BASE/name)!=value:raise ValueError('Input integrity failure')
    spec=importlib.util.spec_from_file_location('original_component2_runner',BASE/'colab_experiment.py');runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
    cfg,train,refs=runner.verify_bundle(BASE)
    original_hashes={name:sha(BASE/name) for name in list(checks)+['checksums.json']}
    common=['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','sentencepiece.bpe.model']
    xlmr=local_snapshot(cfg['xlmr_model'],cfg['xlmr_revision'],['config.json','model.safetensors','tokenizer.json'],common)
    e5=local_snapshot(cfg['e5_model'],cfg['e5_revision'],['config.json','model.safetensors','tokenizer.json','modules.json','1_Pooling/config.json'],common+['modules.json','config_sentence_transformers.json','sentence_bert_config.json','1_Pooling/config.json','2_Normalize/config.json'])
    runtime_cfg=dict(cfg,xlmr_model=xlmr,e5_model=e5,max_epochs=MAX_EPOCHS,learning_rate_head=HEAD_LR,learning_rate_encoder=ENCODER_LR)
    original_verify=runner.verify_bundle
    def verified_runtime(base):
        c,t,r=original_verify(base)
        if c!=cfg:raise ValueError('Original configuration changed')
        return runtime_cfg,t,r
    runner.verify_bundle=verified_runtime;runner.train_epochs=corrected_train_epochs;runner.archive_results=archive_results
    OUT.mkdir()
    protocol=dict(status='CORRECTIVE_EXPLORATORY_COMPARISON',reason='Training-only diagnostic demonstrated faster fitting with a larger LR for the new classifier head; no claim of improved generalization yet.',xlmr_model_id=cfg['xlmr_model'],xlmr_revision=cfg['xlmr_revision'],e5_model_id=cfg['e5_model'],e5_revision=cfg['e5_revision'],head_lr=HEAD_LR,encoder_lr=ENCODER_LR,maximum_epochs=MAX_EPOCHS,gradient_accumulation_steps=cfg['gradient_accumulation_steps'],sequence_length=cfg['max_length'],class_weighting='training-fold-only inverse frequency',scheduler='10% warmup plus linear decay per parameter group',trainable_layers='last two XLM-R encoder layers plus classifier head',folds='unchanged original two video/text-disjoint folds',data='351 original reviewed labels unchanged; no adjudication overrides',selection='Mean fixed-eight development macro-F1 across the two folds; earlier epoch on ties; report all three model families',reference_limitations=['Previously inspected 200-comment Dream Star reference; not independent final testing.','Legacy news/sports references use older annotation policies.','29 training examples used in diagnostic to choose head LR are also development examples in the opposite CV fold; therefore the development comparison is exploratory, not an untouched estimate.','No spam generalization claim from two training examples.'],no_hyperparameter_search=True,source_sha256=original_hashes,script_sha256=sha(Path(__file__)),maximum_total_cv_optimizer_steps=2*6*22,maximum_final_optimizer_steps=6*44)
    save(OUT/'corrective_protocol_lock.json',protocol)
    original_execute=runner.execute
    # Existing execute allows an unfinished output directory; all files use this NEW path.
    try:
        original_execute(BASE,OUT)
        if not all(sha(BASE/n)==h for n,h in original_hashes.items()):raise ValueError('Original input changed')
        completion=json.loads((OUT/'completion.json').read_text());completion['experiment']='corrective_partial_xlmr';completion['original_sources_verified_unchanged']=True;completion['original_failed_experiment_overwritten']=False
        save(OUT/'completion.json',completion)
        selection=json.loads((OUT/'selection_lock.json').read_text());curves=json.loads((OUT/'development_cv.json').read_text())
        print('Selected XLM-R epoch:',selection['xlmr_epoch'],'Preferred family:',selection['preferred_family'],flush=True)
        print('All reference results are exploratory diagnostics, not fresh independent validation.',flush=True)
    finally:archive_results(OUT)

if __name__=='__main__':main()
