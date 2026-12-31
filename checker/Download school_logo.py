"""Find a public school's own website logo for the PDF cover.

No external search, tracking images, third-party hosts or private addresses.
If no suitable logo is found, the report remains text-only.
"""
import argparse
import ipaddress
import socket
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from PIL import Image as PILImage

MAX_IMAGE = 2_000_000

def public_host(host):
    if not host or host.lower() == 'localhost' or host.endswith(('.local','.internal')):
        return False
    try:
        return all(ipaddress.ip_address(info[4][0]).is_global for info in socket.getaddrinfo(host,None,type=socket.SOCK_STREAM))
    except (OSError, ValueError):
        return False

def safe_url(url, host):
    try:
        p = urlsplit(url)
        return p.scheme == 'https' and p.hostname == host and p.port in (None,443) and not p.username and not p.password
    except ValueError:
        return False

def candidates(html, base):
    soup = BeautifulSoup(html,'html.parser')
    found=[]
    for img in soup.find_all('img',src=True):
        src=urljoin(base,img['src'])
        descriptor=' '.join(str(img.get(x,'')) for x in ('alt','class','id','src')).lower()
        score=(10 if 'logo' in descriptor else 0)+(5 if 'crest' in descriptor else 0)+(3 if 'school' in descriptor else 0)
        if score:
            found.append((score,src))
    for meta in soup.find_all('meta'):
        if meta.get('property','').lower() == 'og:image' and meta.get('content'):
            found.append((2,urljoin(base,meta['content'])))
    return [url for _,url in sorted(found,key=lambda item:-item[0])]

def discover(url, output):
    p=urlsplit(url)
    host=p.hostname
    if not safe_url(url,host) or not public_host(host):
        return False
    # Disallow redirects so every connection stays on the approved host.
    with httpx.Client(timeout=12,follow_redirects=False,trust_env=False,headers={'User-Agent':'SchoolWebsiteComplianceChecker/0.7'}) as client:
        try:
            page=client.get(url)
            if page.status_code!=200 or len(page.content)>2_000_000:
                return False
            for candidate in candidates(page.text,url)[:12]:
                if not safe_url(candidate,host):
                    continue
                try:
                    with client.stream('GET',candidate) as response:
                        if response.status_code!=200:
                            continue
                        data=b''
                        for chunk in response.iter_bytes():
                            data+=chunk
                            if len(data)>MAX_IMAGE:
                                raise ValueError('Image too large')
                    image=PILImage.open(BytesIO(data))
                    if image.format not in ('PNG','JPEG','WEBP','GIF'):
                        continue
                    image.load()
                    if image.width<60 or image.height<60 or image.width/image.height>5:
                        continue
                    image.thumbnail((900,900))
                    if image.mode not in ('RGB','RGBA'):
                        image=image.convert('RGBA')
                    output=Path(output)
                    output.parent.mkdir(parents=True,exist_ok=True)
                    image.save(output,format='PNG')
                    return True
                except (OSError,ValueError,httpx.HTTPError):
                    continue
        except (OSError,ValueError,httpx.HTTPError):
            return False
    return False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',required=True)
    parser.add_argument('--output',default='reports/school-logo.png')
    args=parser.parse_args()
    print('School logo saved' if discover(args.url,args.output) else 'No suitable public logo located; text-only cover retained')

if __name__=='__main__':
    main()
