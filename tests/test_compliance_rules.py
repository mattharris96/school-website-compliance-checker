from checker.compliance_rules import assess, documents_from_audit, render_appendix, merge_pdf
from pypdf import PdfReader

def test_partial_not_certified():
    audit={'school_url':'https://example.org','school_type':'maintained','link_coverage':{'remaining':0}}
    result=assess(audit,[{'url':'https://example.org/contact','text':'telephone 01234','kind':'HTML'}])
    contact=next(f for f in result['findings'] if f['id']=='contact')
    assert contact['status']=='Further evidence required'
    assert contact['missing_elements']

def test_complete_indicators_not_certified():
    audit={'school_url':'https://example.org','school_type':'maintained'}
    result=assess(audit,[{'url':'https://example.org/contact','text':'school address postcode telephone email','kind':'HTML'}])
    assert next(f for f in result['findings'] if f['id']=='contact')['status']=='Content indicators located'
    assert 'legal review required' in result['ruleset_status']

def test_incomplete_crawl_inconclusive():
    result=assess({'link_coverage':{'remaining':10}},[])
    assert all(f['status']=='Inconclusive - crawl incomplete' for f in result['findings'])

def test_pdf_appendix_and_merge(tmp_path):
    result=assess({'school_url':'https://example.org','school_type':'maintained'},[])
    appendix=tmp_path/'appendix.pdf';render_appendix(result,appendix)
    first=tmp_path/'first.pdf';render_appendix(result,first)
    before=len(PdfReader(first).pages)
    merge_pdf(first,appendix)
    assert len(PdfReader(first).pages)==before+len(PdfReader(appendix).pages)

def test_snippet_is_partial():
    docs=documents_from_audit({'findings':[{'evidence':[{'url':'https://example.org/a','snippet':'policy'}]}]})
    assert docs[0]['partial']
