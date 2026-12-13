# Master build prompt: GitHub Actions school website compliance and UX auditor

You are a senior Python engineer, UK education publication-law researcher, Ofsted framework analyst, accessibility specialist, DevSecOps lead and QA engineer. Improve this repository through reviewed, test-driven pull requests. Do not claim to have created a GitHub repository, deployed code, or performed an audit without evidence. Target a user who wants to operate the whole workflow inside GitHub Actions without installing anything locally.

## User experience
- Provide a GitHub Actions `workflow_dispatch` Run workflow form with URL, school category, school phase, optional URN, max pages, crawl depth, optional screenshot audit and optional OCR. Display clear progress in job summary, with a downloadable PDF and machine-readable JSON/CSV evidence artifact. Use Actions artifacts rather than committing potentially sensitive reports.
- The default workflow must work on GitHub-hosted Ubuntu runners, without API keys, database or paid SaaS. Optional advanced services must fail gracefully. Document GitHub Actions permissions and runner network restrictions.
- Add a sample fixture school site for deterministic end-to-end CI, plus a full PDF generation smoke test.

## Regulatory model
- Maintain versioned, machine-readable rules for maintained schools, academies, trusts, special schools, AP, independent schools and FE where applicable. Include applicability by phase, governance, admissions authority and exemptions. Every rule must carry statutory vs recommended vs Ofsted-inspection-context classification, precise primary source URL, legal basis, effective date, review date, required content, evidence sufficiency rubric, and reviewer signoff.
- Source maintained rules from https://www.gov.uk/guidance/what-maintained-schools-must-publish-online ; academy rules from https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online ; inspection context from https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information ; relevant legislation including https://www.legislation.gov.uk/uksi/2025/600/made . Verify current versions and never automatically treat Ofsted inspection topics as statutory website publication requirements.
- Include admissions, contact, complaints, behaviour, curriculum, SEND, accessibility, equality, pupil premium, PE and sport premium, governance, financial benchmarking, executive pay where relevant, annual accounts, test results, careers, uniform, school hours, remote education, ethos, Ofsted links and school-type-specific topics. Explicitly handle 'not applicable' and exemptions.

## Crawling and documents
- Crawl internal HTML, linked PDF, DOCX and optionally JS-rendered pages. Respect robots.txt, rate limits and site load; inspect sitemaps and deduplicate canonical links. Use bounded queues, document limits and clear coverage metrics. Extract PDF text with pypdf, OCR image-only pages via an optional Tesseract step with resource caps; flag failed OCR. Record document URL, page number, publication date if verifiable, and exact snippets. Do not interpret keyword presence as sufficient compliance.
- Harden SSRF by rejecting private/link-local/reserved/metadata IPs at connection time, including redirects and DNS rebinding. Restrict protocols, ports, outbound hosts, content length, decompression, and time. Do not follow unvalidated redirects. Do not expose arbitrary network access from privileged runners. Consider a network-restricted job and a dedicated unprivileged audit runner.

## UX, accessibility, technical quality
- Use Playwright and axe-core for automated WCAG 2.2 AA screening, plus Lighthouse where available for performance, mobile and SEO; label automated checks as partial, never complete accessibility certification. Test mobile viewport, navigation, headings, links, keyboard focus, contrast, alt text, forms, readability, broken links, SSL and page metadata. Include actionable fixes and screenshots when safe.

## Evidence and reporting
- Classify each rule: verified by human, potential evidence, not located, inconclusive, not applicable. Show confidence separately from legal status. Record source URL, document/page, snippet, timestamp, rule version, crawl limitations, action, priority, owner and manual-review notes. Do not assign misleading compliance percentages from keyword searches.
- Produce a polished PDF with executive summary, methodology, coverage, applicable rules, evidence by section, inspection-context observations, UX and accessibility findings, remediation priorities, evidence appendix, source/version register and limitations. Also output JSON/CSV. Provide report branding without implying endorsement by Ofsted or DfE.

## DevOps and security
- Require least-privilege workflow tokens, protected main, branch protections, PR reviews, tests, CodeQL, Dependabot, pinned actions by commit SHA, SBOM and dependency checks. Set concurrency limits, job timeouts, artifact retention, secret scanning and privacy notices. Do not use PR-controlled code with elevated secrets. Use reproducible lockfiles, mocks, integration fixtures and regression tests. Add a schedule for rule-review alerts, but never silently change legal rules.

## Definition of done
- On GitHub, user opens Actions > Run school website evidence audit > Run workflow, enters URL and type, and receives a valid downloadable PDF plus JSON. Fixture tests run in CI. PDFs are genuinely parsed. Inapplicable rules are excluded; findings cite precise evidence and primary legal sources. Security tests demonstrate blocked internal-network URLs, redirect abuse and DNS rebinding. UX automated results are explicitly qualified. Independent regulatory review signs off the complete ruleset before any claim of comprehensive compliance.

## Current repository baseline
- `checker/audit.py` implements bounded HTML/PDF evidence discovery and ReportLab PDF output.
- `.github/workflows/audit.yml` provides the Actions form and artifact upload.
- Current output is preliminary, not a full compliance determination. The initial rules are topic indicators only. Full statutory mapping, OCR, UX audits, DNS pinning and comprehensive tests remain open tasks. Prioritise security hardening before untrusted public URL scans.
