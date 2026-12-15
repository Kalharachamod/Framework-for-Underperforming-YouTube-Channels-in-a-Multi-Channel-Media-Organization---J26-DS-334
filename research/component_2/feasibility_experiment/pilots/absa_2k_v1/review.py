from pathlib import Path
import json,sqlite3,streamlit as st
D=Path(__file__).resolve().parents[2]/'outputs'/'absa_2k_v1'
st.set_page_config(page_title="Programme feedback • Blind review",layout="centered")
items=json.loads((D/'review100.json').read_text())
db=sqlite3.connect(D/'human_PRIVATE.sqlite3')
db.execute("CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY, pairs TEXT, note TEXT, updated TEXT)")
done={i:(json.loads(p),n) for i,p,n in db.execute("SELECT id,pairs,note FROM reviews")}
st.title("Programme feedback")
st.caption("Blind review · 100 comments · No model suggestions")
st.progress(len(done)/len(items),text=f"{len(done)} of {len(items)} saved")
if 'notice' in st.session_state:st.success(st.session_state.pop('notice'))
first=next((i for i,r in enumerate(items,1) if r['id'] not in done),1)
if 'nextitem' in st.session_state:st.session_state.position=st.session_state.pop('nextitem')
if 'position' not in st.session_state:st.session_state.position=first
pos=st.number_input("Review number",1,len(items),key="position")
r=items[pos-1]
old,note=done.get(r['id'],([],'')); prior=dict(old)
st.subheader(r['programme'])
st.caption(r['title'])
st.text(r['text'])
targets=dict(P='Programme / production',S='Story / pairing',C='Fictional character',A='Actor / acting',R='Contestant / performance',J='Judges / judging',V='Voting process',H='Host',G='Guest / singer',M='Song / band / arrangement',U='Unspecified / other')
options={'':'—','+':'Praise / support','-':'Criticism','0':'Neutral','~':'Mixed','?':'Unclear'}
st.write("Select a sentiment for each target mentioned. Leave other rows blank.")
st.caption("Use Mixed for opposing opinions about one target type. A bare request can be neutral. Use Unspecified alone when the target cannot be identified. Flag doubts in the note.")
with st.form(f"review{pos}"):
 pairs=[]
 for k,label in targets.items():
  val=st.selectbox(label,list(options),index=list(options).index(prior.get(k,'')),format_func=options.get,key=f'{pos}{k}')
  if val:pairs.append(k+val)
 note=st.text_area('Optional note or ambiguity',value=note)
 if st.form_submit_button("Save & Next",type="primary"):
  if not pairs or (len(pairs)>1 and any(p.startswith('U') for p in pairs)):
   st.error("Choose a target, or use Unspecified alone.")
  else:
   with db:db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,datetime('now'))",(r['id'],json.dumps(pairs),note))
   st.session_state.notice=f"Saved review {pos}."
   st.session_state.nextitem=next((i for i in list(range(pos+1,len(items)+1))+list(range(1,pos)) if items[i-1]['id'] not in done),pos)
   st.rerun()
db.close()
