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
    'Governance': ('governor information', 'governors', 'governance', 'governing body', 'how governing body is made up', 'membership', 'pecuniary', 'declaration of interests', 'register of interests', 'business interests', 'attendance at meetings', 'governor attendance'),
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

def deep_discovery(base, host, fetch, client, max_pages=180, max_depth=4):
    """Bounded same-host breadth-first traversal, including links with query strings.

    Returns cached HTML and candidate URLs; never assumes homepage links are exhaustive.
    """
    from collections import deque
    queue = deque([(base, 0)])
    seen = set()
    cache = {}
    found = {area: [] for area in TOPIC_TERMS}
    while queue and len(seen) < max_pages:
        url, depth = queue.popleft()
        if url in seen or not same_site(url, host):
            continue
        seen.add(url)
        page = fetch(client, url, host)
        cache[url] = page
        if page is None:
            continue
        for area, links in candidate_links(page, url, host).items():
            for link in links:
                if link not in found[area]:
                    found[area].append(link)
        if depth >= max_depth:
            continue
        for anchor in page.select('a[href]'):
            next_url = urldefrag(urljoin(url, anchor.get('href', '')))[0]
            if same_site(next_url, host) and next_url not in seen:
                queue.append((next_url, depth + 1))
    return cache, found


def governance_facts(soup):
    text = main_content(soup)
    count = re.search(r'(?i)governing body has\s+(\w+)\s+members', text)
    tables = soup.select('table')
    members = []
    for table in tables:
        rows = table.select('tr')
        if not rows:
            continue
        header = ' '.join(c.get_text(' ', strip=True) for c in rows[0].select('th,td')).lower()
        if not ('name' in header and ('type' in header or 'term' in header)):
            continue
        for row in rows[1:]:
            cells = [c.get_text(' ', strip=True) for c in row.select('th,td')]
            if cells and cells[0] and len(cells) >= 2:
                members.append(cells)
    interest_rows = []
    for table in tables:
        rows = table.select('tr')
        if not rows:
            continue
        header = ' '.join(c.get_text(' ', strip=True) for c in rows[0].select('th,td')).lower()
        if 'interest' in header and ('governor' in header or 'name' in header):
            interest_rows.extend([[c.get_text(' ', strip=True) for c in row.select('th,td')]
                                  for row in rows[1:] if len(row.select('th,td')) >= 2])
    return {'structure': count.group(0) if count else '', 'members': members[:50], 'interests': interest_rows[:50]}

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

def substantive_blocks(soup, area, dedicated=False):
    """Extract topic-relevant complete statements, excluding site chrome.

    These are supporting observations, not legal compliance decisions.
    """
    clone = BeautifulSoup(str(soup), 'html.parser')
    for tag in clone.select('script,style,nav,header,footer,aside,form,[role="navigation"],.breadcrumb,.breadcrumbs,.cookie-banner'):
        tag.decompose()
    root = clone.select_one('main,[role="main"],article,#content,.main-content') or clone.body or clone
    terms = TOPIC_TERMS.get(area, ())
    selected = []
    for tag in root.select('p,li,td,th,h2,h3,h4'):
        # Only leaf-ish content: nested list/table wrappers duplicate text.
        if tag.find(['p','li','td','th','h2','h3','h4']):
            continue
        text = re.sub(r'\s+', ' ', tag.get_text(' ', strip=True)).strip()
        if not 55 <= len(text) <= 700:
            continue
        low = text.casefold()
        if not dedicated and not any(term in low for term in terms):
            continue
        if any(noise in low for noise in ('skip to content','cookie settings','all rights reserved','view sitemap','pdf file')):
            continue
        if text[-1] not in '.!?':
            continue
        if text not in selected:
            selected.append(text)
        if len(selected) == 3:
            break
    return selected


def topic_summary(soup, area, dedicated=False):
    blocks = substantive_blocks(soup, area, dedicated=dedicated)
    if not blocks:
        return ''
    # Preserve original meaning: no arbitrary grammatical paraphrasing of
    # partial extracts. The prose identifies the source and quotes complete
    # relevant statements only.
    return 'The school publishes the following information: ' + ' '.join(blocks)[:1200]

def enrich(data, fetch=fetch_html, client=None):
    """Apply the same dedicated-page review to every publication topic.

    Preserve existing findings and all PDF/DOCX/Google policy review evidence.
    Never certify a statutory requirement from a topic keyword alone.
    """
    result = json.loads(json.dumps(data))
    base = result.get('school_url', '').rstrip('/')
    host = urlsplit(base).hostname
    if not same_site(base, host) or not public_host(host):
        raise ValueError('A public HTTPS school URL is required')
    owned = client is None
    if owned:
        client = httpx.Client(timeout=12, follow_redirects=False, trust_env=False,
                              headers={'User-Agent': UA})
    try:
        cache, discovered = deep_discovery(base, host, fetch, client)
        if cache.get(base) is None:
            return result
        for finding in result.get('findings', []):
            area = finding.get('area', '')
            if area not in TOPIC_TERMS:
                continue
            # Include HTML evidence links already found by the main crawler.
            # Prefer links with a topic-specific path to generic home pages.
            urls = list(discovered.get(area, []))
            for e in finding.get('evidence', []):
                if not isinstance(e, dict) or e.get('type') != 'HTML':
                    continue
                u = e.get('url', '')
                if same_site(u, host) and u != base and u not in urls:
                    path = urlsplit(u).path.lower().replace('-', ' ')
                    if any(term in path for term in TOPIC_TERMS[area]):
                        urls.append(u)
            for url in (sorted(urls, key=lambda u: ('governing' not in u.lower(), 'governor' not in u.lower())) if area == 'Governance' else urls)[:100]:
                if url not in cache:
                    cache[url] = fetch(client, url, host)
                page = cache[url]
                if page is None:
                    continue
                facts = None
                if area == 'Contact details':
                    facts = contact_facts(page)
                    summary = contact_summary(facts)
                    sufficient = bool(facts['address'] and facts['telephone'] and facts['emails'])
                elif area == 'School opening hours':
                    summary = hours_summary(page)
                    sufficient = False  # Start/end times alone do not prove weekly hours.
                else:
                    # The link text/path has already established topic context.
                    # Read substantive paragraphs even if they do not repeat
                    # the topic keyword in every sentence.
                    summary = topic_summary(page, area, dedicated=True)
                    sufficient = False  # A relevant paragraph is not full statutory compliance.
                if area == 'Governance':
                    governance = governance_facts(page)
                    if governance['members'] or governance['structure'] or governance['interests']:
                        previous = finding.get('governance_evidence', {})
                        finding['governance_evidence'] = {
                            'structure': governance['structure'] or previous.get('structure', ''),
                            'members': governance['members'] or previous.get('members', []),
                            'interests': governance['interests'] or previous.get('interests', []),
                            'url': url if governance['members'] else previous.get('url', url),
                            'interests_url': url if governance['interests'] else previous.get('interests_url', ''),
                        }
                        if governance['members']:
                            summary = ('The governing body membership is published, with ' +
                                       str(len(governance['members'])) + ' named entries and associated roles or terms. ' + summary)
                if not summary:
                    continue
                evidence = finding.setdefault('evidence', [])
                if not any(e.get('url') == url and e.get('source') == 'dedicated_page' for e in evidence if isinstance(e, dict)):
                    evidence.insert(0, {'url': url, 'type': 'HTML', 'source': 'dedicated_page'})
                if len(summary) > len(finding.get('verified_summary', '')):
                    finding['verified_summary'] = summary
                finding['evidence_review_status'] = 'substantive_content_found'
                if sufficient:
                    finding['status'] = 'found'
                elif finding.get('status') == 'not_located':
                    finding['status'] = 'needs_clarification'
                if facts:
                    finding['structured_facts'] = facts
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
