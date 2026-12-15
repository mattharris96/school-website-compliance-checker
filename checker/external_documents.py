"""Public Google Workspace and Microsoft document discovery/extraction.

Compatible with checker.resumable version 3: discover(state,...), process(state,...).
"""
import ipaddress
import socket
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
import httpx
from .google_workspace import fetch_google_document, supported_host as google_host, extract_file

MICROSOFT_HOSTS = {'1drv.ms', 'onedrive.live.com'}


def allowed_host(host):
    host = (host or '').lower().rstrip('.')
    return google_host(host) or host in MICROSOFT_HOSTS or host.endswith(('.sharepoint.com','.files.1drv.com','.storage.live.com'))


def validate_url(url):
    p = urlsplit(url)
    if p.scheme != 'https' or not allowed_host(p.hostname) or p.username or p.password or p.port not in (None,443):
        raise ValueError('Unsupported external document URL')
    addresses = socket.getaddrinfo(p.hostname, None, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('External host resolved to non-public IP')
    return p


def microsoft_download_url(url):
    p = validate_url(url)
    if p.hostname.endswith('.sharepoint.com') or p.hostname == 'onedrive.live.com':
        query = parse_qs(p.query)
        query['download'] = ['1']
        return urlunsplit((p.scheme,p.netloc,p.path,urlencode(query,doseq=True),''))
    return url


def fetch_microsoft_document(url, client=None):
    current = microsoft_download_url(url)
    own = client is None
    if own:
        client = httpx.Client(timeout=25,follow_redirects=False,trust_env=False)
    try:
        for _ in range(6):
            validate_url(current)
            with client.stream('GET',current) as response:
                if response.status_code in (301,302,303,307,308):
                    if not response.headers.get('location'):
                        raise ValueError('Redirect missing location')
                    current = urljoin(current,response.headers['location'])
                    continue
                if response.status_code in (401,403):
                    raise PermissionError('Microsoft document requires authentication')
                if response.status_code != 200:
                    raise ValueError(f'HTTP {response.status_code}')
                size=0;chunks=[]
                for chunk in response.iter_bytes():
                    size+=len(chunk)
                    if size>20_000_000:raise ValueError('Document exceeds download limit')
                    chunks.append(chunk)
            kind,pages=extract_file(b''.join(chunks))
            if not any(p.strip() for p in pages):raise ValueError('No extractable text; OCR required')
            return {'url':url,'download_url':current,'kind':kind,'pages':pages,
                    'text':' '.join(pages).lower()[:500000],'external':True,'provider':'microsoft'}
        raise ValueError('Too many redirects')
    finally:
        if own:client.close()


def fetch_document(url):
    p = urlsplit(url)
    if google_host(p.hostname):
        return fetch_google_document(url)
    return fetch_microsoft_document(url)


def discover(state,links,origin):
    state.setdefault('external_links',[])
    state.setdefault('external_done',[])
    known={item['url'] for item in state['external_links']}
    for url,title in links:
        p=urlsplit(url)
        if p.hostname==origin or p.scheme!='https' or not allowed_host(p.hostname) or url in known:
            continue
        state['external_links'].append({'url':url,'title':(title or 'External document')[:250]})
        known.add(url)
    done=set(state['external_done'])
    state['external_remaining']=sum(item['url'] not in done for item in state['external_links'])


def process(state,batch=50,downloader=fetch_document):
    state.setdefault('external_links',[])
    state.setdefault('external_done',[])
    state.setdefault('documents',[])
    state.setdefault('warnings',[])
    done=set(state['external_done'])
    count=0
    for item in state['external_links']:
        if count>=batch:break
        url=item['url']
        if url in done:continue
        try:
            doc=downloader(url)
            doc['title']=item.get('title','')
            doc['external']=True
            if not any(x.get('url')==url for x in state['documents']):
                state['documents'].append(doc)
        except Exception as exc:
            state['warnings'].append(f'External document inaccessible or unsupported: {url}: {type(exc).__name__}: {str(exc)[:160]}')
        done.add(url);count+=1
    state['external_done']=sorted(done)
    state['external_remaining']=sum(item['url'] not in done for item in state['external_links'])
    return count
