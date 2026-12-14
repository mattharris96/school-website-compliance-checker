from datetime import date
from checker.resumable import build_audit,kind,enqueue
from checker.assessment import render
from pypdf import PdfReader

def test_asp_pdf_detected():
    assert kind('https://school.org/attachments/documents.asp?id=139','application/octet-stream',b'%PDF-1.7')=='PDF'

def test_link_title_and_document_only():
    s={'url':'https://school.org/policies','school_type':'maintained','documents':[{'url':'https://school.org/safeguarding','kind':'HTML','title':'Safeguarding','pages':['Safeguarding information'],'text':'safeguarding information'},{'url':'https://school.org/attachments/documents.asp?id=139','kind':'PDF','title':'Safeguarding and Child Protection Policy 2026.pdf','pages':['Date written  September 2026\nDate of next full review  September 2027'],'text':'date written september 2026 date of next full review september 2027'}],'images':[],'warnings':[],'discovered':2,'seen':[],'pending':[],'complete':True}
    audit=build_audit(s)
    assert len(audit['policy_reviews'])==1
    assert audit['policy_reviews'][0]['date_status']=='Review month not passed'
    assert audit['policy_reviews'][0]['title'].startswith('Safeguarding')

def test_link_title_preserved():
    s={'pending':[],'seen':[],'link_titles':{},'discovered':0}
    enqueue(s,[('https://school.org/attachments/documents.asp?id=83','Behaviour Policy PDF File')],'school.org')
    assert s['link_titles']['https://school.org/attachments/documents.asp?id=83']=='Behaviour Policy PDF File'

def test_report_prints_actual_dates(tmp_path):
    data={'school_url':'https://school.org','policy_reviews':[{'url':'https://school.org/policy.pdf','title':'Safeguarding policy','dates':[{'label':'next_review','date_text':'September 2027','page':1}],'date_status':'Review month not passed'}]}
    path=tmp_path/'report.pdf';render(data,path)
    text=' '.join(p.extract_text() for p in PdfReader(path).pages)
    assert 'September 2027' in text and 'Safeguarding policy' in text
