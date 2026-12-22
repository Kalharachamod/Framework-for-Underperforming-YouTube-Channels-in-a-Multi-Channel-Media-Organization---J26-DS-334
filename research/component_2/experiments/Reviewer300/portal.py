from pathlib import Path
from html import escape
import sys,json,os
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base.parent/'ActivePilot'))
os.environ.update(REVIEW_BATCH='21',REVIEW_PORT=os.getenv('PORT21','8578'))
import decisions as app
app.db=base/'final21_PRIVATE.sqlite3'
def read(p):return json.loads((base/p).read_text())
first={i:(o,r) for i,o,r in read('../ActivePilot/training82_PRIVATE.json')}
second=read('second_PRIVATE.json')
groups=['Demand or no demand','Unclear cases','Demand subtype']
cards=[]
for i,p,title,text in read('rows.json'):
 o,r=first[i]
 b=second[str(i)]
 pair=[r,b['Demand']]
 if pair[0]==pair[1]:continue
 g=1 if 'Unclear' in pair else 0 if 'No content demand' in pair else 2
 cards.append((g,i,p,title,text,o,r,b))
cards.sort(key=lambda x:x[0])
app.items={i:r for g,i,p,t,x,o,r,b in cards}
assert len(app.items)==21
page=app.html.split('<h1>')[0].replace('Training sample','21 differences')+'''
<style>.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin:10px 0}.pair div{background:#eef3fb;padding:12px;border-radius:8px}.pair strong{display:block}article p{font-size:18px}nav{box-shadow:0 4px 6px #15242709}h1{margin-bottom:0}</style>
<h1>Demand review · 21 differences</h1>
<p>දෙන්නාගේ පිළිතුරු සසඳලා අවසන් තීරණය තෝරන්න. හේතුව ලියන්නත් පුළුවන්. මුල් පිළිතුරු වෙනස් වෙන්නේ නැහැ.</p>
<details><summary>Demand guide and examples</summary>'''
guide=(app.root/'demand_guide.md').read_text().split('## Four')[0]
page+=''.join('<p>'+escape(x.replace('**','').strip('# '))+'</p>' for x in guide.splitlines() if x)
page+='</details><nav><select id="group" onchange="filter()"><option value="all">All 21 comments</option>'+''.join(f'<option value="{j}">{g}</option>' for j,g in enumerate(groups))+'</select> <input id="search" placeholder="Search ID or words" oninput="filter()"> <small id="number"></small></nav>'
for n,(g,i,p,t,x,o,r,b) in enumerate(cards,1):
 page+=f'''<article data-item="{i}" data-original="{escape(r)}" data-group="{g}"><small>{n} / 21 · {groups[g]}</small><br><b>Item {i} · {escape(p)}</b><br><small>{escape(t)}</small><p>{escape(x)}</p>
 <div class="pair"><div>ඔයාගේ label එක<strong>{escape(r)}</strong>'''
 if o!=r:page+='<small>Before review · '+escape(o)+'</small>'
 page+='</div><div>අම්මාගේ label එක<strong>'+escape(b['Demand'])+'</strong><small>'+escape(b.get('Notes',''))+'</small></div></div></article>'
ui=(app.root/'decision_ui.html').read_text().replace('127.0.0.1:8576',app.addr).replace('My decision after review','Final demand decision').replace('Original label kept','Matches your reviewed label').replace('Changed from ','Final decision differs from ').replace('Changed labels','Different from your label')
app.html=page+ui
if __name__=='__main__':
 app.init()
 app.ThreadingHTTPServer(('127.0.0.1',app.port),app.Handler).serve_forever()
