"""Evidence-led DfE publication screening. Not a statutory certification.

Works with reports/audit.json from the existing school website crawler.
No FastAPI, external AI service, or network access required.
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from pypdf import PdfReader, PdfWriter

MAINTAINED='https://www.gov.uk/guidance/what-maintained-schools-must-publish-online'
ACADEMY='https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online'
OFSTED='https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information'
# Screening indicators, NOT a substitute for a versioned, legally reviewed requirements catalogue.
# Grouped phrases are alternative evidence terms. ALL groups must be found in the SAME document.
RULES=[
 ('contact','Contact details',[['school address','postal address','postcode'],['telephone','phone number'],['email','@']], 'statutory'),
 ('admissions','Admission information',[['admission','apply for a place'],['appeal','admissions authority']], 'conditional'),
 ('behaviour','Behaviour policy',[['behaviour'],['policy','procedure']], 'statutory'),
 ('complaints','Complaints procedure',[['complaint'],['procedure','how to complain','stages']], 'statutory'),
 ('curriculum','Curriculum information',[['curriculum'],['subjects','subject content','year group']], 'statutory'),
 ('governance','Governance information',[['governor','governing body'],['register of interests','business interests','attendance']], 'statutory'),
 ('send','SEND information',[['special educational needs','send'],['senco','sendco','contact']], 'statutory'),
 ('equality','Equality information',[['equality'],['objectives','public sector equality']], 'statutory'),
 ('pupil_premium','Pupil premium',[['pupil premium'],['strategy','spending','impact']], 'conditional'),
 ('pe_premium','PE and sport premium',[['sport premium','pe premium'],['impact','spending','allocation']], 'conditional'),
 ('opening_hours','School opening hours',[['opening hours','school day','school hours']], 'statutory'),
 ('uniform','School uniform',[['uniform'],['cost','supplier','second-hand']], 'statutory'),
 ('charging','Charging and remissions',[['charging'],['remission','waiver']], 'statutory'),
 ('financial','Financial information',[['financial benchmarking','financial benchmarking and insights','financial information']], 'conditional'),
 ('results','Assessment results',[['performance tables','results','key stage 2']], 'conditional'),
 ('careers','Careers programme',[['careers programme','careers guidance']], 'conditional'),
 ('remote','Remote education',[['remote education','remote learning']], 'recommended_or_conditional'),
 ('ethos','Ethos and values',[['ethos','values','vision']], 'recommended'),
 ('ofsted','Ofsted report information',[['ofsted'],['report','inspection']], 'statutory'),
]

def normalize(text):
    return re.sub(r'\s+',' ',str(text or '')).lower()

def documents_from_checkpoint(checkpoint):
    if not checkpoint:return []
    state=json.loads(Path(checkpoint).read_text(encoding='utf-8'))
    return [{'url':d.get('url',''),'kind':d.get('kind',''),'text':normalize(' '.join(d.get('pages') or []) or d.get('text','')),'title':d.get('title','')} for d in state.get('documents',[])]

def documents_from_audit(audit):
    # Snippets are partial. Never silently promote them to complete documents.
    seen=set();docs=[]
    for f in audit.get('findings',[]):
        for e in f.get('evidence',[]):
            url=e.get('url','')
            if not url or url in seen:continue
            seen.add(url)
            docs.append({'url':url,'kind':e.get('type',''),'text':normalize(e.get('snippet','')),'title':'','partial':True})
    return docs

def assess(audit,documents):
    results=[];school_type=audit.get('school_type','maintained')
    source=MAINTAINED if school_type=='maintained' else ACADEMY
    complete=not audit.get('link_coverage',{}).get('remaining',0) and not audit.get('link_coverage',{}).get('limit_reached',False)
    for key,title,groups,classification in RULES:
        candidates=[]
        for d in documents:
            text=d.get('text','')
            matches=[next((term for term in group if term in text),None) for group in groups]
            score=sum(bool(x) for x in matches)
            if score:
                candidates.append((score,d,matches))
        candidates.sort(key=lambda x:x[0],reverse=True)
        if not candidates:
            status='Not located in reviewed evidence'
            reason='No relevant evidence found in the available material.'
        elif candidates[0][0]<len(groups):
            status='Further evidence required'
            reason='Some screening elements could not be established from the same document.'
        else:
            status='Content indicators located'
            reason='All screening indicators were located in one document; statutory completeness and accuracy remain unverified.'
        if not complete and status=='Not located in reviewed evidence':status='Inconclusive - crawl incomplete'
        best=candidates[0] if candidates else None
        results.append({'id':key,'title':title,'classification':classification,'status':status,'reason':reason,
                        'source':source,'evidence_url':best[1]['url'] if best else None,
                        'matched_elements':[{'terms':g,'matched':m} for g,m in zip(groups,best[2])] if best else [],
                        'missing_elements':[' / '.join(g) for g,m in zip(groups,best[2]) if not m] if best else [' / '.join(g) for g in groups],
                        'partial_evidence':bool(best and best[1].get('partial')),
                        'action':'Check the full source document and current applicable DfE requirement before signing off.'})
    return {'school_url':audit.get('school_url',''),'school_type':school_type,
            'generated_utc':datetime.now(timezone.utc).isoformat(),'discovery_complete':complete,
            'ruleset_status':'illustrative screening rubrics; legal review required',
            'findings':results,'policy_reviews':audit.get('policy_reviews',[]),
            'safeguarding_images':{'references':audit.get('images_found',0),'review_candidates':len(audit.get('pupil_image_review_candidates',[]))},
            'accessibility':{'status':'Not tested','required_next_step':'Automated axe-core/Playwright WCAG screening plus manual keyboard and PDF accessibility review'},
            'ofsted_context':{'status':'Not an inspection judgement','source':OFSTED},
            'sources':[source,OFSTED]}

def render_appendix(result,path,extended=None):
    extended=extended or {}
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='AuditSection',parent=styles['Heading2'],textColor=colors.HexColor('#17394F'),spaceBefore=12,spaceAfter=6))
    styles.add(ParagraphStyle(name='AuditBody',parent=styles['BodyText'],fontSize=9,leading=13,spaceAfter=5))
    styles.add(ParagraphStyle(name='AuditCell',parent=styles['AuditBody'],fontSize=8,leading=11))
    def para(s,style='AuditBody'):return Paragraph(escape(str(s or '')),styles[style])
    story=[para('Detailed publication requirement screening','Title'),para(result['school_url']),
           para('Evidence screening only. These checks do not certify compliance or replace a reviewed statutory requirements catalogue.')]
    for item in result['findings']:
        story.append(para(item['title'],'AuditSection'))
        story.append(para(f"Status: {item['status']} | Classification: {item['classification']}"))
        story.append(para(item['reason']))
        if item['evidence_url']:story.append(para('Evidence: '+item['evidence_url']))
        if item['missing_elements']:story.append(para('Further checks: '+', '.join(item['missing_elements'])))
        story.append(para('Reference: '+item['source']))
    story.append(para('Policy content screening by document','AuditSection'))
    policy_items=extended.get('policy_content',[])
    if policy_items:
        for item in policy_items[:100]:
            story.append(para(item.get('title') or item.get('url'),'AuditSection'))
            story.append(para('Document: '+str(item.get('url',''))))
            for check in item.get('checks',[]):
                label='Evidence on page '+str(check['page']) if check.get('page') else 'Not established from extracted text'
                story.append(para(check['criterion'].title()+': '+label))
                if check.get('excerpt'):story.append(para('Excerpt: '+check['excerpt'][:220]))
    else:story.append(para('No eligible document-level content screens available.','AuditBody'))
    quality=extended.get('website_quality',{})
    story.append(para('Website quality observations','AuditSection'))
    story.append(para('Images without descriptive alt text in captured HTML: '+str(quality.get('images_without_alt_attribute_text','Not assessed'))))
    story.append(para('Observed broken links: '+str(len(quality.get('broken_links_observed',[])))))
    story.append(para('Automated WCAG and PDF accessibility certification: not performed.'))
    story.append(para('Policy assurance','AuditSection'))
    story.append(para(f"{len(result['policy_reviews'])} policy review records available. Dates and approval require review of the actual policy text and applicable review cycle."))
    story.append(para('Accessibility and safeguarding','AuditSection'))
    story.append(para('Accessibility: not tested. Run WCAG 2.2 AA automated screening and manual checks.'))
    story.append(para(f"Image references: {result['safeguarding_images']['references']}; possible pupil-image review candidates: {result['safeguarding_images']['review_candidates']}. Review images and permissions manually."))
    story.append(para('Ofsted inspection context','AuditSection'))
    story.append(para('Ofsted inspects school provision, not simply whether text appears on a website. Published information is only one source of evidence.'))
    doc=SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=20*mm,bottomMargin=20*mm)
    doc.build(story)

def merge_pdf(original,appendix):
    original=Path(original);appendix=Path(appendix)
    writer=PdfWriter()
    for source in (original,appendix):
        for page in PdfReader(str(source)).pages:writer.add_page(page)
    tmp=original.with_suffix('.merged.pdf')
    with tmp.open('wb') as out:writer.write(out)
    tmp.replace(original)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--audit',required=True);ap.add_argument('--checkpoint')
    ap.add_argument('--out',default='reports/compliance-screening.json')
    ap.add_argument('--appendix',default='reports/compliance-appendix.pdf')
    ap.add_argument('--merge-with')
    ap.add_argument('--extended')
    args=ap.parse_args()
    audit=json.loads(Path(args.audit).read_text(encoding='utf-8'))
    docs=documents_from_checkpoint(args.checkpoint) if args.checkpoint and Path(args.checkpoint).exists() else documents_from_audit(audit)
    result=assess(audit,docs)
    out=Path(args.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    extended=json.loads(Path(args.extended).read_text(encoding='utf-8')) if args.extended and Path(args.extended).exists() else {}
    render_appendix(result,args.appendix,extended)
    if args.merge_with:merge_pdf(args.merge_with,args.appendix)
    print(f"Screened {len(result['findings'])} topics using {len(docs)} available document records")
if __name__=='__main__':main()
