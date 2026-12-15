from checker.google_policy_bridge import enhance_state

def test_reprocesses_unsupported_slides_and_preserves_existing():
    url='https://docs.google.com/presentation/d/abc/edit'
    state={'external_links':[{'url':url,'title':'Safeguarding Policy'}], 'documents':[{'url':'https://school.org/policy.pdf','kind':'PDF'}], 'warnings':['Earlier unsupported format']}
    def fake(u):return {'url':u,'kind':'PPTX','pages':['Approved September 2026; next review September 2027'], 'provider':'google_workspace','external':True}
    assert enhance_state(state,fake)==1
    assert state['documents'][-1]['title']=='Safeguarding Policy'
    assert enhance_state(state,fake)==0
    assert len(state['documents'])==2
