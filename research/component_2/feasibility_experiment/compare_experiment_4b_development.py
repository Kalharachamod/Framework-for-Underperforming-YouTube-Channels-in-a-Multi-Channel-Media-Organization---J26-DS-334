"""Compare main-contestant target detection on the 40 development comments.

Name matching has no stance or intent predictions. Its comparable metric scope
is the same twelve main contestants for both methods, not all target categories.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re

from .evaluate_experiment_4b import digest, score, validate_records
from .run_experiment_4b_development import roster


def detect_names(text: str, names: dict[str,list[str]]) -> list[dict]:
    hits=[]
    for name,variants in names.items():
        matches=[]
        for spelling in variants:
            if not spelling:
                continue
            latin=bool(re.search('[A-Za-z]',spelling))
            boundary=r'(?<![A-Za-z])' if latin else r'(?<![\u0d80-\u0dff])'
            ending=r'(?![A-Za-z])' if latin else ''
            match=re.search(boundary+re.escape(spelling)+ending,text,re.IGNORECASE)
            if match:
                matches.append((match.start(),-len(match.group()),match.group()))
        if matches:
            offset,_,matched=min(matches)
            hits.append({'target':name,'matched_text':matched,'offset':offset})
    return sorted(hits,key=lambda r:(r['offset'],r['target']))[:3]


def target_metrics(gold:list[dict], predictions:list[dict], allowed:set[str]) -> dict:
    ids=[r['review_id'] for r in predictions]
    if len(ids)!=len(set(ids)) or set(ids)!={r['review_id'] for r in gold}:
        raise ValueError('Prediction IDs missing, extra or duplicated')
    predicted={r['review_id']:r for r in predictions}
    tp=fp=fn=exact=0
    audit=[]
    for g in gold:
        p=predicted[g['review_id']]
        a={t['target'] for t in g['targets'] if t['target'] in allowed}
        b={t['target'] for t in p['targets'] if t['target'] in allowed}
        tp+=len(a&b);fp+=len(b-a);fn+=len(a-b);exact+=a==b
        audit.append({'review_id':g['review_id'],'gold_main_targets':sorted(a),'predicted_main_targets':sorted(b),
                      'missed':sorted(a-b),'extra':sorted(b-a)})
    return {'n':len(gold),'target_scope':sorted(allowed),'tp':tp,'fp':fp,'fn':fn,
            'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,
            'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,'exact_comments':exact,'per_comment':audit}


def compare(freeze:Path, base:Path, run:Path, out:Path) -> dict:
    if out.exists():
        raise ValueError('Comparison output exists; choose a new version')
    manifest=json.loads((freeze/'freeze_manifest.json').read_text())
    for name in ('development_inputs_40.json','development_gold_40.json'):
        if digest(freeze/name)!=manifest['frozen_file_sha256'][name]:
            raise ValueError('Frozen development source changed')
    plan=json.loads((run/'run_manifest.json').read_text())
    if plan['freeze_manifest_sha256']!=digest(freeze/'freeze_manifest.json'):
        raise ValueError('Run uses a different frozen snapshot')
    for name,expected in plan['sources'].items():
        if digest(base/name)!=expected:
            raise ValueError('Run roster/guide source changed')
    names,conflicts=roster(base)
    inputs=json.loads((freeze/'development_inputs_40.json').read_text())
    gold=json.loads((freeze/'development_gold_40.json').read_text())
    if len(gold)!=40 or {r['review_id'] for r in inputs}!={r['review_id'] for r in gold}:
        raise ValueError('Expected the same forty development IDs')
    validate_records(gold)
    baseline=[{'review_id':r['review_id'],'targets':detect_names(r['comment'],names)} for r in inputs]
    result={'status':'BASELINE_COMPLETE_GEMINI_PENDING','n':40,'interpretation':'Development diagnostic only; not final evaluation.',
            'comparison_scope':'Twelve main contestants only; no stance or intent baseline is fabricated.',
            'name_matching':target_metrics(gold,baseline,set(names)), 'spelling_conflicts_excluded':conflicts,
            'freeze_manifest_sha256':digest(freeze/'freeze_manifest.json'),'prompt_sha256':plan['prompt_sha256'],
            'notes':['Both methods use the agreed-spellings subset.', 'Baseline searches the comment text only; excludes parent/title-derived names.',
                     'Generic targets and individual identities inside them are outside the shared comparison scope.',
                     'The 40 development labels include AI-assisted review. Performance is diagnostic.',
                     'The 40/200 samples share 25 videos; future evaluation is not unseen-video generalization.']}
    predictions_path=run/'predictions_40.json'
    if plan['status']=='COMPLETE' and predictions_path.is_file():
        if digest(predictions_path)!=plan['prediction_sha256']:
            raise ValueError('Saved Gemini predictions changed')
        predictions=json.loads(predictions_path.read_text())
        validate_records(predictions,[r['review_id'] for r in gold])
        result['gemini_main_targets']=target_metrics(gold,predictions,set(names))
        result['gemini_full_task']=score(gold,predictions)
        result['status']='COMPARISON_COMPLETE'
    elif plan['status']=='FAILED':
        result['status']='BASELINE_COMPLETE_GEMINI_FAILED'
        result['safe_gemini_failure']={k:plan.get(k) for k in ('safe_error_type','safe_http_code','requests_attempted')}
        partial=[]
        for j in (1,2):
            saved=run/f'batch_{j}_response.json'
            if saved.is_file():
                raw=json.loads(saved.read_text())
                parsed=json.loads(raw['text'])
                expected=[r['review_id'] for r in inputs[(j-1)*20:j*20]]
                validate_records(parsed,expected)
                partial.extend(parsed)
        if partial:
            partial_ids={r['review_id'] for r in partial}
            matched_gold=[g for g in gold if g['review_id'] in partial_ids]
            matched_baseline=[p for p in baseline if p['review_id'] in partial_ids]
            result['partial_comparison']={
                'n':len(partial),'review_ids':[g['review_id'] for g in matched_gold],
                'name_matching':target_metrics(matched_gold,matched_baseline,set(names)),
                'gemini_main_targets':target_metrics(matched_gold,partial,set(names)),
                'gemini_full_task':score(matched_gold,partial),
                'interpretation':'Only completed, preordered batches; not a full 40-comment result. Unavailable comments are not counted as model errors.'}
            result['status']='PARTIAL_COMPARISON_GEMINI_FAILED'
    out.mkdir(parents=True)
    (out/'name_matching_predictions_40.json').write_text(json.dumps(baseline,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'comparison_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    per=result['name_matching']['per_comment']
    gemini_targets=result.get('gemini_main_targets',result.get('partial_comparison',{}).get('gemini_main_targets',{}))
    gm={r['review_id']:r for r in gemini_targets.get('per_comment',[])}
    with (out/'main_target_comparison_40.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['review_id','gold_main_targets','baseline_main_targets','baseline_missed','baseline_extra','gemini_main_targets','gemini_missed','gemini_extra'])
        for r in per:
            g=gm.get(r['review_id'])
            writer.writerow([r['review_id'],*['; '.join(r[k]) for k in ('gold_main_targets','predicted_main_targets','missed','extra')],
                             *[('; '.join(g[k]) if g else 'NOT_AVAILABLE') for k in ('predicted_main_targets','missed','extra')]])
    lines=['# Experiment 4B: 40-comment development comparison','',
           'Status: '+result['status'], '', 'This is a development diagnostic using researcher-approved labels, with AI suggestions available during review.', '',
           '| Method | Main-target precision | Main-target recall | Main-target F1 |','|---|---:|---:|---:|']
    for label,key in [('Verified name matching','name_matching'),('Gemini','gemini_main_targets')]:
        values=result.get(key)
        nums=[f'{values[k]:.4f}' if values and values[k] is not None else 'N/A' for k in ('precision','recall','f1')]
        lines.append('| '+label+' | '+' | '.join(nums)+' |')
    lines+=['','The table uses only the twelve main contestants for both methods. Name matching does not predict stance or intent.']
    if 'gemini_full_task' in result:
        s=result['gemini_full_task']
        lines+=['',f'Gemini intent accuracy: {s["intent"]["accuracy"]:.4f}.',f'Intent macro-F1 (fixed eight labels): {s["intent"]["macro_f1_fixed_labels"]:.4f}.',
                f'Intent macro-F1 (observed labels): {s["intent"]["macro_f1_observed_labels"]:.4f}.',
                'Full target-category, joint target/stance and conditional stance metrics are in comparison_results.json.']
    else:
        lines+=['','No complete Gemini result is available. Do not infer an LLM score from the local baseline.']
    if 'partial_comparison' in result:
        partial=result['partial_comparison']
        lines+=['','## Partial paired comparison', '',
                f'Only {partial["n"]} of the planned 40 comments have valid Gemini predictions. The run failed with HTTP {result["safe_gemini_failure"]["safe_http_code"]}; no retries were made.',
                '', '| Method on the same completed comments | Precision | Recall | F1 |','|---|---:|---:|---:|']
        for label,key in [('Verified name matching','name_matching'),('Gemini','gemini_main_targets')]:
            m=partial[key]
            lines.append('| '+label+' | '+' | '.join(f'{m[k]:.4f}' if m[k] is not None else 'N/A' for k in ('precision','recall','f1'))+' |')
        s=partial['gemini_full_task']
        lines+=['',f'Partial Gemini intent accuracy: {s["intent"]["accuracy"]:.4f}.',
                f'Partial intent macro-F1 (fixed eight labels): {s["intent"]["macro_f1_fixed_labels"]:.4f}.',
                f'Partial intent macro-F1 (observed labels): {s["intent"]["macro_f1_observed_labels"]:.4f}.',
                '', 'These are partial development diagnostics. Do not treat them as the full 40-comment test or independent evaluation.']
    lines+=['','The 200 evaluation comments were not scored. Generalization, content-demand extraction quality and downstream content-gap usefulness remain to be established.','']
    (out/'development_comparison_report.md').write_text('\n'.join(lines),encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('freeze','base','run','out'):p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args();r=compare(args.freeze,args.base,args.run,args.out)
    print(json.dumps({'status':r['status'],'baseline_main_target_f1':r['name_matching']['f1'],'n':40}))


if __name__=='__main__':main()
