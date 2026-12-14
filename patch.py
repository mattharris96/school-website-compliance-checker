from pathlib import Path
p=Path('/mnt/data/_enhance/checker/audit.py');s=p.read_text()
s=s.replace('import json\n','import json\nimport csv\nimport posixpath\nfrom datetime import date\n')
s=s.replace('from pypdf import PdfReader','from pypdf import PdfReader\nfrom docx import Document')
needle='def audit(url, school_type='; idx=s.index(needle)
helpers='''DATE_PATTERNS = [
    re.compile(r"(?i)\\b(?:approved|adopted|ratified|reviewed|updated|issued|published|effective|next review|review due|review date)\\s*(?:date|on|:|-)?\\s*(\\d{1,2}[ /.-]\\d{1,2}[ /.-]20\\d{2}|20\\d{2}[/-]\\d{1,2}[/-]\\d{1,2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\\s+20\\d{2})"),
    re.compile(r"(?i)\\b(?:approved|adopted|ratified|reviewed|updated|issued|published|effective|next review|review due|review date)\\s*(?:date|on|:|-)?\\s*(\\d{1,2}\\s+[a-z]+\\s+20\\d{2})"),
]
POLICY_TERMS = ('policy','procedure','safeguarding','send','complaints','behaviour','admissions','equality','curriculum','charging','privacy','attendance','anti-bullying')

def policy_dates(text):
    \"\"\"Return labelled date excerpts, not unverified assertions of currency.\"\"\"
    hits=[]
    for pattern in DATE_PATTERNS:
        for m in pattern.finditer(text[:250000]):
            hits.append({'date_text':m.group(1),'context':text[max(0,m.start()-45):m.end()+45].strip()})
            if len(hits)>=12:return hits
    return hits

def document_review(doc):
    url=doc['url']; text=doc['text']
    if not any(t in url.lower() for t in POLICY_TERMS) and not any(t in text[:700] for t in ('policy','procedure')):
        return None
    dates=policy_dates(text)
    return {'url':url,'format':doc['kind'],'date_evidence':dates,
            'currency_status':'manual_review_required',
            'note':'Dates are extracted as labelled text. Review cycle, approval authority and currentness cannot be certified automatically.' if dates else 'No explicit labelled policy dates found; inspect document manually.'}

def image_inventory(soup, page_url):
    found=[]
    for img in soup.select('img[src], img[data-src]'):
        src=img.get('src') or img.get('data-src') or ''
        if src.startswith('data:'):continue
        alt=img.get('alt','')
        found.append({'page':page_url,'image_url':urljoin(page_url,src),'alt':alt[:180],
                      'possible_pupil_image':bool(re.search(r'(?i)\\b(pupil|student|child|children|class photo|school trip|year [0-9])\\b',alt+' '+src)),
                      'assessment':'requires_visual_review'})
    return found

'''
s=s[:idx]+helpers+s[idx:]
s=s.replace('documents=[]\n        errors=[]','documents=[]\n        errors=[]\n        images=[]\n        discovered_links=set()')
s=s.replace("is_pdf='application/pdf' in typ or urlsplit(target).path.lower().endswith('.pdf')", "is_pdf='application/pdf' in typ or urlsplit(target).path.lower().endswith('.pdf')\n                    is_docx='application/vnd.openxmlformats-officedocument.wordprocessingml.document' in typ or urlsplit(target).path.lower().endswith('.docx')")
s=s.replace('limit=8_000_000 if is_pdf else 2_000_000','limit=8_000_000 if (is_pdf or is_docx) else 2_000_000')
s=s.replace("elif 'text/html' in typ:","elif is_docx:\n                    word=Document(BytesIO(raw))\n                    text=' '.join(p.text for p in word.paragraphs)[:350000]\n                    documents.append({'url':target,'kind':'DOCX','text':text.lower()})\n                elif 'text/html' in typ:")
s=s.replace("text=soup.get_text(' ',strip=True)[:350000].lower()", "images.extend(image_inventory(soup,target))\n                    text=soup.get_text(' ',strip=True)[:350000].lower()")
s=s.replace("if p.hostname==origin and p.scheme in ('http','https') and link not in visited", "if p.hostname==origin and p.scheme in ('http','https'):\n                            discovered_links.add(link)\n                        if p.hostname==origin and p.scheme in ('http','https') and link not in visited")
s=s.replace("ux={'pages_with_title'", "policies=[r for doc in documents if (r:=document_review(doc))]\n    image_candidates=[i for i in images if i['possible_pupil_image']]\n    ux={'pages_with_title'")
s=s.replace("'findings':findings,'crawl_warnings':errors[:100]", "'findings':findings,'policy_documents':policies,'images_found':len(images),'pupil_image_review_candidates':image_candidates[:100],'image_notice':'Image inventory is not computer-vision identification. No determination that any image depicts a child. If identifiable pupils appear, review consent, lawful basis, safeguarding and retention; consider removal or restricted access to reduce reuse and AI scraping exposure.','link_coverage':{'internal_links_discovered':len(discovered_links),'urls_attempted':len(visited),'limit_reached':bool(queue),'note':'Bounded crawl; not every link is necessarily checked.'},'crawl_warnings':errors[:100]")
s=s.replace("story.append(Paragraph('UX and accessibility review'", "story.append(Paragraph('Policy document dates and review status',styles['Heading2']))\n    for policy in result.get('policy_documents',[]):\n        story.append(Paragraph(escape(policy['url']),styles['BodyText']))\n        story.append(Paragraph('Currency: manual review required. '+escape('; '.join(d['context'][:110] for d in policy['date_evidence'][:3]) or 'No labelled dates found.'),styles['BodyText']))\n    story.append(Paragraph('Images and safeguarding information',styles['Heading2']))\n    story.append(Paragraph(f\"Images discovered: {result.get('images_found',0)}; text/filename pupil-image review candidates: {len(result.get('pupil_image_review_candidates',[]))}. No visual identification was performed.\",styles['BodyText']))\n    story.append(Paragraph(escape(result.get('image_notice','')),styles['BodyText']))\n    for item in result.get('pupil_image_review_candidates',[])[:25]:\n        story.append(Paragraph(escape(item['page']+' : '+item['image_url']),styles['BodyText']))\n    story.append(Paragraph('Link coverage',styles['Heading2']))\n    story.append(Paragraph(escape(str(result.get('link_coverage',{}))),styles['BodyText']))\n    story.append(Paragraph('UX and accessibility review'")
s=s.replace("(out/'audit.json').write_text", "(out/'audit.json').write_text")
p.write_text(s)
