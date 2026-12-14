"""Concise, professional, evidence-led PDF reporting."""
from collections import Counter
from datetime import datetime
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
import re
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether

NAV = colors.HexColor('#16354C')
TEAL = colors.HexColor('#147D87')
MUTED = colors.HexColor('#4C5A66')
PALE = colors.HexColor('#F0F5F6')

def clean(text, max_len=230):
    text = str(text or '').replace('\ufffd','').replace('\u00a0',' ')
    text = re.sub(r'\s+', ' ', text).strip(' ,.;:-')
    if len(text)>max_len:
        text=text[:max_len].rsplit(' ',1)[0].rstrip(' ,.;:')+'...'
    return text

def para(text, style):
    return Paragraph(escape(clean(text,1200)), style)

def readable_date(value):
    try:
        return datetime.fromisoformat(value.replace('Z','+00:00')).strftime('%d %B %Y')
    except (ValueError, AttributeError):
        return clean(value,50)

def page_footer(canvas,doc):
    canvas.saveState()
    w,h=doc.pagesize
    canvas.setStrokeColor(colors.HexColor('#DCE5E8'))
    canvas.line(19*mm,17*mm,w-19*mm,17*mm)
    canvas.setFont('Helvetica',8)
    canvas.setFillColor(MUTED)
    canvas.drawString(19*mm,12*mm,'School website review | Evidence for follow-up')
    canvas.drawRightString(w-19*mm,12*mm,f'Page {doc.page}')
    canvas.restoreState()

def make_pdf(result, path):
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='ReportTitle',parent=styles['Title'],fontName='Helvetica-Bold',fontSize=21,leading=26,textColor=NAV,spaceAfter=10,alignment=0))
    styles.add(ParagraphStyle(name='ReportSub',fontName='Helvetica',fontSize=10,leading=15,textColor=MUTED,spaceAfter=14))
    styles.add(ParagraphStyle(name='ReportH1',fontName='Helvetica-Bold',fontSize=13,leading=17,textColor=NAV,spaceBefore=18,spaceAfter=8,keepWithNext=True))
    styles.add(ParagraphStyle(name='ReportH2',fontName='Helvetica-Bold',fontSize=10.5,leading=14,textColor=NAV,spaceBefore=11,spaceAfter=4,keepWithNext=True))
    styles.add(ParagraphStyle(name='ReportBody',fontName='Helvetica',fontSize=9.1,leading=13.8,textColor=colors.HexColor('#24333D'),spaceAfter=7))
    styles.add(ParagraphStyle(name='ReportSmall',parent=styles['ReportBody'],fontSize=8,leading=11.5,textColor=MUTED))
    styles.add(ParagraphStyle(name='ReportHeader',fontName='Helvetica-Bold',fontSize=8.5,leading=12,textColor=colors.white))
    styles.add(ParagraphStyle(name='ReportCell',parent=styles['ReportBody'],fontSize=8.5,leading=12,spaceAfter=0))
    doc=SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=20*mm,bottomMargin=23*mm,title='School website review',author='School Website Compliance Checker')
    story=[]
    host=urlsplit(result.get('school_url','')).hostname or 'School website'
    findings=result.get('findings',[])
    found=[f for f in findings if f.get('status')=='potential_evidence']
    missing=[f for f in findings if f.get('status')!='potential_evidence']
    docs=result.get('policy_documents',[])
    n_pdf=result.get('pdfs_examined',0)
    n_pages=result.get('pages_examined',0)
    story += [para('School website review',styles['ReportTitle']),para(f'{host}  |  {readable_date(result.get("generated_utc",""))}',styles['ReportSub'])]
    story.append(para('Purpose and scope',styles['ReportH1']))
    story.append(para('This review identifies information available on the school website and highlights items that need checking. It is a screening report, not a finding of statutory compliance or an Ofsted judgement.',styles['ReportBody']))
    rows=[['Website',clean(result.get('school_url',''),120)],['School type',clean(result.get('school_type','')).title()],['HTML pages reviewed',str(n_pages)],['PDF documents reviewed',str(n_pdf)],['Word documents reviewed',str(result.get('docx_examined',0))]]
    tab=Table([[para(a,styles['ReportCell']),para(b,styles['ReportCell'])] for a,b in rows],colWidths=[49*mm,120*mm],hAlign='LEFT')
    tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),PALE),('ROWBACKGROUNDS',(0,0),(-1,-1),[PALE,colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
    story.extend([tab,Spacer(1,9),para('Summary',styles['ReportH1'])])
    story.append(para(f'Potential evidence was located for {len(found)} of {len(findings)} topics checked. {len(missing)} topics had no matching text within the pages and documents reviewed. These are search results, not pass or fail decisions.',styles['ReportBody']))
    if n_pdf==0:
        story.append(para('Document coverage needs attention: no PDF text was examined. This does not mean the website has no PDFs. Check download links, response formats and crawler warnings before drawing conclusions.',styles['ReportBody']))
    coverage=result.get('link_coverage',{})
    if coverage.get('limit_reached'):
        story.append(para('The scan reached a crawl limit. Findings may exclude relevant pages or documents.',styles['ReportBody']))
    story.append(para('Publication topics',styles['ReportH1']))
    story.append(para('The table shows where relevant text was found. It does not assess whether the published information is complete, accurate or up to date.',styles['ReportSmall']))
    table_rows=[[para('Topic',styles['ReportHeader']),para('Result',styles['ReportHeader']),para('Best available source',styles['ReportHeader'])]]
    for f in findings:
        ev=f.get('evidence',[])
        # Prefer a direct document or dedicated page over repeated menu text.
        best=sorted(ev,key=lambda e:(0 if e.get('type') in ('PDF','DOCX') else 1, len(urlsplit(e.get('url','')).path)))[0] if ev else None
        source=best.get('url','') if best else 'Not identified in this scan'
        table_rows.append([para(f.get('area',''),styles['ReportCell']),para('Located for review' if best else 'Not located',styles['ReportCell']),para(source,styles['ReportCell'])])
    table=Table(table_rows,colWidths=[43*mm,37*mm,89*mm],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAV),('TEXTCOLOR',(0,0),(-1,0),colors.white),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.6,TEAL),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
    story.append(table)
    story.append(para('Policy document dates',styles['ReportH1']))
    if docs:
        story.append(para(f'{len(docs)} policy-related documents were identified. The dates below are taken from document text and must be checked against the approved version and the policy review cycle.',styles['ReportBody']))
        for item in docs[:80]:
            dates=item.get('date_evidence',[])
            summary='; '.join(clean(d.get('context',''),110) for d in dates[:2]) if dates else 'No labelled approval or review date found'
            story.append(KeepTogether([para(item.get('url',''),styles['ReportH2']),para(summary,styles['ReportBody'])]))
        if len(docs)>80:story.append(para(f'{len(docs)-80} further policy records are available in the JSON report.',styles['ReportSmall']))
    else:
        story.append(para('No policy document text was available for date review. Check attachment discovery and document accessibility before treating policies as missing.',styles['ReportBody']))
    story.append(para('Images and safeguarding',styles['ReportH1']))
    n=result.get('images_found',0);candidates=result.get('pupil_image_review_candidates',[])
    story.append(para(f'{n} image references were recorded. {len(candidates)} have filenames or descriptions that suggest a pupil-image review may be useful. The checker has not visually identified children.',styles['ReportBody']))
    story.append(para('Review publicly displayed photographs against the school’s safeguarding arrangements, image permissions and privacy information. Where identifiable images are unnecessary or create additional risk, consider removing, replacing, blurring or restricting them to reduce copying and AI reuse.',styles['ReportBody']))
    story.append(para('Website usability and accessibility',styles['ReportH1']))
    story.append(para('Usability and accessibility were not tested in this scan. A separate review should cover keyboard access, colour contrast, mobile layouts, navigation, link quality and WCAG 2.2 AA criteria.',styles['ReportBody']))
    warnings=result.get('crawl_warnings',[])
    story.append(para('Scan coverage and exceptions',styles['ReportH1']))
    story.append(para(f'{coverage.get("internal_links_discovered","Unknown")} internal links discovered; {coverage.get("urls_attempted","Unknown")} URLs attempted. This is not confirmation that every link was checked.',styles['ReportBody']))
    if warnings:
        for w in warnings[:12]:story.append(para('• '+clean(w,260),styles['ReportSmall']))
        if len(warnings)>12:story.append(para(f'{len(warnings)-12} further warnings are available in the JSON report.',styles['ReportSmall']))
    else:story.append(para('No crawler warnings were recorded.',styles['ReportBody']))
    story.append(para('Recommended next steps',styles['ReportH1']))
    for line in ['Check any topics marked “Not located” against the relevant DfE publication requirements.','Confirm policy approval dates, review schedules and whether each linked file is the current version.','Investigate missing or inaccessible attachments before finalising the findings.','Carry out a separate accessibility and safeguarding review.']:
        story.append(para('• '+line,styles['ReportBody']))
    story.append(para('Reference guidance',styles['ReportH1']))
    for label,link in result.get('sources',{}).items():story.append(para(f'{label.title()}: {link}',styles['ReportSmall']))
    doc.build(story,onFirstPage=page_footer,onLaterPages=page_footer)
