from datetime import date
from checker.policy_review import review_policy,dates_from_pages

def test_dates_in_pdf_layout_table():
    pages=['Safeguarding Policy  Approved by governors: 14 October 2025   Next review: 14 October 2026']
    d=dates_from_pages(pages)
    assert any(x['label']=='next_review' and x['iso_date']=='2026-10-14' for x in d)

def test_content_rubric_checks_full_document():
    doc={'url':'https://example.org/safeguarding.pdf','pages':['Safeguarding policy. Designated safeguarding lead DSL. Reporting concerns and disclosures.','Refer to local authority children social care. Allegations against staff. Safeguarding training for staff. Next review 10 January 2025']}
    r=review_policy(doc,date(2026,12,14))
    assert r['date_status']=='review_date_passed'
    assert r['content_status']=='screening_criteria_located'
    assert r['criteria'][2]['page']==2

def test_missing_content_flagged():
    r=review_policy({'url':'https://example.org/complaints-policy.pdf','pages':['Complaints procedure.']})
    assert r['content_status']=='further_review'
