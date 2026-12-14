"""Extract conservative school branding from public HTML and same-host CSS."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import httpx
from bs4 import BeautifulSoup

DEFAULT={'school_name':'School website','primary':'#17394F','accent':'#087D85','source':'fallback'}
COLOR=re.compile(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b')

def normalize_color(value):
    if not value:return None
    value=value.lower()
    if re.fullmatch(r'#[0-9a-f]{3}',value):value='#'+''.join(c*2 for c in value[1:])
    return value if re.fullmatch(r'#[0-9a-f]{6}',value) else None

def luminance(value):
    vals=[int(value[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in vals]
    return .2126*linear[0]+.7152*linear[1]+.0722*linear[2]

def suitable(value):
    value=normalize_color(value)
    return bool(value and .018<luminance(value)<.25)

def school_name(soup,host):
    for selector,attribute in [('meta[property="og:site_name"]','content'),('header .school-name',None),('.school-name',None),('header h1',None),('h1',None),('title',None)]:
        node=soup.select_one(selector)
        if node:
            text=node.get(attribute,'') if attribute else node.get_text(' ',strip=True)
            text=re.split(r'\s+[|–-]\s+',text)[0].strip()
            if 4<=len(text)<=100 and text.lower() not in ('home','welcome','policies'):return text
    return host.replace('www.','')

def parse_branding(html,css='',host='school.example'):
    soup=BeautifulSoup(html,'html.parser')
    name=school_name(soup,host)
    candidates=[]
    for node in soup.select('meta[name="theme-color"], meta[name="msapplication-TileColor"]'):
        candidates.append(node.get('content',''))
    for match in re.finditer(r'(?i)(?:--(?:primary|brand|school|accent)[\w-]*|background-color|color)\s*:\s*(#[0-9a-f]{3,6})\b',css):
        candidates.append(match.group(1))
    candidates+=COLOR.findall(css)[:300]
    counts=Counter(c for x in candidates if (c:=normalize_color(x)) and suitable(c))
    primary=next((normalize_color(x) for x in candidates[:3] if suitable(x)),None)
    if not primary and counts:primary=counts.most_common(1)[0][0]
    primary=primary or DEFAULT['primary']
    accent=next((c for c,_ in counts.most_common() if c!=primary),DEFAULT['accent'])
    return {'school_name':name,'primary':primary,'accent':accent,'source':'website' if counts or any(suitable(x) for x in candidates) else 'fallback'}

def fetch_branding(url):
    from .resumable import validate
    host=validate(url).hostname
    with httpx.Client(timeout=12,follow_redirects=False,trust_env=False,headers={'User-Agent':'SchoolSiteAuditBranding/0.1'}) as client:
        response=client.get(url)
        if response.status_code!=200 or 'text/html' not in response.headers.get('content-type',''):raise ValueError('HTML branding page unavailable')
        html=response.text[:1_000_000]
        soup=BeautifulSoup(html,'html.parser')
        css='\n'.join(node.get_text(' ',strip=True) for node in soup.select('style'))[:100000]
        for link in soup.select('link[rel~="stylesheet"][href]')[:5]:
            target=urljoin(url,link['href'])
            if urlsplit(target).hostname!=host:continue
            validate(target)
            try:
                r=client.get(target)
                if r.status_code==200 and len(r.content)<500000:css+='\n'+r.text
            except httpx.HTTPError:pass
        result=parse_branding(html,css,host)
        result['source_url']=url
        return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--url',required=True);ap.add_argument('--out',required=True)
    args=ap.parse_args()
    try:result=fetch_branding(args.url)
    except Exception as exc:result={**DEFAULT,'source_note':f'Website branding unavailable: {type(exc).__name__}'}
    p=Path(args.out);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(result,indent=2),encoding='utf-8')
if __name__=='__main__':main()
