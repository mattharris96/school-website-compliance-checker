"""Bounded, evidence-first website audit. Not a legal determination."""
import argparse
import ipaddress
import json
import re
import socket
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader
from docx import Document
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from xml.sax.saxutils import escape

SOURCES = {
 'maintained': 'https://www.gov.uk/guidance/what-maintained-schools-must-publish-online',
 'academy': 'https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online',
 'ofsted': 'https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information',
}
# Discovery indicators, NOT individually verified legal obligations.
RULES = [
 ('Contact details', ['contact us','telephone','email address']),
 ('Admissions', ['admissions','admission arrangements']),
 ('Behaviour policy', ['behaviour policy','behavior policy']),
 ('Complaints procedure', ['complaints policy','complaints procedure']),
 ('Curriculum', ['curriculum','subjects taught']),
 ('Governance', ['governors','governance']),
 ('SEND', ['special educational needs','send information','senco']),
 ('Pupil premium', ['pupil premium']),
 ('PE and sport premium', ['sport premium','pe premium']),
 ('Equality', ['equality objectives','public sector equality']),
 ('Ofsted reports', ['ofsted report','ofsted']),
 ('School opening hours', ['opening hours','school hours']),
 ('School uniform', ['school uniform','uniform policy']),
 ('Charging and remissions', ['charging and remissions','charging policy']),
 ('Financial information', ['financial benchmarking','financial information']),
 ('Assessment results', ['performance tables','key stage 2 results','assessment results']),
 ('Safeguarding signposting', ['safeguarding','child protection']),
 ('Accessibility information', ['accessibility statement','accessibility']),
]
UA = 'SchoolWebsiteEvidenceAudit/0.2 (GitHub Actions; contact repository owner)'

def validate(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443):
        raise ValueError('Only public HTTP(S) websites on standard ports are permitted')
    if p.hostname.lower() == 'localhost' or p.hostname.lower().endswith(('.local','.internal')):
        raise ValueError('Local hostname blocked')
    ips=[ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(p.hostname,None,type=socket.SOCK_STREAM)]
    if not ips or not all(ip.is_global for ip in ips):
        raise ValueError('Non-public address blocked')
    return p

DATE_PATTERNS = [
    re.compile(r"(?i)\b(?:approved|adopted|ratified|reviewed|updated|issued|published|effective|next review|review due|review date)\s*(?:date|on|:|-)?\s*(\d{1,2}[ /.-]\d{1,2}[ /.-]20\d{2}|20\d{2}[/-]\d{1,2}[/-]\d{1,2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+20\d{2})"),
    re.compile(r"(?i)\b(?:approved|adopted|ratified|reviewed|updated|issued|published|effective|next review|review due|review date)\s*(?:date|on|:|-)?\s*(\d{1,2}\s+[a-z]+\s+20\d{2})"),
]
POLICY_TERMS = ('policy','procedure','safeguarding','send','complaints','behaviour','admissions','equality','curriculum','charging','privacy','attendance','anti-bullying')

def policy_dates(text):
    """Return labelled date excerpts, not unverified assertions of currency."""
    hits=[]
    for pattern in DATE_PATTERNS:
        for m in pattern.finditer(text[:250000]):
            hits.append({'date_text':m.group(1),'context':text[max(0,m.start()-45):m.end()+45].strip()})
            if len(hits)>=12:return hits
    return hits

def document_review(doc):
    url=doc['url']; text=doc['text']
    if not any(t in url.lower() for t in POLICY_TERMS) and not any(t in text[:700] for t in ('policy','procedure')):
        return None
    dates=policy_dates(text)
    return {'url':url,'format':doc['kind'],'date_evidence':dates,
            'currency_status':'manual_review_required',
            'note':'Dates are extracted as labelled text. Review cycle, approval authority and currentness cannot be certified automatically.' if dates else 'No explicit labelled policy dates found; inspect document manually.'}

def image_inventory(soup, page_url):
    found=[]
    for img in soup.select('img[src], img[data-src]'):
        src=img.get('src') or img.get('data-src') or ''
        if src.startswith('data:'):continue
        alt=img.get('alt','')
        found.append({'page':page_url,'image_url':urljoin(page_url,src),'alt':alt[:180],
                      'possible_pupil_image':bool(re.search(r'(?i)\b(pupil|student|child|children|class photo|school trip|year [0-9])\b',alt+' '+src)),
                      'assessment':'requires_visual_review'})
    return found

def detect_attachment_kind(url, content_type, raw):
    """Detect PDF/DOCX by signature, not extension: ASP downloads often have neither."""
    path=urlsplit(url).path.lower()
    typ=content_type.lower()
    if raw.lstrip()[:5]==b'%PDF-' or 'application/pdf' in typ or path.endswith('.pdf'):
        return 'PDF'
    if (raw[:4]==b'PK\x03\x04' and ('wordprocessingml' in typ or path.endswith('.docx'))):
        return 'DOCX'
    if 'text/html' in typ or raw.lstrip().lower().startswith((b'<!doctype html',b'<html')):
        return 'HTML'
    return 'OTHER'


def attachment_priority(link, label=''):
    path=urlsplit(link).path.lower()
    return bool(path.endswith(('.pdf','.docx')) or '/attachments/' in path or
                'documents.asp' in path or re.search(r'(?i)\b(pdf file|policy\.pdf|download policy)\b',label))

def audit(url, school_type='maintained', max_pages=80, max_pdfs=100):
    if school_type not in ('maintained','academy'):
        raise ValueError('Unsupported school type')
    origin=validate(url).hostname
    base=f'{urlsplit(url).scheme}://{origin}'
    robots=RobotFileParser()
    robots.set_url(base+'/robots.txt')
    # Fail closed if robots rules cannot be retrieved.
    with httpx.Client(timeout=12,follow_redirects=False,headers={'User-Agent':UA},trust_env=False) as client:
        try:
            r=client.get(base+'/robots.txt')
            if r.status_code==200:
                robots.parse(r.text.splitlines())
            elif r.status_code in (401,403,429) or r.status_code>=500:
                raise ValueError('robots.txt access denied or unavailable; audit stopped')
            else:
                robots.parse([])
        except httpx.HTTPError as exc:
            raise ValueError('Could not check robots.txt; audit stopped') from exc
        queue=[url]
        visited=set()
        documents=[]
        errors=[]
        images=[]
        discovered_links=set()
        pdf_count=0
        html_count=0
        attachment_count=0
        while queue and len(visited)<max_pages+max_pdfs+100:
            target=urldefrag(queue.pop(0))[0]
            if target in visited: continue
            if urlsplit(target).hostname != origin: continue
            try: validate(target)
            except (ValueError, OSError): continue
            if not robots.can_fetch(UA,target):
                errors.append(f'Blocked by robots.txt: {target}')
                continue
            visited.add(target)
            time.sleep(0.15)
            try:
                # Explicitly disable redirects and reject redirects instead of following them.
                with client.stream('GET',target) as response:
                    if response.status_code in (301,302,303,307,308):
                        loc=urljoin(target,response.headers.get('location',''))
                        if urlsplit(loc).hostname==origin and loc not in visited: queue.append(loc)
                        continue
                    if response.status_code!=200:
                        errors.append(f'HTTP {response.status_code}: {target}')
                        continue
                    typ=response.headers.get('content-type','').lower()
                    limit=8_000_000 if attachment_priority(target) or 'application/' in typ else 2_000_000
                    chunks=[]; size=0
                    for chunk in response.iter_bytes():
                        size+=len(chunk)
                        if size>limit: raise ValueError('File size limit exceeded')
                        chunks.append(chunk)
                    raw=b''.join(chunks)
                kind=detect_attachment_kind(target,typ,raw)
                if kind=='PDF' and pdf_count>=max_pdfs:
                    errors.append(f'PDF limit reached: {target}')
                    continue
                if kind=='HTML' and html_count>=max_pages:
                    errors.append(f'HTML page limit reached: {target}')
                    continue
                if kind=='PDF':
                    pdf_count+=1
                    reader=PdfReader(BytesIO(raw),strict=False)
                    if reader.is_encrypted:
                        errors.append(f'Encrypted PDF: {target}')
                        continue
                    text=' '.join((page.extract_text() or '') for page in reader.pages[:80])[:350000]
                    if not text.strip(): errors.append(f'PDF has no extractable text (OCR required): {target}')
                    documents.append({'url':target,'kind':'PDF','text':text.lower()})
                elif kind=='DOCX':
                    attachment_count+=1
                    word=Document(BytesIO(raw))
                    text=' '.join(p.text for p in word.paragraphs)[:350000]
                    documents.append({'url':target,'kind':'DOCX','text':text.lower()})
                elif kind=='HTML':
                    html_count+=1
                    soup=BeautifulSoup(raw,'html.parser')
                    for t in soup(['script','style']):t.decompose()
                    images.extend(image_inventory(soup,target))
                    text=soup.get_text(' ',strip=True)[:350000].lower()
                    documents.append({'url':target,'kind':'HTML','text':text})
                    priority_links=[]
                    normal_links=[]
                    for a in soup.select('a[href]'):
                        link=urldefrag(urljoin(target,a.get('href','')))[0]
                        p=urlsplit(link)
                        if p.hostname==origin and p.scheme in ('http','https'):
                            discovered_links.add(link)
                        if p.hostname==origin and p.scheme in ('http','https') and link not in visited and link not in queue:
                            if attachment_priority(link,a.get_text(' ',strip=True)):
                                priority_links.append(link)
                            else:
                                normal_links.append(link)
                    # Prefer document endpoints over unrelated navigation pages.
                    queue=priority_links+queue+normal_links
                    queue=list(dict.fromkeys(queue))[:600]
            except Exception as exc:
                errors.append(f'{target}: {type(exc).__name__}: {str(exc)[:140]}')
    findings=[]
    for title,terms in RULES:
        evidence=[]
        for doc in documents:
            match=next((re.search(re.escape(term),doc['text'],re.I) for term in terms if re.search(re.escape(term),doc['text'],re.I)),None)
            if match:
                snippet=doc['text'][max(0,match.start()-90):match.end()+150]
                evidence.append({'url':doc['url'],'type':doc['kind'],'snippet':snippet})
            if len(evidence)>=4:break
        findings.append({'area':title,'status':'potential_evidence' if evidence else 'not_located', 'evidence':evidence,'requires_human_review':True,'source':SOURCES[school_type]})
    policies=[r for doc in documents if (r:=document_review(doc))]
    image_candidates=[i for i in images if i['possible_pupil_image']]
    ux={'pages_with_title':None,'images_missing_alt':None,'broken_links':'not_tested','keyboard_access':'not_tested','contrast':'not_tested','mobile_responsiveness':'not_tested'}
    return {'school_url':url,'school_type':school_type,'generated_utc':datetime.now(timezone.utc).isoformat(),'pages_examined':sum(d['kind']=='HTML' for d in documents),'pdfs_examined':sum(d['kind']=='PDF' for d in documents),'docx_examined':sum(d['kind']=='DOCX' for d in documents),'attachment_urls':[d['url'] for d in documents if d['kind'] in ('PDF','DOCX')],'findings':findings,'policy_documents':policies,'images_found':len(images),'pupil_image_review_candidates':image_candidates[:100],'image_notice':'Image inventory is not computer-vision identification. No determination that any image depicts a child. If identifiable pupils appear, review consent, lawful basis, safeguarding and retention; consider removal or restricted access to reduce reuse and AI scraping exposure.','link_coverage':{'internal_links_discovered':len(discovered_links),'urls_attempted':len(visited),'limit_reached':bool(queue) or html_count>=max_pages or pdf_count>=max_pdfs,'note':'Bounded crawl; not every link is necessarily checked.'},'crawl_warnings':errors[:100],'ux':ux,'sources':SOURCES,'limitations':'Evidence discovery, not legal certification or an Ofsted judgement. Applicability, completeness, accuracy, currency, UX accessibility and linked external sites require further assessment. Image-only PDFs require OCR.'}

def make_pdf(result, path):
    styles=getSampleStyleSheet()
    doc=SimpleDocTemplate(str(path),pagesize=(595,842),rightMargin=44,leftMargin=44,topMargin=45,bottomMargin=45)
    story=[Paragraph('School website evidence review',styles['Title']),Spacer(1,12)]
    for key in ('school_url','school_type','generated_utc','pages_examined','pdfs_examined','docx_examined'):
        story.append(Paragraph(f'<b>{escape(key.replace("_"," ").title())}:</b> {escape(str(result.get(key, 0)))}',styles['BodyText']))
    story.extend([Spacer(1,12),Paragraph('<b>Important limitations</b>',styles['Heading2']),Paragraph(escape(result['limitations']),styles['BodyText']),Spacer(1,12),Paragraph('Publication evidence indicators',styles['Heading2'])])
    for f in result['findings']:
        parts=[Paragraph(escape(f['area'])+' - '+escape(f['status'].replace('_',' ')),styles['Heading3'])]
        if f['evidence']:
            for ev in f['evidence'][:3]:
                parts.append(Paragraph('<b>'+escape(ev['type'])+'</b> '+escape(ev['url']),styles['BodyText']))
                parts.append(Paragraph(escape(ev['snippet'][:220]),styles['BodyText']))
        else:parts.append(Paragraph('No matching text found within the crawl limits. This is not proof of absence.',styles['BodyText']))
        parts.append(Paragraph('Manual verification required. Source: '+escape(f['source']),styles['BodyText']))
        story.extend(parts+[Spacer(1,7)])
    story.append(Paragraph('Attachment inventory',styles['Heading2']))
    for link in result.get('attachment_urls',[]):
        story.append(Paragraph(escape(link),styles['BodyText']))
    story.append(Paragraph('Policy document dates and review status',styles['Heading2']))
    for policy in result.get('policy_documents',[]):
        story.append(Paragraph(escape(policy['url']),styles['BodyText']))
        story.append(Paragraph('Currency: manual review required. '+escape('; '.join(d['context'][:110] for d in policy['date_evidence'][:3]) or 'No labelled dates found.'),styles['BodyText']))
    story.append(Paragraph('Images and safeguarding information',styles['Heading2']))
    story.append(Paragraph(f"Images discovered: {result.get('images_found',0)}; text/filename pupil-image review candidates: {len(result.get('pupil_image_review_candidates',[]))}. No visual identification was performed.",styles['BodyText']))
    story.append(Paragraph(escape(result.get('image_notice','')),styles['BodyText']))
    for item in result.get('pupil_image_review_candidates',[])[:25]:
        story.append(Paragraph(escape(item['page']+' : '+item['image_url']),styles['BodyText']))
    story.append(Paragraph('Link coverage',styles['Heading2']))
    story.append(Paragraph(escape(str(result.get('link_coverage',{}))),styles['BodyText']))
    story.append(Paragraph('UX and accessibility review',styles['Heading2']))
    story.append(Paragraph('Automated UX/accessibility audit is not implemented in this release. Do not interpret missing results as a pass. Perform WCAG 2.2 AA, mobile, navigation, readability and keyboard testing separately.',styles['BodyText']))
    story.append(Paragraph('Crawl warnings',styles['Heading2']))
    for err in result['crawl_warnings'][:30]:story.append(Paragraph(escape(err),styles['BodyText']))
    story.append(Paragraph('Primary references',styles['Heading2']))
    for key,value in result['sources'].items():story.append(Paragraph(escape(key)+': '+escape(value),styles['BodyText']))
    doc.build(story)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--url',required=True)
    ap.add_argument('--type',choices=['maintained','academy'],default='maintained')
    ap.add_argument('--out',default='reports')
    args=ap.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    result=audit(args.url,args.type)
    (out/'audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    make_pdf(result,out/'compliance-evidence-report.pdf')
    print(f"Created report: {out/'compliance-evidence-report.pdf'}")
if __name__=='__main__':main()
