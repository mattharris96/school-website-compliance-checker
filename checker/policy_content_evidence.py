"""Reconcile publication gaps against text actually extracted from policy files.

This does not treat the presence of a policy title as proof of its contents.
Existing PDF/DOCX/Google/SharePoint extractors should supply pages/text to
policy_documents or document records. Never manufacture missing policy text.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path

# Narrow text patterns identify evidence, not legal completeness by themselves.
CRITERIA = {
 'School uniform': {
   'required and optional items': (r'compulsory|must wear|required items?', r'optional|may wear'),
   'seasonal uniform arrangements': (r'summer uniform|winter uniform|seasonal uniform',),
   'branded versus generic items': (r'branded|school logo', r'generic|unbranded|non.branded'),
   'retailers and second-hand options': (r'second.hand|pre.loved', r'supplier|retailer|shop|purchase'),
 },
 'Admissions': {
   'application process': (r'apply|application form|local authority admissions',),
   'oversubscription criteria': (r'oversubscription|over.subscribed',),
   'appeals arrangements where applicable': (r'appeal',),
 },
 'Behaviour policy': {
   'published behaviour policy': (r'behaviour policy|behaviour expectations',),
   'anti-bullying arrangements where applicable': (r'bullying|anti.bullying',),
 },
 'Safeguarding signposting': {
   'safeguarding policy': (r'safeguarding|child protection',),
   'designated safeguarding contacts': (r'designated safeguarding lead|\bDSL\b',),
   'how to report a concern': (r'report a concern|raise a concern|disclosure|referral',),
 },
 'SEND': {
   'SEN information report': (r'SEN information report|SEND information report',),
   'SENCO contact details': (r'\bSENCO\b|special educational needs co.ordinator',),
   'accessibility and admission arrangements for pupils with SEND': (r'accessibility|reasonable adjustments', r'admissions|admission arrangements'),
 },
 'Equality': {'published equality objectives': (r'equality objectives?',)},
 'Accessibility information': {'accessibility plan': (r'accessibility plan',)},
 'Charging and remissions': {
   'charging policy': (r'charging policy|charges for|charge for',),
   'remissions and exemptions arrangements': (r'remissions|exemptions|financial hardship',),
 },
 'Complaints procedure': {
   'published complaints procedure': (r'complaints procedure|making a complaint',),
   'complaint stages and escalation routes': (r'stage 1|stage one|stage 2|stage two|escalat',),
 },
}

def policy_pages(policy):
    """Read real content from available extraction fields, not metadata dates."""
    review = policy.get('review') or {}
    candidates = [policy.get('pages'), review.get('pages')]
    for value in candidates:
        if isinstance(value, list) and value:
            pages = []
            for i, part in enumerate(value):
                text = part.get('text','') if isinstance(part, dict) else part
                if isinstance(text, str) and text.strip():
                    pages.append((i+1, text))
            if pages:
                return pages
    for value in (policy.get('text'), review.get('text'), review.get('extracted_text')):
        if isinstance(value, str) and len(value.strip()) > 80:
            return [(None, value)]
    return []

def matching_passage(pages, patterns):
    for page, text in pages:
        if not all(re.search(pattern, text, re.I) for pattern in patterns):
            continue
        match = re.search(patterns[0], text, re.I)
        start = max(0, match.start()-110)
        end = min(len(text), match.end()+260)
        passage = re.sub(r'\s+', ' ', text[start:end]).strip()
        if passage:
            return {'page':page,'excerpt':passage[:370]}
    return None

def hydrate_from_checkpoint(data, checkpoint):
    """Join policy metadata to text already extracted by the resumable crawler.

    The public audit.json intentionally omits full documents, but checkpoint
    documents commonly retain pages/text for internal and external policies.
    """
    result = json.loads(json.dumps(data))
    by_url = {d.get('url'): d for d in checkpoint.get('documents', [])
              if isinstance(d, dict) and d.get('url')}
    for policy in result.get('policy_documents', []):
        source = by_url.get(policy.get('url'))
        if not source:
            continue
        if not policy_pages(policy):
            if isinstance(source.get('pages'), list):
                policy['pages'] = source['pages']
            elif isinstance(source.get('text'), str):
                policy['text'] = source['text']
    return result

def attach_policy_evidence(data):
    result = json.loads(json.dumps(data))
    documents = result.get('policy_documents') or []
    for finding in result.get('findings') or []:
        area = finding.get('area')
        requirements = CRITERIA.get(area, {})
        matches = []
        for policy in documents:
            pages = policy_pages(policy)
            if not pages:
                continue
            for label, patterns in requirements.items():
                passage = matching_passage(pages, patterns)
                if passage:
                    matches.append({
                        'requirement':label,
                        'policy':policy.get('title') or 'Policy document',
                        'url':policy.get('url',''),
                        **passage,
                    })
        # Deduplicate by criterion and document, preserve page reference.
        keys=set();unique=[]
        for item in matches:
            key=(item['requirement'],item['url'])
            if key not in keys:
                unique.append(item);keys.add(key)
        finding['policy_content_matches']=unique
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',default='reports/audit-enriched.json')
    parser.add_argument('--output',default='reports/audit-policy-evidence.json')
    parser.add_argument('--checkpoint',default='reports/checkpoint.json')
    args=parser.parse_args()
    output=Path(args.output);output.parent.mkdir(parents=True,exist_ok=True)
    data=json.loads(Path(args.input).read_text(encoding='utf-8'))
    if Path(args.checkpoint).exists():
        checkpoint=json.loads(Path(args.checkpoint).read_text(encoding='utf-8'))
        data=hydrate_from_checkpoint(data,checkpoint)
    output.write_text(json.dumps(attach_policy_evidence(data),indent=2,ensure_ascii=False),encoding='utf-8')
    print('Policy content evidence saved:',output)
if __name__=='__main__':
    main()
