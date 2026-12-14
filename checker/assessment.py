"""Evidence-quality assessment of existing audit.json; no legal certification."""
import argparse
import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

# Required elements are *screening criteria*, not legal requirements. These are
# conservative checks; statutory completeness requires a maintained legal ruleset.
SCREENING = {
 'Contact details': ('telephone', 'email', 'address'),
 'Admissions': ('admission', 'apply'),
 'Behaviour policy': ('behaviour',),
 'Complaints procedure': ('complaint', 'procedure'),
 'Curriculum': ('curriculum',),
 'Governance': ('governor',),
 'SEND': ('special educational needs',),
 'Pupil premium': ('pupil premium',),
 'PE and sport premium': ('sport premium',),
 'Equality': ('equality',),
 'Ofsted reports': ('ofsted',),
 'School opening hours': ('hours',),
 'School uniform': ('uniform',),
 'Charging and remissions': ('charging',),
 'Financial information': ('financial',),
 'Assessment results': ('results',),
 'Safeguarding signposting': ('safeguarding',),
 'Accessibility information': ('accessibility',),
}

def parse_date(value):
    value=str(value or '').strip()
    for fmt in ('%d %B %Y','%d %b %Y','%d/%m/%Y','%d-%m-%Y','%Y-%m-%d'):
        try:return datetime.strptime(value,fmt).date()
        except ValueError:pass
    return None

def date_assessment(policy, today=None):
    today=today or date.today()
    dates=policy.get('date_evidence') or []
    due=[]; reviewed=[]
    for d in dates:
        context=str(d.get('context','')).lower()
        parsed=parse_date(d.get('date_text'))
        if not parsed:continue
        if re.search(r'next review|review due|due for review',context):due.append(parsed)
        elif re.search(r'approved|adopted|ratified|last review|reviewed|updated',context):reviewed.append(parsed)
    if any(d<today for d in due):return 'Review date passed', 'The stated next review date is in the past.'
    if any(d>today for d in reviewed):return 'Date anomaly', 'An approval or last-review date appears to be in the future.'
    if due:return 'Review date not passed', 'The stated next review date has not passed; check approval and content.'
    return 'Date not established', 'No reliable next-review date was extracted.'

def assess(data,today=None):
    today=today or date.today()
    policies=[]
    for p in data.get('policy_documents',[]):
        status,reason=date_assessment(p,today)
        policies.append({'url':p.get('url',''),'status':status,'reason':reason,'dates':p.get('date_evidence',[])})
    findings=[]
    for f in data.get('findings',[]):
        ev=f.get('evidence') or []
        text=' '.join(str(e.get('snippet','')) for e in ev).lower()
        criteria=SCREENING.get(f.get('area'),())
        missing=[x for x in criteria if x not in text]
        if not ev:
            status='Not located'; reason='No supporting text found within the scan.'
        elif missing:
            status='Further evidence needed';reason='Evidence excerpts do not establish: '+', '.join(missing)+'.'
        else:
            status='Content indicated';reason='The available excerpts contain the screening terms; accuracy and full statutory coverage remain unverified.'
        findings.append({'area':f.get('area',''),'status':status,'reason':reason,'source':ev[0].get('url','') if ev else '', 'evidence_count':len(ev)})
    return {'website':data.get('school_url',''),'school_type':data.get('school_type',''),'generated_utc':data.get('generated_utc',''), 'pages_examined':data.get('pages_examined',0),'pdfs_examined':data.get('pdfs_examined',0),'docx_examined':data.get('docx_examined',0),'findings':findings,'policies':policies,'policy_reviews':data.get('policy_reviews',[]),'warnings':data.get('crawl_warnings',[]),'coverage':data.get('link_coverage',{}),'image_count':data.get('images_found',0),'image_candidates':len(data.get('pupil_image_review_candidates',[])),'sources':data.get('sources',{})}

def render_pdf(result,path):
    navy=colors.HexColor('#17374C'); light=colors.HexColor('#EDF3F5')
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Main',parent=styles['Title'],fontSize=20,leading=25,textColor=navy,spaceAfter=12))
    styles.add(ParagraphStyle(name='Section',parent=styles['Heading2'],fontSize=12,leading=16,textColor=navy,spaceBefore=15,spaceAfter=7))
    styles.add(ParagraphStyle(name='BodyX',parent=styles['BodyText'],fontSize=9,leading=13,spaceAfter=6))
    styles.add(ParagraphStyle(name='CellX',parent=styles['BodyText'],fontSize=8,leading=11))
    def p(text,style='BodyX'):
        return Paragraph(escape(str(text or '')),styles[style])
    def footer(canvas,doc):
        canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#63737B'))
        canvas.drawString(19*mm,13*mm,'School website audit | Evidence-based screening')
        canvas.drawRightString(191*mm,13*mm,f'Page {doc.page}')
    story=[p('School website audit','Main'),p(result['website']),p('Assessment date: '+date.today().strftime('%d %B %Y')),
           p('Executive summary','Section')]
    counts={x:sum(f['status']==x for f in result['findings']) for x in ('Content indicated','Further evidence needed','Not located')}
    story.append(p(f"Of {len(result['findings'])} publication topics, {counts['Content indicated']} have content indicators, {counts['Further evidence needed']} need additional evidence and {counts['Not located']} were not located. These are evidence-quality findings, not a statutory compliance rating."))
    story.append(p(f"Coverage: {result['pages_examined']} HTML pages, {result['pdfs_examined']} PDFs and {result['docx_examined']} Word documents examined."))
    if not result['pdfs_examined']:story.append(p('Attention: No PDFs were examined. Document coverage is incomplete until download links and crawler errors are checked.'))
    story.append(p('Publication findings','Section'))
    rows=[[p('Area','CellX'),p('Assessment','CellX'),p('Evidence and follow-up','CellX')]]
    for f in result['findings']:
        detail=f['reason']+ (' Source: '+f['source'] if f['source'] else '')
        rows.append([p(f['area'],'CellX'),p(f['status'],'CellX'),p(detail,'CellX')])
    table=Table(rows,colWidths=[38*mm,42*mm,91*mm],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),light),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,light]),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7)]))
    story.append(table)
    story.append(p('Policy review dates','Section'))
    if not result['policies']:story.append(p('No policy dates were available for assessment. Review document extraction and coverage.'))
    for policy in result['policies'][:80]:
        story.append(p(policy['url']))
        story.append(p(policy['status']+'. '+policy['reason']))
    story.append(p('Policy content checks','Section'))
    if result.get('policy_reviews'):
        for review in result['policy_reviews'][:80]:
            story.append(p(review['category']+' | '+review['url']))
            story.append(p('Review date: '+review['date_status'].replace('_',' ')+'. Content: '+review['content_status'].replace('_',' ')+'.'))
            for d in review.get('dates',[])[:5]:
                story.append(p(d['label'].replace('_',' ').title()+': '+d['date_text']+' (PDF page '+str(d['page'])+')'))
            for c in review.get('criteria',[]):
                story.append(p(c['criterion'].title()+': '+('Evidence located on page '+str(c['page']) if c['status']=='evidence_found' else 'Not established from extracted text')))
    else:story.append(p('No policy content assessments were available. Check document discovery and extraction.'))
    story.append(p('Images and safeguarding','Section'))
    story.append(p(f"{result['image_count']} image references recorded; {result['image_candidates']} filename or description matches flagged for review. The checker does not identify children in photographs. Review identifiable pupil images and consider removal or restricted access where appropriate to reduce safeguarding and AI reuse risks."))
    story.append(p('Coverage and exceptions','Section'))
    if result['coverage'].get('limit_reached'):story.append(p('Crawl limit reached. Some content may not have been reviewed.'))
    for warning in result['warnings'][:12]:story.append(p(str(warning)[:260]))
    story.append(p('Method and limits','Section'))
    story.append(p('This audit evaluates available excerpts and explicit policy dates. It does not verify every statutory sub-requirement, the accuracy of school statements, approval authority, policy-specific review cycles, scanned PDF contents or complete site coverage. An item is not marked compliant without sufficient rule-specific evidence.'))
    doc=SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=20*mm,bottomMargin=23*mm)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    data=json.loads(Path(args.input).read_text(encoding='utf-8'))
    result=assess(data)
    render_pdf(result,args.output)
    Path(args.output).with_name('assessment.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
if __name__=='__main__':main()
