from unittest.mock import patch
from checker.resumable import enqueue,kind,save,load,build_audit

def test_asp_pdf_signature():
    assert kind('https://school.org/attachments/documents.asp?id=12','application/octet-stream',b'%PDF-1.7')=='PDF'

def test_batch_queue_persists(tmp_path):
    s={'version':1,'url':'https://school.org','school_type':'maintained','pending':['https://school.org/a'],'seen':[],'documents':[],'images':[],'warnings':[],'attempts':{},'complete':False,'discovered':1}
    enqueue(s,['https://school.org/attachments/documents.asp?id=12','https://school.org/a'], 'school.org')
    assert s['pending'][0].endswith('id=12')
    path=tmp_path/'checkpoint.json';save(s,path)
    assert load(path,'https://school.org','maintained')['pending']==s['pending']

def test_resume_rejects_wrong_target(tmp_path):
    s={'version':1,'url':'https://school.org','school_type':'maintained','pending':[]}
    path=tmp_path/'state.json';save(s,path)
    import pytest
    with pytest.raises(ValueError):load(path,'https://other.org','maintained')

def test_output_covers_discovered():
    s={'url':'https://school.org','school_type':'maintained','documents':[{'url':'https://school.org/policy.pdf','kind':'PDF','text':'safeguarding policy approved: 12 September 2025'}], 'images':[],'warnings':[],'discovered':1,'seen':['https://school.org/policy.pdf'],'pending':[],'complete':True}
    a=build_audit(s)
    assert a['pdfs_examined']==1 and a['link_coverage']['remaining']==0
