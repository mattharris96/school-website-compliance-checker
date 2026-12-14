"""Professional PDF report with actual document dates and page references."""
import argparse
import json
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
from xml.sax.saxutils import escape

def render(data,path):
    styles=getSampleStyleSheet();navy=colors.HexColor('#193C52')
    styles.add(ParagraphStyle(name='SectionX',parent=styles['Heading2'],textColor=navy,spaceBefore=15,spaceAfter=7))
    styles.add(ParagraphStyle(name='TextX',parent=styles['BodyText'],fontSize=9,leading=13,spaceAfter=7))
    styles.add(ParagraphStyle(name='CellX',parent=styles['BodyText'],fontSize=8,leading=11))
    def p(text,style='TextX'):return Paragraph(escape(str(text or '')),styles[style])
    def footer(c,d):
        c.setFont('Helvetica',8);c.setFillColor(colors.grey)
        c.drawString(18*mm,12*mm,'School website evidence review')
        c.drawRightString(192*mm,12*mm,f'Page {d.page}')
    story=[p('School website audit','Title'),p(data.get('school_url','')),p('Executive summary','SectionX')]
    findings=data.get('findings',[]);policies=data.get('policy_reviews',[])
    story.append(p(f"Reviewed {data.get('pages_examined',0)} web pages, {data.get('pdfs_examined',0)} PDFs and {data.get('docx_examined',0)} Word documents. Identified {len(policies)} policy documents for date review."))
    story.append(p('Publication topics','SectionX'))
    rows=[[p('Area','CellX'),p('Evidence','CellX')]]
    for item in findings:rows.append([p(item.get('area'),'CellX'),p('Text located for review' if item.get('evidence') else 'Not located in scan','CellX')])
    table=Table(rows,colWidths=[65*mm,105*mm],repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E6EEF1')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F6F7')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
    story.append(table)
    story.append(p('Policy review dates','SectionX'))
    if not policies:story.append(p('No eligible PDF or Word policy was successfully identified. Review document discovery and extraction warnings.'))
    for item in policies:
        story.append(p(item.get('title') or item['url'],'Heading3'))
        story.append(p(item['url']))
        if item.get('dates'):
            for d in item['dates'][:15]:story.append(p(f"{d['label'].replace('_',' ').title()}: {d['date_text']} (document page {d['page']})"))
        else:story.append(p('No labelled date found in extracted document text. Check the original document, including scanned or graphical tables.'))
        story.append(p('Review assessment: '+item.get('date_status','Not assessed')+'. This does not confirm policy approval or statutory sufficiency.'))
    story.append(p('Website images and safeguarding','SectionX'))
    story.append(p(f"{data.get('images_found',0)} image references identified. Review pupil photographs, permissions and the risk of copying or AI reuse. The checker does not identify children visually."))
    story.append(p('Scan limitations and follow-up','SectionX'))
    coverage=data.get('link_coverage',{})
    story.append(p(f"URLs discovered: {coverage.get('internal_links_discovered','Unknown')}; attempted: {coverage.get('urls_attempted','Unknown')}. A completed discovery queue does not guarantee that every document was readable."))
    for w in data.get('crawl_warnings',[])[:20]:story.append(p(str(w)[:250]))
    story.append(p('The findings are evidence-based screening observations, not a definitive DfE legal compliance assessment or Ofsted inspection judgement. Policy contents and approvals must be checked against applicable current rules.'))
    doc=SimpleDocTemplate(str(path),pagesize=(210*mm,297*mm),leftMargin=19*mm,rightMargin=19*mm,topMargin=18*mm,bottomMargin=21*mm)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--input',required=True);ap.add_argument('--output',required=True);args=ap.parse_args()
    data=json.loads(Path(args.input).read_text(encoding='utf-8'))
    render(data,args.output)
    Path(args.output).with_name('assessment.json').write_text(json.dumps({'policy_reviews':data.get('policy_reviews',[]),'link_coverage':data.get('link_coverage',{})},indent=2),encoding='utf-8')
if __name__=='__main__':main()
