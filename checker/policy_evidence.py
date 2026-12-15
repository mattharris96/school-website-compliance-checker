"""Document-centric evidence for externally hosted school policies."""
import re
from datetime import date

POLICY_TERMS=re.compile(r'(?i)policy|procedure|safeguarding|child protection|behaviour|complaints|governance|attendance|SEND|special educational needs|equality|premium|curriculum|admissions')
LABEL=re.compile(r'(?i)(approved|ratified|adopted|last reviewed|last updated|next review|review due|review date|date of next full review)\s*(?:by|on|:|-|date)?\s*([A-Za-z]+\s+20\d{2}|\d{1,2}\s+[A-Za-z]+\s+20\d{2}|\d{1,2}/\d{1,2}/20\d{2}|20\d{2}-\d{2}-\d{2})')
GENERIC={'external document','google document','google docs','untitled document','document','view document','click here','download','open document','pdf file'}


def infer_title(document):
    title=(document.get('title') or '').strip()
    if title and title.lower() not in GENERIC:
        return title
    for page in (document.get('pages') or [])[:2]:
        for line in page.splitlines()[:25]:
            line=' '.join(line.split()).strip(' :-')
            if 6<=len(line)<=140 and POLICY_TERMS.search(line) and not line.lower().startswith(('table of contents','contents')):
                return line
    return title if title and title.lower() not in GENERIC else 'External document - title not established'


def document_evidence(document):
    pages=document.get('pages') or []
    title=infer_title(document)
    dates=[]
    for number,text in enumerate(pages,1):
        for m in LABEL.finditer(' '.join(text.split())):
            dates.append({'label':m.group(1),'date':m.group(2),'page':number,'excerpt':m.group(0)})
    return {'url':document.get('url',''),'title':title,'kind':document.get('kind',''),
            'pages_examined':len(pages),'text_characters':sum(len(p) for p in pages),
            'dates':dates[:40],'extraction_status':'text_extracted' if any(p.strip() for p in pages) else 'no_text',
            'content_excerpt':next((' '.join(p.split())[:350] for p in pages if p.strip()),'')}
