"""Programme vocabulary and request cues. No annotation IDs or predicted labels."""
import re,unicodedata
def clean(s):
 return re.sub('[^a-z0-9\u0d80-\u0dff]','',unicodedata.normalize('NFC',s.casefold()))
guests={
 'Chamara Weerasinghe':'චාමරවීරසිංහ|චාමරවීරසින්හ|chamaraweerasingh',
 'Chamara Ranawaka':'චාමරර[නණ]වක|chamararanawaka',
 'Damith Asanka':'දමිත්අස[ංන]්?ක|damithasanka',
 'Karunarathna Divulgane':'දිවුල්ගනේ|diwlgana|divulgane',
 'Kasun Kalhara':'කසුන්කල්හාර|kasunkalhara',
 'Sunil Edirisinghe':'සුනිල්එදිරිසිංහ|suniledirisingh',
 'Raini Charuka':'රයිනිචාරුකා|rainicharuka',
 'BNS':'bns|භාතියසන්තුෂ්',
 'Umali':'umali|උමාලි',
 'Athma Liyanage':'athmaliyanage|ආත්මාලියනගේ',
 'Chitral Somapala':'chitralsomapala|චිත්රාල්සෝමපාල',
 'Ranidu':'ranidu|රනිදු',
 'Denuwan Kaushka':'denuwankaushka',
 'Herath Hami':'හේරත්හාමි',
 'Indrajith Dolamulla':'indrajithdolamulla',
 'Athula Sri':'athulasri'}
invite='ගෙන්න|ගේන්න|ගෙනෙන්න|ගෙන්ව|ගේමු|අරන්එන්න|යෝජනාකර|ඕන|genn|genwanna|aranenna|gannannako|gannan(an)?adda|gannananadda|gannanadda|oni|one$|program.*puluwn'
deny='එපා|epa|dont|නැතුව|ගෙන්නන්නබෑ'
couples={
 'Hathweni Manali':[('Dew & Manasi','දේව්|දෙව්|dew','ම[ා]?නස[ීි]|manasi')],
 'Haadu':[('Uresh & Vidu','uresh|උරේෂ්','vidu|විද[ුූ]'),('Vidu & Punchi Mahaththaya','vidu|විද[ුූ]','පුංචිමහත්|punchimahath')],
 'Man Adarei':[('Tehan & Saranya','ටෙහාන්|tehan','සාරන්යා|සාරණ්යා|saranya'),('Sesath & Saranya','සේසත්|sesath','සරණ්ය|සාරන්ය|saranya')],
 'Meesha':[('Meesha & Mahi','meesha|mishi|මීශා|මීෂා','mahi|මහී')],
 'Iskole':[('Nethuli & Senith','nethuli','senith')],
 'Sihineka Thaniwela':[('Ajith & Sachini','ajith|අජිත්|අජිත','sachini|සචිනි'),('Adi & Niki','ආදි|adi','නිකී|නිකි|niki')]}
def extract(programme,text):
 s=clean(text)
 def has(p):return bool(re.search(p,s))
 result=set()
 def add(a,b):result.add((a,b))
 if programme in ('ස්පර්ශ - SPARSHA','Chat & Music ITN','Ma Nowana Mama'):
  if has(invite) and not has(deny):
   for name,p in guests.items():
    if has(p):add('Invite',name)
  if has('technosounds') and has('nathuwa|නැතුව'):add('Remove','Techno sounds')
  if has('පුටුවක්තිබු'):add('Improve','Guest seating')
  if has('සොරබොරවැව|soraborawawa') and has('episode|epeka'):add('Film at','Sorabora Wewa')
  if has('වාදනයන්.*හොඳවිය'):add('Improve','Musical accompaniment')
  if has('නිවේදිකාවක්දැම්'):add('Change','Presenter')
 if programme=='Man Adarei' and has('කවී|කවිහාරි|kawi|kavee') and has('අයින්කර|ainkar') and not has('epa|එපා'):add('Remove character','Kavi')
 if programme=='Haadu' and has('විදු|විදූ|widumini') and has('නිළිය|නිලිය|niliyak') and has('වෙන|wena|මාරු'):add('Recast','Vidu')
 if programme=='Meesha' and has('roshanpilapitiya|රොෂාන්පිලපිටිය') and has('pennann|පෙන්නන්න') and not has(deny):add('Show character played by','Roshan Pilapitiya')
 if programme=='Derana Little Star' and has('කියවිල්ලනවත්ත'):add('Reduce','Talk between performances')
 if programme=='Dream Star' and has('boringthemes.*epa'):add('Avoid','Boring themes')
 if has('ravana|රාවණ') and has('season3'):add('Release','Ravana season 3')
 for name,a,b in couples.get(programme,[]):
  if not(has(a) and has(b)):continue
  neg=has('එපා|epa')
  if has('වෙ[න්]+කර|වෙනකර|wenkr|wenkar') and neg or has('එකටඉන්නවනම්'):add('Keep together',name)
  elif has('wedding.*penn|බන්දව') and not neg:add('Show wedding',name)
  elif has('සෙට්කර|සෙට්වුණ|සෙට්වෙනවට|එකතුකර|ekathu|lovestoryekkpatan'):
   if has('සෙට්කර.{0,6}එපා|ekathukara.{0,5}epa'):add('Avoid pairing',name)
   elif not neg:add('Pair',name)
  if has('කොටස්මදි|lass?a?nakotas.*den|lassanakotas.*dun'):add('Show more scenes',name)
 return sorted(result)

def review_hint(programme,text):
 s=clean(text)
 if programme in ('ස්පර්ශ - SPARSHA','Chat & Music ITN','Ma Nowana Mama') and re.search(invite,s):
  if 'චාමර' in s or 'chamara' in s:return 'Check guest identity · ambiguous Chamara'
  return 'Check guest or content request'
 if re.search('අයින්|ainkar|wenas|වෙනස්',s):return 'Check change or removal'
 if re.search('වෙන්|වෙනකර|සෙට්|එකතු|ekathu|couple',s):return 'Check pairing and direction'
 if re.search('පෙන්න|pennan|කොටස්|kotas',s):return 'Check requested scenes'
 return 'Check meaning in context'
