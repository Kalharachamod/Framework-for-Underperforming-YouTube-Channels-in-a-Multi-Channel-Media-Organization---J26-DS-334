import json,re,unicodedata
from pathlib import Path
D=Path(__file__).resolve().parents[2]/'outputs'/'absa_2k_v1'
rows=json.loads((D/'sample.json').read_text())
codes={int(k):v for k,v in json.loads((D/'audit_codes_PRIVATE.json').read_text()).items()}
assert set(codes)=={r['id'] for r in rows if r['role']=='audit'}
lex={
'H':'නිවේද|නිවෙද|නිවේධ|නිවේදික|host|presenter|niwed|niwed|niw[eé]dh|announcer',
'J':'විනි|විනිශ්|ජජ්|මණ්ඩල|මන්ඩල|judge|judg|panel|mandal|vinis|විනිසුරු',
'V':'වෝට්|මනාප|චන්ද|ඡන්ද|sms|vote|voting|වොට්',
'A':'රංග|රඟ|රගප|නළු|නිළි|නලුව|නිලිය|act[io]|actress|performance of|rangapa|ragapa|ragap',
'S':'කතාව|කථාව|කතා[වෙ]|පිටපත|වෙන් කර|එකට කර|ඉවර|අවසාන|කසාද|story|plot|script|episode eke|kathaw|kathav|kataw|wen kar|wen kr|marry|ending|couple|ජෝඩු',
'P':'programme|program|show|වැඩසටහ|වැඩ සටහ|ප්‍රෝග්|වැඩෙ|වැඩේ|wedasata|wadasata|camera|sound|audio|edit|quality|production|video|ටෙලි|drama|නාට්‍ය|නාට්ය|කැමරා|සවුන්|episode|channel|derana|දෙරණ|itn|අධ්‍යක්ෂ|director|location',
'M':'ගීත|සිංදු|සින්දු|සින්දුව|සිංදුව|සංගීත|මියුසික්|music|song|sindu|sinduwa|sinduva|sindu|sindu|band|බෑන්ඩ්|වාදන|lyrics|melody',
'C':'චරිත|charith|character|කෙල්ල|කොල්ල|කෙලා|මහත්ත|අක්ක|අම්ම|තාත්ත|නංගි|අයියා|මූ|මේක[ාි]|එයා|මෙයා|මිනිහ|කෙල්ල|මහී|විදූ|මනසි|දෙව්|නාද්|යුගානි|ටීච|අසේනි|kella|kolla|manasi|nadya|vidu|kaweesh|yugani|kavi|megha|punchi|teacher|paw |pau |පව්|පවු',
'person':'ඔයා|ඔබ|අයිය|නංගි|අක්ක|දුව|පුත|මල්ලි|කටහ|කට හ|හඬ|හඩ|ගාය|ගායි|ගායක|තරග|තරඟ|දක්ෂ|දක්ශ|සුබ|සුභ|ජය|දින|ආශීර්|බුදු සරණ|කොල්ලා|මැණික|නැටු|නර්තන|කියනව|sing|sang|voice|vocal|perform|guest|dance|winner|finalist|talent|artist|aiy|ayy|nangi|malli|thath|putha|duwa|nang|jaya|oy[aā]|ob[aā]|dinan|bless|congrat|good luck|best of luck|suba|you|nipuni|gamini|siy[eā]|star'
}
pos='❤️|❤|♥|💖|💜|💕|🔥|😍|🥰|😘|👍|👏|🎉|💯|සුපිරි|ලස්සන|ලසන|නියම|මරු|පට්ට|ආස|ආදර|දක්ෂ|දක්ශ|හොඳ|හොද|ජය|සුබ|සුභ|විශිෂ්|සුමිහිරි|කදිම|සරණ|සුන්දර|ලස්සන|අගෙයි|හිත නිව|super|lass|lasan|lasna|lasni|niyam|patta|adare|adarai|hoda|honda|maru|good|great|nice|love|wow|woow|best|amazing|beautiful|excellent|congrat|bless|perfect|jaya|suba|wonderful|brilliant|talent|awesome'
neg='😡|🤮|👎|🤬|අපෝ|අපො|අප්පිර|කැත|ජරා|මදි|වැඩි|එපා|නරක|අසාර්ථක|වැරදි|අකමැති|චාටර්|ගොන්|මෝඩ|රහක් න|එපාව|විකාර|අයින්|හරි නෑ|සවුත්තු|අසාධාර|කාලා|කාල |bad|hate|horrible|unfair|boring|worst|useless|appiri|jara|madi|gonn|wad[iy]|epa|ayin kar|ain kr|chaater|ketha|apoo|mel[oō] rah'
def weak(r):
 g=r['genre']
 out={}
 for t in re.split(r'[.!?;\n]+|හැබැයි|\bbut\b',unicodedata.normalize('NFC',r['text'].lower())):
  if not t.strip():continue
  targets=[k for k in ('H','J','V','A','S','P','M','C') if (k not in 'ASC' or g=='drama') and (k not in 'JV' or g=='reality') and re.search(lex[k],t)]
  if g!='drama' and re.search(lex['person'],t) and not set(targets)&set('HJV'):targets.append('G' if g=='music' else 'R')
  p,n=bool(re.search(pos,t)),bool(re.search(neg,t))
  pol='~' if p and n else '+' if p else '-' if n else '0' if targets or len(t.split())>3 else '?'
  for k in targets or ['U']:out.setdefault(k,set()).add(pol)
 if not out:return ['U?']
 if len(out)>1:out.pop('U',None)
 return [k+('~' if '~' in v or {'+','-'}<=v else next(x for x in '+-0?' if x in v)) for k,v in out.items()]
for r in rows:
 r['source']='direct_AI' if r['id'] in codes else 'weak_rules'
 r['pairs']=codes[r['id']] if r['id'] in codes else weak(r)
(D/'labels_PRIVATE.json').write_text(json.dumps(rows,ensure_ascii=False))
