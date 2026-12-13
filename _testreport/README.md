# School Website Compliance Checker - GitHub Actions edition

**Experimental evidence discovery only. Not a full statutory or Ofsted compliance check.**

## Run entirely in GitHub
1. Add these files to your existing `mattharris96/school-website-compliance-checker` repository, preserving the `.github/workflows/audit.yml` path.
2. Open **Actions > Run school website evidence audit > Run workflow**.
3. Enter a public HTTPS school URL and select **maintained** or **academy**.
4. When the workflow completes, download **school-compliance-evidence-report** from the workflow run's Artifacts section. It contains `compliance-evidence-report.pdf` and `audit.json`.

The workflow needs no API key and uses GitHub-hosted Ubuntu runners. The runner must have outbound access to the school website. If the repository already contains `checker/` or workflows, merge these files rather than deleting existing code.

## Local verification (optional)
`pip install -r requirements.txt && pytest -q`

`python -m checker.audit --url https://example.org --type maintained --out reports`

## Limitations
- Current checks detect possible evidence by keyword; they do not verify completeness, timeliness, school-type applicability or legal compliance.
- HTML and text-based PDFs are scanned; image-only PDFs are flagged for OCR. DOCX, JavaScript-heavy sites and external links are not scanned.
- UX and accessibility are explicitly **not tested** in this release. No Ofsted inspection outcome is inferred.
- For safety, robots.txt failures stop the scan, redirects are not automatically followed to other hosts, and private addresses are rejected. **DNS rebinding is not fully prevented at the connection layer**. Do not run against untrusted targets on privileged or self-hosted runners before security hardening.
- GitHub-hosted runners are still outbound-capable; review security risk and restrict who can run workflows.

See `IMPLEMENTATION_PROMPT.md` for the detailed next-stage engineering brief.
