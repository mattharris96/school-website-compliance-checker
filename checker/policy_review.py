"""Extract policy date evidence from PDF page text, including cover-page tables."""
import re
from datetime import date, datetime

MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)'
DATE = rf'(?:\d{{1,2}}\s+{MONTH}\s+20\d{{2}}|{MONTH}\s+20\d{{2}}|\d{{1,2}}[./-]\d{{1,2}}[./-]20\d{{2}}|20\d{{2}}[./-]\d{{1,2}}[./-]\d{{1,2}}|(?:Spring|Summer|Autumn|Winter)\s+20\d{{2}})'
LABELS = {
 'approved':r'date agreed and ratified by governing body or management committee|approved by|approval date|date approved|ratified|adopted',
 'written':r'date written|date of issue|issued on',
 'updated':r'date of last update|last updated|last reviewed|date reviewed',
 'next_review':r'date of next full review|next review due by|next review date|next review|review due|due for review',
}

def parse_date(raw):
    raw=re.sub(r'\s+',' ',raw.strip())
    for fmt in ('%d %B %Y','%d %b %Y','%B %Y','%b %Y','%d/%m/%Y','%d-%m-%Y','%d.%m.%Y','%Y-%m-%d'):
        try:
            dt=datetime.strptime(raw,fmt).date()
            return {'iso':dt.isoformat(),'precision':'month' if '%d' not in fmt else 'day'}
        except ValueError:pass
    m=re.fullmatch(r'(Spring|Summer|Autumn|Winter)\s+(20\d{2})',raw,re.I)
    if m:return {'iso':None,'precision':'term','year':int(m.group(2)),'term':m.group(1).title()}
    return {'iso':None,'precision':'unknown'}

def extract_dates(pages):
    findings=[];seen=set()
    for page_no,page in enumerate(pages,1):
        # Preserve line boundaries to avoid attaching a date from an unrelated row.
        lines=[re.sub(r'[ \t]+',' ',line).strip() for line in page.splitlines() if line.strip()]
        for index,line in enumerate(lines):
            for label,expression in LABELS.items():
                for match in re.finditer(expression,line,re.I):
                    # Date can appear in same table row or immediately next line.
                    nearby=' '.join(lines[index:index+2])[:350]
                    after=nearby[match.end():]
                    candidate=re.search(DATE,after,re.I)
                    if not candidate:continue
                    # Do not cross another field label before reaching the date.
                    before=after[:candidate.start()]
                    if re.search(r'(?i)date of|next review|last update|approved by|ratified',before):continue
                    raw=candidate.group();key=(page_no,label,raw)
                    if key in seen:continue
                    seen.add(key)
                    findings.append({'label':label,'date_text':raw,'page':page_no,'excerpt':nearby[:240],**parse_date(raw)})
    return findings

def currency(dates,today=None):
    today=today or date.today()
    next_dates=[d for d in dates if d['label']=='next_review']
    if not next_dates:return 'Review date not identified'
    for item in next_dates:
        if item['precision']=='day' and item['iso'] and date.fromisoformat(item['iso'])<today:return 'Review date passed'
        if item['precision']=='month' and item['iso']:
            year,month=map(int,item['iso'].split('-')[:2])
            if (year,month)<(today.year,today.month):return 'Review month passed'
            return 'Review month not passed'
        if item['precision']=='term':return 'Term-based review date: manual confirmation needed'
    return 'Review date found: verify approval and content'

def review_policy(document,today=None):
    pages=document.get('pages') or [document.get('text','')]
    dates=extract_dates(pages)
    return {'url':document.get('url',''),'title':document.get('title') or document.get('link_title') or document.get('url',''),
            'dates':dates,'date_status':currency(dates,today),
            'note':'Date evidence is extracted from the document itself; approval and regulatory sufficiency require review.'}
