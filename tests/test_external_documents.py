import json
from io import BytesIO
from unittest.mock import patch
import httpx
import pytest
from docx import Document
from reportlab.pdfgen import canvas
from checker.external_documents import allowed_host, download_url, extract, fetch_document, discover, process
from checker.resumable import build_audit


def test_hosts_and_spoofing():
    assert allowed_host('docs.google.com')
    assert allowed_host('school.sharepoint.com')
    assert allowed_host('1drv.ms')
    assert not allowed_host('school.sharepoint.com.attacker.test')
    assert not allowed_host('evil.test')

@patch('checker.external_documents.validate_external_url')
def test_google_docs_export(mock):
    from urllib.parse import urlsplit
    mock.return_value=urlsplit('https://docs.google.com/document/d/abc123/edit')
    assert download_url('https://docs.google.com/document/d/abc123/edit').endswith('/export?format=pdf')

@patch('checker.external_documents.validate_external_url')
def test_google_drive_export(mock):
    from urllib.parse import urlsplit
    mock.return_value=urlsplit('https://drive.google.com/file/d/abc123/view')
    assert 'export=download' in download_url('https://drive.google.com/file/d/abc123/view')

def test_pdf_and_docx_extraction():
    stream=BytesIO();c=canvas.Canvas(stream);c.drawString(40,750,'Safeguarding policy approved September 2026');c.save()
    kind,pages=extract(stream.getvalue())
    assert kind=='PDF' and 'Safeguarding' in pages[0]
    word=Document();word.add_paragraph('Behaviour policy');table=word.add_table(rows=1,cols=1);table.cell(0,0).text='Review September 2027'
    b=BytesIO();word.save(b)
    kind,pages=extract(b.getvalue())
    assert kind=='DOCX' and 'September 2027' in pages[0]

def test_external_discovery_and_resume():
    state={'external_links':[],'external_done':[],'documents':[],'warnings':[]}
    discover(state,[('https://docs.google.com/document/d/abc/edit','Safeguarding Policy'),('https://unknown.test/policy.pdf','Ignore')],'school.org')
    assert len(state['external_links'])==1
    def fake(url):return {'url':url,'kind':'PDF','pages':['Safeguarding policy reviewed September 2026'],'text':'safeguarding policy reviewed september 2026'}
    assert process(state,downloader=fake)==1
    assert process(state,downloader=fake)==0
    assert state['external_remaining']==0 and len(state['documents'])==1
    assert state['documents'][0]['title']=='Safeguarding Policy'

def test_unavailable_is_recorded():
    state={'external_links':[{'url':'https://docs.google.com/document/d/private/edit','title':'Private policy'}],'external_done':[],'documents':[],'warnings':[]}
    def blocked(url):raise PermissionError('Sign-in required')
    process(state,downloader=blocked)
    assert len(state['warnings'])==1 and state['external_remaining']==0

@patch('checker.external_documents.validate_external_url')
def test_redirect_to_untrusted_host_rejected(mock):
    from urllib.parse import urlsplit
    def check(url):
        p=urlsplit(url)
        if not allowed_host(p.hostname):raise ValueError('Unsupported host')
        return p
    mock.side_effect=check
    def handler(req):return httpx.Response(302,headers={'location':'https://evil.test/secret'})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError,match='Unsupported host'):
            fetch_document('https://docs.google.com/document/d/abc/edit',client)

def test_audit_counts_external_pdf_and_policy():
    state={'url':'https://school.org','school_type':'maintained','documents':[{'url':'https://docs.google.com/document/d/abc/edit','kind':'PDF','title':'Safeguarding Policy','pages':['Safeguarding Policy\nDate of next full review September 2027'],'text':'safeguarding policy date of next full review september 2027','external':True}], 'images':[],'warnings':[],'discovered':1,'seen':[],'pending':[],'complete':True,'external_links':[{'url':'https://docs.google.com/document/d/abc/edit'}],'external_done':['https://docs.google.com/document/d/abc/edit'],'external_remaining':0}
    audit=build_audit(state)
    assert audit['pdfs_examined']==1
    assert audit['external_documents']['extracted']==1
    assert len(audit['policy_reviews'])==1
