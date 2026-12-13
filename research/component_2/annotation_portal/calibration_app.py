"""Local eight-signal calibration UI; independent of the legacy production portal."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BATCH = ROOT / 'research/component_2/feasibility_experiment/outputs/calibration_20261211_v1/batch.json'
GUIDE_VERSION = 'calibration-draft-20261211-v1'
TARGETED_BATCH = DEFAULT_BATCH.parent.parent / 'calibration_20261213_targeted_v1/batch.json'
LABELS = {
    'EXPLICIT_CONTENT_REQUEST': 'Direct request to produce, upload or cover a specific content item/topic. / නිශ්චිත content එකක් ඉල්ලීම.',
    'CONTENT_CHANGE_PREFERENCE': 'Wants a change to format, presentation, schedule or programme operation. / වැඩසටහන හෝ ඉදිරිපත් කිරීම වෙනස් කිරීමට යෝජනාවක්.',
    'INFORMATION_NEED': 'A genuine question seeking facts, details or clarification. / තොරතුරක් හෝ පැහැදිලි කිරීමක් ඉල්ලන ප්‍රශ්නයක්.',
    'CONTENT_QUALITY_FEEDBACK': 'Specific assessment of performance, production or presentation quality. / ගායනය, ශබ්දය, editing වැනි නිශ්චිත ගුණාත්මක feedback.',
    'TOPICAL_INTEREST_OR_DISCUSSION': 'An opinion, argument, factual contribution or discussion about the subject. / අදාළ මාතෘකාව ගැන අදහසක් හෝ සාකච්ඡාවක්.',
    'ORDINARY_REACTION': 'General praise, encouragement, emotion, thanks, banter or emoji without specific feedback. / සාමාන්‍ය ප්‍රතිචාරයක්.',
    'SPAM_OR_IRRELEVANT': 'Spam, promotion or material unrelated to the video/conversation. / spam හෝ අදාළ නැති comment.',
    'UNCLEAR': 'Cannot determine the primary signal confidently from available evidence. / තිබෙන context එකෙන් intent පැහැදිලි නැහැ.',
}
ANSWERS = ('YES', 'NO', 'UNCLEAR')
SPAM = ('SPAM', 'NOT_SPAM', 'UNCLEAR')
BLANK = '— Select / තෝරන්න —'

def load_batch(path: Path):
    raw = path.read_bytes()
    manifest = json.loads(path.with_name('manifest.json').read_text())
    if hashlib.sha256(raw).hexdigest() != manifest['batch_sha256']:
        raise ValueError('Batch fingerprint differs from its manifest. Stop and review the source.')
    rows = json.loads(raw)
    if len(rows) != manifest['rows'] or len({r['review_id'] for r in rows}) != len(rows):
        raise ValueError('Batch count or review IDs are inconsistent.')
    for row in rows:
        if row['dataset_role'] != manifest.get('dataset_role', 'calibration_only_20261211') or not row['dataset_role'].startswith('calibration_only_'):
            raise ValueError('This app accepts the calibration batch only.')
        if hashlib.sha256(row['raw_comment_text'].encode()).hexdigest() != row['raw_comment_text_sha256']:
            raise ValueError('Comment fingerprint differs from manifest.')
    return rows, manifest

def connect(path: Path):
    db = sqlite3.connect(path)
    db.execute('''CREATE TABLE IF NOT EXISTS calibration_events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_hash TEXT NOT NULL, annotator TEXT NOT NULL, round_id TEXT NOT NULL,
        review_id TEXT NOT NULL, saved_at_utc TEXT NOT NULL, payload TEXT NOT NULL)''')
    db.commit()
    return db

def responses(db, batch_hash, annotator, round_id):
    saved = {}
    for review_id, payload in db.execute('''SELECT review_id, payload FROM calibration_events
        WHERE batch_hash=? AND annotator=? AND round_id=? ORDER BY event_id''',
        (batch_hash, annotator, round_id)):
        saved[review_id] = json.loads(payload)
    return saved

def validate(payload, comment):
    if payload['primary_signal'] not in LABELS:
        raise ValueError('Choose one primary signal, or save a draft to review later.')
    if payload['actionability'] not in ANSWERS or payload['spam_status'] not in SPAM:
        missing = []
        if payload['actionability'] not in ANSWERS:
            missing.append('2. Actionable content/programme demand')
        if payload['spam_status'] not in SPAM:
            missing.append('3. Spam status')
        raise ValueError('Please choose: ' + '; '.join(missing))
    evidence = payload.get('evidence_span', '').strip()
    if evidence and evidence not in comment:
        raise ValueError('Evidence must be an exact passage copied from the displayed comment.')
    if payload['actionability'] == 'YES' and not payload.get('requested_action', '').strip():
        raise ValueError('For YES, briefly describe what the channel/programme is being asked to do.')
    if payload['spam_status'] == 'SPAM' and (payload['primary_signal'] != 'SPAM_OR_IRRELEVANT' or payload['actionability'] != 'NO') and not payload.get('notes', '').strip():
        raise ValueError('Add a note explaining this unusual spam/intent/actionability combination.')

def append_response(db, batch_hash, annotator, round_id, review_id, payload):
    if not annotator.strip() or not round_id.strip():
        raise ValueError('Annotator and round must be specified.')
    timestamp = datetime.now(timezone.utc).isoformat()
    record = dict(payload, guide_version=payload.get('guide_version', GUIDE_VERSION), saved_at_utc=timestamp,
                  provenance='HUMAN_ENTERED_NO_MODEL_SUGGESTIONS_DISPLAYED')
    # Append revisions rather than overwriting a past human decision.
    with db:
        db.execute('''INSERT INTO calibration_events
            (batch_hash,annotator,round_id,review_id,saved_at_utc,payload) VALUES (?,?,?,?,?,?)''',
            (batch_hash, annotator, round_id, review_id, timestamp, json.dumps(record, ensure_ascii=False)))

def submit_decision(db_path, batch_hash, annotator, round_id, row, index, total, mode):
    import streamlit as st
    state = st.session_state
    rid = row['review_id']
    get = lambda name, default='': state.get(f'{rid}_{name}', default)
    payload = dict(guide_version=state.get('calibration_guide_version', GUIDE_VERSION), primary_signal=get('primary_signal'), actionability=get('actionability'),
        spam_status=get('spam_status'), requested_action=get('requested_action'),
        secondary_signals=get('secondary', []), evidence_span=get('evidence'),
        notes=get('notes'), context_needed=get('context', False),
        review_later=get('flag', False), status='draft')
    for field in ['primary_signal', 'actionability', 'spam_status']:
        if payload[field] == BLANK:
            payload[field] = ''
    db = None
    try:
        db = connect(db_path)
        own = responses(db, batch_hash, annotator, round_id).get(rid, {})
        if mode == 'submit':
            try:
                validate(payload, row['raw_comment_text'])
            except ValueError as exc:
                append_response(db, batch_hash, annotator, round_id, rid, payload)
                state.calibration_error = 'Draft saved / Draft එක save වුණා. To complete: ' + str(exc)
                return
            payload['status'] = 'reviewed'
        elif own.get('status') == 'reviewed' and all(payload[k] == own.get(k) for k in payload if k != 'status'):
            payload['status'] = 'reviewed'
        append_response(db, batch_hash, annotator, round_id, rid, payload)
    except (ValueError, sqlite3.Error) as exc:
        state.calibration_error = str(exc)
    else:
        state.calibration_index = index if mode == 'draft' else (max(0, index-1) if mode == 'previous' else min(total-1, index+1))
        state.calibration_notice = f"Saved {rid} locally · {payload['status']} / Save වුණා."
    finally:
        if db is not None:
            db.close()


def main():
    import streamlit as st
    st.set_page_config(page_title='C2 · Comment calibration', page_icon='✍️', layout='centered')
    st.title('Comment calibration / අදහස් ලේබල් කිරීම')
    batch_key = st.query_params.get('batch', 'first')
    paths = {'first': DEFAULT_BATCH, 'targeted': TARGETED_BATCH}
    if batch_key not in paths:
        st.error('Unknown batch. Use batch=first or batch=targeted.')
        st.stop()
    path = Path(os.environ.get('C2_CALIBRATION_BATCH', str(paths[batch_key]))).resolve()
    try:
        rows, manifest = load_batch(path)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f'Calibration batch could not be loaded: {exc}')
        st.stop()
    if st.session_state.get('calibration_scope') != manifest['batch_sha256']:
        for key in ['calibration_index', 'calibration_notice', 'calibration_error']:
            st.session_state.pop(key, None)
        st.session_state.calibration_scope = manifest['batch_sha256']
    st.session_state.calibration_guide_version = manifest.get('guide_version', GUIDE_VERSION)
    st.caption(f"{len(rows)} comments · Guideline calibration, not final testing · Save screen v4")
    st.write('Batch 2 · Targeted calibration' if batch_key == 'targeted' else 'Batch 1 · Initial calibration')
    with st.expander('Other batch / කලින් batch එක'):
        st.caption('Save your current answer before opening another batch. Answers stay in separate stores.')
        st.link_button('Open Batch 1 · 24 comments', 'http://127.0.0.1:8502/?batch=first')
        st.link_button('Open Batch 2 · 16 comments', 'http://127.0.0.1:8502/?batch=targeted')
    db_path = Path(os.environ.get('C2_CALIBRATION_DB', str(path.with_name('responses_PRIVATE.sqlite3'))))
    st.info('ඔයාගේ තීරණය අනුව label කරන්න. AI predictions සහ පැරණි labels පෙන්වන්නේ නැහැ. සැකයක් නම් “Review later” සලකුණු කරන්න.')
    with st.expander('Guide / label definitions', expanded=False):
        st.write('Draft guide — මේ calibration එකෙන් පසුව boundary rules තීරණය කරමු.')
        for label, definition in LABELS.items():
            st.markdown(f'**{label}** — {definition}')
        st.write('Actionability: YES = an identifiable content or programme action for this channel; NO = no such request; UNCLEAR = insufficient evidence. Decide separately from the intent category.')
        st.write('Video title and parent comment are context, not proof of an unstated request. Record context dependence. A reply supplying information is not automatically an information need.')
        if manifest.get('guide_version') == 'calibration-draft-20261213-v2':
            st.write('Agreed calibration boundaries: substantive topical claims/denials are discussion even when short; generic cheering/praise/emotion is reaction; incomplete fragments can be UNCLEAR. Record parent context use. Do not infer production criticism from an appearance insult.')
            st.write('Spam guidance remains under calibration: look for unsolicited promotion, deception or artificial-engagement solicitation. A URL, keyword, insult or repeated emoji alone does not establish spam. Use UNCLEAR when evidence is insufficient; do not assume user/bot behaviour from a single comment.')
        st.write('For mixed-intent or disputed full-upload, judging, outcome-wish and outside-channel cases: choose your best label, flag Review later and explain. No historical conflict has been silently resolved.')
    if 'calibration_identity' not in st.session_state:
        with st.form('identity'):
            name = st.text_input('Annotator ID / ඔබේ නම', value='nawyaa')
            if st.form_submit_button('Start / පටන්ගන්න', type='primary'):
                if not name.strip():
                    st.error('Enter an annotator ID.')
                else:
                    st.session_state.calibration_identity = (name.strip(), 'calibration_round_1')
                    st.rerun()
        st.stop()
    annotator, _ = st.session_state.calibration_identity
    round_id = manifest.get('round_id', 'calibration_round_1')
    db = connect(db_path)
    saved = responses(db, manifest['batch_sha256'], annotator, round_id)
    if 'calibration_index' not in st.session_state:
        st.session_state.calibration_index = next((i for i, r in enumerate(rows) if saved.get(r['review_id'], {}).get('status') != 'reviewed'), 0)
    index = st.session_state.calibration_index
    row = rows[index]
    own = saved.get(row['review_id'], {})
    completed = sum(r.get('status') == 'reviewed' for r in saved.values())
    st.progress(completed / len(rows))
    st.caption(f'{annotator} · Completed {completed}/{len(rows)} · Comment {index+1}/{len(rows)} · {row["review_id"]}')
    notice = st.session_state.pop('calibration_notice', '')
    error = st.session_state.pop('calibration_error', '')
    if notice:
        st.success(notice)
    if error:
        st.error(error)
    if own:
        st.caption(f"Last stored for {row['review_id']}: {own.get('status', 'draft')} · {own.get('saved_at_utc', '')}")
    if completed == len(rows):
        st.success('Initial pass complete. Flagged comments still need calibration discussion; this is not an accuracy score.')
    st.subheader(row['video_title'])
    st.caption(f'{row["channel_name"]} · {row["domain"]}')
    if row['is_reply']:
        with st.expander('Parent comment / පෙර comment එක', expanded=True):
            st.text(row['parent_comment_text'] or 'Parent comment is not available in this local snapshot.')
    with st.container(border=True):
        st.markdown('**Comment / ලේබල් කළ යුතු comment එක**')
        st.text(row['raw_comment_text'])
    with st.expander('Video description / වැඩි context'):
        st.text(row['video_description'] or 'Not available')
    callback_args = (db_path, manifest['batch_sha256'], annotator, round_id, row, index, len(rows))
    with st.container(border=True):
        def choose(label, options, field):
            values = [BLANK] + list(options)
            value = own.get(field, '')
            return st.selectbox(label, values, index=values.index(value) if value in values else 0, key=f"{row['review_id']}_{field}")
        primary = choose('1. Primary signal / ප්‍රධාන intent එක', LABELS, 'primary_signal')
        action = choose('2. Actionable content/programme demand?', ANSWERS, 'actionability')
        spam = choose('3. Spam status — separate decision', SPAM, 'spam_status')
        st.caption('Only the three choices above are required for NO / NO නම් උඩ choices තුන ප්‍රමාණවත්.')
        requested = st.text_input('Requested action — required for YES / මොනවාද කරන්න ඉල්ලන්නේ?', value=own.get('requested_action', ''), key=f"{row['review_id']}_requested_action")
        secondary = st.multiselect('Secondary signals — optional', list(LABELS), default=own.get('secondary_signals', []), key=f"{row['review_id']}_secondary")
        evidence = st.text_input('Evidence — optional exact words copied from comment', value=own.get('evidence_span', ''), key=f"{row['review_id']}_evidence")
        note = st.text_area('Notes / තීරණය අමාරු නම් හේතුව', value=own.get('notes', ''), key=f"{row['review_id']}_notes")
        context = st.checkbox('Title/parent context was needed', value=own.get('context_needed', False), key=f"{row['review_id']}_context")
        flagged = st.checkbox('Review later / පසුව සාකච්ඡා කරන්න', value=own.get('review_later', False), key=f"{row['review_id']}_flag")
        st.caption('To finish: choose all three fields above. For YES, add the requested action. Incomplete answers are saved as drafts without moving forward.')
        a,b,c = st.columns(3)
        with a:
            previous = st.button('← Previous · save draft', disabled=index == 0, on_click=submit_decision, args=callback_args + ('previous',))
        with b:
            submit = st.button('Save & Next →', type='primary', on_click=submit_decision, args=callback_args + ('submit',))
        with c:
            skip = st.button('Skip · save draft →', on_click=submit_decision, args=callback_args + ('skip',))
        st.button('Save draft · stay here', on_click=submit_decision, args=callback_args + ('draft',))
        if error:
            st.error(error)
        if notice:
            st.success(notice)
    export = dict(batch_sha256=manifest['batch_sha256'], annotator=annotator,
        round_id=round_id, guide_version=manifest.get('guide_version', GUIDE_VERSION),
        purpose='CALIBRATION_ONLY_NOT_TEST_GOLD', responses=saved)
    st.download_button('Download my labels (JSON)', json.dumps(export, ensure_ascii=False, indent=2),
                       file_name='calibration_labels_PRIVATE.json', mime='application/json')
    with st.expander('Storage and session'):
        st.caption('Local-only. Use the same annotator ID to resume. Each saved revision is retained. Save before closing; unsaved form edits are not stored.')
        st.code(str(db_path))
        if st.button('Change annotator / leave session'):
            st.session_state.clear()
            db.close()
            st.rerun()
    db.close()

if __name__ == '__main__':
    main()
