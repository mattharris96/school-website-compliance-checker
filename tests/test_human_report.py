from checker.human_report import normalized_findings, report_model, policy_rows, generate, MISSING

def test_deduplication_and_status():
    d={'findings':[{'area':'Governors','status':'not_located'}, {'area':'Governance','status':'potential_evidence','evidence':[{'url':'https://example.org/governors'}]}]}
    assert normalized_findings(d)['Governance']['state']=='Located'
    assert sum(x['name']=='Governance' for _,items in report_model(d)[0] for x in items)==1

def test_policy_not_invented():
    p=policy_rows({'policy_documents':[{'title':'Safeguarding policy','url':'https://example.org/p.pdf','review':{}}]})
    assert 'not available' in p[0]['summary']
    assert not p[0]['dates']

def test_pdf(tmp_path):
    out=tmp_path/'report.pdf'
    generate({'school_url':'https://example.org','findings':[{'area':'Contact details','status':'not_located'}]},out)
    assert out.read_bytes()[:4]==b'%PDF'

def test_logo_candidates():
    from checker.school_logo import candidates, safe_url
    html='<img src="/photos/class.jpg" alt="class"><img src="/assets/school-logo.png" alt="School logo">'
    assert candidates(html,'https://school.example.org/')[0].endswith('school-logo.png')
    assert not safe_url('https://other.example.org/logo.png','school.example.org')

def test_detail_comes_from_evidence_not_guessed():
    from checker.human_report import details_for
    item={'area':'Contact details','evidence':[{'url':'https://school.example.org/contact','snippet':'Telephone: 0121 555 0123. Email: office@school.example.org'}]}
    detail=details_for(item)
    assert '0121 555 0123' in detail
    assert 'office@school.example.org' in detail
    assert 'headteacher' not in detail.lower()

def test_missing_excerpt_is_explicit():
    from checker.human_report import details_for
    assert 'could not be confirmed' in details_for({'evidence':[{'url':'https://school.example.org'}]})
