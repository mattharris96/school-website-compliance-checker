from io import BytesIO
from unittest.mock import patch
import httpx
from docx import Document
from pptx import Presentation
from pptx.util import Inches
from reportlab.pdfgen import canvas
from checker.google_workspace import export_candidates, extract_file, fetch_google_document, supported_host


def test_exports_docs_slides_sheets():
    assert 'format=docx' in export_candidates('https://docs.google.com/document/d/abc123/edit')[0][1]
    assert '/pdf' in export_candidates('https://docs.google.com/presentation/d/abc123/edit')[0][1]
    assert 'format=pdf' in export_candidates('https://docs.google.com/spreadsheets/d/abc123/edit')[0][1]


def test_host_spoof_blocked():
    assert supported_host('docs.google.com')
    assert not supported_host('docs.google.com.evil.test')


def test_docx_text_and_table():
    d=Document();d.add_paragraph('Safeguarding policy');t=d.add_table(rows=1,cols=1);t.cell(0,0).text='Review September 2027'
    b=BytesIO();d.save(b)
    kind,pages=extract_file(b.getvalue())
    assert kind=='DOCX' and 'September 2027' in pages[0]


def test_presentation_slide_text_and_table():
    p=Presentation();slide=p.slides.add_slide(p.slide_layouts[6]);box=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(2));box.text='Behaviour policy review September 2027'
    b=BytesIO();p.save(b)
    kind,pages=extract_file(b.getvalue())
    assert kind=='PPTX' and 'Behaviour policy' in pages[0]


def test_pdf_extraction():
    b=BytesIO();c=canvas.Canvas(b);c.drawString(50,700,'Policy review September 2027');c.save()
    kind,pages=extract_file(b.getvalue())
    assert kind=='PDF' and 'September 2027' in pages[0]


def test_mock_google_slides_download():
    b=BytesIO();c=canvas.Canvas(b);c.drawString(50,700,'Admissions policy next review September 2027');c.save()
    def handler(req):return httpx.Response(200,content=b.getvalue(),headers={'content-type':'application/pdf'})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result=fetch_google_document('https://docs.google.com/presentation/d/abc123/edit',client=client,validator=lambda u: None)
    assert result['kind']=='PDF' and 'Admissions policy' in result['pages'][0]


def test_sign_in_page_not_treated_as_policy():
    def handler(req):return httpx.Response(200,text='<html>Sign in</html>')
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        try:fetch_google_document('https://docs.google.com/document/d/abc123/edit',client=client,validator=lambda u: None)
        except ValueError as e:assert 'export formats failed' in str(e)
        else:assert False,'HTML sign-in page was incorrectly accepted'
