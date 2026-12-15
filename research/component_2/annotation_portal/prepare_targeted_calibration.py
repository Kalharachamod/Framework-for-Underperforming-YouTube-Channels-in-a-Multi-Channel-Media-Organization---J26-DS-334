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
OUT = BASE / 'calibration_20261213_targeted_v1'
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
    for extra in ['experiment_4c_local_intents/v1/evaluation_predictions.csv','experiment_4e_ai_training/v1/analysis/human_verification_60_BLIND.csv']:
        extra_path=BASE/extra
        before[str(extra_path.relative_to(ROOT))]=sha(extra_path)
        protected_videos.update(r['video_id'] for r in read(extra_path))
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
    import re
    previous = json.loads((BASE/'calibration_20261211_v1/batch.json').read_text())
    prior_vids={r['video_id'] for r in previous}
    prior_texts={norm(r['raw_comment_text']) for r in previous}
    allowed={'Ada Derana','FM Derana','TV Derana','Dream Star','Derana Little Star','Derana 60 Plus'}
    eligible=[r for r in eligible if r['channel_name'] in allowed and r['video_id'] not in prior_vids and norm(r['raw_comment_text']) not in prior_texts and len(r['raw_comment_text'])<1400]
    patterns={
      'content':r'(?i)(upload|full.?video|full.?episode|next.?season|another.?season|season.?\d|episode|වීඩියෝ|එපිසෝඩ්|සීසන්|වැඩසටහන|video|sinduwa).{0,60}(danna|denna|දාන්න|දෙන්න|ඕන|one|please)|(?i:please).{0,60}(upload|video|season)',
      'change':r'(?i)(subtitles|subtitle|සබ්ටයිටල්|editing|edit|music|මියුසික්|සංගීත|background|sound|ශබ්ද|හඬ|විනාඩි).{0,65}(එපා|අඩු|කරන්න|epa|adu|karanna|danna|දාන්න)',
      'quality':r'(?i)(sound|audio|ශබ්ද|හඬ|voice|වොයිස්|music|editing|edit|judges|විනිශ්චය|pitch|suraya|සුර|තාල).{0,55}(වැඩි|අඩු|මදි|පැහැදිලි|madi|adu|වැරදි|wadi|අපැහැදිලි|clear|නෑ|නැහැ|awul|අවුල්)',
      'promotion':r'(?i)(subscribe|sub.?for.?sub|my.?channel|මගේ.?චැනල්|මගේ.?channel|mage.?channel|whatsapp|telegram|investment|earn|crypto|https?://|www\.)',
    }
    newsroot=ROOT/'data/raw/component_2/ada_derana_20261119'
    newrows=[json.loads(l) for l in (newsroot/'comments.jsonl').read_text().splitlines() if l.strip()]
    newvids={r['video_id']:r for r in [json.loads(l) for l in (newsroot/'videos.jsonl').read_text().splitlines() if l.strip()]}
    videos.update(newvids)
    ids={r['comment_id'] for r in eligible}
    for r in newrows:
      if r['comment_id'] in ids or r['video_id'] in protected_videos|prior_vids or norm(r['text']) in blocked_texts|prior_texts or len(r['text'])>1400:continue
      row=dict(r,raw_comment_text=r['text'],parent_comment_id=r.get('parent_id') or '')
      eligible.append(row)
    newsbyid={r['comment_id']:r for r in newrows}
    ids_by_group = json.loads((BASE / 'targeted_ids_PRIVATE.json').read_text())
    criteria = [
        ('content_item_candidate', 'Full-episode wording; explicit item versus format preference.'),
        ('topic_coverage_candidate', 'Specific proposed video topic.'),
        ('location_vs_upload_boundary', 'Existing full-video link request versus producing/uploading content.'),
        ('outside_channel_target_boundary', 'Video-related imperative naming another creator; distinguish request target.'),
        ('schedule_change_candidate', 'Continuation and daily frequency preference.'),
        ('duration_coverage_change_candidate', 'Longer programme and all performances versus SMS fairness.'),
        ('change_quality_item_boundary', 'Old programme/presenter preference mixed with hostile quality feedback.'),
        ('news_media_discussion_boundary', 'Question about releasing a letter; media criticism versus discussion/information.'),
        ('specific_performance_feedback_candidate', 'Pitch criticism mixed with comparison and emoji.'),
        ('specific_voice_feedback_candidate', 'Praise mixed with voice-control criticism; parent available.'),
        ('specific_quality_vs_praise_boundary', 'Presenter voice clarity versus generic praise.'),
        ('imperative_vs_content_request_boundary', 'Learn-about-technology advice with unclear addressee.'),
        ('promotional_topic_mismatch_candidate', 'Crypto promotion-like wording on music; no authenticity claim.'),
        ('bare_channel_url_boundary', 'Bare channel URL with uncertain purpose.'),
        ('contextual_link_boundary', 'URL reply to missing-song request; destination unverified.'),
        ('keyword_false_positive_boundary', 'Investment keyword in music praise; retrieval is not a label.'),
    ]
    choices = [(ids_by_group[g],g,r) for g,r in criteria]
    selected_by_id={r['comment_id']:r for r in eligible}
    assert all(cid in selected_by_id for cid,_,_ in choices),'A curated candidate is no longer eligible'
    assert len({cid for cid,_,_ in choices})==16
    for path in [newsroot/'comments.jsonl',newsroot/'videos.jsonl',BASE/'calibration_20261211_v1/batch.json']:
      before[str(path.relative_to(ROOT))]=sha(path)
    rng=random.Random(20261213);rng.shuffle(choices)
    context_lookup={r['comment_id']:r['raw_comment_text'] for r in rows}
    context_lookup.update({r['comment_id']:r['text'] for r in newrows})
    batch=[];key=[];seen_texts=set()
    for i,(cid,group,reason) in enumerate(choices,1):
      r=selected_by_id[cid];v=videos[r['video_id']];text=r['raw_comment_text'];normalized=norm(text)
      assert normalized not in seen_texts|blocked_texts|prior_texts
      assert r['video_id'] not in protected_videos|prior_vids
      seen_texts.add(normalized)
      parent_id=r.get('parent_comment_id') or ''
      parent=context_lookup.get(parent_id,'')
      domain='news' if r['channel_name']=='Ada Derana' else 'entertainment'
      batch.append(dict(review_id=f'CAL2-{i:03d}',comment_id=cid,video_id=r['video_id'],channel_name=r['channel_name'],domain=domain,domain_basis='Video title desk-checked as news/interview or music/programme entertainment.',video_title=v['title'],video_description=v.get('description',''),raw_comment_text=text,raw_comment_text_sha256=hashlib.sha256(text.encode()).hexdigest(),is_reply=str(r['is_reply']).lower()=='true',parent_comment_text=parent,parent_context_status='available' if parent else ('not_in_local_snapshot' if parent_id else 'not_a_reply'),dataset_role='calibration_only_20261213_targeted',source_role=roles.get(cid,'existing_news_collection_reserved_for_calibration'),comment_published_at=r.get('published_at',''),video_published_at=v.get('published_at','')))
      key.append(dict(review_id=f'CAL2-{i:03d}',comment_id=cid,candidate_retrieval_group=group,assistant_curation_reason=reason,not_a_gold_label=True))
    assert len({r['video_id'] for r in batch})==16
    assert all(sha(ROOT/p)==h for p,h in before.items()),'Source changed'
    OUT.mkdir()
    def save(name,data):
      (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    save('batch.json',batch);save('selection_key_PRIVATE.json',key)
    manifest=dict(status='PREPARED_NOT_ANNOTATED',rows=16,unique_videos=16,seed=20261213,batch_id='calibration_20261213_targeted_v1',round_id='calibration_targeted_round_1',dataset_role='calibration_only_20261213_targeted',guide_version='calibration-draft-20261213-v2',selection='Regex retrieval followed by assistant desk curation for boundary coverage; listed comment IDs; fixed-seed shuffle ONLY. Not random sampling or class balance.',domains=dict(collections.Counter(r['domain'] for r in batch)),channels=dict(collections.Counter(r['channel_name'] for r in batch)),source_sha256=before,batch_sha256=sha(OUT/'batch.json'),source_files_unchanged=True,existing_first_batch_unchanged=True,selection_key_hidden_from_annotator=True,no_prefilled_human_labels=True,purpose='Guideline calibration only; not evaluation, prevalence or independent agreement.',future_exclusion='Reserve selected comment AND video IDs from future final evaluation.',exclusions=['Non-development partition roles','Legacy 504 and reviewed 60 videos','Frozen 200 reference and prompt-development context','Existing news review queue videos','First calibration videos and normalized text','Exact normalized frozen training/reference text'],exposure='Existing corpus and assistant-curated samples; may have prior automated processing. No labels supplied. Not globally unseen.',limitations=['Derana network only.','4 news and 12 entertainment deliberately selected; not representative.','No guarantee of final class counts or confirmed spam.','URLs not opened; destination and author behaviour not verified.','No independent second annotator or reliability estimate.'])
    save('manifest.json',manifest)
    (OUT/'README.txt').write_text('''Targeted calibration — 13 December 2026

16 real existing comments from 16 videos: 4 news, 12 entertainment.
Sources: existing expanded corpus and local Ada Derana collection.
No new API calls, training or previous label edits.

The assistant retrieved phrases and deliberately selected boundary cases,
then shuffled with seed 20261213. This is NOT a random sample. The private
selection key explains every inclusion and must not be shown in the UI.
Retrieval groups are not gold labels or guaranteed class counts.

The original 24-comment batch and human decisions remain intact.
Use this for guideline development, never prevalence or final test scores.
Keep these comments AND videos out of future independent final evaluation.
The guide is still a draft; corrections remain separately versioned.

Read title/parent context and choose intent, actionability and spam separately.
For YES, describe the requested action. Flag hard cases; use UNCLEAR when
evidence is insufficient. A URL or keyword alone does not establish spam.
All initial answers are blank; only human decisions become responses.
''')
    print(json.dumps({k:manifest[k] for k in ['status','rows','unique_videos','channels','domains','source_files_unchanged']},indent=2))
    print(OUT)

if __name__ == '__main__':main()
