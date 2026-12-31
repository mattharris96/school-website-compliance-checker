from bs4 import BeautifulSoup
from checker.page_evidence import governance_facts, candidate_links
from checker.report_review import adjudicate

def test_pecuniary_interest_synonym_and_table():
    soup=BeautifulSoup('<a href="/page/?title=Register+of+Pecuniary+Interests&pid=58">Register of Pecuniary Interests</a>','html.parser')
    found=candidate_links(soup,'https://school.example.org','school.example.org')
    assert any('pid=58' in u for u in found['Governance'])
    page=BeautifulSoup('<main><h1>Register of Pecuniary Interests</h1><table><tr><th>Governor</th><th>Business/Pecuniary Interests</th><th>Other Relevant Roles</th></tr><tr><td>Example Governor</td><td>NIL</td><td>School trustee</td></tr></table></main>','html.parser')
    rows=governance_facts(page)['interests']
    assert rows[0][0]=='Example Governor'
    finding={'area':'Governance','status':'potential_evidence','governance_evidence':{'interests':rows,'interests_url':'https://school.example.org/page/?pid=58'}}
    outstanding=adjudicate({'findings':[finding]})['findings'][0]['publication_review']['outstanding_checks']
    assert 'business and pecuniary interests' not in outstanding
    assert 'meeting attendance records' in outstanding
