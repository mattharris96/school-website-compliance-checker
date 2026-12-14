from checker.extended_checks import policy_checks,quality_checks

def test_relevant_policy_not_unrelated_safeguarding():
    state={'documents':[{'kind':'PDF','title':'Safeguarding policy','url':'https://school.org/safeguarding.pdf','pages':['Behaviour is discussed. Designated safeguarding lead. Report concerns. Referral to social care. Staff allegations. Safeguarding training.']}], 'images':[],'warnings':[]}
    results=policy_checks(state)
    assert len(results)==1 and results[0]['category']=='safeguarding'
    assert results[0]['checks'][0]['page']==1

def test_quality_counts_only_signals():
    state={'documents':[{'kind':'HTML'}],'images':[{'src':'a.jpg','alt':''},{'src':'b.jpg','alt':'Logo'}],'warnings':['HTTP 404: https://school.org/broken']}
    r=quality_checks(state)
    assert r['images_without_alt_attribute_text']==1
    assert len(r['broken_links_observed'])==1
    assert r['keyboard']=='not tested'
