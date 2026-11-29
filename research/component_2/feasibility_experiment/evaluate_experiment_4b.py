"""Freeze Experiment 4B labels and score saved predictions without API requests.

Targets are evaluated as category multisets: repeated OTHER_CONTESTANT entries
retain their cardinality. These scores do not evaluate individual identities.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import random
import re
import shutil

from .annotation_schema import PRIMARY_SIGNALS

STANCES = ('SUPPORT', 'CRITICISE', 'NEUTRAL', 'UNCLEAR')
TARGETS = tuple('Janani Anupama Brian Nipuni Pahanmi Thenuka Shamitha Dasith Ayesha Thusitha Thanuri Venuri OTHER_CONTESTANT JUDGES VOTING_OR_RESULTS HOST_OR_CREW CHANNEL_OR_SHOW OTHER_PERSON'.split())
CONTEXT = ('video_title', 'video_published', 'is_reply', 'parent_comment_text', 'comment_published', 'comment_text', 'video_url')
SEED = 20261120


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sheet(path: Path, sheet='Annotate') -> list[dict]:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        values = list(wb[sheet].iter_rows(values_only=True))
        header = values[0]
        if len(header) != len(set(header)):
            raise ValueError('Duplicate workbook headers')
        return [dict(zip(header, row)) for row in values[1:] if row[0] is not None]
    finally:
        wb.close()


def validate_records(records: list[dict], expected_ids=None) -> None:
    if not isinstance(records, list) or not records:
        raise ValueError('Expected a nonempty record list')
    seen = set()
    for r in records:
        rid = r.get('review_id')
        if not isinstance(rid, str) or not rid or rid in seen:
            raise ValueError('Missing or duplicate review ID')
        seen.add(rid)
        if r.get('intent') not in PRIMARY_SIGNALS:
            raise ValueError(f'Invalid intent: {rid}')
        pairs = r.get('targets')
        if not isinstance(pairs, list) or len(pairs) > 3:
            raise ValueError(f'Invalid target list: {rid}')
        for p in pairs:
            if not isinstance(p, dict) or p.get('target') not in TARGETS or p.get('stance') not in STANCES:
                raise ValueError(f'Invalid target/stance: {rid}')
        if len({(p['target'], p['stance']) for p in pairs}) < len(pairs):
            # Repeated generic categories may denote different people. Do not
            # deduplicate them; they still count as separate category entries.
            if any(p['target'] not in {'OTHER_CONTESTANT', 'OTHER_PERSON', 'JUDGES', 'HOST_OR_CREW'} for p in pairs if sum(q == p for q in pairs) > 1):
                raise ValueError(f'Duplicate named target: {rid}')
        named = [p['target'] for p in pairs if p['target'] not in {'OTHER_CONTESTANT', 'OTHER_PERSON', 'JUDGES', 'HOST_OR_CREW'}]
        if len(named) != len(set(named)):
            raise ValueError(f'Duplicate named target: {rid}')
    if expected_ids is not None and seen != set(expected_ids):
        raise ValueError('Prediction IDs do not exactly match expected IDs')


def label_records(rows: list[dict], strict_actions=True) -> list[dict]:
    out = []
    for r in rows:
        pairs = []
        for j in (1, 2, 3):
            t, s = r.get(f'target_{j}') or '', r.get(f'stance_{j}') or ''
            if bool(t) != bool(s):
                raise ValueError(f'Incomplete target/stance: {r["review_id"]}')
            if t:
                pairs.append({'target': t, 'stance': s})
        action = r.get('requested_action') or ''
        if strict_actions and action and r['intent'] not in {'EXPLICIT_CONTENT_REQUEST', 'CONTENT_CHANGE_PREFERENCE'}:
            raise ValueError(f'Unexpected requested action: {r["review_id"]}')
        if strict_actions and not action and r['intent'] in {'EXPLICIT_CONTENT_REQUEST', 'CONTENT_CHANGE_PREFERENCE'}:
            raise ValueError(f'Missing requested action: {r["review_id"]}')
        out.append({'review_id': r['review_id'], 'intent': r['intent'], 'targets': pairs, 'requested_action': action, 'notes': r.get('notes') or ''})
    validate_records(out)
    return out


def classification(gold, predicted, labels):
    matrix = [[sum(a == x and b == y for a, b in zip(gold, predicted)) for y in labels] for x in labels]
    n = len(gold)
    exact = sum(a == b for a, b in zip(gold, predicted))
    ga, pr = Counter(gold), Counter(predicted)
    expected = sum(ga[x] * pr[x] for x in labels) / n**2 if n else None
    accuracy = exact / n if n else None
    f1s = {}
    for x in labels:
        tp = sum(a == b == x for a, b in zip(gold, predicted))
        f1s[x] = 2 * tp / (ga[x] + pr[x]) if ga[x] + pr[x] else 0.0
    observed = [x for x in labels if ga[x] + pr[x]]
    return {'n': n, 'accuracy': accuracy, 'macro_f1_fixed_labels': sum(f1s.values()) / len(labels) if n else None,
            'macro_f1_observed_labels': sum(f1s[x] for x in observed) / len(observed) if observed else None,
            'kappa': (accuracy - expected) / (1 - expected) if n and expected < 1 else None,
            'labels': list(labels), 'confusion_matrix_gold_rows': matrix, 'per_class_f1': f1s}


def score(gold: list[dict], predictions: list[dict]) -> dict:
    validate_records(gold)
    validate_records(predictions, [r['review_id'] for r in gold])
    pred = {r['review_id']: r for r in predictions}
    tp = fp = fn = joint_tp = target_exact = joint_exact = 0
    gs, ps = [], []
    for g in gold:
        p = pred[g['review_id']]
        a = Counter(t['target'] for t in g['targets'])
        b = Counter(t['target'] for t in p['targets'])
        aj = Counter((t['target'], t['stance']) for t in g['targets'])
        bj = Counter((t['target'], t['stance']) for t in p['targets'])
        common = a & b
        tp += common.total(); fp += (b-a).total(); fn += (a-b).total()
        joint_tp += (aj & bj).total()
        target_exact += a == b; joint_exact += aj == bj
        # Match identical stances first within each shared category. Remaining
        # ambiguous instances are paired in fixed stance order, never by text.
        for t, count in sorted(common.items()):
            ga = Counter(x['stance'] for x in g['targets'] if x['target'] == t)
            pa = Counter(x['stance'] for x in p['targets'] if x['target'] == t)
            matched = ga & pa
            for s in STANCES:
                gs.extend([s] * matched[s]); ps.extend([s] * matched[s])
            rem = count - matched.total()
            left = [s for s in STANCES for _ in range((ga-matched)[s])]
            right = [s for s in STANCES for _ in range((pa-matched)[s])]
            gs.extend(left[:rem]); ps.extend(right[:rem])
    def ratio(a, b):
        return a / b if b else None
    return {'n': len(gold), 'target_category_multiset': {'tp': tp, 'fp': fp, 'fn': fn, 'precision': ratio(tp,tp+fp), 'recall': ratio(tp,tp+fn), 'f1': ratio(2*tp,2*tp+fp+fn), 'exact_comments': target_exact},
            'joint_category_stance_multiset': {'f1': ratio(2*joint_tp,2*tp+fp+fn), 'exact_comments': joint_exact},
            'stance_on_shared_categories': classification(gs, ps, STANCES),
            'intent': classification([r['intent'] for r in gold], [pred[r['review_id']]['intent'] for r in gold], PRIMARY_SIGNALS),
            'limitations': ['Category scores do not verify individual identities inside generic target categories.', 'Stance matching within repeated categories is optimistic; joint category/stance F1 includes missed targets.', 'Requested-action meaning is not automatically scored.', 'Enriched sample metrics do not estimate audience prevalence.']}


def prepare(source: Path, base: Path, out: Path) -> dict:
    if out.exists():
        raise ValueError('Freeze directory already exists; choose a new version')
    evaluation_rows = read_sheet(source)
    original = read_sheet(base/'validation_blind_200.xlsx')
    development_rows = read_sheet(base/'prompt_dev_40.xlsx')
    if len(evaluation_rows) != 200 or len(development_rows) != 40:
        raise ValueError('Expected exactly 200 evaluation and 40 development rows')
    if [r['review_id'] for r in evaluation_rows] != [r['review_id'] for r in original]:
        raise ValueError('Evaluation IDs/order changed')
    for a, b in zip(evaluation_rows, original):
        if any((a.get(k) or '') != (b.get(k) or '') for k in CONTEXT):
            raise ValueError('Evaluation context changed')
    evaluation = label_records(evaluation_rows)
    development = label_records(development_rows, strict_actions=False)
    development_action_issues = [r['review_id'] for r in development
        if bool(r['requested_action']) != (r['intent'] in {'EXPLICIT_CONTENT_REQUEST', 'CONTENT_CHANGE_PREFERENCE'})]
    with (base/'validation_private_key.csv').open(encoding='utf-8', newline='') as f:
        key_rows = list(csv.DictReader(f))
    keys = {r['review_id']: r for r in key_rows}
    if len(keys) != 200 or len(key_rows) != 200 or set(keys) != {r['review_id'] for r in evaluation}:
        raise ValueError('Private key IDs missing or duplicated')
    with (base/'prompt_dev_40.csv').open(encoding='utf-8', newline='') as f:
        dev_csv = list(csv.DictReader(f))
    if len(dev_csv) != 40 or [r['review_id'] for r in development] != [f'PD-{i+1:02d}' for i in range(40)]:
        raise ValueError('Development mapping is not the expected PD order')
    if {r['comment_id'] for r in dev_csv} & {r['comment_id'] for r in key_rows}:
        raise ValueError('Development/evaluation comment overlap')
    shared_videos = {r['video_id'] for r in dev_csv} & {r['video_id'] for r in key_rows}
    from openpyxl import load_workbook
    wb = load_workbook(source, read_only=True, data_only=True)
    guide = '\n'.join(str(r[0]) for r in wb['Guide'].iter_rows(values_only=True) if r[0] is not None)
    wb.close()
    def context(r):
        return {'review_id': r['review_id'], 'comment': r['comment_text'], 'parent_comment': r.get('parent_comment_text') or '', 'video_title': r['video_title']}
    metadata = []
    for r in evaluation_rows:
        text = r['comment_text']
        si, la = bool(re.search('[\u0d80-\u0dff]', text)), bool(re.search('[A-Za-z]',text))
        script = 'mixed' if si and la else 'sinhala' if si else 'latin' if la else 'other'
        metadata.append({'review_id':r['review_id'], 'video_id':keys[r['review_id']]['video_id'], 'stratum':keys[r['review_id']]['stratum'], 'script':script})
    manifest = {'version':'4b.evaluation.freeze.v1', 'rows':200, 'development_rows':40,
                'label_source_sha256':digest(source), 'baseline_guide_sha256':hashlib.sha256(guide.encode()).hexdigest(),
                'source_versions':{p.name:digest(p) for p in [source,base/'prompt_dev_40.xlsx',base/'prompt_dev_40.csv',base/'validation_private_key.csv',base/'validation_blind_200.xlsx',base/'prompt_v1.txt']},
                'label_distribution':dict(Counter(r['intent'] for r in evaluation)),
                'status':'LABELS_FROZEN_PROMPT_NOT_YET_VALIDATED',
                'development_requested_action_review_ids':development_action_issues,
                'development_evaluation_shared_videos':len(shared_videos),
                'evaluation_scope':'Comment-disjoint evaluation; not an unseen-video test when shared video count is nonzero.',
                'provenance':'Researcher final labels; AI suggestions available during review. No fresh independent post-adjudication reliability study.',
                'target_contract':'Keep target arrays. Score category multisets; no individual identity claims for OTHER_CONTESTANT.',
                'prompt_policy':'Only the separate 40 development labels may guide prompt changes. Never tune against these 200 labels.',
                'remaining_limits':['Guide still uses explicit-target rule; proposed parent-coreference policy is not silently adopted.', 'Name dictionary review versions differ; resolve before freezing a live model configuration.', 'Raveen as fourth V4B-070 target retained in source notes, outside max-three evaluation slots.']}
    out.mkdir(parents=True)
    shutil.copy2(source,out/'human_labels_200_source.xlsx')
    objects = {'gold_200.json':evaluation,'development_gold_40.json':development,
               'development_inputs_40.json':[context(r) for r in development_rows],
               'evaluation_inputs_200.json':[context(r) for r in evaluation_rows], 'evaluation_metadata.json':metadata}
    for name, value in objects.items():
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'annotation_guide_source.txt').write_text(guide,encoding='utf-8')
    shutil.copy2(base/'prompt_v1.txt',out/'prompt_v1_development_reference.txt')
    manifest['frozen_file_sha256']={p.name:digest(p) for p in out.iterdir() if p.is_file()}
    (out/'freeze_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest


def score_file(freeze: Path, prediction_path: Path, split: str, output: Path, bootstrap=200) -> dict:
    manifest=json.loads((freeze/'freeze_manifest.json').read_text())
    for name, expected in manifest['frozen_file_sha256'].items():
        if digest(freeze/name) != expected:
            raise ValueError('Frozen artifact fingerprint changed')
    gold=json.loads((freeze/('gold_200.json' if split=='evaluation' else 'development_gold_40.json')).read_text())
    predictions=json.loads(prediction_path.read_text())
    result=score(gold,predictions)
    pred_by_id={r['review_id']:r for r in predictions}
    result['per_comment_audit']=[{'review_id':g['review_id'], 'gold':g,
        'prediction':pred_by_id[g['review_id']],
        'intent_match':g['intent']==pred_by_id[g['review_id']]['intent'],
        'target_stance_multiset_match':Counter((t['target'],t['stance']) for t in g['targets'])==Counter((t['target'],t['stance']) for t in pred_by_id[g['review_id']]['targets'])}
        for g in gold]
    if split=='evaluation':
        metadata=json.loads((freeze/'evaluation_metadata.json').read_text())
        meta={r['review_id']:r for r in metadata}
        pred={r['review_id']:r for r in predictions}
        result['by_group']={}
        for field in ('stratum','script'):
            result['by_group'][field]={}
            for value in sorted({m[field] for m in metadata}):
                group=[g for g in gold if meta[g['review_id']][field]==value]
                result['by_group'][field][value]=score(group,[pred[g['review_id']] for g in group])
        # Resample whole videos; matching predictions are renamed with the same
        # occurrence suffix so repeated groups remain independent observations.
        rng=random.Random(SEED); groups={}
        for g in gold: groups.setdefault(meta[g['review_id']]['video_id'],[]).append(g)
        videos=sorted(groups); draws=[]
        for _ in range(bootstrap):
            sampled=[]; pp=[]
            for j,v in enumerate(rng.choices(videos,k=len(videos))):
                for g in groups[v]:
                    rid=f'{g["review_id"]}:{j}'
                    sampled.append({**g,'review_id':rid});pp.append({**pred[g['review_id']],'review_id':rid})
            s=score(sampled,pp)
            draws.append((s['intent']['accuracy'],s['intent']['macro_f1_fixed_labels'],s['target_category_multiset']['f1']))
        result['video_bootstrap']={'seed':SEED,'replicates':bootstrap,'percentile_95':{}}
        for j,name in enumerate(('intent_accuracy','intent_macro_f1_fixed_labels','target_category_f1')):
            vals=sorted(x[j] for x in draws if x[j] is not None)
            result['video_bootstrap']['percentile_95'][name]=[vals[int(.025*(len(vals)-1))],vals[int(.975*(len(vals)-1))]] if vals else None
    result['prediction_sha256']=digest(prediction_path)
    if output.exists():
        raise ValueError('Refusing to overwrite score output')
    output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='command',required=True)
    p=subs.add_parser('prepare');p.add_argument('--source',type=Path,required=True);p.add_argument('--base',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p=subs.add_parser('score');p.add_argument('--freeze',type=Path,required=True);p.add_argument('--predictions',type=Path,required=True);p.add_argument('--split',choices=('development','evaluation'),required=True);p.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='prepare':
        m=prepare(args.source,args.base,args.out)
        print(json.dumps({'status':m['status'],'evaluation_rows':m['rows'],'development_rows':m['development_rows']}))
    else:
        r=score_file(args.freeze,args.predictions,args.split,args.out)
        print(json.dumps({'n':r['n'],'intent_accuracy':r['intent']['accuracy'],'target_category_f1':r['target_category_multiset']['f1']}))


if __name__=='__main__':
    main()
