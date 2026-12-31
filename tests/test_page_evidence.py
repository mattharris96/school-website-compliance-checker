from bs4 import BeautifulSoup
from checker import page_evidence as pe
from checker.human_report import normalized_findings

BASE='https://www.mill-lodge.solihull.sch.uk'
HOME='''<html><nav><a href="/contact-details">Contact Details</a></nav></html>'''
CONTACT='''<html><body><main><h1>Mill Lodge Primary School</h1>
<p>Address: Aqueduct Road<br>Shirley<br>Solihull<br>West Midlands<br>B90 1BT</p>
<p>Telephone: 0121 430 3010</p><p>Email: office@mill-lodge.solihull.sch.uk</p>
<p>Mrs Hickin in the office is happy to answer questions or make appointments for parents to speak to members of staff including the headteacher.</p>
<p>SENCO: Miss Debbie Whitehead</p><p><a href="mailto:senco@mill-lodge.solihull.sch.uk">senco@mill-lodge.solihull.sch.uk</a></p>
<p>ARC Lead: Alex Blanchflower</p><p><a href="mailto:s41ablanchflower@mill-lodge.solihull.sch.uk">s41ablanchflower@mill-lodge.solihull.sch.uk</a></p>
</main></body></html>'''

def test_contact_facts_from_user_supplied_page():
    facts=pe.contact_facts(BeautifulSoup(CONTACT,'html.parser'))
    assert 'Aqueduct Road' in facts['address'] and 'B90 1BT' in facts['address']
    assert facts['telephone']=='0121 430 3010'
    assert facts['senco']=='Miss Debbie Whitehead'
    assert facts['arc_lead']=='Alex Blanchflower'
    assert len(facts['emails'])==3
    assert 'Mrs Hickin' in facts['office_note']

def test_enrichment_and_report_handoff(monkeypatch):
    monkeypatch.setattr(pe,'public_host',lambda host:True)
    def fake(client,url,host):
        return BeautifulSoup(CONTACT if url.endswith('/contact-details') else HOME,'html.parser')
    original={'school_url':BASE,'findings':[{'area':'Contact details','status':'potential_evidence','evidence':[]}]}
    enriched=pe.enrich(original,fetch=fake,client=object())
    row=normalized_findings(enriched)['Contact details']
    assert row['state']=='Located'
    assert 'Aqueduct Road' in row['details']
    assert row['links'][0].endswith('/contact-details')
    assert original['findings'][0]['status']=='potential_evidence'

def test_no_unsafe_url():
    assert not pe.same_site('http://www.mill-lodge.solihull.sch.uk/contact-details','www.mill-lodge.solihull.sch.uk')
    assert not pe.same_site('https://evil.example/contact-details','www.mill-lodge.solihull.sch.uk')
