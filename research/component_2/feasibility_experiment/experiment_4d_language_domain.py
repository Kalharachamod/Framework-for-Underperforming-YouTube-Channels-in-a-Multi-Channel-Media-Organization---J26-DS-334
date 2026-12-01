"""Offline language/domain diagnostics; no fitting, downloads or label changes.

Run as a package module with --out pointing below outputs/. Existing output
versions are never overwritten. Review templates are BLIND and use the existing
canonical intent/actionability contract; language fields are separate metadata.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .annotation_schema import (
    ACTIONABILITY_LABELS, PRIMARY_SIGNALS, REVIEW_ANNOTATION_FIELDS,
    ANNOTATION_SCHEMA_VERSION, TEXT_PROVENANCE_VERSION, normalized_text,
    raw_text_sha256, validate_annotation_frame,
)
from .baseline import detect_comment
from .build_expanded_corpus import ExpandedCorpusGuard, TRAINING_ROLES
from .experiment_4c_local_intents import (
    embed_local, load_data, metrics, normalized, text_key, write_json,
)
from .evaluate_experiment_4b import digest
from research.component_2.src.text_processing import script_features

SEED = 20261127
LANGUAGE_LABELS = (
    'SINHALA', 'ENGLISH', 'SINHALA_ENGLISH_CODE_MIXED',
    'TAMIL', 'OTHER', 'UNCERTAIN', 'NO_LINGUISTIC_CONTENT',
)
SCRIPT_LABELS = ('SINHALA', 'LATIN', 'MIXED', 'TAMIL', 'OTHER', 'NO_LETTERS')
ERROR_REASONS = (
    'LANGUAGE_OR_SPELLING', 'MISSING_CONTEXT', 'LABEL_BOUNDARY',
    'INSUFFICIENT_TRAINING_EXAMPLES', 'OTHER', 'UNCERTAIN',
)


def script_group(text):
    f = script_features(text)
    if f['mixed_sinhala_latin']:
        return 'mixed'
    if f['has_sinhala']:
        return 'sinhala'
    if f['has_latin']:
        return 'latin'
    return 'other'


def ranked(value, namespace):
    return hashlib.sha256(f'{SEED}|{namespace}|{value}'.encode()).hexdigest()


def blocked_boundaries(package, training, evaluation):
    """Use validated existing roles; protect whole videos, not only comment IDs."""
    base = package / 'outputs'
    guard = ExpandedCorpusGuard.load(base / 'experiment_3a/comment_partition_manifest_v2.csv')
    manifest = guard.manifest
    protected = manifest.loc[~manifest.dataset_role.isin(TRAINING_ROLES)]
    labels = pd.read_csv(base / 'experiment_3c/annotation_batch1_504.csv', dtype=str, keep_default_na=False)
    dev = pd.read_csv(base / 'experiment_4b/prompt_dev_40.csv', dtype=str, keep_default_na=False)
    calibration = pd.read_csv(base / 'calibration_40_comments.csv', dtype=str, keep_default_na=False)
    blocked_videos = (set(protected.video_id) | set(labels.video_id) |
                      set(training.video_id) | set(evaluation.video_id) | set(dev.video_id))
    if 'video_id' in calibration:
        blocked_videos |= set(calibration.video_id)
    blocked_ids = set(labels.comment_id) | set(evaluation.comment_id) | set(dev.comment_id) | set(calibration.comment_id)
    blocked_texts = set(training.text_key) | set(evaluation.text_key) | {text_key(x) for x in dev.raw_comment_text}
    for column in ('raw_comment_text', 'original_comment_text', 'comment_text', 'original_text'):
        if column in calibration:
            blocked_texts |= {text_key(x) for x in calibration[column]}
    return blocked_videos, blocked_ids, blocked_texts


def select_news(frame, blocked_videos, blocked_ids, blocked_texts, random_n=60, enriched_n=40):
    """One comment/video; random video then random comment; separate enrichment.

    The random arm's inclusion probability is n / eligible_videos /
    eligible_comments_in_video. It is NOT uniform comment sampling. Enriched
    selection is deterministic purposive retrieval and has no survey weight.
    """
    if frame.comment_id.eq('').any() or frame.comment_id.duplicated().any():
        raise ValueError('Invalid or duplicate source comment IDs')
    clean = frame.copy()
    clean['text_key'] = clean.comment_text.map(text_key)
    attrition = {'input_rows': len(clean)}
    filters = (
        ('blocked_video', clean.video_id.isin(blocked_videos)),
        ('blocked_id', clean.comment_id.isin(blocked_ids)),
        ('blocked_exact_text', clean.text_key.isin(blocked_texts)),
        ('empty_text', clean.comment_text.map(normalized).eq('')),
    )
    for reason, mask in filters:
        remove = mask.reindex(clean.index)
        attrition[reason] = int(remove.sum())
        clean = clean.loc[~remove].copy()
    attrition['eligible_rows'] = len(clean)
    videos = sorted(clean.video_id.unique(), key=lambda x: ranked(x, 'random-video'))
    if len(videos) < random_n:
        raise ValueError('Insufficient eligible videos for random arm')
    chosen = []
    selected_texts = set()
    for video in videos[:random_n]:
        group = clean.loc[clean.video_id.eq(video)]
        # No duplicate-text conditioning in the probability arm: retain valid
        # repeated wording and record it; unique IDs/videos are the constraint.
        row = group.iloc[min(range(len(group)), key=lambda i: ranked(group.iloc[i].comment_id, 'random-comment'))].to_dict()
        row.update(selection_arm='random_video_then_comment', eligible_video_count=len(videos),
                   eligible_comments_in_video=len(group), inclusion_probability=random_n / len(videos) / len(group))
        chosen.append(row)
        selected_texts.add(row['text_key'])
    remaining = clean.loc[~clean.video_id.isin(videos[:random_n])].copy()
    candidates = []
    # The original frozen detector is used unchanged; no rules are tuned here.
    for row in remaining.to_dict('records'):
        result = detect_comment(row)
        if result['candidate_for_content_demand']:
            row.update(rule_evidence=result.get('evidence_span') or '', selection_arm='rule_enriched',
                       inclusion_probability='', eligible_video_count='', eligible_comments_in_video='')
            candidates.append(row)
    used_videos = set(videos[:random_n])
    for row in sorted(candidates, key=lambda r: ranked(r['comment_id'], 'enriched')):
        if row['video_id'] in used_videos or row['text_key'] in selected_texts:
            continue
        chosen.append(row)
        used_videos.add(row['video_id'])
        selected_texts.add(row['text_key'])
        if len(chosen) == random_n + enriched_n:
            break
    if len(chosen) != random_n + enriched_n:
        raise ValueError('Insufficient distinct-video candidates; refusing to substitute controls')
    selected = pd.DataFrame(chosen)
    selected = selected.iloc[sorted(range(len(selected)), key=lambda i: ranked(selected.iloc[i].comment_id, 'blind-order'))].reset_index(drop=True)
    attrition.update(eligible_videos=len(videos), rule_candidate_rows=len(candidates), selected_rows=len(selected),
                     random_rows=random_n, enriched_rows=enriched_n,
                     repeated_text_rows_in_random_arm=int(selected.loc[selected.selection_arm.eq('random_video_then_comment'), 'text_key'].duplicated().sum()))
    return selected, attrition


def blank_review(frame, prefix):
    """Canonical blind template; never copy old labels, predictions or evidence."""
    columns = ['comment_id', 'video_id', 'channel_name', 'video_title', 'video_description',
               'video_url', 'video_published_at', 'comment_published_at', 'is_reply',
               'parent_comment_id', 'parent_comment_text', 'parent_context_status', 'comment_text']
    out = frame.reindex(columns=columns, fill_value='').copy()
    out.insert(0, 'review_id', [f'{prefix}-{i:03d}' for i in range(1, len(out) + 1)])
    out = out.rename(columns={'comment_text': 'raw_comment_text'})
    out['annotation_schema_version'] = ANNOTATION_SCHEMA_VERSION
    out['text_provenance_version'] = TEXT_PROVENANCE_VERSION
    out['raw_comment_text_sha256'] = out.raw_comment_text.map(raw_text_sha256)
    out['normalized_text'] = out.raw_comment_text.map(normalized_text)
    out['cleaned_text'] = out.normalized_text
    out['evidence_text_field'] = 'raw_comment_text'
    for field in REVIEW_ANNOTATION_FIELDS:
        out[field] = ''
    for reviewer in ('annotator_1', 'annotator_2', 'final'):
        for field in ('language', 'script', 'context_needed', 'context_sufficient', 'language_notes'):
            out[f'{reviewer}_{field}'] = ''
    validate_annotation_frame(out)
    return out


def read_news(repo):
    folder = repo / 'data/raw/component_2/ada_derana_20261119'
    cp, vp = folder / 'comments.jsonl', folder / 'videos.jsonl'
    comments = [json.loads(line) for line in cp.open(encoding='utf-8') if line.strip()]
    # Keep metadata from latest collected_at; document duplicates explicitly.
    records = [json.loads(line) for line in vp.open(encoding='utf-8') if line.strip()]
    videos = {}
    for row in sorted(records, key=lambda r: str(r.get('collected_at', ''))):
        videos[row['video_id']] = row
    parents = {r['comment_id']: r for r in comments}
    rows = []
    for row in comments:
        if row['video_id'] not in videos:
            raise ValueError('News comment missing video metadata')
        video = videos[row['video_id']]
        parent_id = row.get('parent_id') or ''
        parent = parents.get(parent_id)
        parent_ok = parent is not None and parent['video_id'] == row['video_id']
        rows.append(dict(comment_id=row['comment_id'], video_id=row['video_id'], channel_name=row['channel_name'],
                         comment_text=row['text'], video_title=video.get('title', ''), video_description=video.get('description', ''),
                         video_url='https://www.youtube.com/watch?v=' + row['video_id'],
                         video_published_at=video.get('published_at', ''), comment_published_at=row.get('published_at', ''),
                         is_reply=bool(row.get('is_reply')), parent_comment_id=parent_id,
                         parent_comment_text=parent.get('text', '') if parent_ok else '',
                         parent_context_status=('AVAILABLE' if parent_ok else 'MISSING') if row.get('is_reply') else 'NOT_A_REPLY'))
    return pd.DataFrame(rows), {'metadata_rows': len(records), 'unique_video_metadata': len(videos),
                                'duplicate_video_metadata_rows': len(records) - len(videos)}, [cp, vp]


def summarize(truth, prediction):
    result = metrics(np.array(truth), np.array(prediction))
    return {'n': len(truth), **result}


def run(package, repo, output):
    if output.exists():
        raise ValueError('Output exists; refusing to overwrite possible human work')
    if not output.resolve().is_relative_to((package / 'outputs').resolve()):
        raise ValueError('Private outputs must stay below ignored experiment outputs/')
    prior = package / 'outputs/experiment_4c_local_intents/v1'
    training, evaluation, _ = load_data(package)
    base = package / 'outputs'
    lab_path = base / 'experiment_3c/annotation_batch1_504.csv'
    raw_path = base / 'experiment_3c/annotation_batch1.csv'
    freeze = base / 'experiment_4b/evaluation_freeze_v2'
    source_paths = [lab_path, raw_path, base / 'calibration_40_comments.csv',
                    base / 'experiment_3a/comment_partition_manifest_v2.csv',
                    base / 'experiment_4b/prompt_dev_40.csv', package / 'baseline.py',
                    *sorted(freeze.glob('*.json')), prior / 'selection_lock.json',
                    prior / 'evaluation_predictions.csv', prior / 'tfidf_logreg.joblib', prior / 'e5_logreg.joblib']
    news, metadata, raw_paths = read_news(repo)
    source_paths += raw_paths
    before = {str(p.relative_to(repo)): digest(p) for p in source_paths}
    lock = json.loads((prior / 'selection_lock.json').read_text())
    old_results = json.loads((prior / 'evaluation_results.json').read_text())
    if digest(prior / 'selection_lock.json') != old_results['selection_lock_sha256']:
        raise ValueError('Prior model-selection lock mismatch')
    labels = pd.read_csv(lab_path, dtype=str, keep_default_na=False)
    raw = pd.read_csv(raw_path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    labelled = labels.merge(raw[['review_id', 'comment_text']], on='review_id', validate='one_to_one')
    transfer = labelled.loc[labelled.channel_name.isin(['Ada Derana', 'Ada Derana Sports'])].copy()
    guard = ExpandedCorpusGuard.load(base / 'experiment_3a/comment_partition_manifest_v2.csv')
    guard.validate_training_frame(transfer[['comment_id']])  # previously development-role labels only
    transfer['text_key'] = transfer.comment_text.map(text_key)
    transfer = transfer.loc[~transfer.video_id.isin(set(training.video_id) | set(evaluation.video_id)) &
                            ~transfer.text_key.isin(set(training.text_key) | set(evaluation.text_key))].copy()
    if transfer.empty:
        raise ValueError('No eligible legacy domain diagnostic rows')
    transfer['script'] = transfer.comment_text.map(script_group)
    transfer['model_text'] = transfer.comment_text.map(normalized)
    output.mkdir(parents=True)
    # Frozen fitted artifacts only. No fit(), parameter selection or model downloads.
    predictions = {}
    tfidf = joblib.load(prior / 'tfidf_logreg.joblib')
    saved_eval = pd.read_csv(prior / 'evaluation_predictions.csv', dtype=str)
    if saved_eval.comment_id.tolist() != evaluation.comment_id.tolist():
        raise ValueError('Prior evaluation ordering mismatch')
    if not np.array_equal(tfidf.predict(evaluation.model_text.tolist()), saved_eval.tfidf_logreg):
        raise ValueError('Frozen TF-IDF artifact does not reproduce prior predictions')
    predictions['tfidf_logreg'] = tfidf.predict(transfer.model_text.tolist())
    e5 = joblib.load(prior / 'e5_logreg.joblib')
    predictions['e5_logreg'] = e5.predict(embed_local(transfer.model_text.tolist()))
    majority = training.primary_signal.value_counts().idxmax()
    predictions['majority'] = np.repeat(majority, len(transfer))
    results = {}
    for channel in sorted(transfer.channel_name.unique()):
        mask = transfer.channel_name.eq(channel).to_numpy()
        results[channel] = {m: summarize(transfer.primary_signal.to_numpy()[mask], p[mask]) for m, p in predictions.items()}
    # A target-domain majority is descriptive only, never a trained prediction.
    target_majorities = {c: float(f.primary_signal.value_counts().max() / len(f)) for c, f in transfer.groupby('channel_name')}
    audit = {'status': 'EXPLORATORY_NO_FITTING', 'seed': SEED,
             'legacy_domain_metrics': results, 'target_label_majority_fraction_descriptive_only': target_majorities,
             'legacy_label_counts': {c: f.primary_signal.value_counts().to_dict() for c, f in transfer.groupby('channel_name')},
             'entertainment_by_script': old_results['by_script'],
             'model_selection_unchanged': lock['preferred_model_by_training_cv'],
             'label_policy_comparability': 'UNVERIFIED: older news/sports labels versus reviewed Dream Star labels',
             'news_metadata': metadata, 'network_requests': 0, 'models_fitted': 0}
    transfer[['review_id', 'comment_id', 'video_id', 'channel_name', 'script', 'primary_signal']].assign(**predictions).to_csv(output / 'legacy_domain_predictions.csv', index=False)
    blocked_videos, blocked_ids, blocked_texts = blocked_boundaries(package, training, evaluation)
    chosen, counts = select_news(news, blocked_videos, blocked_ids, blocked_texts)
    review = blank_review(chosen, 'NEWS4D')
    review.to_csv(output / 'news_blind_review_100.csv', index=False, encoding='utf-8-sig')
    key = chosen[['comment_id', 'video_id', 'selection_arm', 'inclusion_probability',
                  'eligible_video_count', 'eligible_comments_in_video', 'text_key']].copy()
    key.insert(0, 'review_id', review.review_id)
    key.to_csv(output / 'news_selection_key_PRIVATE.csv', index=False)
    audit['news_sampling'] = counts
    audit['selected_script_counts_automatic_not_language'] = dict(Counter(chosen.comment_text.map(script_group)))
    audit['parent_context_counts'] = dict(Counter(chosen.parent_context_status))
    contexts = json.loads((freeze / 'development_inputs_40.json').read_text())
    mapping = pd.read_csv(base / 'experiment_4b/prompt_dev_40.csv', dtype=str, keep_default_na=False)
    if len(contexts) != len(mapping) or [r['comment'] for r in contexts] != mapping.raw_comment_text.tolist():
        raise ValueError('Development context/text order mismatch')
    dev_rows = []
    for ctx, row in zip(contexts, mapping.to_dict('records')):
        dev_rows.append(dict(comment_id=row['comment_id'], video_id=row['video_id'], channel_name='Dream Star',
                             comment_text=ctx['comment'], video_title=ctx['video_title'], parent_comment_text=ctx.get('parent_comment', ''),
                             parent_context_status='AVAILABLE' if ctx.get('parent_comment') else 'UNAVAILABLE_OR_NOT_A_REPLY',
                             video_url='https://www.youtube.com/watch?v=' + row['video_id']))
    dev_review = blank_review(pd.DataFrame(dev_rows), 'DEV4D')
    dev_review.to_csv(output / 'development_language_context_review_40.csv', index=False, encoding='utf-8-sig')
    # Researcher-only diagnostic: predictions alongside existing approved intent;
    # no automatic linguistic explanations or proposed replacement human labels.
    gold = json.loads((freeze / 'development_gold_40.json').read_text())
    gold_by_id = {g['review_id']: g for g in gold}
    dev_predictions = tfidf.predict([normalized(c['comment']) for c in contexts])
    errors = []
    for i, (ctx, prediction) in enumerate(zip(contexts, dev_predictions)):
        g = gold_by_id[ctx['review_id']]
        errors.append(dict(review_id=dev_review.review_id.iloc[i], original_review_id=ctx['review_id'],
                           approved_intent=g['intent'], frozen_tfidf_intent=prediction,
                           disagreement=prediction != g['intent'], researcher_error_reason='', researcher_evidence=''))
    pd.DataFrame(errors).to_csv(output / 'development_error_audit_PRIVATE.csv', index=False)
    audit['development_review_rows'] = len(dev_review)
    audit['source_sha256'] = before
    if any(digest(repo / p) != h for p, h in before.items()):
        raise ValueError('Source changed during diagnostic')
    audit['sources_unchanged'] = True
    write_json(output / 'language_domain_audit.json', audit)
    guide = [
        'EXPERIMENT 4D: OFFLINE DOMAIN DIAGNOSTIC AND BLIND REVIEW', '',
        'No fitting, API calls, label edits or changes to existing experiment outputs.',
        'Legacy news/sports scores use frozen 4C models; older labels need policy review.',
        'They are exploratory transfer evidence, not a controlled causal domain comparison.', '',
        'NEWS: 100 new comments / 100 videos from the existing local Ada Derana collection.',
        '60 random videos then one random eligible comment per video; 40 separate rule-enriched videos.',
        'Fixed SHA-256 ranking with seed 20261127; reviewer rows shuffled by a separate ranking.',
        'Random-arm probabilities and enrichment membership are ONLY in the private key.',
        'Random arm estimates apply to the eligible collected video frame, not all YouTube.',
        'Enriched examples are development examples and cannot estimate demand prevalence.',
        'All selected rows are DEVELOPMENT/ANNOTATION material, never a future untouched test.',
        'Existing held-out/calibration videos and previously labelled/development videos are excluded.',
        'Only Ada Derana news is sampled here; no claim of other-news-channel coverage.', '',
        'MANUAL NEXT STEP: review DEV4D 40 first, then NEWS4D 100. No field is machine labelled.',
        'For a quick start, annotate NEWS4D rows 1-30, but finish all 100 before arm comparisons.',
        'Each reviewer must work in a separate COPY of the blank template, without private keys/predictions.',
        'Compare independent reviews before adjudication; do not overwrite the original 40 labels.',
        'The development sheet rechecks policy and adds metadata; it is NOT a fresh blind test.',
        'Primary signals: ' + ', '.join(PRIMARY_SIGNALS),
        'Actionability: ' + ', '.join(ACTIONABILITY_LABELS),
        'A request to a politician/judge/public agency is not automatically a request to the channel.',
        'Record who should act in request_target; preserve evidence_span and use UNCLEAR when needed.',
        'Language metadata: ' + ', '.join(LANGUAGE_LABELS),
        'Script metadata: ' + ', '.join(SCRIPT_LABELS),
        'SINHALA + LATIN means Singlish. CODE_MIXED can occur wholly in Latin script.',
        'Do not infer language confidently from names, emoji or a single ambiguous word.',
        'context_needed/context_sufficient: YES/NO/UNCLEAR. Missing parent context is not invented.',
        'Original intent/actionability/spam taxonomies remain unchanged; language is added metadata.',
        'Optional researcher error reasons: ' + ', '.join(ERROR_REASONS),
        'These reasons are hypotheses requiring review, not proven causes of model failure.', '',
        'AFTER REVIEW: validate labels and independent agreement, then compare language/context',
        'treatments within video-grouped development folds. Fit vocabulary only inside training folds.',
        'No test scores are used to select a treatment. Evaluate only after freezing choices.',
        'The previous 200 are already inspected; new tuned models need new protected final evidence.',
        'No automatic language identifier, transliterator or new encoder has been trained here.', '',
        'REPRODUCE (choose a new ignored output version; never overwrite human work):',
        '.venv/bin/python -B -m research.component_2.feasibility_experiment.experiment_4d_language_domain --out research/component_2/feasibility_experiment/outputs/experiment_4d_language_domain/v2', '',
    ]
    for channel, models in results.items():
        guide.append(channel + ':')
        for name, result in models.items():
            guide.append(f'  {name}: n={result["n"]}, accuracy={result["accuracy"]:.4f}, fixed8 macro-F1={result["macro_f1_fixed_eight"]:.4f}')
    (output / 'READ_ME_FIRST.txt').write_text('\n'.join(guide) + '\n', encoding='utf-8')
    print(json.dumps({'legacy_domain_metrics': {c: {m: {'n': r['n'], 'accuracy': r['accuracy'], 'macro_f1': r['macro_f1_fixed_eight']} for m, r in ms.items()} for c, ms in results.items()},
                      'news_sampling': counts, 'sources_unchanged': True}, indent=2))
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    package = Path(__file__).resolve().parent
    run(package, package.parents[2], args.out)


if __name__ == '__main__':
    main()
