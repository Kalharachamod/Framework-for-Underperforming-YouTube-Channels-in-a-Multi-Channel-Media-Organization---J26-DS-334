"""Prepare a reproducible, label-hidden calibration batch from local development data."""
import collections
import csv
import hashlib
import json
import random
import sys
import unicodedata
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
BASE = ROOT / 'research/component_2/feasibility_experiment/outputs'
OUT = BASE / 'calibration_20261211_v1'
SEED = 20261211

def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    if OUT.exists():
        raise RuntimeError('Batch already exists; refusing to overwrite comments or responses.')
    source = BASE / 'experiment_3a/expanded_comments.csv'
    video_source = BASE / 'experiment_3a/expanded_videos.csv'
    role_source = BASE / 'experiment_3a/comment_partition_manifest_v2.csv'
    legacy = BASE / 'experiment_3c/annotation_batch1_504.csv'
    news = BASE / 'experiment_4d_language_domain/v1/news_blind_review_100.csv'
    bundle = BASE / 'experiment_4g_xlmr_feasibility/colab_v1/bundle'
    inputs = [source, video_source, role_source, legacy, news,
              bundle / 'training.json', bundle / 'references.json']
    before = {str(p.relative_to(ROOT)): sha(p) for p in inputs}
    rows = read(source)
    roles = {r['comment_id']: r['dataset_role'] for r in read(role_source)}
    videos = {r['video_id']: r for r in read(video_source)}
    protected_videos = {r['video_id'] for r in rows
                        if roles.get(r['comment_id']) not in {'development_pool', 'expanded_development_pool'}}
    blocked_texts = set()
    for path in [legacy, news]:
        for r in read(path):
            protected_videos.add(r['video_id'])
            blocked_texts.add(norm(r.get('raw_comment_text', r.get('cleaned_text', ''))))
    training = json.loads((bundle / 'training.json').read_text())
    references = json.loads((bundle / 'references.json').read_text())
    for r in training + [r for group in references.values() for r in group]:
        blocked_texts.add(norm(r['text']))
    # Map frozen model-visible texts back to all matching source videos.
    protected_videos.update(r['video_id'] for r in rows if norm(r['raw_comment_text']) in blocked_texts)
    # Prompt-development and frozen reference titles/texts also remain excluded.
    freeze = BASE / 'experiment_4b/evaluation_freeze_v2'
    for name in ['evaluation_inputs_200.json', 'development_inputs_40.json']:
        path = freeze / name
        if not path.exists():
            if name.startswith('development'):
                # Require the real prompt source rather than silently omit it.
                alternatives = list(freeze.glob('*development*input*.json'))
                if len(alternatives) != 1:
                    raise RuntimeError('Locate the frozen prompt-development inputs before sampling.')
                path = alternatives[0]
            else:
                raise FileNotFoundError(path)
        before[str(path.relative_to(ROOT))] = sha(path)
        context = json.loads(path.read_text())
        titles = {r.get('video_title', '') for r in context} - {''}
        blocked_texts.update(norm(r.get('comment', '')) for r in context)
        protected_videos.update(v for v, r in videos.items() if r.get('title') in titles)
    eligible = [r for r in rows
                if roles.get(r['comment_id']) in {'development_pool', 'expanded_development_pool'}
                and r['video_id'] not in protected_videos
                and norm(r['raw_comment_text']) not in blocked_texts
                and r['raw_comment_text'].strip() and r['video_id'] in videos]
    rng = random.Random(SEED)
    selected, seen_texts, video_counts = [], set(), collections.Counter()
    counts = {'Ada Derana': 12, 'Dream Star': 4, 'FM Derana': 4, 'TV Derana': 4}
    pools = {}
    for channel, target in counts.items():
        pool = sorted([r for r in eligible if r['channel_name'] == channel], key=lambda r: r['comment_id'])
        pools[channel] = len(pool)
        rng.shuffle(pool)
        accepted = 0
        for r in pool:
            key = norm(r['raw_comment_text'])
            if key in seen_texts or video_counts[r['video_id']] >= 2:
                continue
            selected.append(r)
            seen_texts.add(key)
            video_counts[r['video_id']] += 1
            accepted += 1
            if accepted == target:
                break
        assert accepted == target, (channel, accepted, target)
    rng.shuffle(selected)
    by_id = {r['comment_id']: r for r in rows}
    batch = []
    for i, r in enumerate(selected, 1):
        v = videos[r['video_id']]
        parent = by_id.get(r['parent_comment_id'])
        batch.append(dict(review_id=f'CAL26-{i:03d}', comment_id=r['comment_id'],
            video_id=r['video_id'], channel_name=r['channel_name'],
            domain='news' if r['channel_name'] == 'Ada Derana' else 'entertainment',
            video_title=v['title'], video_description=v.get('description', ''),
            raw_comment_text=r['raw_comment_text'],
            raw_comment_text_sha256=hashlib.sha256(r['raw_comment_text'].encode()).hexdigest(),
            is_reply=str(r['is_reply']).lower() == 'true',
            parent_comment_text=parent['raw_comment_text'] if parent else '',
            parent_context_status='available' if parent else ('not_in_local_snapshot' if r['parent_comment_id'] else 'not_a_reply'),
            dataset_role='calibration_only_20261211', source_role=roles[r['comment_id']]))
    assert len(batch) == len({r['comment_id'] for r in batch}) == len(seen_texts) == 24
    assert not {r['video_id'] for r in batch} & protected_videos
    assert all(sha(ROOT / p) == h for p, h in before.items())
    OUT.mkdir()
    (OUT / 'batch.json').write_text(json.dumps(batch, ensure_ascii=False, indent=2) + '\n')
    manifest = dict(status='PREPARED_NOT_ANNOTATED', seed=SEED, rows=24,
        domains={'news': 12, 'entertainment': 12}, channels=counts,
        eligible_pool_sizes=pools, unique_videos=len(video_counts),
        guide_version='calibration-draft-20261211-v1',
        selection='Channel quotas; seeded random order; unique normalized texts; at most two comments per video. No intent labels or model scores used.',
        purpose='Guideline calibration only; not prevalence estimation, training or independent final evaluation.',
        exposure='Existing local corpus; prior automated processing may exist. No prior labels or predictions supplied to annotator. Not claimed globally unseen.',
        future_exclusion='Reserve selected comment IDs AND video IDs from any new final evaluation frame.',
        limitations=['Derana channels only in this first batch; not a multi-organization sample.',
                     'Random calibration does not guarantee all eight labels or language groups.',
                     'No independent second annotator or agreement result yet.'],
        source_sha256=before, batch_sha256=sha(OUT / 'batch.json'), source_files_unchanged=True)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k: manifest[k] for k in ['status', 'rows', 'domains', 'channels', 'unique_videos', 'source_files_unchanged']}, indent=2))
    print(OUT)

if __name__ == '__main__':
    main()
