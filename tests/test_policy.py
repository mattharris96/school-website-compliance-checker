from bs4 import BeautifulSoup
from checker.audit import policy_dates, image_inventory, document_review, make_pdf, SOURCES
from pypdf import PdfReader

def test_date_evidence():
    dates=policy_dates('Safeguarding policy. Approved: 12 September 2025. Next review: 12 September 2026.')
    assert len(dates)==2
    assert dates[0]['date_text']=='12 September 2025'

def test_no_false_currentness():
    doc=document_review({'url':'https://example.org/safeguarding-policy.pdf','kind':'PDF','text':'approved: 12 september 2025'})
    assert doc['currency_status']=='manual_review_required'

def test_image_is_only_candidate():
    soup=BeautifulSoup('<img src="/class-photo.jpg" alt="Year 6 pupils">','html.parser')
    img=image_inventory(soup,'https://example.org/')[0]
    assert img['possible_pupil_image'] and img['assessment']=='requires_visual_review'

def test_report_sections(tmp_path):
    data={'school_url':'https://example.org','school_type':'maintained','generated_utc':'now','pages_examined':1,'pdfs_examined':1,'limitations':'Preliminary only','findings':[],'crawl_warnings':[],'sources':SOURCES,'policy_documents':[{'url':'https://example.org/policy.pdf','date_evidence':[{'context':'Approved: 12 September 2025'}]}],'images_found':1,'pupil_image_review_candidates':[],'image_notice':'Review images','link_coverage':{'internal_links_discovered':1}}
    path=tmp_path/'report.pdf';make_pdf(data,path)
    text=' '.join(p.extract_text() for p in PdfReader(path).pages)
    assert 'Policy document dates' in text and 'Images and safeguarding' in text
