from datetime import date
from checker.policy_review import extract_dates,currency,review_policy

def test_mill_lodge_safeguarding_table():
    pages=['''Safeguarding and child protection policy
Mill Lodge Primary School
Date written                    September 2026
Date of last update             September 2026
Date agreed and ratified by governing body or management committee     September 2026
Date of next full review        September 2027''']
    dates=extract_dates(pages)
    assert {x['label'] for x in dates}=={'written','updated','approved','next_review'}
    assert currency(dates,date(2026,12,14))=='Review month not passed'

def test_behaviour_term():
    dates=extract_dates(['Approved by: Full Governing Body  Date:\nLast reviewed on:\nNext review due by: Autumn 2026'])
    assert any(x['date_text']=='Autumn 2026' for x in dates)
    assert 'manual' in currency(dates).lower()

def test_no_random_html_policy():
    assert review_policy({'url':'https://example.org/policy.pdf','pages':['No dates available']})['date_status']=='Review date not identified'
