"""Evidence-led school website audit report, with concise findings and a detailed appendix."""
import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

NAVY=colors.HexColor('#17394F'); TEAL=colors.HexColor('#087D85'); PALE=colors.HexColor('#EFF5F6')

def tidy(value,limit=500):
    value=re.sub(r'\s+',' ',str(value or '')).strip()
    return value if len(value)<=limit else value[:limit].rsplit(' ',1)[0]+'...'

def normal_title(title):
    title=re.sub(r'(?i)\s*(?:\.pdf)?\s+PDF File\s*$','',str(title or '')).strip()
    return title or 'Untitled policy document'

def policy_priority(item):
    status=item.get('date_status','')
    if status in ('Review month passed','Review date passed'):return ('High','Stated review date has passed; confirm the current approved version.')
    if not item.get('dates'):return ('Review','No labelled date extracted; check the original document and OCR if needed.')
    if 'manual' in status.lower():return ('Review','Term-based deadline needs confirmation against the school calendar.')
    return ('Routine','Review date recorded; check policy content and approval separately.')

def render(data,path,branding=None):
    branding=branding or {}
    primary=branding.get("primary", "#17394F")
    accent=branding.get("accent", "#087D85")
    try:
        brand_navy=colors.HexColor(primary);brand_accent=colors.HexColor(accent)
    except ValueError:
        brand_navy=NAVY;brand_accent=TEAL
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='MainTitleX',parent=styles['Title'],fontName='Helvetica-Bold',fontSize=21,leading=25,textColor=brand_navy,spaceAfter=10))
    styles.add(ParagraphStyle(name='SectionX',parent=styles['Heading2'],fontSize=12.5,leading=17,textColor=brand_navy,spaceBefore=17,spaceAfter=8,keepWithNext=True))
    styles.add(ParagraphStyle(name='PolicyX',parent=styles['Heading3'],fontSize=10,leading=14,textColor=brand_navy,spaceBefore=12,spaceAfter=4,keepWithNext=True))
    styles.add(ParagraphStyle(name='BodyX',parent=styles['BodyText'],fontSize=9,leading=13.5,spaceAfter=7))
    styles.add(ParagraphStyle(name='SmallX',parent=styles['BodyX'],fontSize=8,leading=11.5,textColor=colors.HexColor('#425561')))
    styles.add(ParagraphStyle(name='CellX',parent=styles['BodyX'],fontSize=8,leading=11,spaceAfter=0))
    styles.add(ParagraphStyle(name='HeadX',parent=styles['CellX'],fontName='Helvetica-Bold',textColor=colors.white))
    def p(text,style='BodyX'):return Paragraph(escape(tidy(text,2500)),styles[style])
    def footer(canvas,doc):
        canvas.saveState();w,h=doc.pagesize
        canvas.setStrokeColor(colors.HexColor('#D4E0E3'));canvas.line(18*mm,18*mm,w-18*mm,18*mm)
        canvas.setFillColor(colors.HexColor('#51626C'));canvas.setFont('Helvetica',8)
        canvas.drawString(18*mm,13*mm,'School website audit | Evidence and actions')
        canvas.drawRightString(w-18*mm,13*mm,f'Page {doc.page}');canvas.restoreState()
    school=branding.get('school_name') or (urlsplit(data.get('school_url','')).hostname or 'School website')
    created=data.get('generated_utc','')[:10] or date.today().isoformat()
    try:created=date.fromisoformat(created).strftime('%d %B %Y')
    except ValueError:pass
    styles.add(ParagraphStyle(name='CoverSchoolX',parent=styles['Title'],fontName='Helvetica-Bold',fontSize=26,leading=33,textColor=brand_navy,alignment=1,spaceAfter=18))
    styles.add(ParagraphStyle(name='CoverSubX',parent=styles['Title'],fontSize=17,leading=24,textColor=brand_accent,alignment=1,spaceAfter=18))
    styles.add(ParagraphStyle(name='CoverDateX',parent=styles['BodyX'],fontSize=12,leading=18,alignment=1))
    story=[Spacer(1,65*mm),p(school,'CoverSchoolX'),p('School Website Compliance Check','CoverSubX'),p('Report created: '+created,'CoverDateX'),Spacer(1,13*mm),p(data.get('school_url',''),'CoverDateX'),PageBreak(),p('School website audit','MainTitleX'),p(data.get('school_url',''),'SmallX')]
    findings=data.get('findings',[]);policies=data.get('policy_reviews',[])
    warnings=data.get('crawl_warnings',[]);coverage=data.get('link_coverage',{})
    located=sum(bool(f.get('evidence')) for f in findings)
    priorities=[(item,*policy_priority(item)) for item in policies]
    high=[x for x in priorities if x[1]=='High'];review=[x for x in priorities if x[1]=='Review']
    story.append(p('Executive summary','SectionX'))
    story.append(p(f"The scan examined {data.get('pages_examined',0)} website pages, {data.get('pdfs_examined',0)} PDF documents and {data.get('docx_examined',0)} Word documents. Potential evidence was found for {located} of {len(findings)} publication topics. {len(policies)} policy documents were identified for review."))
    story.append(p(f"Policy follow-up: {len(high)} with a stated review date that has passed; {len(review)} needing a date or deadline check. The remaining documents have date evidence, but still require content and approval checks."))
    if warnings:story.append(p(f'{len(warnings)} crawler warnings were recorded, including inaccessible or unreadable resources. These affect the confidence of the review.'))
    story.append(p('Priority actions','SectionX'))
    if high:
        for item,_,action in high[:12]:story.append(p('HIGH | '+normal_title(item.get('title'))+': '+action))
    if review:story.append(p(f'Review the {len(review)} policies with missing or ambiguous dates. The detailed policy register identifies each document.'))
    if not data.get('pdfs_examined'):story.append(p('Investigate document discovery: no PDFs were successfully examined.'))
    if not high and not review:story.append(p('No date-related priority actions were identified from the extracted evidence. Check document contents and approvals before signing off.'))
    story.append(p('Website publication review','SectionX'))
    story.append(p('These findings indicate where supporting information was found. Each topic still needs to be checked against the applicable DfE publication requirements.','SmallX'))
    rows=[[p('Publication topic','HeadX'),p('Finding','HeadX'),p('Evidence location','HeadX')]]
    for f in findings:
        ev=f.get('evidence') or []
        best=next((e for e in ev if e.get('type') in ('PDF','DOCX')),ev[0] if ev else None)
        rows.append([p(f.get('area'),'CellX'),p('Evidence located' if ev else 'Not located in scan','CellX'),p(best.get('url') if best else 'Further search needed','CellX')])
    table=Table(rows,colWidths=[43*mm,37*mm,91*mm],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),brand_navy),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7)]))
    story.append(table)
    external=data.get('external_documents',{})
    story.append(p('Externally hosted policy documents','SectionX'))
    story.append(p(f"Discovered: {external.get('discovered',0)}; attempted: {external.get('processed',0)}; extracted: {external.get('extracted',0)}; pending: {external.get('remaining',0)}. Inaccessible documents are listed in crawl warnings and are not treated as missing policies."))
    external_policies=[x for x in policies if 'docs.google.com' in x.get('url','') or 'drive.google.com' in x.get('url','') or '.sharepoint.com' in x.get('url','') or 'onedrive.live.com' in x.get('url','') or '1drv.ms' in x.get('url','')]
    for item in external_policies[:50]:
        story.append(p(normal_title(item.get('title'))+' | '+item.get('url',''),'SmallX'))
    story.append(p('Policy review register','SectionX'))
    story.append(p('The register records dates taken from policy documents, their page references and the resulting follow-up. Repeated dates within the same document are shown once.','SmallX'))
    if not policies:story.append(p('No eligible policy documents were extracted. Check the document links and crawler warnings.'))
    for item in policies:
        title=normal_title(item.get('title'))
        priority,action=policy_priority(item)
        dates=[];seen=set()
        for d in item.get('dates',[]):
            key=(d.get('label'),d.get('date_text'))
            if key not in seen:seen.add(key);dates.append(d)
        parts=[p(title,'PolicyX'),p(item.get('url',''),'SmallX')]
        if dates:
            parts.append(p('; '.join(f"{d.get('label','Date').replace('_',' ').title()}: {d.get('date_text','')} (p. {d.get('page','?')})" for d in dates[:8])))
        else:parts.append(p('No labelled date was reliably extracted. The document may require manual inspection or OCR.'))
        parts.append(p(f'{priority} | {action}'))
        story.append(KeepTogether(parts))
    story.append(p('Policy content assessment','SectionX'))
    content_checks=0
    for item in policies:
        checks=item.get('criteria') or []
        if not checks:continue
        content_checks+=1
        story.append(p(normal_title(item.get('title')),'PolicyX'))
        for c in checks:
            msg='Evidence on p. '+str(c.get('page')) if c.get('status')=='evidence_found' else 'Not established from extracted text'
            story.append(p(f"{c.get('criterion','Criterion').title()}: {msg}"))
    if not content_checks:story.append(p('Detailed policy-content criteria were not included in this scan output. Policy dates alone do not establish whether the document meets its required content. A rule-based content assessment is still needed.'))
    story.append(p('Website usability and accessibility','SectionX'))
    story.append(p('Automated WCAG 2.2 AA, mobile layout, keyboard navigation, readability and broken-link testing were not included in this scan. These areas require a separate accessibility and UX assessment.'))
    story.append(p('Images and safeguarding','SectionX'))
    story.append(p(f"{data.get('images_found',0)} image references were discovered; {len(data.get('pupil_image_review_candidates',[]))} were flagged by filenames or descriptions for further review. The checker has not visually identified children."))
    story.append(p('Review any identifiable pupil photographs against the school’s safeguarding arrangements, privacy notices and permissions. Where risk warrants it, consider removal, blurring, replacement or access restrictions to reduce copying and AI reuse.'))
    story.append(p('Coverage and exceptions','SectionX'))
    story.append(p(f"Internal URLs discovered: {coverage.get('internal_links_discovered','Unknown')}; URLs attempted: {coverage.get('urls_attempted','Unknown')}; pending: {coverage.get('remaining','Unknown')}. A finished queue does not prove every resource was accessible or all content was extracted."))
    if warnings:
        counts=Counter('OCR needed' if 'OCR' in str(w) or 'Image-only' in str(w) else 'HTTP error' if 'HTTP ' in str(w) else 'Extraction or size issue' for w in warnings)
        story.append(p('Exceptions by type: '+', '.join(f'{k}: {v}' for k,v in counts.items())))
        story.append(p('Selected exceptions','PolicyX'))
        for w in warnings[:30]:story.append(p(str(w)[:320],'SmallX'))
        if len(warnings)>30:story.append(p(f'{len(warnings)-30} further warnings are available in audit.json.','SmallX'))
    story.append(p('Method, sources and limitations','SectionX'))
    story.append(p('This is an evidence-based screening audit, not an Ofsted inspection or a certification of statutory compliance. Dates are extracted from document text; the school should confirm the approved version, content, applicable review cycle and current legal requirements.'))
    for key,url in data.get('sources',{}).items():story.append(p(f'{key.title()}: {url}','SmallX'))
    doc=SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=20*mm,bottomMargin=23*mm,title='School website audit',author='School Website Checker')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',required=True);parser.add_argument('--output',required=True);parser.add_argument('--branding',default='reports/branding.json')
    args=parser.parse_args();data=json.loads(Path(args.input).read_text(encoding='utf-8'))
    branding=json.loads(Path(args.branding).read_text(encoding='utf-8')) if Path(args.branding).exists() else {}
    render(data,args.output,branding)
    Path(args.output).with_name('assessment.json').write_text(json.dumps({'policy_reviews':data.get('policy_reviews',[]),'link_coverage':data.get('link_coverage',{}),'findings':data.get('findings',[])},indent=2),encoding='utf-8')
if __name__=='__main__':main()
