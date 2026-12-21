from streamlit.testing.v1 import AppTest
import tempfile,os,shutil,sqlite3,json
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
 os.environ['PILOT_ROUND']=tmp
 shutil.copy('round1/comments_PRIVATE.json',tmp)
 a=AppTest.from_file('review.py').run()
 assert not a.exception
 a.button[-1].click().run()
 assert a.error
 a.selectbox[0].select('No content demand')
 a.selectbox[1].select('+')
 a.button[-1].click().run()
 assert a.number_input[0].value==2
 a.button[1].click().run()
 assert a.number_input[0].value==1 and a.selectbox[1].value=='+'
 a.selectbox[1].select('-')
 a.button[-1].click().run()
 con=sqlite3.connect(Path(tmp)/'human_PRIVATE.sqlite3')
 assert con.execute('select pairs,label from reviews join demand_reviews using(id) join elapsed using(id)').fetchall()==[('["P-"]','No content demand')]
 print('PASS')
