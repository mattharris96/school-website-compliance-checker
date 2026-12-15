from checker.google_workspace import export_candidates
from checker.policy_evidence import infer_title,document_evidence
from checker.google_policy_bridge import enhance_state
from checker.external_policy_report import collect,render,append_pdf
from pypdf import PdfReader


def test_drive_open_id_fallback_exports():
    links=export_candidates('https://drive.google.com/open?id=abc123')
    assert any('document/d/abc123/export?format=docx' in u for _,u in links)
    assert any('presentation/d/abc123/export/pdf' in u for _,u in links)


def test_google_forms_not_policy_export():
    assert export_candidates('https://docs.google.com/forms/d/e/abc/viewform')==[]


def test_title_from_document_not_generic_link():
    d={'title':'External document','pages':['Safeguarding and Child Protection Policy\nApproved September 2026\nNext review September 2027']}
    assert infer_title(d)=='Safeguarding and Child Protection Policy'
    ev=document_evidence(d)
    assert len(ev['dates'])==2
    assert ev['dates'][1]['date']=='September 2027'


def test_bridge_upgrades_generic_title():
    url='https://docs.google.com/document/d/abc/edit'
    state={'external_links':[{'url':url,'title':'External document'}],'documents':[],'warnings':[]}
    def fake(u):return {'url':u,'kind':'DOCX','pages':['Behaviour Policy\nNext review September 2027'],'external':True}
    assert enhance_state(state,fake)==1
    assert state['documents'][0]['title']=='Behaviour Policy'


def test_append_detailed_evidence(tmp_path):
    items=[document_evidence({'url':'https://docs.google.com/document/d/abc/edit','kind':'DOCX','title':'External document','pages':['Behaviour Policy\nNext review September 2027']})]
    appendix=tmp_path/'appendix.pdf';report=tmp_path/'report.pdf'
    render(items,appendix);render([],report)
    old=len(PdfReader(report).pages)
    append_pdf(report,appendix)
    assert len(PdfReader(report).pages)>old
    text=' '.join(p.extract_text() for p in PdfReader(report).pages)
    assert 'Behaviour Policy' in text and 'September 2027' in text
