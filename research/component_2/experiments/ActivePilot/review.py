from pathlib import Path
import json,sqlite3,streamlit as st
import os,time
D=Path(__file__).resolve().parent/os.environ.get('PILOT_ROUND','round1')

st.set_page_config(page_title="Programme feedback · Blind pilot "+D.name+" • Blind review",layout="centered")
items=json.loads((D/'comments_PRIVATE.json').read_text())
db=sqlite3.connect(D/'human_PRIVATE.sqlite3')
db.execute("CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY, pairs TEXT, note TEXT, updated TEXT)")
done={i:(json.loads(p),n) for i,p,n in db.execute("SELECT id,pairs,note FROM reviews")}
db.execute("CREATE TABLE IF NOT EXISTS demand_reviews (id INTEGER PRIMARY KEY, label TEXT NOT NULL, updated TEXT NOT NULL)")
demands=dict(db.execute("SELECT id,label FROM demand_reviews"))
labels=['Explicit content request','Implicit content request','Content change preference','No content demand','Unclear']
pending=[i for i,r in enumerate(items,1) if r['id'] in done and r['id'] not in demands]
complete=done.keys() & demands.keys()
st.title("Programme feedback · Blind pilot "+D.name+"")
st.caption("Blind review · 100 comments · No model suggestions")
st.progress(len(complete)/len(items),text=f"{len(complete):,} of {len(items):,} complete")
st.caption(f"{len(done):,} sentiment reviews saved · {len(pending)} saved reviews need a demand label")
if len(complete)==len(items):st.success('Round complete. All 100 answers are saved.')
notice=st.empty()
if 'notice' in st.session_state:notice.success(st.session_state.pop('notice'))
first=pending[0] if pending else next((i for i,r in enumerate(items,1) if r['id'] not in done),1)
if st.button("Go to first missing demand label",disabled=not pending):
 st.session_state.nextitem=first
if 'nextitem' in st.session_state:st.session_state.position=st.session_state.pop('nextitem')
if 'position' not in st.session_state:st.session_state.position=first
def step(delta):
 st.session_state.position+=delta
left,mid,right=st.columns([1,1.35,1],vertical_alignment="bottom")
with mid:
 pos=st.number_input("Review number",1,len(items),key="position")
left.button("← Back",on_click=step,args=(-1,),disabled=pos==1,use_container_width=True)
right.button("Next →",on_click=step,args=(1,),disabled=pos==len(items),use_container_width=True)
st.caption("Save changes before navigating. Back and Next move without saving.")
r=items[pos-1]
if st.session_state.get('shown')!=r['id']:
 st.session_state.shown=r['id']
 st.session_state.started=time.time()
db.execute("CREATE TABLE IF NOT EXISTS elapsed (id INTEGER PRIMARY KEY, seconds REAL)")
editing=r['id'] in done
status=st.empty()
if pos in pending:
 status.info("Your sentiment labels and note are saved. Choose Audience Content Demand and click Update & Next.")
elif editing:
 status.info(f"Review {pos} is saved. Edit below and select Update & Next to replace your previous answer.")
old,note=done.get(r['id'],([],'')); prior=dict(old)
st.subheader(r['programme'])
st.caption(f"ABSA item ID {r['id']}")
st.caption(r['title'])
st.text(r['text'])
targets=dict(P='Programme / production',S='Story / pairing',C='Fictional character',A='Actor / acting',R='Contestant / performance',J='Judges / judging',V='Voting process',H='Host',G='Guest / singer',M='Song / band / arrangement',U='Unspecified / other')
options={'':'—','+':'Praise / support','-':'Criticism','0':'Neutral','~':'Mixed','?':'Unclear'}
with st.expander("Demand guide and examples"):
 st.write("Consider only requests the channel or programme team could address. Choose the main request. A specific change to an existing programme takes priority over the wording of the request.")
 st.markdown("""
- **Explicit content request** — තව season එකක් ගේන්නකෝ
- **Implicit content request** — මේ වගේ වැඩසටහන් තව තිබුණා නම්
- **Content change preference** — Judges ලා වෙනස් කරන්නකෝ. This includes asking to keep a current pairing.
- **No content demand** — අද performance එක සුපිරි. Praise or criticism alone is not a request.
- **Unclear** — The wording or context leaves the request ambiguous.
""")
validation=st.empty()
with st.form(f"review{pos}"):
 current=demands.get(r['id'])
 demand=st.selectbox("Audience Content Demand",labels,index=labels.index(current) if current else None,placeholder="Choose a demand label",key=f"demand{pos}")
 submitted=st.form_submit_button("Update & Next" if editing else "Save & Next",type="primary") if pos in pending else False
 st.write("Select a sentiment for each target mentioned. Leave other rows blank.")
 st.caption("Use Mixed for opposing opinions about one target type. A bare request can be neutral. Use Unspecified alone when the target cannot be identified. Flag doubts in the note.")
 pairs=[]
 for k,label in targets.items():
  val=st.selectbox(label,list(options),index=list(options).index(prior.get(k,'')),format_func=options.get,key=f'{pos}{k}')
  if val:pairs.append(k+val)
 note=st.text_area('Optional note or ambiguity',value=note,key=f'note{pos}')
 if pos not in pending:
  submitted=st.form_submit_button("Update & Next" if editing else "Save & Next",type="primary")
 if submitted:
  problem=None
  if demand not in labels:
   problem="Select Audience Content Demand before saving."
  elif not pairs:
   problem="Select a sentiment for at least one target. If no target fits, use Unspecified / other."
  elif len(pairs)>1 and any(p.startswith('U') for p in pairs):
   others=", ".join(targets[p[0]] for p in pairs if p[0]!='U')
   problem=(f"Unspecified / other cannot be combined with {others}. "
            "Set Unspecified / other to — or clear the other selected targets, then save again.")
  if problem:
   message=f"Review {pos} not saved. {problem}"
   validation.error(message)
   st.error(message)
  else:
   with db:
    db.execute("INSERT OR IGNORE INTO elapsed VALUES (?,?)",(r["id"],max(0,time.time()-st.session_state.started)))
    if not editing or dict(pairs)!=prior or note!=done[r['id']][1]:
     db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,datetime('now'))",(r['id'],json.dumps(pairs),note))
    db.execute("INSERT OR REPLACE INTO demand_reviews VALUES (?,?,datetime('now'))",(r['id'],demand))
   db.close()
   st.session_state.notice=("Updated" if editing else "Saved")+f" review {pos}."
   remaining=[i for i in pending if i!=pos]
   if pos in pending and remaining:
    st.session_state.nextitem=next((i for i in remaining if i>pos),remaining[0])
   elif editing and pos not in pending:
    st.session_state.nextitem=min(pos+1,len(items))
   else:
    st.session_state.nextitem=next((i for i in list(range(pos+1,len(items)+1))+list(range(1,pos)) if items[i-1]['id'] not in done),pos)
   st.rerun()
db.close()
