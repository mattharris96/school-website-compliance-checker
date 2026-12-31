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


def polish_evidence(text):
    """Conservative UK-English proofreading of ingested evidence.

    Does not invent facts, rewrite policy meaning, or modify source URLs.
    Truncated crawler snippets remain excerpts, not full sentences.
    """
    text = str(text or '')
    text = text.replace('\uf06e', ' • ').replace('\uf0b7', ' • ').replace('\ufffd', ' ')
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    corrections = {
        r'\bpupl\b': 'pupil',
        r'\bappointents\b': 'appointments',
        r'\bthier\b': 'their',
        r'\bbehavour\b': 'behaviour',
        r'\brecieve\b': 'receive',
        r'\bseperate\b': 'separate',
        r'\bgrammer\b': 'grammar',
        r'\bdefinately\b': 'definitely',
    }
    for pattern, replacement in corrections.items():
        text = re.sub(pattern, replacement, text, flags=re.I)
    text = re.sub(r'\s+([,.;:!?])', r'\1', text)
    text = re.sub(r'([,;:])(?=[A-Za-z])', r'\1 ', text)
    return text


def policy_for_topic(name, data):
    """Match actual discovered policy titles to publication topics."""
    needles = {
        'Admissions': ('admissions policy', 'nursery admissions'),
        'School uniform': ('uniform policy',),
        'Complaints procedure': ('parent guide to school complaints',),
        'Safeguarding signposting': ('safeguarding and child protection policy',),
        'Behaviour policy': ('behaviour and anti-bullying policy',),
        'SEND': ('send policy and information report',),
        'Equality': ('equality policy statement',),
        'Accessibility information': ('accessibility policy and plan',),
        'Charging and remissions': ('charging and remissions policy',),
    }.get(name, ())
    matches = []
    for policy in data.get('policy_documents', []) or []:
        title = clean(policy.get('title',''), 180)
        if any(term in title.lower() for term in needles):
            if not any(re.sub(r'(?i)(?:\.pdf)?\s+PDF File$', '', clean(m.get('title',''),180)).strip().casefold() == re.sub(r'(?i)(?:\.pdf)?\s+PDF File$', '', title).strip().casefold() for m in matches):
                matches.append(policy)
    return matches


def dates_phrase(policy):
    dates = policy.get('date_evidence') or (policy.get('review') or {}).get('dates') or []
    labels = {'approved':'approved', 'updated':'last updated', 'written':'written', 'next_review':'next due for review'}
    unique = []
    for d in dates:
        label = labels.get(d.get('label',''))
        date = clean(d.get('date_text',''), 45)
        if label and date and (label,date) not in unique:
            unique.append((label,date))
    return '; '.join(f'{label} {date}' for label,date in unique[:4])


def details_for(item, data=None):
    """Create meaningful factual prose from actual evidence and policy metadata.

    Raw snippets are never quoted as full sentences. No generic statements
    about a specific school's provision are invented from keyword matches.
    """
    data = data or {}
    name = canonical(item.get('area') or item.get('name') or '')
    summary = polish_evidence(clean(item.get('verified_summary') or item.get('content_summary') or '', 700))
    if summary and not re.search(r'(?i)skip to content|useful links|cookie settings|\ufffd',summary):
        return summary
    # A labelled telephone/email excerpt is a concrete fact, unlike a
    # navigation keyword. Preserve it without treating the whole requirement
    # as verified.
    if name == 'Contact details':
        snippets = [str(e.get('snippet') or e.get('excerpt') or '') for e in item.get('evidence', []) if isinstance(e, dict)]
        combined = ' '.join(snippets)
        phones = re.findall(r'(?i)\b(?:telephone|phone|tel)\s*:\s*(0[\d ]{9,16}\d)', combined)
        emails = re.findall(r'(?i)\b(?:email|e-mail)\s*:\s*([\w.+-]+@[\w.-]+\.[a-z]{2,})', combined)
        if phones or emails:
            parts = []
            if phones:
                parts.append('A telephone number is given as ' + polish_evidence(phones[0]) + '.')
            if emails:
                parts.append('An email address is given as ' + emails[0] + '.')
            return ' '.join(parts)
    sentences = []
    policies = policy_for_topic(name, data)
    if policies:
        titles = []
        for policy in policies[:2]:
            title = re.sub(r'(?i)(?:\.pdf)?\s+PDF File$', '', clean(policy.get('title',''), 160)).strip()
            titles.append(title)
        sentences.append('The published documents include ' + ' and '.join(titles) + '.')
        for policy in policies[:2]:
            dates = dates_phrase(policy)
            if dates:
                sentences.append('The document records the following dates: ' + dates + '.')
    # Narrow structured observations in the audit are preferable to
    # navigation menus, inspection commentary or unrelated legal guidance.
    if name == 'PE and sport premium':
        relevant = [e for e in item.get('evidence',[]) if 'physical-education-and-sports-funding' in str(e.get('url',''))]
        if relevant:
            sentences.append('A dedicated PE and sport premium page was found.')
        years = set()
        for e in item.get('evidence',[]):
            text = str(e.get('snippet',''))
            if re.search(r'(?i)primary pe and sport premium|grant expenditure',text):
                years.update(re.sub(r'\s+', ' ', y) for y in re.findall(r'20\d{2}\s*(?:to|[-–])\s*20\d{2}',text))
        if years:
            sentences.append('The reporting material refers to the ' + ', '.join(sorted(years)) + ' academic year.')
    elif name == 'Ofsted reports':
        if any('/ofsted-report' in str(e.get('url','')) for e in item.get('evidence',[])):
            sentences.append('The school has an Ofsted report page and links to inspection documents.')
    elif name == 'Accessibility information':
        if any('accessibility statement' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('The website footer links to an accessibility statement.')
    elif name == 'Governance':
        if any('governor information' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('Governor information is listed in the school website navigation.')
    elif name == 'Curriculum':
        if any('curriculum planning' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('The website navigation includes curriculum and curriculum-planning pages.')
    elif name == 'Contact details':
        if any('contact details' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('A contact details page is listed on the school website.')
    elif name == 'Pupil premium':
        if any('pupil premium' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('Pupil premium information is linked from the school website.')
    elif name == 'Financial information':
        if any('financial information' in str(e.get('snippet','')).lower() for e in item.get('evidence',[])):
            sentences.append('The website navigation includes a financial information section.')
    elif name == 'School opening hours':
        # The supplied audit has only incidental references to school hours.
        pass
    if not sentences:
        return 'Information could not be found or is not obviously stated.'
    if name == 'School uniform':
        sentences.append('The extracts do not establish which items are compulsory or where they can be purchased.')
    elif name == 'Contact details':
        sentences.append('The current postal address, telephone number and named contacts were not established by these extracts.')
    elif name == 'Curriculum':
        sentences.append('Subject-by-subject content and reading or phonics schemes were not established by these extracts.')
    elif name == 'Pupil premium':
        sentences.append('The allocation, planned spending and impact could not be confirmed from these extracts.')
    elif name == 'PE and sport premium':
        sentences.append('The funding allocation and expenditure totals were not established by these extracts.')
    elif name == 'Governance':
        sentences.append('Current membership, interests and attendance records require further checking.')
    return ' '.join(sentences)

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
        display = item.get('display_status')
        if display == 'Information available':
            state, phrase = 'Located', FOUND
        elif display == 'Further review':
            state, phrase = 'Needs clarification', UNCLEAR
        elif display == 'Not found':
            state, phrase = 'Not found', MISSING
        links = evidence_for(item)
        if name in ('Contact details', 'School opening hours'):
            links = [u for u in links if any(term in urlsplit(u).path.lower() for term in ('contact', 'school-day', 'opening-hours', 'school-hours'))]
        dedicated = [e.get('url') for e in item.get('evidence', []) if isinstance(e,dict) and e.get('source') == 'dedicated_page' and valid_link(e.get('url'))]
        if dedicated:
            links = list(dict.fromkeys(dedicated + links))[:2]
        # A keyword match is a lead for review, not confirmation of completeness.
        if not display and str(item.get('status','')).lower() == 'potential_evidence':
            state, phrase = 'Needs clarification', UNCLEAR
        detail = MISSING if state == 'Not found' else details_for(item, data)
        review = item.get('publication_review') or {}
        row = {'name':name,'state':state,'phrase':phrase,'links':links,'details':detail,
               'outstanding':review.get('outstanding_checks') or [],
               'policy_matches':item.get('policy_content_matches') or []}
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
        title = re.sub(r'(?i)(?:\.pdf)?\s+PDF File$', '', title).strip()
        key = re.sub(r'(?i)\.pdf$', '', title).casefold().strip()
        if key in rows:
            continue
        review = p.get('review') or {}
        dates = review.get('dates') or p.get('date_evidence') or []
        date_labels = []
        for d in dates:
            if isinstance(d, dict):
                label = clean(d.get('label') or 'Date', 40).replace('_',' ').capitalize()
                date = clean(d.get('date_text') or '', 60)
                if date:
                    date_labels.append(f'{label}: {date}')
        # Use short verified excerpts, not invented summaries of policy contents.
        summary = clean(review.get('summary') or review.get('content_summary') or '', 450)
        if not summary:
            summary = 'The policy is published, but the available evidence does not establish its detailed provisions.'
        rows[key] = {'title':title,'url':url if valid_link(url) else '',
                     'dates':list(dict.fromkeys(date_labels))[:4], 'summary':summary}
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
    styles.add(ParagraphStyle(name='BodyCustom', parent=styles['BodyText'], fontSize=9.5, leading=15, spaceAfter=7))
    styles.add(ParagraphStyle(name='Small', parent=styles['BodyText'], fontSize=8, leading=12, textColor=GREY, spaceAfter=4, wordWrap='CJK'))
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
        [Paragraph('<b>Further review</b>',styles['BodyCustom']),str(counts['Needs clarification'])],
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
            label = {'Located':'Information available','Needs clarification':'Further review','Not found':'Not found'}[item['state']]
            blocks = [Paragraph(safe_para(item['name']),styles['ItemCustom']),
                      Paragraph(f'<font color="{colour.hexval()}"><b>{escape(label)}</b></font>',styles['BodyCustom'])]
            if item['state'] == 'Not found':
                blocks.append(Paragraph(MISSING, styles['BodyCustom']))
            elif item.get('details') and item['details'] != MISSING:
                blocks.append(Paragraph(safe_para(item['details']), styles['BodyCustom']))
            if item.get('policy_matches'):
                blocks.append(Paragraph('<b>Information found in published policies:</b>', styles['BodyCustom']))
                seen_policy_items = set()
                for match in item['policy_matches'][:8]:
                    key = (match.get('requirement'), match.get('url'))
                    if key in seen_policy_items:
                        continue
                    seen_policy_items.add(key)
                    page = f", page {match['page']}" if match.get('page') else ''
                    text = f"{match.get('requirement', 'Relevant information').capitalize()} is addressed in {match.get('policy', 'a policy document')}{page}."
                    blocks.append(Paragraph(safe_para(text), styles['BodyCustom']))
                    excerpt = clean(match.get('excerpt', ''), 320)
                    if excerpt:
                        blocks.append(Paragraph('Evidence: ' + safe_para(excerpt), styles['Small']))
                    link = link_paragraph(match.get('url'), styles)
                    if link:
                        blocks.append(link)
            if item['state'] == 'Needs clarification' and item.get('outstanding'):
                remaining = '; '.join(clean(x, 150) for x in item['outstanding'][:6])
                blocks.append(Paragraph('<b>Not yet verified:</b> ' + safe_para(remaining) + '.', styles['BodyCustom']))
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
