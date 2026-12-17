import json,sys,pathlib
a=json.load(open(sys.argv[1]+'/sample.json'))
assert [r['id'] for r in a]==list(range(1,2001))
for i in range(0,2000,100):
 with open(f'b{i//100+1:02}.txt','w') as f:
  last=None
  for r in a[i:i+100]:
   if last!=r['video_id']:print('##',r['genre'],r['programme'],r['title'],file=f);last=r['video_id']
   print(r['id'],' '.join(r['text'].split()),file=f)
