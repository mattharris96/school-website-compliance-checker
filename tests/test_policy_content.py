from checker.policy_content_evidence import attach_policy_evidence
from checker.report_review import adjudicate
from checker.human_report import normalized_findings

def test_policy_text_satisfies_only_supported_items():
    data={'school_type':'maintained','findings':[{'area':'School uniform','status':'potential_evidence','evidence':[]}],
          'policy_documents':[{'title':'Uniform Policy','url':'https://example.org/uniform.pdf','pages':[
          'The school uniform includes compulsory trousers and optional summer dresses. Winter uniform may be worn. Branded jumpers are available but generic unbranded alternatives are accepted. Second-hand items can be purchased from our supplier shop.']} ]}
    out=adjudicate(attach_policy_evidence(data))
    f=out['findings'][0]
    assert len(f['policy_content_matches'])==4
    assert f['display_status']=='Information available'
    assert f['publication_review']['outstanding_checks']==[]
    assert 'Uniform Policy' in f['policy_content_matches'][0]['policy']

def test_partial_policy_removes_only_confirmed_gaps():
    data={'school_type':'maintained','findings':[{'area':'School uniform','status':'potential_evidence'}],
          'policy_documents':[{'title':'Uniform Policy','url':'https://example.org/uniform.pdf',
                               'pages':['Winter uniform may be worn during the colder months.']} ]}
    f=adjudicate(attach_policy_evidence(data))['findings'][0]
    assert f['display_status']=='Further review'
    assert 'seasonal uniform arrangements' not in f['publication_review']['outstanding_checks']
    assert 'required and optional items' in f['publication_review']['outstanding_checks']

def test_policy_title_and_date_alone_do_not_verify_content():
    data={'school_type':'maintained','findings':[{'area':'School uniform','status':'potential_evidence'}],
          'policy_documents':[{'title':'Uniform Policy','url':'https://example.org/uniform.pdf',
                               'review':{'dates':[{'date_text':'April 2025'}]}}]}
    f=adjudicate(attach_policy_evidence(data))['findings'][0]
    assert not f['policy_content_matches']
    assert f['display_status']=='Further review'

def test_checkpoint_pages_feed_policy_review():
    from checker.policy_content_evidence import hydrate_from_checkpoint
    data={'policy_documents':[{'url':'https://example.org/uniform.pdf','title':'Uniform Policy'}]}
    checkpoint={'documents':[{'url':'https://example.org/uniform.pdf','pages':['Winter uniform may be worn during the colder months.']} ]}
    enriched=hydrate_from_checkpoint(data,checkpoint)
    assert enriched['policy_documents'][0]['pages']==checkpoint['documents'][0]['pages']
    assert 'pages' not in data['policy_documents'][0]
