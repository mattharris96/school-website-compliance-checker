from checker.report_review import adjudicate
from checker.human_report import normalized_findings, generate
from pypdf import PdfReader

def test_contact_lists_only_unverified_fields():
    f={'area':'Contact details','status':'potential_evidence',
       'structured_facts':{'address':'Aqueduct Road','telephone':'0121 430 3010',
                           'emails':['office@example.org'], 'office_note':'Mrs Hickin answers enquiries'},
       'evidence':[{'url':'https://example.org/contact','source':'dedicated_page'}]}
    reviewed=adjudicate({'school_type':'maintained','findings':[f]})
    checks=reviewed['findings'][0]['publication_review']['outstanding_checks']
    assert checks==['SENCO name and contact details']
    assert reviewed['findings'][0]['display_status']=='Further review'

def test_topic_specific_unverified_not_asserted_missing():
    f={'area':'School opening hours','status':'potential_evidence',
       'verified_summary':'The school-day page gives the morning registration time.'}
    reviewed=adjudicate({'school_type':'maintained','findings':[f]})
    checks=reviewed['findings'][0]['publication_review']['outstanding_checks']
    assert 'total hours in a typical school week' in checks
    assert reviewed['findings'][0]['publication_review']['absence_confirmed'] is False

def test_explicit_requirement_checks_only_report_failures():
    f={'area':'Governance','status':'potential_evidence',
       'required_check_ids':['members','interests','attendance'],
       'requirement_checks':[{'id':'members','applicable':True,'met':True,'evidence_url':'https://example.org/governors'},
                             {'id':'interests','applicable':True,'met':False,'description':'register of interests'}]}
    reviewed=adjudicate({'school_type':'maintained','findings':[f]})
    assert reviewed['findings'][0]['publication_review']['outstanding_checks']==['register of interests','attendance']

def test_pdf_contains_specific_followup(tmp_path):
    f={'area':'School opening hours','status':'potential_evidence',
       'verified_summary':'The school-day page gives the morning registration time.',
       'evidence':[{'url':'https://example.org/school-day','source':'dedicated_page'}]}
    d=adjudicate({'school_type':'maintained','school_url':'https://example.org','findings':[f]})
    p=tmp_path/'report.pdf';generate(d,p)
    text=' '.join(page.extract_text() for page in PdfReader(str(p)).pages)
    assert 'Not yet verified:' in text
    assert 'compulsory finish time' in text
    assert 'Needs clarification' not in text
