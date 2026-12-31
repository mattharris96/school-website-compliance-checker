from checker.report_review import adjudicate, pdf_quality
from checker.human_report import generate

def contact():
    return {'area':'Contact details','status':'potential_evidence',
            'structured_facts':{'address':'Aqueduct Road, Shirley, Solihull, B90 1BT',
                                'telephone':'0121 430 3010',
                                'emails':['office@mill-lodge.solihull.sch.uk'],
                                'senco':'Miss Debbie Whitehead',
                                'office_note':'Mrs Hickin answers parent enquiries'},
            'verified_summary':'The school publishes its postal address, telephone number and named contacts.',
            'evidence':[{'url':'https://www.mill-lodge.solihull.sch.uk/contact-details','source':'dedicated_page'}]}

def test_verified_contact_loses_uncertain_label():
    d=adjudicate({'school_type':'maintained','school_url':'https://example.org',
                  'findings':[contact()]})
    assert d['findings'][0]['display_status']=='Information available'
    assert d['findings'][0]['status']=='potential_evidence'

def test_partial_contact_keeps_review():
    f=contact();f['structured_facts'].pop('senco')
    d=adjudicate({'school_type':'maintained','findings':[f]})
    assert d['findings'][0]['display_status']=='Further review'

def test_requirements_cannot_be_cherry_picked():
    f={'area':'Governance','status':'potential_evidence','required_check_ids':['members','interests'],
       'requirement_checks':[{'id':'members','applicable':True,'met':True,'evidence_url':'https://school.example/governors'}]}
    d=adjudicate({'school_type':'academy','findings':[f]})
    assert d['findings'][0]['display_status']=='Further review'
    f['requirement_checks'].append({'id':'interests','applicable':True,'met':True,'evidence_url':'https://school.example/governors'})
    assert adjudicate({'school_type':'academy','findings':[f]})['findings'][0]['display_status']=='Information available'

def test_pdf_after_review(tmp_path):
    d=adjudicate({'school_type':'maintained','school_url':'https://example.org',
                  'findings':[contact()], 'policy_documents':[]})
    pdf=tmp_path/'review.pdf';generate(d,pdf)
    assert not pdf_quality(pdf)
    from pypdf import PdfReader
    text=' '.join(p.extract_text() for p in PdfReader(str(pdf)).pages)
    assert 'Information available' in text
    assert 'Needs clarification' not in text
