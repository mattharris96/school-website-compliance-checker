from bs4 import BeautifulSoup
from checker.page_evidence import enrich
from checker.report_review import adjudicate

def test_governance_three_links_deep_without_school_specific_fallback(monkeypatch):
    from checker import page_evidence as pe
    monkeypatch.setattr(pe, 'public_host', lambda host: True)
    pages = {
      '/': '<a href="/information">Information</a>',
      '/information': '<a href="/governors">Governor Information</a>',
      '/governors': '<a href="/page/?title=How+Governing+Body+is+Made+Up&pid=60">How Governing Body is Made Up</a>',
      '/page/': '''<main><p>The Full Governing Body has twelve members made up as follows: three parent governors, one local authority governor, the headteacher, one staff governor and six co-opted governors.</p>
       <table><tr><th>Name</th><th>Type</th><th>How selected</th><th>Term from</th><th>Term until</th></tr>
       <tr><td>Governor Example</td><td>Parent</td><td>Election</td><td>01.01.25</td><td>01.01.29</td></tr></table></main>''',
    }
    def fake(client, url, host):
        from urllib.parse import urlsplit
        return BeautifulSoup(pages.get(urlsplit(url).path or '/', ''), 'html.parser')
    data = {'school_url':'https://school.example.org', 'findings':[{'area':'Governance','status':'not_located','evidence':[]}]}
    out = enrich(data, fetch=fake, client=object())
    finding = out['findings'][0]
    assert finding['governance_evidence']['members'][0][0] == 'Governor Example'
    assert 'pid=60' in finding['governance_evidence']['url']
    reviewed = adjudicate(out)['findings'][0]['publication_review']['outstanding_checks']
    assert 'governing body structure and membership' not in reviewed
    assert 'business and pecuniary interests' in reviewed
