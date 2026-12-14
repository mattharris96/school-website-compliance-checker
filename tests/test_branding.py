from checker.branding import parse_branding
from checker.assessment import render
from pypdf import PdfReader

def test_extract_school_name_and_colours():
    html='<html><head><meta property="og:site_name" content="Mill Lodge Primary School"><meta name="theme-color" content="#124578"></head><body></body></html>'
    result=parse_branding(html,'body{--accent:#147d87}','www.mill-lodge.solihull.sch.uk')
    assert result['school_name']=='Mill Lodge Primary School'
    assert result['primary']=='#124578'

def test_reject_pale_colours():
    result=parse_branding('<title>Test School</title>','body{--primary:#ffffff}', 'school.org')
    assert result['primary']=='#17394F'

def test_branded_cover(tmp_path):
    out=tmp_path/'report.pdf'
    render({'school_url':'https://example.org','generated_utc':'2026-12-14T12:00:00Z','findings':[],'policy_reviews':[]},out,{'school_name':'Example Primary School','primary':'#124578','accent':'#147d87'})
    text=PdfReader(out).pages[0].extract_text()
    assert 'Example Primary School' in text and 'Compliance Check' in text and '14 December 2026' in text
