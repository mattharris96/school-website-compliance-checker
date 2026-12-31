"""Human-readable school website publication review from existing audit.json.

This is a presentation layer. It never changes crawl, extraction or compliance data.
Run: python -m checker.human_report --input reports/audit.json --output reports/school-website-review.pdf
"""
from __future__ import annotations
import argparse
import json
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, PageBreak, Image
from xml.sax.saxutils import escape

NAVY = colors.HexColor('#17324F')
TEAL = colors.HexColor('#147D79')
AMBER = colors.HexColor('#986100')
RED = colors.HexColor('#A33D3D')
GREY = colors.HexColor('#506073')
LIGHT = colors.HexColor('#EDF3F7')

# Starting checklist for a primary school. Apply school-type rules in the
# assessment engine; this report does not certify any requirement.
TOPICS = [
 ('School information', ['Contact details','School opening hours','Admissions','School uniform']),
 ('Leadership and accountability', ['Governance','Ofsted reports','Complaints procedure','Financial information']),
 ('Teaching and outcomes', ['Curriculum','Assessment results','Remote education']),
 ('Pupil support and safeguarding', ['Safeguarding signposting','Behaviour policy','SEND','Equality','Accessibility information']),
 ('Funding and policies', ['Pupil premium','PE and sport premium','Charging and remissions']),
]
ALIASES = {
 'School contact details':'Contact details', 'Governors':'Governance',
 'Ofsted':'Ofsted reports', 'Behaviour':'Behaviour policy',
 'Special educational needs':'SEND', 'SEN':'SEND',
 'School hours':'School opening hours', 'Exam and Assessment Results':'Assessment results',
 'Performance tables':'Assessment results', 'Uniform':'School uniform',
 'Safeguarding':'Safeguarding signposting', 'Equality objectives':'Equality',
 'PE and Sport Premium':'PE and sport premium',
}
MISSING = 'Information could not be found or is not obviously stated.'
UNCLEAR = 'Relevant information was identified, but its completeness needs checking.'
FOUND = 'Relevant information was found on the school website.'


def clean(value, limit=1200):
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    text = re.sub(r'(?i)\b(?:http error|traceback|exception|crawler|scrap(?:e|ing)|extracted|wcag certification)\b[^.]*\.?', '', text)
    return text[:limit].strip()


def canonical(label):
    label = clean(label, 150)
    return ALIASES.get(label, label)


def status(item):
    raw = str(item.get('status', '')).lower()
    if raw in {'not_located','missing','not_found','absent','no_evidence'}:
        return 'Not found', MISSING
    if raw in {'potential_evidence','found','present','available','evidence_found'}:
        return 'Located', FOUND
    if raw in {'partial','unclear','needs_review','needs_clarification'}:
        return 'Needs clarification', UNCLEAR
    return 'Needs clarification', UNCLEAR


def valid_link(url):
    try:
        p = urlsplit(str(url))
        return p.scheme in ('https','http') and bool(p.netloc) and not p.username and not p.password
    except (ValueError, TypeError):
        return False


def evidence_for(item):
    out = []
    for e in item.get('evidence', []) or []:
        if not isinstance(e, dict):
            continue
        url = e.get('url', '')
        if valid_link(url) and url not in out:
            out.append(url)
    return out[:2]


def details_for(item):
    """Extract concise, traceable detail from evidence excerpts, never invent facts.

    The crawler currently stores keyword-centred snippets. A detailed contact
    address/name may be absent even when a page was found; say so plainly.
    """
    details = []
    for evidence in item.get('evidence', []) or []:
        if not isinstance(evidence, dict):
            continue
        snippet = clean(evidence.get('snippet') or evidence.get('excerpt') or '', 420)
        if not snippet or snippet.lower() in {'none', 'n/a'}:
            continue
        # Evidence snippets may be partial sentences. Present as an excerpt,
        # not as an independently verified statement about the school.
        if snippet.lower() not in {d.lower() for d in details}:
            details.append(snippet)
        if len(details) == 2:
            break
    if details:
        return 'The website includes the following relevant information: ' + ' … '.join(details)
    if item.get('summary') or item.get('description'):
        return clean(item.get('summary') or item.get('description'), 600)
    return 'The information was identified, but its specific details could not be confirmed from the evidence available for this review.'

def normalized_findings(data):
    # Preserve one finding per publication topic, favouring a located result
    # over an ambiguous one, and never equating a keyword hit with compliance.
    ranked = {'Located':2, 'Needs clarification':1, 'Not found':0}
    found = OrderedDict()
    for item in data.get('findings', []) or []:
        if not isinstance(item, dict):
            continue
        name = canonical(item.get('area') or item.get('name') or '')
        if not name:
            continue
        state, phrase = status(item)
        row = {'name':name,'state':state,'phrase':phrase,'links':evidence_for(item),'details':(MISSING if state == 'Not found' else details_for(item))}
        if name not in found or ranked[state] > ranked[found[name]['state']]:
            found[name] = row
        elif name in found:
            found[name]['links'] = list(dict.fromkeys(found[name]['links'] + row['links']))[:2]
    return found


def policy_rows(data):
    # Only describe information explicitly present in extracted review data.
    rows = OrderedDict()
    for p in data.get('policy_documents', []) or []:
        if not isinstance(p, dict):
            continue
        url = p.get('url', '')
        title = clean(p.get('title') or p.get('review', {}).get('title') or 'Policy document', 140)
        key = url or title.lower()
        if key in rows:
            continue
        review = p.get('review') or {}
        dates = p.get('date_evidence') or review.get('dates') or []
        date_labels = []
        for d in dates:
            if isinstance(d, dict):
                label = clean(d.get('label') or 'Date', 40)
                date = clean(d.get('date_text') or '', 60)
                if date:
                    date_labels.append(f'{label}: {date}')
        # Use short verified excerpts, not invented summaries of policy contents.
        summary = clean(review.get('summary') or review.get('content_summary') or '', 450)
        if not summary:
            summary = 'The document was identified. A detailed summary of its provisions was not available in the assessment data.'
        rows[key] = {'title':title,'url':url if valid_link(url) else '',
                     'dates':list(dict.fromkeys(date_labels))[:3], 'summary':summary}
    return list(rows.values())


def report_model(data):
    findings = normalized_findings(data)
    policies = policy_rows(data)
    grouped = []
    used = set()
    for heading, names in TOPICS:
        items = []
        for name in names:
            item = findings.get(name, {'name':name,'state':'Not found','phrase':MISSING,'links':[],'details':'No specific information was available to describe.'})
            items.append(item)
            used.add(name)
        grouped.append((heading,items))
    extra = [x for k,x in findings.items() if k not in used]
    if extra:
        grouped.append(('Additional publication areas',extra))
    all_items = [item for _, items in grouped for item in items]
    counts = {label:sum(x['state']==label for x in all_items)
              for label in ('Located','Needs clarification','Not found')}
    return grouped, policies, counts


def safe_para(text):
    return escape(clean(text, 1600))


def link_paragraph(url, styles):
    if not valid_link(url):
        return None
    # Escaping both text and attribute protects ReportLab markup.
    safe = escape(url, {'"':'&quot;'})
    label = escape(urlsplit(url).netloc + urlsplit(url).path[:72])
    return Paragraph(f'<link href="{safe}" color="#147D79">{label}</link>', styles['Small'])


def generate(data, output, logo=None):
    grouped, policies, counts = report_model(data)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='CoverTitle', parent=styles['Title'], fontSize=23, leading=29, textColor=NAVY, spaceAfter=12))
    styles.add(ParagraphStyle(name='SectionCustom', parent=styles['Heading2'], fontSize=14, leading=18, textColor=NAVY, spaceBefore=16, spaceAfter=9))
    styles.add(ParagraphStyle(name='ItemCustom', parent=styles['Heading3'], fontSize=10.5, leading=14, textColor=NAVY, spaceBefore=9, spaceAfter=4))
    styles.add(ParagraphStyle(name='BodyCustom', parent=styles['BodyText'], fontSize=9.5, leading=14, spaceAfter=5))
    styles.add(ParagraphStyle(name='Small', parent=styles['BodyText'], fontSize=8, leading=11, textColor=GREY, spaceAfter=3, wordWrap='CJK'))
    styles.add(ParagraphStyle(name='CenteredCustom', parent=styles['BodyText'], alignment=TA_CENTER, fontSize=10, leading=15, textColor=GREY))
    doc = SimpleDocTemplate(str(output), pagesize=(210*mm,297*mm), leftMargin=20*mm, rightMargin=20*mm, topMargin=22*mm, bottomMargin=20*mm,
                            title='School website publication review')
    story = []
    website = data.get('school_url') or data.get('url') or 'School website'
    school = clean(data.get('school_name') or urlsplit(str(website)).hostname or 'School', 120)
    if logo and Path(logo).is_file():
        from PIL import Image as PILImage
        with PILImage.open(logo) as picture:
            width, height = picture.size
        scale = min(1.0, 42*mm/width, 32*mm/height)
        story.append(Image(str(logo), width=width*scale, height=height*scale))
        story.append(Spacer(1,6*mm))
    story.extend([Spacer(1,15*mm), Paragraph('School website<br/>publication review', styles['CoverTitle']),
                  Paragraph(safe_para(school),styles['SectionCustom']),
                  Paragraph('A clear review of the information available to parents, carers and the wider school community.',styles['BodyCustom']),
                  Spacer(1,8*mm)])
    date = str(data.get('generated_utc') or datetime.now(timezone.utc).date().isoformat())[:10]
    story.append(Paragraph(f'Review date: {escape(date)}',styles['BodyCustom']))
    story.append(Paragraph('Website: '+safe_para(website),styles['Small']))
    story.append(Spacer(1,8*mm))
    story.append(Paragraph('At a glance',styles['SectionCustom']))
    summary = [
        [Paragraph('<b>Information located</b>',styles['BodyCustom']),str(counts['Located'])],
        [Paragraph('<b>Needs clarification</b>',styles['BodyCustom']),str(counts['Needs clarification'])],
        [Paragraph('<b>Not clearly found</b>',styles['BodyCustom']),str(counts['Not found'])],
    ]
    table = Table(summary,colWidths=[115*mm,35*mm],hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('GRID',(0,0),(-1,-1),0.5,colors.white),('TEXTCOLOR',(1,0),(1,-1),NAVY),('FONTNAME',(1,0),(1,-1),'Helvetica-Bold'),('FONTSIZE',(1,0),(1,-1),12),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
    story.append(table)
    story.append(Spacer(1,6*mm))
    story.append(Paragraph('This review identifies publication evidence. Finding a reference to a subject does not, by itself, confirm that every legal requirement has been met.',styles['BodyCustom']))
    story.append(PageBreak())
    story.append(Paragraph('Website information review',styles['CoverTitle']))
    for heading, items in grouped:
        story.append(Paragraph(safe_para(heading),styles['SectionCustom']))
        for item in items:
            colour = {'Located':TEAL,'Needs clarification':AMBER,'Not found':RED}[item['state']]
            blocks = [Paragraph(safe_para(item['name']),styles['ItemCustom']),
                      Paragraph(f'<font color="{colour.hexval()}"><b>{escape(item["state"])}</b></font>  {safe_para(item["phrase"])}',styles['BodyCustom'])]
            blocks.append(Paragraph(safe_para(item.get('details') or MISSING), styles['BodyCustom']))
            if item['links']:
                blocks.append(Paragraph('Where this was found:',styles['Small']))
                blocks.extend(filter(None,(link_paragraph(url,styles) for url in item['links'])))
            story.append(KeepTogether(blocks))
    story.append(PageBreak())
    story.append(Paragraph('Policy document review',styles['CoverTitle']))
    if not policies:
        story.append(Paragraph(MISSING,styles['BodyCustom']))
    for p in policies:
        blocks = [Paragraph(safe_para(p['title']),styles['ItemCustom']),
                  Paragraph(safe_para(p['summary']),styles['BodyCustom'])]
        if p['dates']:
            blocks.append(Paragraph('Dates identified: '+safe_para('; '.join(p['dates'])),styles['BodyCustom']))
        else:
            blocks.append(Paragraph('Approval or review date: '+MISSING,styles['BodyCustom']))
        link = link_paragraph(p['url'],styles)
        if link:
            blocks.append(link)
        story.append(KeepTogether(blocks))
    story.append(Spacer(1,6*mm))
    story.append(Paragraph('Recommended next steps',styles['SectionCustom']))
    missing = [x['name'] for _, items in grouped for x in items if x['state'] != 'Located']
    if missing:
        for name in missing[:15]:
            story.append(Paragraph('Confirm that '+safe_para(name).lower()+' is easy to find and sufficiently detailed.',styles['BodyCustom']))
    else:
        story.append(Paragraph('Review the information located to confirm that it is current, complete and appropriate for the school.',styles['BodyCustom']))
    story.append(Paragraph('About this review',styles['SectionCustom']))
    story.append(Paragraph('This is an evidence-based website publication review, not an Ofsted judgement or a certificate of legal compliance. Items that could not be verified are described as unclear rather than automatically non-compliant.',styles['BodyCustom']))
    def footer(canvas, doc):
        canvas.saveState()
        w,h = doc.pagesize
        canvas.setStrokeColor(colors.HexColor('#D7E1E9'))
        canvas.line(20*mm,17*mm,w-20*mm,17*mm)
        canvas.setFont('Helvetica',8)
        canvas.setFillColor(GREY)
        canvas.drawString(20*mm,12*mm,'School website publication review')
        canvas.drawRightString(w-20*mm,12*mm,f'Page {doc.page}')
        canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input',default='reports/audit.json')
    parser.add_argument('--output',default='reports/school-website-review.pdf')
    parser.add_argument('--logo',default='reports/school-logo.png')
    args = parser.parse_args()
    data = json.loads(Path(args.input).read_text(encoding='utf-8'))
    print(generate(data,args.output,args.logo))

if __name__ == '__main__':
    main()
