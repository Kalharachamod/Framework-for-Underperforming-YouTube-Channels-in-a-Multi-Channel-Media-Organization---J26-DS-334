"""Exploratory batch discovery. Run from this directory with sample directory argument."""
from discover import discover, prepare, tokens, forms, key
import re,json,ast
from pathlib import Path
from collections import Counter,defaultdict
from itertools import combinations
from html import escape

def norm(k):
    return re.sub('e$', 'a',k.replace('sinh','singh')) if len(k)>6 else k

def index(items,docs):
    roots={norm(k) for k,_,_ in items[:25]}
    counts=Counter()
    for text in docs.values():
        words=[norm(key(t)) for t in tokens(text)]
        counts.update(set((a,b) for a,b in zip(words,words[1:]) if a in roots and b in roots and a!=b))
    return {k for k,_,_ in items[:12]}, [k for k,n in sorted(counts.items(),key=lambda item:(-item[1],item[0])) if n>=2]

def find(text,genre,idx):
    roots,full=idx
    words=tokens(text)
    s=''.join(words).lower()
    if genre=='music':
        if re.search('එපා|epa|එපම',s) or not re.search('ඕන|ගෙන්න|ගේන්න|genn|oni|gannanadda|gannananadda',s):return []
        # Prefer frequent full names and prevent overlap across adjacent names.
        seq=[norm(key(t)) for t in words]
        used=set()
        matches=[]
        for a,b in full:
            for j,w in enumerate(seq):
                if w==a+b:positions={j}
                elif seq[j:j+2]==[a,b]:positions={j,j+1}
                else:continue
                if used.isdisjoint(positions):
                    used.update(positions)
                    matches.append(('Invite',a,b))
                    break
        return matches
    if genre!='drama':return []
    hits=[]
    for t in words:
        k=key(t)
        for v in list(forms(t))+[re.sub('(gei|wayi|e)$','',k)]:
            if v in roots:
                hits.append(v)
                break
    hits=list(dict.fromkeys(hits))
    neg=re.search('එපා|එප$|epa',s)
    if not hits:return []
    if len(hits)==1 and re.search('වෙනනි[ලළ]ිය|wenaniliya',s):return [('Recast',*hits)]
    if len(hits)==1 and not neg and re.search('අයින්කර|ainkar',s):return [('Remove',*hits)]
    if len(hits)!=2:return []
    pair=sorted(hits)
    if (neg and re.search('වෙන්කර|වෙනකර|wenkr|wenkar',s)) or 'එකටඉන්නවනම්' in s:
        return [('Keep together',*pair)]
    if neg:return []
    if re.search('සෙට්කර|සෙට්වුණ|එකතුකර|ekathukar|ekathuven|lovestoryekkpatan',s):
        return [('Pair',*pair)]
    if re.search('las+an?akotas.*den|las+nakotas.*den|ලස්සනකොටස්.*දෙ',s):
        return [('More scenes',*pair)]
    return []

def evaluate(groups):
    # Historical exploratory groups loaded only after inference
    code=ast.parse(Path('run.py').read_text())
    themes=ast.literal_eval(next(x.value for x in code.body if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)=='themes'))
    def pairs(g):return {pair for ids in g.values() for pair in combinations(sorted(ids),2)}
    ref=pairs(themes)
    pred=pairs(groups)
    return f'{len(pred & ref)} of {len(ref)} previously grouped comment pairs recovered, {len(pred-ref)} additional pairs. Pair overlap ignores the correctness of the name and action.'

def main():
    rows,docs=prepare()
    cat=discover(rows,docs)
    idx={p:index(items,docs[p]) for p,items in cat.items()}
    pred={i:find(r['text'],r['genre'],idx[r['programme']]) for i,r in rows.items()}
    scores=json.loads(Path('scores_PRIVATE.json').read_text())
    labels={i:l for i,o,l in json.loads(Path('../training82_PRIVATE.json').read_text()) if l!='Unclear'}
    report=['# Programme name discovery pilot','',f'{len(rows)} training comments from {len(cat)} programmes. Context pool of {sum(map(len,docs.values()))} comments including the training examples. No held-out scores.','',
    'Candidate words are ranked by frequency, specificity to a programme and title support. Sinhala and Latin spellings are normalized heuristically. Music invitations require a repeated two-word candidate. Drama rules use one or two candidate words depending on the action. Reality shows have candidate discovery only. No person lists supplied.','',
    'Exploratory only. Candidate discovery uses the whole training pool, including the queried comments. Rules were informed by examples from this pool. Previous themes are selective and AI interpreted. No independent person or action annotations. Counts refer to distinct comments.']
    page=['<meta charset="utf-8"><title>Programme requests</title><style>body{max-width:960px;margin:3em auto;font:17px/1.6 system-ui;color:#183044;background:#f5f8fa}section,details{background:white;padding:1em;margin:1em 0;border-left:4px solid teal}summary{cursor:pointer}small{color:#57697a}</style><h1>Programme requests · exploratory</h1><p>Private training examples. Candidate names and actions need review. Counts are comments, not unique viewers. A comment may contain several requests.</p>']
    for mode,ids in [('Predicted demand',{i for i in rows if scores[str(i)]>0}),('Human demand filter',{i for i in rows if labels[i]!='No content demand'})]:
        groups=defaultdict(list)
        for i in sorted(ids):
            for g in pred[i]:groups[(rows[i]['programme'],*g)].append(i)
        repeat={g:v for g,v in groups.items() if len(v)>1}
        desc=f'{sum(bool(pred[i]) for i in ids)} of {len(ids)} comments matched a rule. {len(repeat)} recurring groups. '+evaluate(groups)
        report+=['','## '+mode,desc,'']
        page+=['<h2>'+mode+'</h2><p>'+desc+'</p>']
        for g,v in sorted(groups.items(),key=lambda x:-len(x[1])):
            title=' · '.join(g)+f' ({len(v)})'
            report.append('- '+title+' — '+str(v))
            page.append('<details><summary>'+escape(title)+'</summary>')
            for i in v:
                page.append(f'<p><small>#{i} · '+escape(rows[i]['title'])+'</small><br>'+escape(rows[i]['text'])+'</p>')
            page.append('</details>')
    page+=['<h2>Candidate words · top five</h2>']
    for p,v in cat.items():page.append('<section>'+escape(p)+'<br>'+escape(' · '.join(t for _,t,_ in v[:5]))+'</section>')
    Path('Names_PRIVATE.html').write_text('\n'.join(page))
    Path('Names.md').write_text('\n'.join(report)+'\n')
if __name__=='__main__':main()
