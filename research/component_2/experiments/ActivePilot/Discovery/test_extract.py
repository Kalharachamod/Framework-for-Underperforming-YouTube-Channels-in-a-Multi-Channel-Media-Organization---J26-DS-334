from extract import extract
p='ස්පර්ශ - SPARSHA'
assert not extract(p,'චාමරව ගෙන්නන්න')
assert not extract(p,'චාමර වීරසිංහ ගෙන්නන්න එපා')
assert not extract(p,'Chamara Ranawaka ❤️')
assert len(extract(p,'Chamara Weerasinghe, Chamara Ranawaka gennako'))==2
assert extract('Man Adarei','කවීව අයින් කරන්න')==[('Remove character','Kavi')]
assert not extract('Man Adarei','කවීව අයින් කරන්න එපා')
assert extract('Hathweni Manali','දේව් මානසී වෙන් කරන්න එපා')==[('Keep together','Dew & Manasi')]
assert not extract('Meesha','දේව් මානසී වෙන් කරන්න එපා')
