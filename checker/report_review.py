"""Evidence-based publication review and final PDF quality assurance.

This is a presentation/evidence validation layer, NOT an Ofsted judgement.
Requirements derive from DfE online publication guidance; applicability and
legal completeness require school-specific rule checks.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from pypdf import PdfReader

DFE_GUIDANCE = {
    'maintained': 'https://www.gov.uk/guidance/what-maintained-schools-must-publish-online',
    'academy': 'https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online',
}
OFSTED_GUIDANCE = 'https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information'

# Explicit checks can be supplied by the existing extended assessment engine.
# Example: {"id":"school_contact_address", "applicable":true,
#           "met":true, "evidence_url":"https://school.example/contact"}
# Never infer a complete statutory requirement from a topic name alone.

def credible_url(url):
    try:
        p = urlsplit(str(url))
        return p.scheme == 'https' and bool(p.hostname) and not p.username and not p.password
    except (ValueError, TypeError):
        return False


def contact_evidence(finding):
    facts = finding.get('structured_facts') or {}
    needed = ('address', 'telephone', 'emails', 'senco', 'office_note')
    missing = [key for key in needed if not facts.get(key)]
    # A named staff member dealing with public enquiries is expected;
    # absence of the name means the contact requirement needs review.
    return not missing, missing


# Areas to verify are based on DfE website-publication guidance. These are
# review prompts, not claims that every item applies to every school/phase.
REVIEW_PROMPTS = {
    'Contact details': ['school postal address', 'telephone number', 'school email address', 'named public-enquiries contact', 'SENCO name and contact details'],
    'School opening hours': ['compulsory start time', 'compulsory finish time', 'total hours in a typical school week'],
    'Admissions': ['application process', 'admission arrangements and published admission number where applicable', 'oversubscription criteria', 'appeals arrangements where applicable'],
    'School uniform': ['required and optional items', 'seasonal uniform arrangements', 'branded versus generic items', 'retailers and second-hand options'],
    'Governance': ['governing body structure and membership', 'appointment and term-of-office details', 'business and pecuniary interests', 'meeting attendance records'],
    'Ofsted reports': ['latest inspection report or direct Ofsted report link'],
    'Complaints procedure': ['published complaints procedure', 'complaint stages and escalation routes', 'response timescales where stated'],
    'Financial information': ['required financial disclosures', 'financial benchmarking link where applicable', 'relevant pay disclosures where applicable'],
    'Curriculum': ['curriculum content for each subject and year', 'phonics and reading schemes', 'how parents can obtain further curriculum information'],
    'Assessment results': ['applicable published performance measures', 'most recent assessment results', 'performance tables link where applicable'],
    'Remote education': ['remote education information or arrangements where applicable'],
    'Safeguarding signposting': ['safeguarding policy', 'designated safeguarding contacts', 'how to report a concern'],
    'Behaviour policy': ['published behaviour policy', 'anti-bullying arrangements where applicable'],
    'SEND': ['SEN information report', 'SENCO contact details', 'accessibility and admission arrangements for pupils with SEND'],
    'Equality': ['equality information', 'published equality objectives'],
    'Accessibility information': ['accessibility plan', 'accessibility arrangements and published statement where applicable'],
    'Pupil premium': ['current pupil premium strategy', 'funding allocation and planned spending', 'impact of previous spending', 'next strategy review date'],
    'PE and sport premium': ['current allocation', 'planned and previous expenditure', 'impact on participation and attainment', 'sustainability of improvements'],
    'Charging and remissions': ['charging policy', 'remissions and exemptions arrangements'],
}
CONTACT_LABELS = {
    'address': 'school postal address',
    'telephone': 'telephone number',
    'emails': 'school email address',
    'senco': 'SENCO name and contact details',
    'office_note': 'named public-enquiries contact',
    'dedicated contact page': 'dedicated contact page',
}

def describe_outstanding(finding, raw_missing):
    """Explain exactly what is unverified, without asserting it is absent."""
    topic = finding.get('area', '')
    supported = policy_supported(finding)
    if topic == 'Governance':
        gov = finding.get('governance_evidence') or {}
        if gov.get('interests') and credible_url(gov.get('interests_url')):
            supported.add('business and pecuniary interests')
        if gov.get('members') and gov.get('structure'):
            supported.add('governing body structure and membership')
        if gov.get('members') and all(len(row) >= 5 and row[3] and row[4] for row in gov['members'] if row[1].lower() not in ('headteacher',)):
            supported.add('appointment and term-of-office details')
    if topic == 'Contact details':
        return [CONTACT_LABELS.get(x, x.replace('_', ' ')) for x in raw_missing
                if CONTACT_LABELS.get(x, x.replace('_', ' ')) not in supported]
    checks = {c.get('id'): c for c in finding.get('requirement_checks', [])
              if isinstance(c, dict)}
    expected = finding.get('required_check_ids') or []
    if expected:
        missing = []
        for identifier in expected:
            c = checks.get(identifier)
            if not c or c.get('met') is not True or not credible_url(c.get('evidence_url')):
                missing.append((c or {}).get('description') or identifier.replace('_', ' '))
        return [x for x in dict.fromkeys(missing) if x not in supported]
    return [x for x in REVIEW_PROMPTS.get(topic, ['the detailed publication requirements for this topic']) if x not in supported]

def policy_supported(finding):
    """Return requirement labels with actual extracted policy text evidence."""
    return {m.get('requirement') for m in finding.get('policy_content_matches', [])
            if m.get('excerpt') and m.get('policy') and credible_url(m.get('url'))}

def review_finding(finding):
    """Return outcome without changing underlying crawl evidence."""
    topic = finding.get('area', '')
    checks = finding.get('requirement_checks') or []
    applicable = [c for c in checks if isinstance(c, dict) and c.get('applicable') is True]
    expected = set(finding.get('required_check_ids') or [])
    provided = {c.get('id') for c in applicable}
    if applicable and expected and expected.issubset(provided):
        failures = [c.get('id', 'unspecified requirement') for c in applicable
                    if c.get('met') is not True or not credible_url(c.get('evidence_url'))]
        if not failures:
            return 'information_available', [], 'The applicable publication checks have supporting evidence.'
        return 'further_review', failures, 'Some required publication details could not be verified.'
    if topic == 'Contact details':
        met, missing = contact_evidence(finding)
        if met and any(credible_url(e.get('url')) and e.get('source') == 'dedicated_page'
                       for e in finding.get('evidence', []) if isinstance(e, dict)):
            return 'information_available', [], 'The published contact details were identified on the dedicated page.'
        return 'further_review', missing or ['dedicated contact page'], 'Some contact details could not be verified.'
    supported = policy_supported(finding)
    if topic == 'Governance':
        gov = finding.get('governance_evidence') or {}
        if gov.get('interests') and credible_url(gov.get('interests_url')):
            supported.add('business and pecuniary interests')
        if gov.get('members') and gov.get('structure'):
            supported.add('governing body structure and membership')
    prompts = REVIEW_PROMPTS.get(topic, [])
    # A complete set of document-backed observations can be described as
    # information available, not as an Ofsted or statutory compliance verdict.
    if prompts and all(p in supported for p in prompts):
        return 'information_available', [], 'The requested information was identified in published policy documents.'
    # A keyword match, document title or general paragraph is not enough to
    # certify school opening hours, governance, admissions or policy contents.
    if finding.get('status') == 'not_located' and not finding.get('verified_summary') and not supported:
        return 'not_found', [], 'Information could not be found or is not obviously stated.'
    return 'further_review', ['requirement-level validation'], 'The published information needs a requirement-by-requirement review.'


def adjudicate(data):
    result = json.loads(json.dumps(data))
    school_type = result.get('school_type', 'maintained')
    if school_type not in DFE_GUIDANCE:
        raise ValueError('school_type must be maintained or academy')
    result['publication_review_sources'] = {
        'dfe': DFE_GUIDANCE[school_type], 'ofsted_context': OFSTED_GUIDANCE,
    }
    for finding in result.get('findings', []):
        if not isinstance(finding, dict):
            continue
        outcome, missing, rationale = review_finding(finding)
        outstanding = describe_outstanding(finding, missing) if outcome != 'information_available' else []
        finding['publication_review'] = {
            'outcome': outcome, 'outstanding_checks': outstanding, 'rationale': rationale,
            'absence_confirmed': False,
        }
        # Reporting status only; never overwrite the crawler's raw status.
        finding['display_status'] = {
            'information_available': 'Information available',
            'further_review': 'Further review',
            'not_found': 'Not found',
        }[outcome]
    return result


BAD_PHRASES = (
    'skip to content', 'ol - home', 'elevant information:',
    'the document was identified. a detailed summary of its provisions was not available',
    'next_review', 'traceback (most recent call last)',
)

def pdf_quality(pdf):
    """Check final PDF after rendering; do not silently rewrite evidence."""
    reader = PdfReader(str(pdf))
    text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    issues = [f'Unprofessional text: {phrase}' for phrase in BAD_PHRASES if phrase in text.lower()]
    if not text.strip():
        issues.append('PDF has no extractable text')
    if 'Website information review' not in text:
        issues.append('Publication review section missing')
    if 'Policy document review' not in text:
        issues.append('Policy review section missing')
    if 'Needs clarification' in text:
        issues.append('Old status label still appears')
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', default='reports/audit-enriched.json')
    ap.add_argument('--output', default='reports/audit-reviewed.json')
    ap.add_argument('--check-pdf')
    ap.add_argument('--qa-output', default='reports/report-quality.json')
    args = ap.parse_args()
    if args.check_pdf:
        issues = pdf_quality(args.check_pdf)
        Path(args.qa_output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.qa_output).write_text(json.dumps({'passed': not issues, 'issues': issues}, indent=2))
        if issues:
            raise SystemExit('PDF quality review failed: ' + '; '.join(issues))
        print('PDF quality review passed')
        return
    result = adjudicate(json.loads(Path(args.input).read_text(encoding='utf-8')))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Evidence review saved:', output)

if __name__ == '__main__':
    main()
