"""Local eight-intent development selection and entertainment evaluation.

No API calls or model downloads. Human annotations remain immutable. This is
an exploratory evaluation of labels with AI-assisted review provenance.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score, accuracy_score, cohen_kappa_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

from .annotation_schema import PRIMARY_SIGNALS
from .build_expanded_corpus import ExpandedCorpusGuard
from .evaluate_experiment_4b import digest

LABELS=tuple(PRIMARY_SIGNALS)
SEEDS=(11,22,33)
C_VALUES=(0.5,1.0)
NEWS_CHANNELS={'Ada Derana','Ada Derana Sports'}
MODEL='intfloat/multilingual-e5-small'
REVISION='614241f622f53c4eeff9890bdc4f31cfecc418b3'


def write_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def normalized(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',str(text))).strip()


def text_key(text):
    return hashlib.sha256(normalized(text).casefold().encode()).hexdigest()


def components(frame):
    """Videos connected by identical normalized comments share a CV group."""
    parent={v:v for v in frame.video_id.unique()}
    def find(v):
        while parent[v]!=v:
            parent[v]=parent[parent[v]];v=parent[v]
        return v
    first={}
    for r in frame.itertuples():
        if r.text_key in first:
            a,b=find(r.video_id),find(first[r.text_key])
            if a!=b:parent[max(a,b)]=min(a,b)
        else:first[r.text_key]=r.video_id
    return frame.video_id.map(lambda v:find(v)).to_numpy()


def filter_training(frame, blocked_videos, blocked_texts):
    frame=frame.copy()
    frame['text_key']=frame.comment_text.map(text_key)
    counts={'input_rows':len(frame)}
    mask=frame.channel_name.isin(NEWS_CHANNELS)
    counts['news_and_sports_reserved']=int(mask.sum());frame=frame.loc[~mask].copy()
    mask=frame.video_id.isin(blocked_videos)
    counts['evaluation_or_prompt_video_rows_excluded']=int(mask.sum());frame=frame.loc[~mask].copy()
    mask=frame.text_key.isin(blocked_texts)
    counts['cross_partition_exact_normalized_text_excluded']=int(mask.sum());frame=frame.loc[~mask].reset_index(drop=True)
    frame['model_text']=frame.comment_text.map(normalized)
    if frame.empty or frame.model_text.eq('').any():raise ValueError('No eligible text or empty training text')
    if set(frame.video_id)&blocked_videos or set(frame.text_key)&blocked_texts:raise ValueError('Leakage after filtering')
    counts['eligible_rows']=len(frame)
    return frame,counts


def load_data(package):
    base=package/'outputs';batch=base/'experiment_3c';b4=base/'experiment_4b';freeze=b4/'evaluation_freeze_v2'
    labels_path=batch/'annotation_batch1_504.csv';text_path=batch/'annotation_batch1.csv'
    lab=pd.read_csv(labels_path,dtype=str,keep_default_na=False)
    raw=pd.read_csv(text_path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    if len(lab)!=504 or len(raw)!=504:raise ValueError('Expected the existing 504-row batch')
    for name in ('review_id','comment_id'):
        if lab[name].eq('').any() or lab[name].duplicated().any():raise ValueError('Training identifier issue')
    if not set(lab.primary_signal)<=set(LABELS):raise ValueError('Invalid training intent')
    if lab.review_id.tolist()!=raw.review_id.tolist():raise ValueError('Training label/text order mismatch')
    frame=lab.merge(raw[['review_id','comment_text']],on='review_id',validate='one_to_one')
    manifest=json.loads((freeze/'freeze_manifest.json').read_text())
    for name,h in manifest['frozen_file_sha256'].items():
        if digest(freeze/name)!=h:raise ValueError('Frozen labels/context changed')
    gold=json.loads((freeze/'gold_200.json').read_text())
    context=json.loads((freeze/'evaluation_inputs_200.json').read_text())
    metadata=json.loads((freeze/'evaluation_metadata.json').read_text())
    devcontext=json.loads((freeze/'development_inputs_40.json').read_text())
    mapping=pd.read_csv(b4/'validation_private_key.csv',dtype=str,keep_default_na=False)
    devmap=pd.read_csv(b4/'prompt_dev_40.csv',dtype=str,keep_default_na=False)
    ids=[r['review_id'] for r in gold]
    if len(ids)!=200 or len(set(ids))!=200 or set(ids)!={r['review_id'] for r in context}:raise ValueError('Evaluation ID mismatch')
    if any(r['intent'] not in LABELS for r in gold):raise ValueError('Invalid evaluation intent')
    if mapping.review_id.duplicated().any() or mapping.comment_id.duplicated().any():raise ValueError('Evaluation key duplicates')
    if set(ids)!=set(mapping.review_id):raise ValueError('Evaluation key mismatch')
    contexts={r['review_id']:r for r in context};metas={r['review_id']:r for r in metadata};keys=mapping.set_index('review_id')
    if len(metas)!=200:raise ValueError('Evaluation metadata duplicates/missing rows')
    rows=[]
    for g in gold:
        rid=g['review_id'];m=metas[rid]
        if m['video_id']!=keys.loc[rid,'video_id']:raise ValueError('Evaluation video mapping mismatch')
        text=contexts[rid]['comment']
        rows.append({'review_id':rid,'comment_id':keys.loc[rid,'comment_id'],'video_id':m['video_id'],
                     'model_text':normalized(text),'text_key':text_key(text),'primary_signal':g['intent'],
                     'script':m['script'],'stratum':m['stratum']})
    evaluation=pd.DataFrame(rows)
    blocked_videos=set(evaluation.video_id)|set(devmap.video_id)
    blocked_texts=set(evaluation.text_key)|{text_key(r['comment']) for r in devcontext}
    clean,attrition=filter_training(frame,blocked_videos,blocked_texts)
    guard=ExpandedCorpusGuard.load(base/'experiment_3a/comment_partition_manifest_v2.csv')
    guard.validate_training_frame(clean[['comment_id']])
    paths=[labels_path,text_path,batch/'annotation_batch1_provenance.json',freeze/'freeze_manifest.json',b4/'validation_private_key.csv',b4/'prompt_dev_40.csv',package/'annotation_schema.py',Path(__file__)]
    audit={'attrition':attrition,'raw_training_comment_overlap_evaluation':int(frame.comment_id.isin(set(evaluation.comment_id)).sum()),
           'raw_training_rows_on_evaluation_videos':int(frame.video_id.isin(set(evaluation.video_id)).sum()),
           'raw_training_overlapping_evaluation_videos':int(frame.loc[frame.video_id.isin(set(evaluation.video_id)),'video_id'].nunique()),
           'training_label_counts':clean.primary_signal.value_counts().to_dict(),'training_channels':clean.channel_name.value_counts().to_dict(),
           'training_videos':int(clean.video_id.nunique()),'training_duplicate_text_rows':int(clean.text_key.duplicated().sum()),
           'class_video_support':clean.groupby('primary_signal').video_id.nunique().to_dict(),
           'evaluation_label_counts':evaluation.primary_signal.value_counts().to_dict(),
           'training_evaluation_video_overlap_after_exclusion':0,'training_evaluation_text_overlap_after_exclusion':0,
           'source_fingerprints':{str(p.relative_to(package)) if p.is_relative_to(package) else p.name:digest(p) for p in paths},
           'interpretation':'Exploratory eight-intent evaluation on Dream Star with video-disjoint eligible entertainment/talk training. Not a validation of binary actionability, target/stance or growth.',
           'limitations':['Training and evaluation annotations have AI-assisted researcher-review provenance; no new independent label reliability study.',
              'Broad intent categories match, but past rule refinements may cause label-policy drift, especially reactions versus quality feedback.',
              'Only two training spam examples; no evaluation spam examples and one evaluation UNCLEAR example.',
              'Evaluation comments were enriched by target strata and belong to one programme; not natural audience prevalence.',
              'The evaluation set shares 25 videos with prior prompt development; no claim of a historically untouched benchmark.',
              'News and sports excluded from this training; future news transfer requires a separate labelled test.',
              'Normalized exact duplicates are controlled; paraphrase duplication and author overlap are not fully controlled.']}
    return clean,evaluation,audit


def make_tfidf(c):
    return Pipeline([('features',FeatureUnion([
        ('word',TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,min_df=1)),
        ('char',TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True,min_df=2))])),
        ('classifier',LogisticRegression(C=c,class_weight='balanced',max_iter=2000,random_state=11))])


def make_e5_classifier(c):
    return LogisticRegression(C=c,class_weight='balanced',max_iter=2000,random_state=11)


def embed_local(texts):
    from huggingface_hub import snapshot_download
    import torch
    from sentence_transformers import SentenceTransformer
    cached=snapshot_download(MODEL,revision=REVISION,local_files_only=True)
    torch.set_num_threads(2);torch.manual_seed(11)
    model=SentenceTransformer(cached,device='cpu',local_files_only=True,trust_remote_code=False)
    return model.encode(['query: '+t for t in texts],batch_size=32,normalize_embeddings=True,show_progress_bar=False)


def majority_label(labels):
    counts=Counter(labels)
    return min(counts,key=lambda x:(-counts[x],LABELS.index(x)))


def choose_parameters(train, embeddings, output):
    y=train.primary_signal.to_numpy();groups=components(train)
    counts=train.assign(cv_group=groups).groupby('primary_signal').cv_group.nunique()
    folds=min(3,int(counts.min()))
    if folds<2:raise ValueError('Insufficient independent groups for rare-class validation')
    fold_records=[];candidate_records=[];split_records=[]
    for seed in SEEDS:
        cv=StratifiedGroupKFold(n_splits=folds,shuffle=True,random_state=seed)
        for fold,(a,b) in enumerate(cv.split(train.model_text,y,groups)):
            if set(train.video_id.iloc[a])&set(train.video_id.iloc[b]):raise ValueError('Video CV leakage')
            if set(train.text_key.iloc[a])&set(train.text_key.iloc[b]):raise ValueError('Text CV leakage')
            split_records.append({'seed':seed,'fold':fold,'training_rows':len(a),'validation_rows':len(b),
                                  'missing_training_labels':sorted(set(LABELS)-set(y[a]))})
            majority=np.repeat(majority_label(y[a]),len(b))
            fold_records.append({'model':'majority','C':None,'seed':seed,'fold':fold,'macro_f1':float(f1_score(y[b],majority,labels=LABELS,average='macro',zero_division=0))})
            for name in ['tfidf_logreg','e5_logreg']:
                for c in C_VALUES:
                    model=make_tfidf(c) if name=='tfidf_logreg' else make_e5_classifier(c)
                    xtr=train.model_text.iloc[a].tolist() if name=='tfidf_logreg' else embeddings[a]
                    xva=train.model_text.iloc[b].tolist() if name=='tfidf_logreg' else embeddings[b]
                    model.fit(xtr,y[a]);pred=model.predict(xva)
                    fold_records.append({'model':name,'C':c,'seed':seed,'fold':fold,'macro_f1':float(f1_score(y[b],pred,labels=LABELS,average='macro',zero_division=0))})
    selection={}
    for name in ['tfidf_logreg','e5_logreg']:
        candidates=[]
        for c in C_VALUES:
            values=[r['macro_f1'] for r in fold_records if r['model']==name and r['C']==c]
            candidates.append({'model':name,'C':c,'mean_macro_f1':float(np.mean(values)),'sd_macro_f1':float(np.std(values))})
        best=min(candidates,key=lambda r:(-r['mean_macro_f1'],r['C']))
        selection[name]=best;candidate_records.extend(candidates)
    preferred=min(selection,key=lambda name:(-selection[name]['mean_macro_f1'],name))
    lock={'selected':selection,'preferred_model_by_training_cv':preferred,'cv_folds':folds,'cv_seeds':list(SEEDS),
          'cv_groups':len(set(groups)),'candidate_scores':candidate_records,'split_audit':split_records,
          'selection_criterion':'Mean fixed-eight-class macro-F1 on training-only grouped folds; lower C wins a tie.',
          'evaluation_labels_used_for_selection':False}
    write_json(output/'selection_lock.json',lock)
    pd.DataFrame(fold_records).to_csv(output/'training_cv_metrics.csv',index=False)
    train.assign(cv_group=groups)[['review_id','comment_id','video_id','primary_signal','cv_group']].to_csv(output/'eligible_training_manifest.csv',index=False)
    return lock


def metrics(y,p):
    matrix=confusion_matrix(y,p,labels=LABELS)
    report={}
    for j,label in enumerate(LABELS):
        tp=int(matrix[j,j]);support=int(matrix[j].sum());predicted=int(matrix[:,j].sum())
        report[label]={'support':support,'predicted':predicted,'precision':tp/predicted if predicted else None,
                       'recall':tp/support if support else None,'f1':2*tp/(support+predicted) if support+predicted else None}
    k=cohen_kappa_score(y,p,labels=LABELS) if len(set(y)|set(p))>1 else None
    return {'accuracy':float(accuracy_score(y,p)),'macro_f1_fixed_eight':float(f1_score(y,p,labels=LABELS,average='macro',zero_division=0)),
            'macro_f1_gold_supported':float(f1_score(y,p,labels=[x for x in LABELS if x in set(y)],average='macro',zero_division=0)),
            'kappa':float(k) if k is not None and np.isfinite(k) else None,'per_class':report,
            'labels':list(LABELS),'confusion_matrix_gold_rows':matrix.tolist()}


def bootstrap_intervals(evaluation,predictions,n=500,seed=20261126):
    truth=evaluation.primary_signal.to_numpy();videos=sorted(evaluation.video_id.unique())
    groups={v:np.flatnonzero(evaluation.video_id.to_numpy()==v) for v in videos}
    rng=np.random.default_rng(seed);scores={name:[] for name in predictions}
    for _ in range(n):
        idx=np.concatenate([groups[v] for v in rng.choice(videos,size=len(videos),replace=True)])
        for name,p in predictions.items():
            scores[name].append(float(f1_score(truth[idx],p[idx],labels=LABELS,average='macro',zero_division=0)))
    return {'replicates':n,'seed':seed,'resampling_unit':'video','fixed_eight_macro_f1_percentile_95':{
        name:np.quantile(values,[.025,.975]).tolist() for name,values in scores.items()},
        'paired_macro_f1_difference_vs_majority_95':{name:np.quantile(np.array(values)-np.array(scores['majority']),[.025,.975]).tolist() for name,values in scores.items() if name!='majority'}}


def run(output,package):
    if output.exists():raise ValueError('Output version exists; refusing overwrite')
    train,evaluation,audit=load_data(package)
    output.mkdir(parents=True)
    write_json(output/'dataset_audit.json',audit)
    print(f'Audit: {len(train)} eligible training rows; {len(evaluation)} evaluation rows; no training/evaluation video overlap.',flush=True)
    print('Loading pinned embedding model from local cache only.',flush=True)
    try:
        train_embeddings=embed_local(train.model_text.tolist())
    except Exception as e:
        write_json(output/'run_status.json',{'status':'BLOCKED_LOCAL_EMBEDDING_LOAD','exception_type':type(e).__name__})
        raise
    np.save(output/'training_embeddings.npy',train_embeddings)
    selection=choose_parameters(train,train_embeddings,output)
    lock_hash=digest(output/'selection_lock.json')
    print('Training-only model selection locked: '+selection['preferred_model_by_training_cv'],flush=True)
    evaluation_embeddings=embed_local(evaluation.model_text.tolist())
    predictions={'majority':np.repeat(majority_label(train.primary_signal),len(evaluation))}
    for name in ['tfidf_logreg','e5_logreg']:
        c=selection['selected'][name]['C']
        model=make_tfidf(c) if name=='tfidf_logreg' else make_e5_classifier(c)
        xtr=train.model_text.tolist() if name=='tfidf_logreg' else train_embeddings
        xev=evaluation.model_text.tolist() if name=='tfidf_logreg' else evaluation_embeddings
        model.fit(xtr,train.primary_signal);predictions[name]=model.predict(xev)
        joblib.dump(model,output/(name+'.joblib'))
    if digest(output/'selection_lock.json')!=lock_hash:raise ValueError('Selection changed during evaluation')
    result={'status':'COMPLETE_EXPLORATORY','training_rows':len(train),'evaluation_rows':len(evaluation),
            'preferred_model_by_training_cv':selection['preferred_model_by_training_cv'],
            'selection_lock_sha256':lock_hash,'models':{name:metrics(evaluation.primary_signal,p) for name,p in predictions.items()},
            'embedding_model':{'name':MODEL,'revision':REVISION,'prefix':'query: ','local_cache_only':True},
            'limitations':audit['limitations']}
    result['video_bootstrap']=bootstrap_intervals(evaluation,predictions)
    result['by_script']={name:{script:metrics(evaluation.loc[evaluation.script.eq(script),'primary_signal'].to_numpy(),p[evaluation.script.eq(script).to_numpy()]) for script in sorted(evaluation.script.unique())} for name,p in predictions.items()}
    evaluation[['review_id','comment_id','video_id','primary_signal','script','stratum']].assign(**predictions).to_csv(output/'evaluation_predictions.csv',index=False)
    write_json(output/'evaluation_results.json',result)
    write_json(output/'run_status.json',{'status':'COMPLETE_EXPLORATORY','network_requests':0,'human_annotations_changed':False})
    lines=['# Experiment 4C: local eight-intent entertainment evaluation','',
        f'Training: {len(train)} comments. Evaluation: {len(evaluation)} Dream Star comments.',
        'News and sports are reserved for later transfer. Training excludes evaluation/prompt videos and exact normalized duplicate text.',
        '', 'This is an exploratory evaluation using AI-assisted researcher-reviewed labels, not an independent final benchmark.',
        '', '| Model | Training-CV selected C | Accuracy | Macro-F1 (8 fixed labels) | Macro-F1 (gold-supported labels) |', '|---|---:|---:|---:|---:|']
    for name,m in result['models'].items():
        c=selection['selected'].get(name,{}).get('C','N/A')
        lines.append(f'| {name} | {c} | {m["accuracy"]:.4f} | {m["macro_f1_fixed_eight"]:.4f} | {m["macro_f1_gold_supported"]:.4f} |')
    lines+=['', 'Preferred model was selected using training CV only: '+selection['preferred_model_by_training_cv']+'.',
        '', 'The eight-intent task is distinct from the earlier binary actionable-demand task. This experiment does not evaluate requested actions, target identities, stance, JSD or channel growth.',
        '', '## Limitations','',*['- '+x for x in audit['limitations']],
        '', '## Next steps','',
        'Inspect disagreement patterns without silently changing labels. Do not tune against these evaluation outcomes and reuse the same set as a fresh test.',
        'Freeze a model for a separate human-labelled news pilot. Use the existing local news collection after a scope and provenance audit; do not begin by recollecting it.', '']
    (output/'experiment_4c_report.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({name:{'accuracy':m['accuracy'],'macro_f1_fixed_eight':m['macro_f1_fixed_eight']} for name,m in result['models'].items()}),flush=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--audit-only',action='store_true')
    args=p.parse_args();package=Path(__file__).resolve().parent
    if args.audit_only:
        _,_,audit=load_data(package)
        print(json.dumps(audit,indent=2));return
    run(args.out,package)


if __name__=='__main__':main()
