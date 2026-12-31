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
    # A keyword match, document title or general paragraph is not enough to
    # certify school opening hours, governance, admissions or policy contents.
    if finding.get('status') == 'not_located' and not finding.get('verified_summary'):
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
        finding['publication_review'] = {
            'outcome': outcome, 'outstanding_checks': missing, 'rationale': rationale,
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
