"""Extract publicly exportable Google Docs, Slides, Sheets and Drive files.

Only public exports are supported. No authentication bypass or browser automation.
"""
import ipaddress
import re
import socket
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import httpx
from docx import Document
from pypdf import PdfReader

MAX_BYTES = 20_000_000
MAX_PAGES = 150
HOSTS = {'docs.google.com', 'drive.google.com', 'drive.usercontent.google.com'}
REDIRECT_SUFFIXES = ('.googleusercontent.com',)


def supported_host(host):
    host = (host or '').lower().rstrip('.')
    return host in HOSTS or any(host.endswith(s) for s in REDIRECT_SUFFIXES)


def check_url(url, resolver=socket.getaddrinfo):
    p = urlsplit(url)
    if p.scheme != 'https' or not supported_host(p.hostname) or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Unsupported or unsafe Google document URL')
    addresses = resolver(p.hostname, None, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Document host resolved to non-public IP')
    return p


def export_candidates(url):
    """Return export URLs ordered by preferred format; preserve original URL for reporting."""
    p = urlsplit(url)
    host = (p.hostname or '').lower()
    if host == 'docs.google.com':
        m = re.match(r'^/(document|presentation|spreadsheets)/d/([A-Za-z0-9_-]+)', p.path)
        if m:
            product, ident = m.groups()
            base = f'https://docs.google.com/{product}/d/{ident}/export'
            if product == 'document':
                return [('DOCX', base + '?format=docx'), ('PDF', base + '?format=pdf')]
            if product == 'presentation':
                return [('PDF', base + '/pdf'), ('PPTX', base + '/pptx')]
            if product == 'spreadsheets':
                return [('PDF', base + '?format=pdf')]
    if host == 'drive.google.com':
        m = re.match(r'^/file/d/([A-Za-z0-9_-]+)', p.path)
        ident = m.group(1) if m else parse_qs(p.query).get('id', [None])[0]
        if ident:
            # Drive open?id= links can point to native Docs/Slides/Sheets,
            # for which /uc downloads return 404. Try the public exports too.
            return [
                ('AUTO', 'https://drive.google.com/uc?' + urlencode({'export': 'download', 'id': ident})),
                ('DOCX', f'https://docs.google.com/document/d/{ident}/export?format=docx'),
                ('PDF', f'https://docs.google.com/document/d/{ident}/export?format=pdf'),
                ('SLIDES_PDF', f'https://docs.google.com/presentation/d/{ident}/export/pdf'),
                ('SHEETS_PDF', f'https://docs.google.com/spreadsheets/d/{ident}/export?format=pdf'),
            ]
    # Google Forms are interactive forms, not policy documents.
    if host == 'docs.google.com' and p.path.startswith('/forms/'):
        return []
    return [('AUTO', url)]


def extract_pdf(data):
    reader = PdfReader(BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise ValueError('Encrypted PDF')
    pages = []
    for page in reader.pages[:MAX_PAGES]:
        try:
            text = page.extract_text(extraction_mode='layout') or ''
        except (TypeError, ValueError):
            text = page.extract_text() or ''
        pages.append(text[:100000])
    return pages


def extract_docx(data):
    doc = Document(BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for section in doc.sections:
        parts.extend(p.text for p in section.header.paragraphs)
        parts.extend(p.text for p in section.footer.paragraphs)
    parts.extend(cell.text for table in doc.tables for row in table.rows for cell in row.cells)
    text = '\n'.join(parts)
    return [text[:500000]]


def extract_pptx(data):
    from pptx import Presentation
    presentation = Presentation(BytesIO(data))
    pages = []
    for slide in presentation.slides:
        pieces = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                pieces.append(shape.text)
            if shape.has_table:
                for row in shape.table.rows:
                    pieces.extend(cell.text for cell in row.cells)
        pages.append('\n'.join(pieces)[:100000])
    return pages


def extract_file(data):
    if data.lstrip().startswith(b'%PDF-'):
        return 'PDF', extract_pdf(data)
    if data.startswith(b'PK\x03\x04'):
        try:
            return 'DOCX', extract_docx(data)
        except Exception:
            try:
                return 'PPTX', extract_pptx(data)
            except Exception as exc:
                raise ValueError('ZIP content is not a supported DOCX or PPTX') from exc
    raise ValueError('Provider did not return a downloadable PDF, DOCX or PPTX')


def download_one(url, client, validator=check_url):
    current = url
    for _ in range(6):
        validator(current)
        with client.stream('GET', current) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get('location')
                if not location:
                    raise ValueError('Redirect missing location')
                current = urljoin(current, location)
                continue
            if response.status_code in (401, 403):
                raise PermissionError('Google document requires access permission')
            if response.status_code != 200:
                raise ValueError(f'HTTP {response.status_code}')
            chunks = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('Google document exceeds download limit')
                chunks.append(chunk)
        return extract_file(b''.join(chunks))
    raise ValueError('Too many redirects')


def fetch_google_document(url, client=None, validator=check_url):
    validator(url)
    if not export_candidates(url):
        raise ValueError('Google Form is not an exportable policy document')
    own = client is None
    if own:
        client = httpx.Client(timeout=25, follow_redirects=False, trust_env=False,
                              headers={'User-Agent': 'SchoolWebsiteComplianceChecker/0.9'})
    failures = []
    try:
        for expected, export_url in export_candidates(url):
            try:
                kind, pages = download_one(export_url, client, validator)
                if not any(p.strip() for p in pages):
                    raise ValueError('No extractable text; OCR required')
                return {'url': url, 'download_url': export_url, 'kind': kind,
                        'pages': pages, 'text': ' '.join(pages).lower()[:500000],
                        'external': True, 'provider': 'google_workspace'}
            except (ValueError, PermissionError, httpx.HTTPError) as exc:
                failures.append(f'{expected}: {type(exc).__name__}: {str(exc)[:100]}')
        raise ValueError('All public export formats failed: ' + '; '.join(failures))
    finally:
        if own:
            client.close()
