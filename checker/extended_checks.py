"""Supplementary policy relevance, content and website-quality checks.

All findings are evidence screens, not legal or Ofsted determinations.
"""
import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

POLICIES={
 'safeguarding':{'title':r'safeguarding|child protection','sections':{'designated safeguarding lead':r'designated safeguarding lead|\bdsl\b','reporting concerns':r'report(?:ing)? (?:a |any )?concerns?|disclosure','referrals':r'children.s social care|referral|local authority designated officer','staff allegations':r'allegations? against staff|low.level concerns?','training':r'safeguarding training|staff training'}},
 'behaviour':{'title':r'behaviour|anti.bullying','sections':{'expectations':r'expected behaviour|behaviour expectations|school rules','response':r'sanctions?|consequences?|restorative','bullying':r'bullying','SEND adjustments':r'reasonable adjustments|special educational needs|\bsend\b'}},
 'complaints':{'title':r'complaints? (?:policy|procedure)|school complaints','sections':{'how to complain':r'how to complain|submit a complaint|make a complaint','stages':r'stage 1|stage one|informal resolution','escalation':r'appeal|panel|escalat','timescales':r'working days|school days|timeframe'}},
 'send':{'title':r'\bsend\b|\bsen\b|special educational needs','sections':{'SEND responsibilities':r'senco|sendco|special educational needs coordinator','support':r'provision|reasonable adjustments|support','engagement':r'parents|carers|consultation'}},
 'admissions':{'title':r'admissions? (?:policy|arrangements?)','sections':{'applications':r'apply|application','allocation':r'oversubscription|allocation|priority','appeals':r'appeal'}},
 'equality':{'title':r'equality (?:policy|statement)|equality objectives','sections':{'duties':r'equality act|public sector equality','objectives':r'equality objectives?','access':r'accessibility|reasonable adjustments'}},
 'attendance':{'title':r'attendance policy','sections':{'absence reporting':r'absence|report.*absen','unauthorised absence':r'unauthorised|persistent absence','support':r'support|intervention'}},
 'charging':{'title':r'charging and remissions|charging policy','sections':{'charges':r'charges?|charging','remissions':r'remissions?|waiver','activities':r'activities|trips|visits'}},
}

def policy_checks(checkpoint):
    results=[]
    for doc in checkpoint.get('documents',[]):
        if doc.get('kind') not in ('PDF','DOCX'):continue
        pages=doc.get('pages') or [doc.get('text','')]
        title=doc.get('title','') or pages[0][:180]
        for category,rubric in POLICIES.items():
            if not re.search(rubric['title'],title,re.I):continue
            checks=[]
            for name,pattern in rubric['sections'].items():
                hit=next(((i,re.search(pattern,text,re.I)) for i,text in enumerate(pages,1) if re.search(pattern,text,re.I)),None)
                checks.append({'criterion':name,'status':'text_evidence' if hit else 'not_established','page':hit[0] if hit else None,
                               'excerpt':re.sub(r'\s+',' ',pages[hit[0]-1][max(0,hit[1].start()-70):hit[1].end()+120]) if hit else None})
            results.append({'category':category,'title':title,'url':doc.get('url'),'checks':checks,
                            'assessment':'content_screened_not_certified'})
            break
    return results

def quality_checks(checkpoint):
    documents=checkpoint.get('documents',[])
    pages=[d for d in documents if d.get('kind')=='HTML']
    images=checkpoint.get('images',[])
    missing_alt=[x for x in images if not str(x.get('alt','')).strip()]
    warnings=checkpoint.get('warnings',[])
    broken=[x for x in warnings if re.search(r'HTTP (404|410)\b',str(x))]
    return {'html_pages_reviewed':len(pages),'image_references':len(images),'images_without_alt_attribute_text':len(missing_alt),
            'image_examples_missing_alt':[x.get('src') for x in missing_alt[:15]],'broken_links_observed':broken[:100],
            'accessibility_status':'partial automated signals only: WCAG 2.2 AA requires axe-core and manual checks',
            'pupil_images':'No visual classification performed; filenames and alt text cannot confirm that children appear',
            'lighthouse':'not run','keyboard':'not tested','contrast':'not tested','pdf_accessibility':'not tested'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',required=True);p.add_argument('--out',required=True)
    args=p.parse_args();state=json.loads(Path(args.checkpoint).read_text(encoding='utf-8'))
    result={'policy_content':policy_checks(state),'website_quality':quality_checks(state),
            'ofsted_context':{'status':'separate inspection evidence review required','source':'https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information'}}
    target=Path(args.out);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Policy documents screened:',len(result['policy_content']))
if __name__=='__main__':main()
