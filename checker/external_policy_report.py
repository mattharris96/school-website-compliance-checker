"""Append substantive external document evidence to the existing PDF report."""
import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
from pypdf import PdfReader, PdfWriter
from .policy_evidence import document_evidence


def collect(checkpoint):
    docs=checkpoint.get('documents',[])
    return [document_evidence(d) for d in docs if d.get('external')]


def render(items,path):
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='EvidenceHeading',parent=styles['Heading2'],textColor=colors.HexColor('#17394F'),spaceBefore=14,spaceAfter=6))
    styles.add(ParagraphStyle(name='EvidenceBody',parent=styles['BodyText'],fontSize=9,leading=13,spaceAfter=6))
    def p(text,style='EvidenceBody'):
        return Paragraph(escape(str(text or '')),styles[style])
    story=[p('Externally hosted policy document evidence','Title'),p('These findings are extracted from document contents, not just the website link. They require verification against applicable publication rules.')]
    if not items:story.append(p('No externally hosted document text was successfully extracted. See the crawler warnings for inaccessible links.'))
    for item in items[:100]:
        parts=[p(item['title'],'EvidenceHeading'),p(item['url']),p(f"Format: {item['kind']}; pages or slides: {item['pages_examined']}; extracted characters: {item['text_characters']}"),p('Content excerpt: '+item['content_excerpt'])]
        if item['dates']:
            for d in item['dates'][:12]:parts.append(p(f"{d['label'].title()}: {d['date']} (page/slide {d['page']})"))
        else:parts.append(p('No labelled approval or review date was identified in the extracted text.'))
        story.extend(parts)
    SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=20*mm,bottomMargin=22*mm).build(story)


def append_pdf(report,appendix):
    report=Path(report);writer=PdfWriter()
    for file in (report,Path(appendix)):
        for page in PdfReader(str(file)).pages:writer.add_page(page)
    temp=report.with_suffix('.updated.pdf')
    with temp.open('wb') as out:writer.write(out)
    temp.replace(report)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--checkpoint',required=True);ap.add_argument('--report',required=True)
    ap.add_argument('--json',default='reports/external-policy-evidence.json');ap.add_argument('--appendix',default='reports/external-policy-appendix.pdf')
    args=ap.parse_args()
    state=json.loads(Path(args.checkpoint).read_text(encoding='utf-8'))
    items=collect(state)
    Path(args.json).write_text(json.dumps(items,indent=2),encoding='utf-8')
    render(items,args.appendix)
    append_pdf(args.report,args.appendix)
    print('Detailed external policy records:',len(items))
if __name__=='__main__':main()
