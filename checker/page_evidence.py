"""Evidence enrichment for public school pages, without altering crawler/checks.

Run after resumable crawl and before the human report:
 python -m checker.page_evidence --input reports/audit.json --output reports/audit-enriched.json
"""
from __future__ import annotations
import argparse
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag

import httpx
from bs4 import BeautifulSoup

UA = 'SchoolWebsiteComplianceChecker/0.8 (public publication evidence)'
MAX_HTML = 2_000_000
TOPIC_TERMS = {
    'Contact details': ('contact details', 'contact us', 'contact'),
    'School opening hours': ('our school day', 'school day', 'opening hours', 'school hours'),
    'Admissions': ('admissions', 'admission arrangements'),
    'School uniform': ('school uniform', 'uniform policy'),
    'Governance': ('governor information', 'governors', 'governance'),
    'Curriculum': ('curriculum',),
    'SEND': ('special educational needs', 'send', 'sen information'),
    'Pupil premium': ('pupil premium',),
    'PE and sport premium': ('physical education and sports funding', 'sport premium'),
    'Financial information': ('financial information',),
    'Ofsted reports': ('ofsted report',),
    'Complaints procedure': ('complaints',),
    'Safeguarding signposting': ('safeguarding',),
    'Assessment results': ('performance data', 'assessment information', 'results'),
    'Equality': ('equality',),
    'Accessibility information': ('accessibility',),
    'Charging and remissions': ('charging and remissions',),
    'Behaviour policy': ('behaviour',),
    'Remote education': ('remote education',),
}

def public_host(host):
    if not host or host in ('localhost',) or host.endswith(('.local', '.internal')):
        return False
    try:
        ips = [ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]
        return bool(ips) and all(ip.is_global for ip in ips)
    except (ValueError, OSError):
        return False

def same_site(url, host):
    try:
        p = urlsplit(url)
        return p.scheme == 'https' and p.hostname == host and p.port in (None, 443) and not p.username and not p.password
    except ValueError:
        return False

def fetch_html(client, url, host):
    if not same_site(url, host):
        return None
    try:
        with client.stream('GET', url) as response:
            if response.status_code != 200 or 'text/html' not in response.headers.get('content-type', '').lower():
                return None
            content = bytearray()
            for part in response.iter_bytes():
                content.extend(part)
                if len(content) > MAX_HTML:
                    return None
        return BeautifulSoup(bytes(content), 'html.parser')
    except (httpx.HTTPError, OSError, ValueError):
        return None

def candidate_links(soup, base, host):
    candidates = {area: [] for area in TOPIC_TERMS}
    for a in soup.select('a[href]'):
        url = urldefrag(urljoin(base, a.get('href', '')))[0]
        if not same_site(url, host):
            continue
        text = a.get_text(' ', strip=True).lower()
        path = urlsplit(url).path.lower().replace('-', ' ')
        for area, terms in TOPIC_TERMS.items():
            if any(term in text or term in path for term in terms):
                if url not in candidates[area]:
                    candidates[area].append(url)
    return candidates

def main_content(soup):
    # Work on a copy to preserve the original link metadata.
    clone = BeautifulSoup(str(soup), 'html.parser')
    for tag in clone.select('script,style,nav,header,footer,aside,form,[role="navigation"],.breadcrumb,.breadcrumbs,.cookie-banner'):
        tag.decompose()
    root = clone.select_one('main, [role="main"], article, #content, .main-content') or clone.body or clone
    return root.get_text('\n', strip=True)

def contact_facts(soup):
    text = main_content(soup)
    # Read labeled fields from the page itself, not from inspection PDFs.
    lines = [re.sub(r'\s+', ' ', x).strip() for x in text.splitlines() if x.strip()]
    whole = '\n'.join(lines)
    emails = list(dict.fromkeys(re.findall(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', whole)))
    for a in soup.select('a[href^="mailto:"]'):
        email = a['href'][7:].split('?', 1)[0].strip()
        if email and email not in emails:
            emails.append(email)
    phone = re.search(r'(?im)^\s*(?:telephone|tel|phone)\s*:\s*(\+?\d[\d\s()-]{8,20}\d)', whole)
    address = []
    for i, line in enumerate(lines):
        if re.match(r'(?i)^address\s*:', line):
            address = [line.split(':', 1)[1].strip()]
            for follow in lines[i+1:i+8]:
                if re.match(r'(?i)^(telephone|tel|email|senco|arc lead|office|contact)\b', follow):
                    break
                address.append(follow)
            break
    # Labels for named roles; do not infer roles from the person's name.
    senco = re.search(r'(?im)^\s*SENCO\s*:\s*(.+)$', whole)
    arc = re.search(r'(?im)^\s*ARC Lead\s*:\s*(.+)$', whole)
    office = next((line for line in lines if re.search(r'(?i)\b(?:office|reception)\b.*\b(?:questions|appointments|enquiries)\b', line)), '')
    return {
        'address': ', '.join(x for x in address if x)[:240],
        'telephone': re.sub(r'\s+', ' ', phone.group(1)).strip() if phone else '',
        'emails': emails[:8],
        'senco': senco.group(1).strip()[:100] if senco else '',
        'arc_lead': arc.group(1).strip()[:100] if arc else '',
        'office_note': office[:300],
    }

def contact_summary(facts):
    parts = []
    if facts['address']:
        parts.append('The school publishes its address as ' + facts['address'].rstrip('.') + '.')
    if facts['telephone']:
        parts.append('The telephone number is ' + facts['telephone'] + '.')
    if facts['emails']:
        parts.append('Published email contacts include ' + ', '.join(facts['emails']) + '.')
    if facts['senco']:
        parts.append('The named SENCO is ' + facts['senco'].rstrip('.') + '.')
    if facts['arc_lead']:
        parts.append('The ARC Lead is ' + facts['arc_lead'].rstrip('.') + '.')
    if facts['office_note']:
        parts.append(facts['office_note'].rstrip('.') + '.')
    return ' '.join(parts)

def hours_summary(soup):
    text = main_content(soup)
    times = re.findall(r'\b(?:[01]?\d|2[0-3])[:.]\d{2}\s*(?:am|pm)?\b', text, re.I)
    weekly = re.search(r'\b\d{2}(?:\.\d+)?\s*hours\s*(?:per|a)\s*week\b', text, re.I)
    if len(times) < 2:
        return ''
    return 'The school-day page states times including ' + ' and '.join(times[:2]) + (', and ' + weekly.group(0) if weekly else '') + '. These times should be checked against the compulsory school day.'

def enrich(data, fetch=fetch_html, client=None):
    """Return enriched copy. Never downgrade or erase original evidence."""
    result = json.loads(json.dumps(data))
    base = result.get('school_url', '').rstrip('/')
    host = urlsplit(base).hostname
    if not same_site(base, host) or not public_host(host):
        raise ValueError('A public HTTPS school URL is required')
    owned = client is None
    if owned:
        client = httpx.Client(timeout=12, follow_redirects=False, trust_env=False, headers={'User-Agent': UA})
    try:
        home = fetch(client, base, host)
        if home is None:
            return result
        discovered = candidate_links(home, base, host)
        for finding in result.get('findings', []):
            area = finding.get('area', '')
            urls = discovered.get(area, [])[:5]
            for url in urls:
                page = fetch(client, url, host)
                if page is None:
                    continue
                summary = ''
                facts = None
                if area == 'Contact details':
                    facts = contact_facts(page)
                    summary = contact_summary(facts)
                    # Contact details require more than a navigation keyword.
                    if not (facts['address'] and facts['telephone'] and facts['emails']):
                        continue
                elif area == 'School opening hours':
                    summary = hours_summary(page)
                # Other topics retain discovered page links; don't invent summaries.
                if not summary and area in ('Contact details', 'School opening hours'):
                    continue
                finding.setdefault('evidence', []).insert(0, {'url':url,'type':'HTML','source':'dedicated_page'})
                if summary:
                    finding['verified_summary'] = summary
                    finding['status'] = 'found'
                    if facts:
                        finding['structured_facts'] = facts
                break
    finally:
        if owned:
            client.close()
    return result

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', default='reports/audit.json')
    ap.add_argument('--output', default='reports/audit-enriched.json')
    args = ap.parse_args()
    result = enrich(json.loads(Path(args.input).read_text(encoding='utf-8')))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Enriched audit saved:', out)
if __name__ == '__main__':
    main()
