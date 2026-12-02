"""Explicitly AI-labelled data augmentation; never human ground truth.

Phases: prepare (immutable context/sampling manifest), show (complete input
batches), validate, train. Existing outputs and annotations are never replaced.
No remote APIs, downloads, live database operations or encoder fine-tuning.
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

from .annotation_schema import PRIMARY_SIGNALS
from .baseline import detect_comment
from .build_expanded_corpus import ExpandedCorpusGuard, TRAINING_ROLES
from .evaluate_experiment_4b import digest
from .experiment_4c_local_intents import (
    load_data, text_key, normalized, make_tfidf, make_e5_classifier,
    embed_local, metrics, write_json, majority_label,
)
from .experiment_4d_language_domain import blocked_boundaries, read_news, script_group

SEED = 20261128
CHANNELS = ('Dream Star', 'FM Derana', 'TV Derana', 'Derana 60 Plus', 'Derana Little Star')
CHANNEL_QUOTAS = {'Dream Star': 120, 'FM Derana': 120, 'TV Derana': 20,
                  'Derana 60 Plus': 120, 'Derana Little Star': 120}
LABELS = tuple(PRIMARY_SIGNALS)


def rank(value, namespace):
    return hashlib.sha256(f'{SEED}|4e|{namespace}|{value}'.encode()).hexdigest()


def sample_arm(frame, n, namespace, excluded_ids=(), excluded_texts=(), max_video=8, allow_short=False):
    if n < 0 or max_video < 1:
        raise ValueError('Invalid sample size or video cap')
    if n == 0:
        return frame.iloc[:0].copy()
    frame = frame.loc[~frame.comment_id.isin(excluded_ids) & ~frame.text_key.isin(excluded_texts)]
    videos = Counter()
    texts = set(excluded_texts)
    selected = []
    for row in sorted(frame.to_dict('records'), key=lambda r: rank(r['comment_id'], namespace)):
        if row['text_key'] in texts or videos[row['video_id']] >= max_video:
            continue
        selected.append(row)
        texts.add(row['text_key'])
        videos[row['video_id']] += 1
        if len(selected) == n:
            break
    if len(selected) != n and not allow_short:
        raise ValueError(f'Insufficient eligible examples for {namespace}: {len(selected)}/{n}')
    return pd.DataFrame(selected, columns=frame.columns)


def sample_domain(frame, n, namespace, excluded_texts=()):
    random = sample_arm(frame, n // 2, namespace + '-random', excluded_texts=excluded_texts)
    remaining = frame.loc[~frame.comment_id.isin(random.comment_id) &
                          ~frame.text_key.isin(set(random.text_key) | set(excluded_texts))].copy()
    candidate = remaining.comment_text.map(lambda t: bool(detect_comment({'comment_text': t})['candidate_for_content_demand']))
    enriched = sample_arm(remaining.loc[candidate], n - len(random), namespace + '-enriched',
                          excluded_texts=set(random.text_key) | set(excluded_texts), allow_short=True)
    random['selection_arm'] = 'random_rank_with_video_cap_and_text_deduplication'
    enriched['selection_arm'] = 'frozen_rule_enrichment'
    parts = [random, enriched]
    if len(random) + len(enriched) < n:
        fill = sample_arm(remaining, n - len(random) - len(enriched), namespace + '-candidate-shortfall-random',
                          excluded_ids=set(enriched.comment_id), excluded_texts=set(random.text_key) | set(enriched.text_key) | set(excluded_texts))
        fill['selection_arm'] = 'random_fill_due_to_insufficient_rule_candidates'
        parts.append(fill)
    return pd.concat(parts, ignore_index=True)


def require_fresh_output(output, package):
    if output.exists():
        raise ValueError('Output exists; refusing to overwrite possible annotations')
    if not output.resolve().is_relative_to((package / 'outputs').resolve()):
        raise ValueError('Private data must be below ignored outputs/')


def prepare(package, repo, output):
    require_fresh_output(output, package)
    train, evaluation, _ = load_data(package)
    base = package / 'outputs'
    guard = ExpandedCorpusGuard.load(base / 'experiment_3a/comment_partition_manifest_v2.csv')
    comments_path = base / 'experiment_3a/expanded_comments.csv'
    videos_path = base / 'experiment_3a/expanded_videos.csv'
    corpus = pd.read_csv(comments_path, dtype=str, keep_default_na=False)
    videos = pd.read_csv(videos_path, dtype=str, keep_default_na=False).drop_duplicates('video_id', keep='last').set_index('video_id')
    bv, bi, bt = blocked_boundaries(package, train, evaluation)
    # Preserve all legacy domain reference labels and the 4D human-review queue.
    legacy = pd.read_csv(base / 'experiment_3c/annotation_batch1_504.csv', dtype=str, keep_default_na=False)
    bv |= set(legacy.video_id)
    human_queue_path = base / 'experiment_4d_language_domain/v1/news_blind_review_100.csv'
    human_queue = pd.read_csv(human_queue_path, dtype=str, keep_default_na=False)
    bv |= set(human_queue.video_id)
    bi |= set(human_queue.comment_id)
    bt |= {text_key(t) for t in human_queue.raw_comment_text}
    old_text = pd.read_csv(base / 'experiment_3c/annotation_batch1.csv', dtype=str, keep_default_na=False)
    bt |= {text_key(t) for t in old_text.comment_text}
    manifest_ids = set(guard.manifest.loc[guard.manifest.dataset_role.isin(TRAINING_ROLES), 'comment_id'])
    source = corpus.loc[corpus.comment_id.isin(manifest_ids) & corpus.channel_name.isin(CHANNELS)].copy()
    source['comment_text'] = source.raw_comment_text
    source['text_key'] = source.comment_text.map(text_key)
    source = source.loc[~source.video_id.isin(bv) & ~source.comment_id.isin(bi) &
                        ~source.text_key.isin(bt) & source.comment_text.map(normalized).ne('')].copy()
    guard.validate_training_frame(source[['comment_id']])
    source['video_title'] = source.video_id.map(videos.title).fillna('')
    source['video_description'] = source.video_id.map(videos.description).fillna('')
    parent_texts = corpus.set_index('comment_id').raw_comment_text.to_dict()
    source['parent_comment_text'] = source.parent_comment_id.map(parent_texts).fillna('')
    available = source.groupby('channel_name').size().to_dict()
    # Exact per-channel target is attempted, never silently substituted.
    selected = []
    selected_texts = set(bt)
    for channel in CHANNELS:
        if channel == 'TV Derana':
            part = sample_arm(source.loc[source.channel_name.eq(channel)], CHANNEL_QUOTAS[channel], channel + '-random', excluded_texts=selected_texts)
            part['selection_arm'] = 'random_rank_with_video_cap_and_text_deduplication'
        else:
            part = sample_domain(source.loc[source.channel_name.eq(channel)], CHANNEL_QUOTAS[channel], channel, selected_texts)
        selected.append(part)
        selected_texts |= set(part.text_key)
    entertainment = pd.concat(selected, ignore_index=True)
    news, news_meta, news_paths = read_news(repo)
    news['text_key'] = news.comment_text.map(text_key)
    eligible_news = news.loc[~news.video_id.isin(bv) & ~news.comment_id.isin(bi) &
                             ~news.text_key.isin(selected_texts) & news.comment_text.map(normalized).ne('')].copy()
    news_sample = sample_domain(eligible_news, 1000, 'news', selected_texts)
    entertainment['domain'] = 'entertainment'
    news_sample['domain'] = 'news'
    joined = pd.concat([entertainment, news_sample], ignore_index=True)
    joined['ai_row_id'] = [f'AI4E-{i:04d}' for i in range(1, len(joined) + 1)]
    joined['script_group_automatic'] = joined.comment_text.map(script_group)
    joined['experimental_role'] = 'ai_training_only_not_human_verified'
    if joined.comment_id.duplicated().any() or joined.text_key.duplicated().any():
        raise ValueError('Training duplication')
    if set(joined.video_id) & bv or set(joined.text_key) & bt:
        raise ValueError('Protected-boundary overlap')
    paths = [comments_path, videos_path, human_queue_path, package / 'baseline.py',
             base / 'experiment_3a/comment_partition_manifest_v2.csv', *news_paths,
             base / 'experiment_3c/annotation_batch1_504.csv', base / 'experiment_3c/annotation_batch1.csv',
             *sorted((base / 'experiment_4b/evaluation_freeze_v2').glob('*.json')),
             base / 'experiment_4c_local_intents/v1/tfidf_logreg.joblib',
             base / 'experiment_4c_local_intents/v1/e5_logreg.joblib']
    hashes = {str(p.relative_to(repo)): digest(p) for p in paths}
    # Batch by complete text/context length; no truncation or short-text filtering.
    batches = []
    current = []
    size = 0
    for row in joined.to_dict('records'):
        entry = {k: row.get(k, '') for k in ('ai_row_id', 'channel_name', 'video_title', 'parent_comment_text', 'comment_text')}
        length = len(json.dumps(entry, ensure_ascii=False))
        if current and (size + length > 14000 or len(current) >= 100):
            batches.append(current)
            current, size = [], 0
        current.append(entry)
        size += length
    if current:
        batches.append(current)
    output.mkdir(parents=True)
    joined[['ai_row_id', 'comment_id', 'video_id', 'channel_name', 'domain', 'selection_arm',
            'text_key', 'script_group_automatic', 'experimental_role']].to_csv(output / 'training_manifest_PRIVATE.csv', index=False)
    joined[['ai_row_id', 'comment_id', 'video_id', 'domain', 'channel_name', 'video_title',
            'parent_comment_text', 'comment_text', 'text_key']].to_json(output / 'training_inputs.json', orient='records', force_ascii=False, indent=2)
    for i, batch in enumerate(batches, 1):
        write_json(output / f'annotation_input_{i:02d}.json', batch)
    write_json(output / 'preparation_lock.json', {
        'seed': SEED, 'training_rows': len(joined), 'entertainment_rows': len(entertainment),
        'news_rows': len(news_sample), 'annotation_batches': len(batches),
        'channel_counts': joined.channel_name.value_counts().to_dict(),
        'selection_arm_counts': joined.groupby('domain').selection_arm.value_counts().to_dict().__str__(),
        'available_entertainment': available, 'eligible_news_rows': len(eligible_news),
        'training_videos': joined.groupby('domain').video_id.nunique().to_dict(),
        'selection': 'Entertainment: 120 each Dream Star/FM/60 Plus/Little Star, target half random-ranked and half rule-enriched, plus 20 random-ranked TV rows (only 22 eligible). News: target 500 random-ranked + 500 rule-enriched. Candidate shortages explicitly filled with separately tracked random rows. Duplicate text removed; cap 8/video/arm; not prevalence evidence.',
        'source_sha256': hashes, 'input_sha256': digest(output / 'training_inputs.json'),
        'label_provenance': 'Codex assistant semantic annotations, AI-only, no human verification',
        'new_news_manifest_extension': 'Training-only experimental IDs with explicit source hashes and blocked-video checks; frozen corpus manifest unchanged.',
        'news_metadata': news_meta,
    })
    print(json.dumps({'rows': len(joined), 'batches': len(batches), 'channels': joined.channel_name.value_counts().to_dict()}, indent=2))


def validate(output, repo):
    lock = json.loads((output / 'preparation_lock.json').read_text())
    if any(digest(repo / p) != value for p, value in lock['source_sha256'].items()):
        raise ValueError('Original source fingerprint changed')
    if digest(output / 'training_inputs.json') != lock['input_sha256']:
        raise ValueError('Prepared inputs changed')
    inputs = pd.read_json(output / 'training_inputs.json', dtype=False)
    expected = inputs.set_index('ai_row_id').to_dict('index')
    records = []
    for i in range(1, lock['annotation_batches'] + 1):
        rows = json.loads((output / f'annotation_input_{i:02d}.json').read_text())
        annotations = json.loads((output / f'ai_labels_{i:02d}.json').read_text())
        if [x['ai_row_id'] for x in rows] != [x['ai_row_id'] for x in annotations]:
            raise ValueError('AI batch ID/order/count mismatch')
        for row in rows:
            original = expected[row['ai_row_id']]
            if any(row[k] != original[k] for k in ('channel_name', 'comment_text', 'video_title', 'parent_comment_text')):
                raise ValueError('Displayed annotation context differs from locked training input')
        for row in annotations:
            if (row['ai_primary_signal'] not in LABELS or row.get('label_source') != 'CODEX_AI_ONLY_UNREVIEWED'
                    or row.get('human_verified') is not False):
                raise ValueError('Invalid AI label or misleading provenance')
        records.extend(annotations)
    labels = pd.DataFrame(records)
    if len(labels) != 1500 or labels.ai_row_id.duplicated().any():
        raise ValueError('Expected 1,500 unique AI labels')
    joined = inputs.merge(labels, on='ai_row_id', validate='one_to_one')
    if joined.domain.value_counts().to_dict() != {'news': 1000, 'entertainment': 500}:
        raise ValueError('Unexpected domain counts')
    manifest = pd.read_csv(output / 'training_manifest_PRIVATE.csv', dtype=str, keep_default_na=False)
    cols = ['ai_row_id', 'comment_id', 'video_id', 'channel_name', 'domain', 'text_key']
    if manifest[cols].to_dict('records') != inputs[cols].to_dict('records'):
        raise ValueError('Experimental manifest differs from locked inputs')
    if not manifest.experimental_role.eq('ai_training_only_not_human_verified').all():
        raise ValueError('AI training manifest contains inappropriate roles')
    if joined.comment_id.duplicated().any() or joined.text_key.duplicated().any():
        raise ValueError('Duplicate training IDs/text')
    print(json.dumps({'AI_ONLY_rows': len(joined), 'labels': joined.groupby('domain').ai_primary_signal.value_counts().to_dict().__str__(), 'human_verification': False}, indent=2))
    return joined, lock


def train_models(package, repo, output):
    joined, lock = validate(output, repo)
    results_dir = output / 'model_comparison'
    if results_dir.exists():
        raise ValueError('Model outputs exist; refusing overwrite')
    human, entertainment_eval, _ = load_data(package)
    old = package / 'outputs/experiment_4d_language_domain/v1/legacy_domain_predictions.csv'
    legacy = pd.read_csv(old, dtype=str, keep_default_na=False)
    batch = package / 'outputs/experiment_3c'
    raw = pd.read_csv(batch / 'annotation_batch1.csv', dtype=str, keep_default_na=False)
    legacy = legacy.merge(raw[['review_id', 'comment_text']], on='review_id', validate='one_to_one')
    joined['model_text'] = joined.comment_text.map(normalized)
    joined['primary_signal'] = joined.ai_primary_signal
    evaluations = {'entertainment_human_reviewed_200': entertainment_eval}
    for channel, rows in legacy.groupby('channel_name'):
        rows = rows.copy()
        rows['model_text'] = rows.comment_text.map(normalized)
        evaluations[channel] = rows
    for frame in evaluations.values():
        if set(joined.video_id) & set(frame.video_id) or set(joined.text_key) & {text_key(t) for t in frame.model_text}:
            raise ValueError('AI training/reference leakage')
    ent = joined.loc[joined.domain.eq('entertainment')].copy()
    news = joined.loc[joined.domain.eq('news')].copy()
    conditions = {
        'human_291': human,
        'ai_entertainment_500': ent,
        'human_plus_ai_entertainment': pd.concat([human, ent], ignore_index=True),
        'ai_news_1000': news,
        'ai_both_1500': joined,
        'human_plus_ai_both': pd.concat([human, joined], ignore_index=True),
    }
    results_dir.mkdir()
    write_json(results_dir / 'pre_evaluation_protocol_lock.json', {
        'conditions': {c: len(f) for c, f in conditions.items()},
        'fixed_C': {'tfidf_logreg': 0.5, 'e5_logreg': 1.0},
        'label_sha256': {p.name: digest(p) for p in sorted(output.glob('ai_labels_*.json'))},
        'purpose': 'AI-label augmentation diagnostics on already-inspected human references; not a fresh final test',
        'human_label_priority': 'Original human labels are immutable; synthetic rows cannot overwrite them.',
        'selection': 'All predefined conditions reported; no test-based threshold or taxonomy selection.',
    })
    # Embed each unique input once using the pinned local model, with no downloads.
    all_rows = pd.concat([human, joined, *evaluations.values()], ignore_index=True)
    texts = list(dict.fromkeys(all_rows.model_text.tolist()))
    embeddings = embed_local(texts)
    lookup = {text: i for i, text in enumerate(texts)}
    def vectors(frame):
        return embeddings[[lookup[t] for t in frame.model_text]]
    results = {}
    prediction_rows = []
    for condition, frame in conditions.items():
        if frame.primary_signal.nunique() < 2:
            raise ValueError('Single-class training condition')
        results[condition] = {}
        for family in ('tfidf_logreg', 'e5_logreg'):
            model = make_tfidf(0.5) if family == 'tfidf_logreg' else make_e5_classifier(1.0)
            x = frame.model_text.tolist() if family == 'tfidf_logreg' else vectors(frame)
            model.fit(x, frame.primary_signal)
            results[condition][family] = {}
            for evaluation_name, reference in evaluations.items():
                features = reference.model_text.tolist() if family == 'tfidf_logreg' else vectors(reference)
                predictions = model.predict(features)
                results[condition][family][evaluation_name] = metrics(reference.primary_signal.to_numpy(), predictions)
                for rid, truth, prediction in zip(reference.review_id, reference.primary_signal, predictions):
                    prediction_rows.append(dict(condition=condition, family=family, reference=evaluation_name,
                                                review_id=rid, human_reference_intent=truth, predicted_intent=prediction))
            joblib.dump(model, results_dir / f'{condition}_{family}.joblib')
        print('Completed fixed condition: ' + condition, flush=True)
    write_json(results_dir / 'results.json', results)
    pd.DataFrame(prediction_rows).to_csv(results_dir / 'predictions_PRIVATE.csv', index=False)
    summary = []
    for condition, families in results.items():
        for family, references in families.items():
            for reference, m in references.items():
                summary.append(dict(condition=condition, family=family, reference=reference,
                                    accuracy=m['accuracy'], macro_f1_fixed_eight=m['macro_f1_fixed_eight'],
                                    macro_f1_gold_supported=m['macro_f1_gold_supported']))
    pd.DataFrame(summary).to_csv(results_dir / 'metrics_summary.csv', index=False)
    if any(digest(repo / p) != value for p, value in lock['source_sha256'].items()):
        raise ValueError('Source changed during training')
    write_json(results_dir / 'completion.json', {'status': 'EXPLORATORY_AI_LABELLED_COMPLETE',
        'human_annotations_changed': False, 'source_hashes_unchanged': True, 'network_requests': 0,
        'encoder_fine_tuning': False, 'note': 'Synthetic labels imitate one AI annotator; human validation remains necessary.'})
    print(pd.DataFrame(summary).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'show', 'validate', 'train'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--batch', type=int)
    args = parser.parse_args()
    package = Path(__file__).resolve().parent
    repo = package.parents[2]
    if args.phase == 'prepare':
        prepare(package, repo, args.out)
    elif args.phase == 'show':
        print((args.out / f'annotation_input_{args.batch:02d}.json').read_text())
    elif args.phase == 'validate':
        validate(args.out, repo)
    else:
        train_models(package, repo, args.out)


if __name__ == '__main__':
    main()
