"""Local research annotation, independent of both calibration batches."""
import hashlib
import json
from pathlib import Path
import streamlit as st
from calibration_app import LABELS, ANSWERS, SPAM, BLANK, connect, responses, submit_decision

F = Path(__file__).resolve().parents[1] / 'feasibility_experiment'
D = F / 'outputs/entertainment_2000_v1'
GUIDE_VERSION = 'c2.intent-guide.20261214.v2.0'

@st.cache_data(show_spinner=False)
def load_main():
    raw = (D / 'batch.json').read_bytes()
    guide = (F / 'annotation_guide_20261214_v2.md').read_bytes()
    m = json.loads((D / 'manifest.json').read_text())
    if (hashlib.sha256(raw).hexdigest() != m['batch_sha256']
        or hashlib.sha256(guide).hexdigest() != m['guide_sha256']
        or m['guide_version'] != GUIDE_VERSION):
        raise ValueError('Main batch or annotation guide changed')
    rows = json.loads(raw)
    if len(rows) != 2000 or len({r['review_id'] for r in rows}) != 2000:
        raise ValueError('Invalid main sample')
    return rows, m, guide.decode()

def main():
    st.set_page_config(page_title='C2 · Entertainment', page_icon='✍️')
    rows, manifest, guide = load_main()
    db_path = D / 'responses_PRIVATE.sqlite3'
    st.session_state.calibration_guide_version = GUIDE_VERSION
    st.title('Entertainment · 2,000 comments')
    st.caption('Derana + ITN · 20 sets of 100 · Guide v2.0 · Saved on this Mac')
    with st.expander('Annotation guide · examples and boundary cases'):
        st.markdown(guide)
    if manifest['round_id'] != 'entertainment_2000_v1':
        st.error('Unexpected annotation round.')
        st.stop()
    if 'calibration_identity' not in st.session_state:
        st.info('Start with Set 1 · Use the same ID to resume. Each set has 50 Derana and 50 ITN comments.')
        with st.form('identity'):
            name = st.text_input('Annotator ID · එකම නම භාවිත කරන්න', value='nawyaa')
            if st.form_submit_button('Start / Resume', type='primary') and name.strip():
                st.session_state.calibration_identity = (name.strip(), manifest['round_id'])
                st.rerun()
        st.stop()
    annotator, round_id = st.session_state.calibration_identity
    db = connect(db_path)
    saved = responses(db, manifest['batch_sha256'], annotator, round_id)
    pending = [i for i,r in enumerate(rows) if saved.get(r['review_id'],{}).get('status')!='reviewed']
    if 'calibration_index' not in st.session_state:
        st.session_state.calibration_index = pending[0] if pending else 0
    index = st.session_state.calibration_index
    row = rows[index]
    own = saved.get(row['review_id'], {})
    completed = len(rows)-len(pending)
    st.progress(completed/len(rows))
    st.caption(f'{annotator} · {completed}/2000 saved as complete · Set {index//100+1}/20 · Comment {index%100+1}/100 · {row["review_id"]}')
    with st.sidebar:
        st.subheader('Go to a comment')
        st.caption('Save your changes before jumping.')
        if pending and st.button('First unfinished'):
            st.session_state.calibration_index = pending[0]
            st.rerun()
        with st.form('jump'):
            number = st.number_input('Comment number', 1, 2000, index+1)
            if st.form_submit_button('Go'):
                st.session_state.calibration_index = number-1
                st.rerun()
        st.caption('Flagged for review')
        st.text('  '.join(k for k,v in saved.items() if v.get('review_later')) or 'None')
    if not pending:
        st.success('All 2,000 saved. Check flagged items and download your labels.')
    elif index == 1999:
        st.caption('Last comment · use First unfinished in the sidebar to revisit drafts.')
    notice = st.session_state.pop('calibration_notice', '')
    error = st.session_state.pop('calibration_error', '')
    if notice:
        st.success(notice)
    if error:
        st.error(error)
    if own:
        st.caption(f"Last stored for {row['review_id']}: {own.get('status', 'draft')} · {own.get('saved_at_utc', '')}")
    st.subheader(row['video_title'])
    st.caption(f'{row["channel_name"]} · {row["programme"]}')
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
        st.caption('To finish: choose all three fields above. For YES, include the action and target if known. Incomplete answers are saved as drafts without moving forward.')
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
        purpose='ENTERTAINMENT_2000_HUMAN_ANNOTATION', responses=saved)
    st.download_button('Download my labels (JSON)', json.dumps(export, ensure_ascii=False, indent=2),
                       file_name='entertainment_2000_labels_PRIVATE.json', mime='application/json')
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
