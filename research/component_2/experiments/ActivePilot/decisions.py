from pathlib import Path
import sqlite3,json,re,os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
root=Path(__file__).resolve().parent
short=os.getenv('REVIEW_BATCH')=='29'
port=int(os.getenv('REVIEW_PORT','8577' if short else '8576'))
addr=f'127.0.0.1:{port}'
db=root/('decisions29_PRIVATE.sqlite3' if short else 'decisions_PRIVATE.sqlite3')
def short_page():
 from html import escape
 header=(root/'Demand100_PRIVATE.html').read_text().split('<h1>')[0]
 guide=(root/'demand_guide.md').read_text().split('## Methods record')[0]
 page=header+'<h1>Demand review · 29 comments</h1><p>Read each comment with the video title. Choose the label that best reflects the viewer’s intent. Save even if your decision is unchanged.</p>'
 page+='<details><summary>Demand guide and examples</summary>'+''.join('<p>'+escape(line.replace('**','').strip('# '))+'</p>' for line in guide.splitlines() if line)+'</details>'
 page+='<nav><select id="group" onchange="filter()"><option value="all">All 29 comments</option></select> <input id="search" placeholder="Search by ID or words" oninput="filter()"> <span id="number"></span></nav>'
 for n,card in enumerate((root/'Check29_PRIVATE.html').read_text().split('<article>')[1:],1):
  item=int(re.match(r'<b>Item (\d+)',card)[1])
  page+=f'<article data-item="{item}" data-original="No content demand"><small>{n} / 29</small><br>'+card.split('</article>')[0]+'</article>'
 return page+(root/'decision_ui.html').read_text().replace('127.0.0.1:8576',addr)
html=short_page() if short else (root/'Demand100_PRIVATE.html').read_text()
items={int(i):v for i,v in re.findall(r'data-item="(\d+)" data-original="([^"]+)"',html)}
assert len(items)==(29 if short else 53)
choices=['Explicit content request','Implicit content request','Content change preference','No content demand','Unclear']
def init():
 with sqlite3.connect(db) as c:
  c.execute("CREATE TABLE IF NOT EXISTS history (version INTEGER PRIMARY KEY, item INTEGER, original TEXT, decision TEXT, note TEXT, saved TEXT DEFAULT CURRENT_TIMESTAMP)")
def save(data):
 i,d,n,v=(data[k] for k in ('item','decision','note','version'))
 if type(i)!=int or i not in items or d not in choices or not isinstance(n,str) or len(n)>2000 or type(v)!=int: raise ValueError
 with sqlite3.connect(db) as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('select coalesce(max(version),0) from history where item=?',(i,)).fetchone()[0]!=v:return None
  return c.execute('insert into history(item,original,decision,note) values(?,?,?,?)',(i,items[i],d,n)).lastrowid
class Handler(BaseHTTPRequestHandler):
 def reply(self,data,status=200):
  page=isinstance(data,str)
  b=(data if page else json.dumps(data)).encode()
  self.send_response(status)
  self.send_header('Content-Type',('text/html' if page else 'application/json')+'; charset=utf-8')
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('Content-Length',str(len(b)))
  self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.headers.get('Host')!=addr:return self.reply({},403)
  if self.path=='/':return self.reply(html)
  if self.path!='/answers':return self.reply({},404)
  with sqlite3.connect(db) as c:
   c.row_factory=sqlite3.Row
   self.reply([dict(x,original=items[x['item']]) for x in c.execute('select * from history where version in (select max(version) from history group by item)') if x['item'] in items])
 def do_POST(self):
  if self.path!='/answers' or self.headers.get('Host')!=addr or self.headers.get('Origin')!='http://'+addr or self.headers.get('Content-Type')!='application/json':return self.reply({},403)
  try:
   length=int(self.headers['Content-Length'])
   if not 0<length<32000:raise ValueError
   v=save(json.loads(self.rfile.read(length)))
   self.reply(dict(version=v),200 if v else 409)
  except (TypeError,KeyError,ValueError):self.reply({},400)
  except sqlite3.Error:self.reply({},500)
if __name__=='__main__':
 init();ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
