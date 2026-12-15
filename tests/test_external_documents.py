"""Regression tests for current external_documents provider interface."""
from io import BytesIO
from unittest.mock import patch

import httpx
import pytest
from docx import Document
from reportlab.pdfgen import canvas

from checker.external_documents import (
    allowed_host,
    discover,
    fetch_document,
    fetch_microsoft_document,
    microsoft_download_url,
    process,
)
from checker.google_workspace import export_candidates, extract_file


def test_provider_hosts_and_spoofing():
    assert allowed_host('docs.google.com')
    assert allowed_host('drive.google.com')
    assert allowed_host('school.sharepoint.com')
    assert allowed_host('1drv.ms')
    assert not allowed_host('school.sharepoint.com.attacker.test')
    assert not allowed_host('unknown.example.org')


def test_google_docs_export():
    exports = export_candidates('https://docs.google.com/document/d/abc123/edit')
    assert 'format=docx' in exports[0][1]
    assert 'format=pdf' in exports[1][1]


def test_google_slides_export():
    exports = export_candidates('https://docs.google.com/presentation/d/abc123/edit')
    assert any('pdf' in url for _, url in exports)


@patch('checker.external_documents.validate_url')
def test_sharepoint_download_url(mock_validate):
    from urllib.parse import urlsplit
    mock_validate.return_value = urlsplit('https://school.sharepoint.com/sites/policies/file.docx')
    url = microsoft_download_url('https://school.sharepoint.com/sites/policies/file.docx')
    assert 'download=1' in url


def test_pdf_extraction():
    stream = BytesIO()
    c = canvas.Canvas(stream)
    c.drawString(40, 750, 'Safeguarding policy approved September 2026')
    c.save()
    kind, pages = extract_file(stream.getvalue())
    assert kind == 'PDF'
    assert 'Safeguarding' in pages[0]


def test_docx_extraction():
    word = Document()
    word.add_paragraph('Behaviour policy')
    table = word.add_table(rows=1, cols=1)
    table.cell(0, 0).text = 'Review September 2027'
    stream = BytesIO()
    word.save(stream)
    kind, pages = extract_file(stream.getvalue())
    assert kind == 'DOCX'
    assert 'September 2027' in pages[0]


def test_html_sign_in_is_not_a_policy():
    with pytest.raises(ValueError):
        extract_file(b'<html>Sign in required</html>')


def test_external_discovery_and_checkpoint_processing():
    state = {'external_links': [], 'external_done': [], 'documents': [], 'warnings': []}
    document_url = 'https://docs.google.com/document/d/abc/edit'
    discover(state, [(document_url, 'Safeguarding Policy'),
                     ('https://example.org/other', 'Other')], 'school.org')
    assert len(state['external_links']) == 1

    def fake_downloader(url):
        return {'url': url, 'kind': 'PDF', 'pages': ['Safeguarding policy'],
                'text': 'safeguarding policy'}

    assert process(state, downloader=fake_downloader) == 1
    assert process(state, downloader=fake_downloader) == 0
    assert state['external_remaining'] == 0
    assert state['documents'][0]['title'] == 'Safeguarding Policy'


def test_inaccessible_document_recorded():
    url = 'https://docs.google.com/document/d/private/edit'
    state = {'external_links': [{'url': url, 'title': 'Private policy'}],
             'external_done': [], 'documents': [], 'warnings': []}

    def inaccessible(_url):
        raise PermissionError('Sign-in required')

    assert process(state, downloader=inaccessible) == 1
    assert len(state['documents']) == 0
    assert len(state['warnings']) == 1
    assert state['external_remaining'] == 0


def test_unsupported_redirect_is_rejected():
    with patch('checker.external_documents.validate_url') as validate:
        from urllib.parse import urlsplit
        def check(url):
            parsed = urlsplit(url)
            if not allowed_host(parsed.hostname):
                raise ValueError('Unsupported host')
            return parsed
        validate.side_effect = check
        def handler(_request):
            return httpx.Response(302, headers={'location': 'https://attacker.test/private'})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(ValueError, match='Unsupported host'):
                fetch_microsoft_document('https://school.sharepoint.com/sites/a/policy.pdf', client)
