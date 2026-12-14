from checker.assessment import render
from pypdf import PdfReader

def test_report_retains_detail_and_deduplicates(tmp_path):
    data={'school_url':'https://example.org','pages_examined':12,'pdfs_examined':4,'docx_examined':0,
      'findings':[{'area':'SEND','evidence':[{'url':'https://example.org/send','type':'HTML'}]}],
      'policy_reviews':[{'url':'https://example.org/policy.pdf','title':'Safeguarding Policy.pdf PDF File','date_status':'Review month passed','dates':[{'label':'approved','date_text':'September 2025','page':1},{'label':'approved','date_text':'September 2025','page':2},{'label':'next_review','date_text':'September 2026','page':1}]}],
      'images_found':9,'pupil_image_review_candidates':[],'crawl_warnings':['Image-only PDF needs OCR: https://example.org/scan.pdf'],
      'link_coverage':{'internal_links_discovered':20,'urls_attempted':18,'remaining':0},'sources':{}}
    path=tmp_path/'report.pdf';render(data,path)
    text=' '.join(page.extract_text() for page in PdfReader(path).pages)
    for phrase in ['Priority actions','Policy review register','September 2026','Policy content assessment','Website usability and accessibility','Coverage and exceptions','SEND']:
        assert phrase in text
    assert text.count('Approved: September 2025')==1
    assert 'Policy.pdf PDF File' not in text
