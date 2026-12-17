import re,sys,pathlib
def parse(b):
 d={}
 for line in pathlib.Path(f'a{b:02}.txt').read_text().splitlines():
  if not line.strip():continue
  n,*codes=line.split()
  assert int(n)==(b-1)*100+len(d)+1 and len(codes)==10,(b,n,len(codes),line)
  for i,c in enumerate(codes,int(n)):
   assert re.fullmatch(r'[PSCArRJVHGMU][+0?~-](,[PSCARJVHGMU][+0?~-])*(?::[EICX])?',c) and 'r' not in c,(i,c)
   t,_,l=c.partition(':');p=t.split(',')
   assert len({s[0] for s in p})==len(p) and ('U' not in t or len(p)==1),(i,c)
   d[i]=(p,l or 'N')
 assert len(d)==100
 return d
if __name__=='__main__':
 for b in sys.argv[1:]:print(b,len(parse(int(b))))
