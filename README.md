# School Website Compliance & Safeguarding Evidence Checker

**GitHub Actions-powered website and document review for schools in England.**

This project helps school leaders, governors, trust teams and website administrators find published information, locate policy documents, identify date evidence and review potential safeguarding risks associated with publicly displayed pupil photographs. It produces a downloadable PDF evidence report and structured JSON data.

> **Status: prototype / evidence-discovery tool.** This is **not** an Ofsted inspection, legal compliance certification, full accessibility audit or confirmation that every policy is current. Every finding needs appropriate human review. It is not affiliated with, approved by or endorsed by Ofsted or the Department for Education (DfE).

## What it does

| Area | Current behaviour | Important limitation |
| --- | --- | --- |
| Website discovery | Follows discovered links on the same hostname, subject to crawl limits and robots.txt | Does not guarantee complete coverage; trust-hosted documents and JS-generated links may be missed |
| HTML content | Extracts readable text from accessible HTML pages | Does not render JavaScript-driven pages |
| PDF attachments | Extracts text from linked, text-based PDFs | No OCR for scanned/image-only PDFs; links inside PDFs are not followed |
| Word attachments | Extracts paragraph text from linked DOCX files | Does not inspect every embedded object, table or link |
| Publication topics | Looks for text evidence across 18 topics such as SEND, admissions, governance, curriculum, equality and pupil premium | Keyword presence is **not** proof of compliance or completeness |
| Policy inventory | Identifies policy-like documents using titles, URLs and text | Not an authoritative list of all policies a particular school must publish |
| Policy dates | Extracts labelled dates such as approved, reviewed, updated and next review | Dates are evidence excerpts; no automatic expiry determination or verified review-cycle logic |
| Images | Inventories HTML image references and flags pupil-related filenames or alt text | **Does not visually recognise children**, assess consent or determine whether publication is lawful |
| UX/accessibility | Includes a report section describing outstanding checks | No automated WCAG, keyboard, mobile, Lighthouse or broken-link assessment yet |
| Reports | Generates PDF and JSON files, uploaded as a GitHub Actions artifact | Reports describe potential evidence and items requiring review |

## How it works

1. A user starts the workflow from **GitHub → Actions** and enters a public school website URL and school type.
2. A GitHub-hosted Ubuntu runner checks out the repository, selects Python 3.15, installs dependencies and runs the automated tests.
3. The audit checks the target URL, reads robots.txt and explores accessible same-host pages within configured limits.
4. It extracts HTML text and the text of linked PDFs and DOCX attachments.
5. It searches for publication-topic indicators, identifies policy-like documents and records explicit date excerpts.
6. It inventories image elements and flags filenames or descriptions that may warrant a pupil-image safeguarding review.
7. It generates a PDF report and JSON evidence file. GitHub makes these available as a downloadable artifact for 14 days.

The runner does **not** require FastAPI, a deployed web server, a database or an external AI API.

## Run an audit in GitHub

Repository: [mattharris96/school-website-compliance-checker](https://github.com/mattharris96/school-website-compliance-checker)

1. Make sure the latest project files are committed to the repository's default branch, including `.github/workflows/audit.yml`, `checker/audit.py`, `checker/main.py`, `requirements.txt` and `tests/`.
2. Open the **Actions** tab.
3. Choose **School website evidence audit (no FastAPI)**.
4. Select **Run workflow**.
5. Enter a publicly accessible school URL, preferably starting with `https://`.
6. Select **maintained** or **academy**.
7. Click **Run workflow** and open the new run to follow its progress.
8. When it finishes, scroll to **Artifacts** and download **school-evidence-report**.
9. Extract the archive to obtain `compliance-evidence-report.pdf` and `audit.json`.

If no report is produced, inspect the **Install dependencies**, **Test entire repository** and **Run audit** steps. The workflow publishes an artifact only when report files exist. GitHub Actions must be enabled for the repository.

### Output files

- **`compliance-evidence-report.pdf`**: readable evidence review covering publication topics, source URLs, policy date excerpts, image review notes, link coverage, limitations and warnings.
- **`audit.json`**: structured findings suitable for future dashboards, comparisons or remediation tracking.

A result of **potential evidence** means a matching phrase was found, not that the requirement is met. **Not located** means no match was found within the crawl, not that the school is non-compliant. Policy currency remains **manual review required**.

## Policy review: what to check manually

For each policy, use the reported URL and date excerpts to verify:

- The document is the school's current, approved version, rather than an archived copy.
- Its approval, effective, last-review and next-review dates are clearly distinguished.
- The approving body, owner and review cycle are appropriate for the policy and school type.
- The published content meets the relevant DfE, legal or funding-agreement requirements.
- The PDF or Word file is readable, accessible and linked from a sensible location.

**Do not treat the date of a web upload, a copyright footer or a PDF metadata timestamp as proof of approval or currency.**

## Pupil photographs and AI scraping: informational review

The checker reports image URLs and flags image descriptions or filenames suggesting pupils may be shown. These are **review candidates only**. A human should inspect the image and the school's photo permissions, safeguarding procedures, lawful basis, privacy information and retention arrangements.

If identifiable pupil photographs are unnecessary or create disproportionate risk, consider removing them, blurring identifying features, replacing them with illustrations or restricting access. Publicly available images may be copied or reused, including for AI-related purposes. Removing or restricting them can reduce exposure but cannot guarantee that earlier copies disappear.

**This is a risk-based recommendation, not a claim that every photograph of a child must legally be removed.** The checker does not identify individuals, estimate ages or send images to an external facial-recognition service.

## Regulatory sources and scope

The project is intended for **schools in England**. The prototype offers a maintained-school or academy selector, but the current keyword indicators are not a fully verified, school-type-specific rules engine.

Primary references to consult and keep under review:

- [DfE: What maintained schools must or should publish online](https://www.gov.uk/guidance/what-maintained-schools-must-publish-online)
- [DfE: What academies and further education colleges must or should publish online](https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online)
- [Ofsted: School inspection toolkit, operating guides and information](https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information)
- [School Information (England) (Amendment) Regulations 2025](https://www.legislation.gov.uk/uksi/2025/600/made)

**DfE statutory publication requirements, DfE recommendations and Ofsted inspection context must be treated separately.** Ofsted's inspection framework does not turn every inspection topic into a website publication obligation. Guidance and legislation can change; check the current source before relying on a finding.

## Technical overview

- **Runtime:** Python 3.15 configured in GitHub Actions.
- **Workflow:** `.github/workflows/audit.yml`.
- **Audit engine:** `checker/audit.py`.
- **CLI entry point:** `python -m checker.audit`.
- **Libraries:** `httpx`, `beautifulsoup4`, `pypdf`, `python-docx`, `reportlab` and `pytest`.
- **Tests:** `tests/`.
- **Engineering roadmap:** `IMPLEMENTATION_PROMPT.md`.

### Optional local execution

Run these commands from the repository root with a supported Python interpreter:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m checker.audit --url https://example.org --type maintained --out reports
```

Reports are written to `reports/`. The current GitHub workflow targets Python 3.15; successful installation and execution on that runner should be verified by a green workflow run. Earlier local tests do not prove Python 3.15 compatibility.

## Crawl limits, safety and privacy

The current audit is bounded (approximately **35 HTML pages and 20 PDFs** by default, with a shared overall visit limit). It respects robots.txt, blocks obvious non-public URL targets and avoids automatic cross-host redirects. It does **not** exhaustively follow links embedded inside PDFs or DOCX files, scan third-party trust hosts, perform OCR or render JavaScript. An inventory of discovered links is not proof that every link was successfully checked.

**Security limitation:** DNS is not pinned at the network connection layer, so DNS rebinding protection is incomplete. Until hardened, run only against approved public school sites on GitHub-hosted runners with no privileged secrets or private network access. Avoid publishing audit artifacts containing personal information. The default artifact retention is 14 days; review repository access and retention policies before processing sensitive content.

## Roadmap

1. Complete a verified, versioned rules catalogue with school-type applicability, exemptions, effective dates and evidence criteria.
2. Add full link reconciliation, sitemaps, approved trust-hosted documents, links within attachments and optional JavaScript rendering.
3. Add OCR for scanned PDFs and stronger date/version interpretation with policy-specific review rules.
4. Add automated WCAG 2.2 AA screening, mobile UX, performance, navigation and broken-link checks.
5. Add optional, privacy-preserving image review with human confirmation, without external facial identification.
6. Harden outbound network security and expand fixture-based end-to-end tests.
7. Improve PDF reporting with remediation priorities, evidence page numbers, review signoff and change tracking.

## Contributing and responsible use

Submit changes through pull requests with tests and links to authoritative sources for any regulatory rule changes. Review school-site crawling permissions and avoid overwhelming websites. Human reviewers remain responsible for conclusions and follow-up actions.
