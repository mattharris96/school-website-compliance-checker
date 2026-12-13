# School Website Compliance Checker (MVP)

**Status: proof of concept, not production ready.** Discovers potential evidence in up to 12 HTML pages. Does **not** verify legal compliance. No PDF parsing, JS rendering, robots.txt handling, full school-type rules, or deployment security yet. Do not expose this service to the public internet before hardening DNS pinning and SSRF controls.

## Local use

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
uvicorn checker.main:app --reload
```

Visit http://127.0.0.1:8000. Enter a public school URL, select maintained or academy, and run an evidence discovery scan. JSON API at POST /api/audit.

## Tests

```sh
pytest -q
```

## GitHub

Create a private repository, upload this project, enable branch protection, require pull-request reviews and passing CI, enable Dependabot and secret scanning. Follow PROMPT.md to extend the MVP into a production system. No GitHub repository has been created or deployed automatically.

## Compliance sources

- https://www.gov.uk/guidance/what-maintained-schools-must-publish-online
- https://www.gov.uk/guidance/what-academies-free-schools-and-colleges-should-publish-online
- https://www.gov.uk/government/publications/school-inspection-toolkit-operating-guide-and-information
- https://www.legislation.gov.uk/uksi/2025/600/made

**Limitations:** Current rules are illustrative keyword signals and not a complete or school-type-specific legal ruleset. A match does not establish the content is accurate, current, complete or applicable. A missing match does not prove non-compliance.
