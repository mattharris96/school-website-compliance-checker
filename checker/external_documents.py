"""Public external policy downloads. Strict provider allowlist; no auth bypass."""
import ipaddress
import re
import socket
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
import httpx
from docx import Document
from pypdf import PdfReader

MAX_BYTES = 15_000_000
MAX_REDIRECTS = 5
USER_AGENT = 'SchoolWebsiteComplianceChecker/0.8'


def allowed_host(host):
    if not host:return False
    host=host.lower().rstrip('.')
    return host in {'docs.google.com','drive.google.com','1drv.ms','onedrive.live.com','drive.usercontent.google.com'} or host.endswith(('.sharepoint.com','.files.1drv.com','.storage.live.com','.googleusercontent.com'))


def validate_external_url(url):
    p=urlsplit(url)
    if p.scheme!='https' or not allowed_host(p.hostname) or p.username or p.password or p.port not in (None,443):
        raise ValueError('Unsupported or unsafe external document URL')
    addresses=socket.getaddrinfo(p.hostname,None,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('External host resolved to non-public IP')
    return p


def download_url(url):
    p=validate_external_url(url);host=p.hostname.lower()
    match=re.match(r'^/document/d/([\w-]+)',p.path)
    if host=='docs.google.com' and match:
        return f'https://docs.google.com/document/d/{match.group(1)}/export?format=pdf'
    if host=='drive.google.com':
        match=re.match(r'^/file/d/([\w-]+)',p.path)
        ident=match.group(1) if match else parse_qs(p.query).get('id',[None])[0]
        if ident:return 'https://drive.google.com/uc?'+urlencode({'export':'download','id':ident})
    if host.endswith('.sharepoint.com') or host=='onedrive.live.com':
        query=parse_qs(p.query);query['download']=['1']
        return urlunsplit((p.scheme,p.netloc,p.path,urlencode(query,doseq=True),''))
    return url


def extract(content):
    if content.lstrip().startswith(b'%PDF-'):
        reader=PdfReader(BytesIO(content),strict=False)
        if reader.is_encrypted:raise ValueError('Encrypted PDF')
        pages=[]
        for page in reader.pages[:120]:
            try:pages.append((page.extract_text(extraction_mode='layout') or '')[:100000])
            except (TypeError,ValueError):pages.append((page.extract_text() or '')[:100000])
        return 'PDF',pages
    if content.startswith(b'PK\x03\x04'):
        try:
            doc=Document(BytesIO(content))
        except Exception as exc:raise ValueError('Unsupported ZIP document, not DOCX') from exc
        text='\n'.join([p.text for p in doc.paragraphs]+[c.text for t in doc.tables for row in t.rows for c in row.cells])
        return 'DOCX',[text[:400000]]
    raise ValueError('Not a downloadable PDF or DOCX; may require authentication or unsupported export')


def fetch_document(url,client=None):
    current=download_url(url);own=client is None
    if own:client=httpx.Client(timeout=20,follow_redirects=False,trust_env=False,headers={'User-Agent':USER_AGENT})
    try:
        for _ in range(MAX_REDIRECTS+1):
            validate_external_url(current)
            with client.stream('GET',current) as response:
                if response.status_code in (301,302,303,307,308):
                    if not response.headers.get('location'):raise ValueError('Redirect missing location')
                    current=urljoin(current,response.headers['location']);continue
                if response.status_code in (401,403):raise PermissionError('Document is not publicly accessible')
                if response.status_code!=200:raise ValueError(f'HTTP {response.status_code}')
                size=0;chunks=[]
                for chunk in response.iter_bytes():
                    size+=len(chunk)
                    if size>MAX_BYTES:raise ValueError('External document exceeds size limit')
                    chunks.append(chunk)
            kind,pages=extract(b''.join(chunks))
            if not any(p.strip() for p in pages):raise ValueError('No extractable text; OCR required')
            return {'url':url,'download_url':current,'kind':kind,'pages':pages,'text':' '.join(pages).lower()[:400000],'external':True}
        raise ValueError('Too many redirects')
    finally:
        if own:client.close()


def discover(state,links,origin):
    state.setdefault('external_links',[]);state.setdefault('external_done',[])
    known={x['url'] for x in state['external_links']}
    for url,title in links:
        p=urlsplit(url)
        if p.hostname==origin or p.scheme!='https' or not allowed_host(p.hostname) or url in known:continue
        state['external_links'].append({'url':url,'title':title[:250] if title else 'External document'})
        known.add(url)
    state['external_remaining']=sum(x['url'] not in state['external_done'] for x in state['external_links'])


def process(state,batch=50,downloader=fetch_document):
    state.setdefault('external_links',[]);state.setdefault('external_done',[])
    done=set(state['external_done']);count=0
    for item in state['external_links']:
        if count>=batch:break
        url=item['url']
        if url in done:continue
        try:
            doc=downloader(url);doc['title']=item.get('title','');doc['external']=True
            if not any(x['url']==url for x in state['documents']):state['documents'].append(doc)
        except Exception as exc:
            state['warnings'].append(f'External document inaccessible or unsupported: {url}: {type(exc).__name__}: {str(exc)[:140]}')
        done.add(url);count+=1
    state['external_done']=sorted(done)
    state['external_remaining']=sum(x['url'] not in done for x in state['external_links'])
    return count
