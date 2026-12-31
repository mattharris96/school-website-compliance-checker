"""Regression tests for the current evidence-aware report semantics."""
from checker.human_report import details_for, normalized_findings, policy_rows, generate, MISSING


def test_deduplication_and_status():
    data = {'findings': [
        {'area': 'Governors', 'status': 'not_located'},
        {'area': 'Governance', 'status': 'potential_evidence',
         'evidence': [{'url': 'https://example.org/governors'}]},
    ]}
    rows = normalized_findings(data)
    assert rows['Governance']['state'] == 'Needs clarification'
    assert len(rows) == 1


def test_verified_evidence_is_located():
    data = {'findings': [{'area': 'Contact details', 'status': 'found',
                         'verified_summary': 'The school publishes its telephone number and address.',
                         'evidence': [{'url': 'https://example.org/contact', 'source': 'dedicated_page'}]}]}
    row = normalized_findings(data)['Contact details']
    assert row['state'] == 'Located'
    assert 'telephone number' in row['details']


def test_detail_comes_from_evidence_not_guessed():
    item = {'area': 'Contact details', 'evidence': [
        {'url': 'https://school.example.org/contact',
         'snippet': 'Telephone: 0121 555 0123. Email: office@school.example.org'}]}
    detail = details_for(item)
    assert '0121 555 0123' in detail
    assert 'office@school.example.org' in detail
    assert 'headteacher' not in detail.lower()


def test_missing_excerpt_is_explicit():
    detail = details_for({'area': 'Contact details', 'evidence': [
        {'url': 'https://school.example.org/contact'}]})
    assert detail == MISSING


def test_policy_not_invented():
    p = policy_rows({'policy_documents': [
        {'title': 'Safeguarding policy', 'url': 'https://example.org/p.pdf', 'review': {}}]})
    assert 'available evidence does not establish its detailed provisions' in p[0]['summary']
    assert not p[0]['dates']


def test_pdf(tmp_path):
    out = tmp_path / 'report.pdf'
    generate({'school_url': 'https://example.org', 'findings': []}, out)
    assert out.read_bytes()[:4] == b'%PDF'
