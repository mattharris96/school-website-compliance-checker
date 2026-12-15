"""Resumable, same-host HTML/PDF/DOCX crawler with document-first policy review."""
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
from docx import Document
from pypdf import PdfReader
from .policy_review import review_policy
from .external_documents import discover as discover_external, process as process_external

UA='SchoolPolicyAudit/0.5 (public website compliance evidence)'
TOPICS={'Contact details':['contact','telephone'],'Admissions':['admission'],'Behaviour policy':['behaviour policy'],'Complaints procedure':['complaint'],'Curriculum':['curriculum'],'Governance':['governor'],'SEND':['special educational needs','senco'],'Pupil premium':['pupil premium'],'PE and sport premium':['sport premium'],'Equality':['equality'],'Ofsted reports':['ofsted'],'School opening hours':['school hours'],'School uniform':['uniform'],'Charging and remissions':['charging'],'Financial information':['financial'],'Assessment results':['results'],'Safeguarding signposting':['safeguarding'],'Accessibility information':['accessibility']}
SOURCES={'maintained':'https://www.gov.uk/guidance/what-maintained-schools-must-publish-online','academy':'https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online','ofsted':'https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information'}
POLICY=re.compile(r'(?i)policy|policies|procedure|safeguarding|behaviour|complaints|attendance|admissions|charging|equality|anti.bullying|whistleblowing|first aid|data protection|uniform|medicines')

def validate(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.port not in (None,80,443):raise ValueError('Invalid URL or port')
    if p.hostname.lower()=='localhost' or p.hostname.lower().endswith(('.local','.internal')):raise ValueError('Local hostname blocked')
    ips=[ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(p.hostname,None,type=socket.SOCK_STREAM)]
    if not ips or any(not ip.is_global for ip in ips):raise ValueError('Non-public address blocked')
    return p

def kind(url,typ,raw):
    path=urlsplit(url).path.lower()
    if raw.lstrip().startswith(b'%PDF-') or 'application/pdf' in typ or path.endswith('.pdf'):return 'PDF'
    if raw.startswith(b'PK\x03\x04') and ('wordprocessingml' in typ or path.endswith('.docx')):return 'DOCX'
    if 'text/html' in typ:return 'HTML'
    return 'OTHER'

def initial(url,school_type):
    validate(url)
    return {'version':3,'url':url,'school_type':school_type,'pending':[url],'seen':[],'documents':[],'warnings':[],'images':[],'link_titles':{},'attempts':{},'external_links':[],'external_done':[],'external_remaining':0,'discovered':1,'complete':False}

def load(path,url,school_type):
    p=Path(path)
    if not p.exists():return initial(url,school_type)
    state=json.loads(p.read_text(encoding='utf-8'))
    if (state.get('version'),state.get('url'),state.get('school_type'))!=(3,url,school_type):raise ValueError('Old/incompatible checkpoint. Start fresh without resume_run_id.')
    return state

def save(state,path):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix('.tmp');temp.write_text(json.dumps(state),encoding='utf-8');temp.replace(p)

def enqueue(state,links,origin):
    known=set(state['pending'])|set(state['seen']);new=[]
    for link,title in links:
        link=urldefrag(link)[0];parsed=urlsplit(link)
        if parsed.hostname!=origin or parsed.scheme not in ('http','https') or parsed.port not in (None,80,443):continue
        if title and (link not in state['link_titles'] or len(title)>len(state['link_titles'][link])):state['link_titles'][link]=title[:250]
        if link in known:continue
        known.add(link);new.append(link)
    new.sort(key=lambda u:0 if ('/attachments/' in u or 'documents.asp' in u or u.lower().endswith(('.pdf','.docx'))) else 1)
    state['pending']=new+state['pending'];state['discovered']+=len(new)

def pdf_pages(raw):
    reader=PdfReader(BytesIO(raw),strict=False)
    if reader.is_encrypted:raise ValueError('Encrypted PDF')
    pages=[]
    for page in reader.pages[:120]:
        try: text=page.extract_text(extraction_mode='layout') or ''
        except (TypeError,ValueError):text=page.extract_text() or ''
        pages.append(text[:100000])
    return pages

def process(state,batch=100,seconds=900,delay=.15):
    origin=validate(state['url']).hostname;root=f'{urlsplit(state["url"]).scheme}://{origin}'
    deadline=time.monotonic()+seconds
    with httpx.Client(timeout=15,follow_redirects=False,trust_env=False,headers={'User-Agent':UA}) as client:
        try:r=client.get(root+'/robots.txt')
        except httpx.HTTPError as e:raise ValueError('robots.txt unavailable') from e
        if r.status_code in (401,403,429) or r.status_code>=500:raise ValueError('robots.txt restricted')
        robots=RobotFileParser();robots.parse(r.text.splitlines() if r.status_code==200 else [])
        count=0
        while state['pending'] and count<batch and time.monotonic()<deadline:
            url=state['pending'].pop(0)
            if url in state['seen']:continue
            try:validate(url)
            except (ValueError,OSError) as e:
                state['warnings'].append(f'Blocked URL {url}: {e}');state['seen'].append(url);continue
            if not robots.can_fetch(UA,url):
                state['warnings'].append(f'robots.txt disallowed {url}');state['seen'].append(url);continue
            time.sleep(delay);count+=1
            try:
                with client.stream('GET',url) as r:
                    if r.status_code in (301,302,303,307,308):
                        enqueue(state,[(urljoin(url,r.headers.get('location','')),state['link_titles'].get(url,''))],origin)
                        state['seen'].append(url);continue
                    if r.status_code in (429,500,502,503,504):
                        n=state['attempts'].get(url,0)+1;state['attempts'][url]=n
                        if n<=3:state['pending'].append(url);time.sleep(min(2**n,8))
                        else:state['warnings'].append(f'HTTP {r.status_code} after retries: {url}');state['seen'].append(url)
                        continue
                    if r.status_code!=200:
                        state['warnings'].append(f'HTTP {r.status_code}: {url}');state['seen'].append(url);continue
                    typ=r.headers.get('content-type','').lower();limit=8_000_000 if ('application/' in typ or '/attachments/' in url or 'documents.asp' in url) else 2_000_000
                    chunks=[];size=0
                    for part in r.iter_bytes():
                        size+=len(part)
                        if size>limit:raise ValueError('File exceeds size limit')
                        chunks.append(part)
                    raw=b''.join(chunks)
                filekind=kind(url,typ,raw);pages=[];links=[]
                if filekind=='PDF':
                    pages=pdf_pages(raw)
                    if not any(p.strip() for p in pages):state['warnings'].append(f'Image-only PDF needs OCR: {url}')
                elif filekind=='DOCX':
                    doc=Document(BytesIO(raw))
                    paragraphs=[p.text for p in doc.paragraphs]+[c.text for t in doc.tables for row in t.rows for c in row.cells]
                    pages=['\n'.join(paragraphs)[:400000]]
                    links=[(urljoin(url,rel.target_ref),'') for rel in doc.part.rels.values() if rel.reltype.endswith('/hyperlink')]
                elif filekind=='HTML':
                    soup=BeautifulSoup(raw,'html.parser')
                    links=[(urljoin(url,a.get('href','')),a.get_text(' ',strip=True)) for a in soup.select('a[href]')]
                    state['images'].extend({'page':url,'src':urljoin(url,img.get('src','')),'alt':img.get('alt','')[:120]} for img in soup.select('img[src]')[:200])
                    for t in soup(['script','style']):t.decompose()
                    pages=[soup.get_text(' ',strip=True)[:400000]]
                discover_external(state,links,origin)
                enqueue(state,links,origin)
                if filekind in ('HTML','PDF','DOCX'):
                    state['documents'].append({'url':url,'kind':filekind,'title':state['link_titles'].get(url,'').strip(), 'pages':pages,'text':' '.join(pages).lower()[:400000]})
                state['seen'].append(url)
            except Exception as e:
                state['warnings'].append(f'{url}: {type(e).__name__}: {str(e)[:140]}');state['seen'].append(url)
        state['complete']=not state['pending'] and not state.get('external_remaining',0)
        return count

def build_audit(state):
    docs=state['documents'];findings=[];policies=[]
    for area,terms in TOPICS.items():
        ev=[]
        for d in docs:
            positions=[d['text'].find(t) for t in terms];pos=next((i for i in positions if i>=0),-1)
            if pos>=0:ev.append({'url':d['url'],'type':d['kind'],'snippet':d['text'][max(0,pos-90):pos+220]})
            if len(ev)>=5:break
        findings.append({'area':area,'status':'potential_evidence' if ev else 'not_located','evidence':ev})
    for d in docs:
        # Only actual documents; HTML policy landing pages belong to publication review.
        if d['kind'] not in ('PDF','DOCX'):continue
        title=d.get('title','')
        first=' '.join(d.get('pages',[])[:1])[:500]
        if not (POLICY.search(title) or POLICY.search(first)):continue
        review=review_policy(d)
        policies.append({'url':d['url'],'title':title or review['title'],'date_evidence':[{'context':x['excerpt'],'date_text':x['date_text'],'page':x['page'],'label':x['label'],'precision':x['precision']} for x in review['dates']], 'review':review})
    candidates=[x for x in state['images'] if re.search(r'(?i)\b(pupil|child|children|class|student)\b',x['alt']+' '+x['src'])]
    return {'school_url':state['url'],'school_type':state['school_type'],'generated_utc':datetime.now(timezone.utc).isoformat(), 'pages_examined':sum(d['kind']=='HTML' for d in docs),'pdfs_examined':sum(d['kind']=='PDF' for d in docs),'docx_examined':sum(d['kind']=='DOCX' for d in docs),'findings':findings,'policy_documents':policies,'policy_reviews':[p['review'] for p in policies],'external_documents':{'discovered':len(state.get('external_links',[])),'processed':len(state.get('external_done',[])),'remaining':state.get('external_remaining',0),'extracted':sum(bool(d.get('external')) for d in docs)},'images_found':len(state['images']),'pupil_image_review_candidates':candidates[:100],'crawl_warnings':state['warnings'][:300], 'link_coverage':{'internal_links_discovered':state['discovered'],'urls_attempted':len(state['seen']),'remaining':len(state['pending']),'external_remaining':state.get('external_remaining',0),'limit_reached':not state['complete']},'sources':SOURCES}

def main():
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--type',choices=['maintained','academy'],default='maintained');p.add_argument('--state',default='reports/checkpoint.json');p.add_argument('--out',default='reports');p.add_argument('--batch-size',type=int,default=100);p.add_argument('--max-seconds',type=int,default=900)
    a=p.parse_args()
    if not 1<=a.batch_size<=250 or not 10<=a.max_seconds<=1800:p.error('Invalid scan budget')
    state=load(a.state,a.url,a.type);process(state,a.batch_size,a.max_seconds);process_external(state);state['complete']=not state['pending'] and not state.get('external_remaining',0);save(state,a.state)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    (out/'audit.json').write_text(json.dumps(build_audit(state),indent=2),encoding='utf-8')
    print('COMPLETE' if state['complete'] else f'INCOMPLETE: {len(state["pending"])} internal, {state.get("external_remaining",0)} external pending')
if __name__=='__main__':main()
