from datetime import date
from checker.assessment import assess,date_assessment,render_pdf
from pypdf import PdfReader

def test_overdue_date():
    p={'date_evidence':[{'date_text':'12 September 2024','context':'Next review: 12 September 2024'}]}
    assert date_assessment(p,date(2026,12,14))[0]=='Review date passed'

def test_future_date_not_certified_current():
    p={'date_evidence':[{'date_text':'12 September 2027','context':'Next review: 12 September 2027'}]}
    assert date_assessment(p,date(2026,12,14))[0]=='Review date not passed'

def test_missing_evidence_not_compliant():
    data={'findings':[{'area':'Contact details','evidence':[{'url':'https://example.org','snippet':'Telephone 01234'}]}]}
    assert assess(data)['findings'][0]['status']=='Further evidence needed'

def test_pdf_render(tmp_path):
    result=assess({'school_url':'https://example.org','findings':[{'area':'SEND','evidence':[]}], 'policy_documents':[]})
    path=tmp_path/'report.pdf';render_pdf(result,path)
    assert 'Publication findings' in PdfReader(path).pages[0].extract_text()
