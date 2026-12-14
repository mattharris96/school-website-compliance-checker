"""Review extracted policy text with traceable page-level evidence, not filename matches."""
import re
from datetime import date, datetime

DATE = r'(?:\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+20\d{2}|\d{1,2}[/.\-]\d{1,2}[/.\-]20\d{2}|20\d{2}[/.\-]\d{1,2}[/.\-]\d{1,2}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d{2})'
LABELS = {'approval':'approved|adopted|ratified|date of approval|approval date','reviewed':'last reviewed|reviewed on|date reviewed|last review','next_review':'next review|review due|due for review|review date|date of next review','effective':'effective from|effective date|implemented|date issued|published on'}
RUBRICS = {
 'Safeguarding': [('responsibility',r'designated safeguarding lead|\bdsl\b'),('reporting',r'report(?:ing)? concerns?|disclosur(?:e|es)'),('referral',r'children.s social care|local authority|referral'),('allegations',r'allegations? against staff|low.level concerns?'),('staff training',r'safeguarding training|training for staff')],
 'Behaviour': [('expectations',r'behaviour expectations|expected behaviour|school rules'),('response',r'sanctions?|consequences?'),('bullying',r'bullying|anti.bullying'),('support',r'support|reasonable adjustments')],
 'Complaints': [('submission',r'raise a complaint|make a complaint|submit a complaint'),('stages',r'stage 1|stage one|informal stage'),('escalation',r'appeal|escalat|panel'),('timescales',r'working days|school days|timeframe')],
 'SEND': [('needs',r'special educational needs|\bsend\b'),('responsibility',r'\bsenco\b|sendco'),('provision',r'reasonable adjustments|provision|support'),('contact',r'contact|email|telephone')],
 'Admissions': [('arrangements',r'admission arrangements|admissions policy'),('applications',r'apply|application'),('allocation',r'oversubscri|allocation|priority'),('appeals',r'appeal')],
 'Equality': [('duties',r'equality act|public sector equality'),('objectives',r'equality objectives?'),('access',r'accessibility|reasonable adjustments')],
 'Attendance': [('absence',r'absence|attendance'),('reporting',r'report.*absen|notify.*absen'),('response',r'unauthorised|persistent absence')],
 'Charging': [('charges',r'charges?|charging'),('remissions',r'remissions?|waiv'),('activities',r'activities|trips|visits')],
}

def parse_date(value):
    value=value.strip().replace('.','/').replace('-','/')
    for fmt in ('%d %B %Y','%d %b %Y','%d/%m/%Y','%Y/%m/%d','%B %Y'):
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    return None

def dates_from_pages(pages):
    hits=[]
    for index,text in enumerate(pages,1):
        text=re.sub(r'\s+',' ',text)
        for label,expression in LABELS.items():
            for m in re.finditer(r'(?i)(?:'+expression+r')\s*(?:date|on|:|-|\s){0,18}\s*('+DATE+r')',text):
                raw=m.group(1);hits.append({'label':label,'date_text':raw,'iso_date':parse_date(raw),'page':index,'excerpt':text[max(0,m.start()-35):m.end()+35]})
            # Common table pattern: date in next cell / next line, within 90 chars.
            for m in re.finditer(r'(?i)(?:'+expression+r')\b',text):
                tail=text[m.end():m.end()+95]
                candidate=re.search(DATE,tail,re.I)
                if candidate and not any(h['page']==index and h['label']==label and h['date_text']==candidate.group() for h in hits):
                    hits.append({'label':label,'date_text':candidate.group(),'iso_date':parse_date(candidate.group()),'page':index,'excerpt':text[m.start():m.end()+candidate.end()]})
    return hits[:60]

def review_policy(document, today=None):
    today=today or date.today()
    pages=document.get('pages') or [document.get('text','')]
    title=(document.get('title','')+' '+document.get('url','')+' '+(pages[0][:300] if pages else '')).lower()
    category=next((name for name in RUBRICS if name.lower() in title),None)
    if not category:return None
    dates=dates_from_pages(pages)
    due=[d for d in dates if d['label']=='next_review' and d['iso_date']]
    expired=any(date.fromisoformat(d['iso_date'])<today for d in due)
    combined=' '.join(pages)
    checks=[]
    for name,pattern in RUBRICS[category]:
        match=re.search(pattern,combined,re.I)
        page=next((i for i,p in enumerate(pages,1) if re.search(pattern,p,re.I)),None)
        checks.append({'criterion':name,'status':'evidence_found' if match else 'not_established','page':page,'excerpt':combined[max(0,match.start()-60):match.end()+100] if match else ''})
    return {'url':document['url'],'category':category,'dates':dates,'date_status':'review_date_passed' if expired else ('review_date_found' if due else 'review_date_not_established'), 'criteria':checks,'content_status':'further_review' if any(c['status']=='not_established' for c in checks) else 'screening_criteria_located','note':'Screening only. Content accuracy, legal sufficiency, applicability and approval require expert verification.'}
