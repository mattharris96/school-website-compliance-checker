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
