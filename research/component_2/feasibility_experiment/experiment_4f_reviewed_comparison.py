"""Bounded offline comparison after AI-assisted researcher review.

Original labels are immutable. AI adjudications have separate provenance.
Previously inspected reference sets are diagnostics, not fresh final tests.
"""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import f1_score

from .experiment_4c_local_intents import (
    LABELS, load_data, normalized, text_key, components, make_tfidf,
    make_e5_classifier, embed_local, metrics, majority_label, write_json,
)
from .experiment_4e_ai_training import validate
from .evaluate_experiment_4b import digest

OVERRIDES = {
    'AIQC-002': ('CONTENT_CHANGE_PREFERENCE', 'YES', 'Explicit instruction not to add music is a presentation-change request, consistent with AIQC-044.'),
    'AIQC-029': ('ORDINARY_REACTION', 'NO', 'Preferred winner and appeal for recognition do not establish a specific producer-controlled change; align with 046/049.'),
    'AIQC-047': ('CONTENT_QUALITY_FEEDBACK', 'NO', 'Guest-selection criticism is clear; a specific exclusion request remains implicit and uncertain.'),
    'AIQC-060': ('CONTENT_CHANGE_PREFERENCE', 'YES', 'The instruction to consider the child’s age is read as a requested change to programme judging feedback. Assumes Gayan is the judge; context uncertainty retained.'),
}

def apply_adjudications(frame):
    out=frame.copy(deep=True)
    if out.review_id.duplicated().any(): raise ValueError('Duplicate review IDs')
    if not set(OVERRIDES)<=set(out.review_id): raise ValueError('Missing adjudication IDs')
    out['effective_intent']=out.annotator_1_primary_signal
    out['effective_actionability']=out.annotator_1_actionable_content_demand
    out['effective_label_provenance']='RESEARCHER_REVIEWED_WITH_AI_ASSISTANCE'
    out['ai_adjudication_rationale']=''
    for rid,(intent,action,reason) in OVERRIDES.items():
        mask=out.review_id.eq(rid)
        out.loc[mask,'effective_intent']=intent
        out.loc[mask,'effective_actionability']=action
        out.loc[mask,'effective_label_provenance']='AI_ADJUDICATED_UNDER_RESEARCHER_DELEGATION_NOT_INDEPENDENT_HUMAN_GOLD'
        out.loc[mask,'ai_adjudication_rationale']=reason
    if not set(out.effective_intent)<=set(LABELS): raise ValueError('Invalid intent')
    if not set(out.effective_actionability)<={'YES','NO','UNCLEAR'}: raise ValueError('Invalid actionability')
    return out

def assert_disjoint(training, reference):
    for col in ('comment_id','video_id','text_key'):
        if set(training[col]) & set(reference[col]): raise ValueError('Leakage: '+col)

def fixed_cv(human, additions, vectors):
    records=[]; groups=components(human)
    for seed in (11,22,33):
        for fold,(a,b) in enumerate(StratifiedGroupKFold(n_splits=2,shuffle=True,random_state=seed).split(human.model_text,human.primary_signal,groups)):
            train=human.iloc[a]; dev=human.iloc[b]
            assert_disjoint(train,dev)
            for condition,extra in additions.items():
                if extra is not None: assert_disjoint(extra,dev)
                f=train if extra is None else pd.concat([train,extra],ignore_index=True)
                for family in ('tfidf_logreg','e5_logreg'):
                    model=make_tfidf(.5) if family=='tfidf_logreg' else make_e5_classifier(1.)
                    x=f.model_text.tolist() if family=='tfidf_logreg' else vectors(f)
                    z=dev.model_text.tolist() if family=='tfidf_logreg' else vectors(dev)
                    model.fit(x,f.primary_signal);pred=model.predict(z)
                    records.append(dict(condition=condition,family=family,seed=seed,fold=fold,training_rows=len(f),validation_rows=len(dev),macro_f1=float(f1_score(dev.primary_signal,pred,labels=LABELS,average='macro',zero_division=0)),missing_training_labels=';'.join(sorted(set(LABELS)-set(f.primary_signal)))))
    return pd.DataFrame(records)

def run(package,output):
    repo=package.parents[2]
    if not output.resolve().is_relative_to((package/'outputs').resolve()): raise ValueError('Must use ignored outputs')
    if output.exists(): raise ValueError('Refusing to overwrite outputs')
    base=package/'outputs/experiment_4e_ai_training/v1'
    review_path=base/'analysis/human_verification_60_BLIND.csv'
    key_path=base/'analysis/human_verification_key_PRIVATE.csv'
    fingerprints={str(p.relative_to(repo)):digest(p) for p in [review_path,key_path,package/'decision_guide.md',package/'annotation_schema_v1.md',Path(__file__)]+sorted(base.glob('ai_labels_*.json'))}
    joined,original_lock=validate(base,repo)
    human,evaluation,data_audit=load_data(package)
    review=pd.read_csv(review_path,dtype=str,keep_default_na=False)
    key=pd.read_csv(key_path,dtype=str,keep_default_na=False)
    if len(review)!=60 or review.comment_id.duplicated().any(): raise ValueError('Expected unique 60')
    if not set(review.annotator_1_primary_signal)<=set(LABELS): raise ValueError('Incomplete review')
    adjudicated=apply_adjudications(review)
    key=key.rename(columns={'comment_id':'key_comment_id'})
    data=adjudicated.merge(key,on='review_id',validate='one_to_one')
    if not data.comment_id.eq(data.key_comment_id).all(): raise ValueError('Key mismatch')
    source=joined.set_index('ai_row_id')
    for r in data.itertuples():
        s=source.loc[r.ai_row_id]
        if r.comment_id!=s.comment_id or r.raw_comment_text!=s.comment_text or r.video_id!=s.video_id or r.ai_primary_signal!=s.ai_primary_signal: raise ValueError('Source mismatch')
    data['model_text']=data.raw_comment_text.map(normalized)
    data['text_key']=data.raw_comment_text.map(text_key)
    if data.text_key.duplicated().any(): raise ValueError('Duplicate reviewed text')
    assert_disjoint(human,data)
    def extra(col):
        f=data.copy();f['primary_signal']=f[col];return f
    additions={'human_291':None,'human_plus_original_ai_60':extra('ai_primary_signal'),'human_plus_reviewed_60':extra('annotator_1_primary_signal'),'human_plus_ai_adjudicated_60':extra('effective_intent')}
    evaluations={'Dream_Star_reviewed_200':evaluation}
    legacy=pd.read_csv(package/'outputs/experiment_4d_language_domain/v1/legacy_domain_predictions.csv',dtype=str,keep_default_na=False)
    raw=pd.read_csv(package/'outputs/experiment_3c/annotation_batch1.csv',dtype=str,keep_default_na=False)
    legacy=legacy.merge(raw[['review_id','comment_text']],on='review_id',validate='one_to_one')
    for name,frame in legacy.groupby('channel_name'):
        frame=frame.copy();frame['model_text']=frame.comment_text.map(normalized);frame['text_key']=frame.model_text.map(text_key);evaluations[name]=frame
    for f in evaluations.values(): assert_disjoint(human,f);assert_disjoint(data,f)
    output.mkdir(parents=True)
    adjudicated.to_csv(output/'ai_adjudicated_working_copy_PRIVATE.csv',index=False)
    write_json(output/'pre_evaluation_protocol_lock.json',{'fixed_C':{'tfidf_logreg':.5,'e5_logreg':1.},'conditions':{k:len(human)+(0 if v is None else len(v)) for k,v in additions.items()},'selection':'Mean fixed-eight macro-F1 on six common original-human training-only folds; augmentation never part of CV scoring; no evaluation selection.','seed':20261203,'ai_adjudications':OVERRIDES,'provenance':'60 reviewed with AI assistance; 4 cases AI-adjudicated under explicit delegation; original human labels preserved.','limitations':['All external references previously inspected; this is development diagnostic comparison, not independent final testing.','Legacy news/sports labels have non-harmonized annotation policy and scarce demand support.','AI-adjudicated cases are not additional human gold.','Old human labels may still have policy drift.','No SPAM or UNCLEAR reliability established by 60-row review.'],'input_sha256':fingerprints,'old_data_audit':data_audit})
    text_list=list(dict.fromkeys(pd.concat([human,data,*evaluations.values()],ignore_index=True).model_text))
    print('Loading pinned local encoder for',len(text_list),'unique texts; offline only.',flush=True)
    embeddings=embed_local(text_list);lookup={t:i for i,t in enumerate(text_list)}
    def vectors(f):return embeddings[[lookup[t] for t in f.model_text]]
    cv=fixed_cv(human,additions,vectors);cv.to_csv(output/'training_only_cv.csv',index=False)
    scores=cv.groupby(['condition','family']).macro_f1.mean().reset_index().sort_values(['macro_f1','condition','family'],ascending=[False,True,True])
    scores.to_csv(output/'training_cv_summary.csv',index=False)
    write_json(output/'selection_lock.json',{'selected_by_training_cv':scores.iloc[0].to_dict(),'evaluation_used_for_selection':False})
    results={};predictions=[];summary=[]
    for condition,add in additions.items():
        train=human if add is None else pd.concat([human,add],ignore_index=True)
        train[['review_id','comment_id','video_id','text_key','primary_signal']].to_csv(output/f'{condition}_training_manifest_PRIVATE.csv',index=False)
        results[condition]={}
        for family in ('tfidf_logreg','e5_logreg'):
            model=make_tfidf(.5) if family=='tfidf_logreg' else make_e5_classifier(1.)
            x=train.model_text.tolist() if family=='tfidf_logreg' else vectors(train)
            model.fit(x,train.primary_signal);results[condition][family]={}
            for name,ref in evaluations.items():
                pred=model.predict(ref.model_text.tolist() if family=='tfidf_logreg' else vectors(ref))
                m=metrics(ref.primary_signal.to_numpy(),pred);results[condition][family][name]=m
                summary.append(dict(condition=condition,family=family,reference=name,training_rows=len(train),evaluation_rows=len(ref),accuracy=m['accuracy'],macro_f1_fixed_eight=m['macro_f1_fixed_eight'],macro_f1_gold_supported=m['macro_f1_gold_supported']))
                predictions.extend(dict(condition=condition,family=family,reference=name,review_id=rid,truth=y,prediction=p) for rid,y,p in zip(ref.review_id,ref.primary_signal,pred))
            joblib.dump(model,output/f'{condition}_{family}.joblib')
        print('Completed',condition,flush=True)
    write_json(output/'results.json',results)
    pd.DataFrame(summary).to_csv(output/'metrics_summary.csv',index=False)
    pd.DataFrame(predictions).to_csv(output/'predictions_PRIVATE.csv',index=False)
    changed=data.loc[data.effective_intent.ne(data.annotator_1_primary_signal)|data.effective_actionability.ne(data.annotator_1_actionable_content_demand),'review_id'].tolist()
    lines=['REVIEWED-60 BOUNDED CLASSIFIER COMPARISON — 3 December 2026','Original human labels and AI labels remain unchanged. Separate AI adjudication is not human gold.',f'Effective revisions: {changed}',f'Training-CV selected condition/model: {scores.iloc[0].to_dict()}','All external references are previously inspected diagnostics; not fresh final tests. No evaluation scores selected the preferred condition.','Class imbalance, small samples, label-policy drift and AI-assisted review limit interpretation. News/sports references are old-policy transfer diagnostics, not validated news demand recall.','No actionability classifier is trained; primary intent must not be mapped automatically into demand.','Results:',pd.DataFrame(summary).to_string(index=False)]
    (output/'comparison_report.txt').write_text('\n'.join(lines)+'\n')
    for rel,h in fingerprints.items():
        if digest(repo/rel)!=h:raise ValueError('Input changed during run')
    for rel,h in original_lock['source_sha256'].items():
        if digest(repo/rel)!=h:raise ValueError('Original protected source changed')
    write_json(output/'completion.json',{'status':'COMPLETE_EXPLORATORY_COMPARISON','source_hashes_unchanged':True,'encoder_fine_tuned':False,'network_requests':0,'training_evaluation_comment_video_exact_text_overlap':0,'ai_adjudicated_cases':list(OVERRIDES),'changed_effective_cases':changed,'human_annotations_changed':False})
    print(pd.DataFrame(summary).to_string(index=False),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    run(Path(__file__).resolve().parent,a.out)

if __name__=='__main__': main()
