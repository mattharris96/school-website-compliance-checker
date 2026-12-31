from bs4 import BeautifulSoup
from checker import page_evidence as pe
from checker.human_report import normalized_findings

BASE='https://school.example.org'
HOME='''<html><nav><a href="/contact-details">Contact Details</a></nav></html>'''
CONTACT='''<html><body><main><h1>Example Primary School</h1>
<p>Address: Example Road<br>Example Town<br>Example County<br>Example Region<br>AB1 2CD</p>
<p>Telephone: 01234 567890</p><p>Email: office@school.example.org</p>
<p>Ms Example in the office is happy to answer questions or make appointments for parents to speak to members of staff including the headteacher.</p>
<p>SENCO: Ms Sample</p><p><a href="mailto:senco@school.example.org">senco@school.example.org</a></p>
<p>ARC Lead: Mr Sample</p><p><a href="mailto:arclead@school.example.org">arclead@school.example.org</a></p>
</main></body></html>'''

def test_contact_facts_from_user_supplied_page():
    facts=pe.contact_facts(BeautifulSoup(CONTACT,'html.parser'))
    assert 'Example Road' in facts['address'] and 'AB1 2CD' in facts['address']
    assert facts['telephone']=='01234 567890'
    assert facts['senco']=='Ms Sample'
    assert facts['arc_lead']=='Mr Sample'
    assert len(facts['emails'])==3
    assert 'Ms Example' in facts['office_note']

def test_enrichment_and_report_handoff(monkeypatch):
    monkeypatch.setattr(pe,'public_host',lambda host:True)
    def fake(client,url,host):
        return BeautifulSoup(CONTACT if url.endswith('/contact-details') else HOME,'html.parser')
    original={'school_url':BASE,'findings':[{'area':'Contact details','status':'potential_evidence','evidence':[]}]}
    enriched=pe.enrich(original,fetch=fake,client=object())
    row=normalized_findings(enriched)['Contact details']
    assert row['state']=='Located'
    assert 'Example Road' in row['details']
    assert row['links'][0].endswith('/contact-details')
    assert original['findings'][0]['status']=='potential_evidence'

def test_no_unsafe_url():
    assert not pe.same_site('http://school.example.org/contact-details','school.example.org')
    assert not pe.same_site('https://evil.example/contact-details','school.example.org')

def test_all_topics_use_substantive_content(monkeypatch):
    monkeypatch.setattr(pe, 'public_host', lambda host: True)
    homepage = BeautifulSoup('''<nav><a href="/curriculum">Curriculum</a><a href="/admissions">Admissions</a><a href="/governors">Governors</a></nav>''','html.parser')
    pages = {
      '/curriculum': '<main><p>Our curriculum includes reading, writing and mathematics. Each subject has a planned progression of knowledge and skills across the school.</p></main>',
      '/admissions': '<main><p>Admissions applications are considered using the published oversubscription criteria. Parents can submit their application through the local authority.</p></main>',
      '/governors': '<main><p>Governors meet regularly to oversee the strategic direction of the school and review its finances, safeguarding and educational performance.</p></main>',
    }
    def fake(client, url, host):
        path = __import__('urllib.parse', fromlist=['urlsplit']).urlsplit(url).path
        return BeautifulSoup(pages.get(path, str(homepage)), 'html.parser')
    data = {'school_url': BASE, 'findings': [
      {'area': a, 'status': 'potential_evidence', 'evidence': []}
      for a in ('Curriculum', 'Admissions', 'Governance')]}
    out = pe.enrich(data, fetch=fake, client=object())
    for f in out['findings']:
        assert f['verified_summary'].startswith('The school publishes')
        assert f['status'] == 'potential_evidence'  # not certified
        assert f['evidence'][0]['source'] == 'dedicated_page'


def test_navigation_only_does_not_create_verified_summary(monkeypatch):
    monkeypatch.setattr(pe, 'public_host', lambda host: True)
    home = BeautifulSoup('<nav><a href="/curriculum">Curriculum</a></nav>', 'html.parser')
    def fake(client, url, host):
        return home
    data = {'school_url': BASE, 'findings': [
        {'area': 'Curriculum', 'status': 'potential_evidence', 'evidence': []}]}
    out = pe.enrich(data, fetch=fake, client=object())
    assert 'verified_summary' not in out['findings'][0]
