"""Discover and inspect publicly accessible external policy documents."""

import argparse
import ipaddress
import json
import re
import socket
from io import BytesIO
from pathlib import Path
from urllib.parse import (
    parse_qs,
    urlencode,
    urlsplit,
    urlunsplit,
)

import httpx
from docx import Document
from pypdf import PdfReader


MAX_BYTES = 15_000_000
MAX_REDIRECTS = 5
MAX_DOCUMENTS_PER_BATCH = 50

USER_AGENT = "SchoolWebsiteComplianceChecker/0.6"


def allowed_host(hostname):
    """Restrict external downloads to recognised document providers."""
    if not hostname:
        return False

    hostname = hostname.lower().rstrip(".")

    exact = {
        "docs.google.com",
        "drive.google.com",
        "1drv.ms",
        "onedrive.live.com",
    }

    suffixes = (
        ".sharepoint.com",
        ".files.1drv.com",
        ".storage.live.com",
    )

    return (
        hostname in exact
        or any(hostname.endswith(suffix) for suffix in suffixes)
    )


def validate_public_url(url):
    """Reject private addresses, unsafe schemes and unsupported hosts."""
    parsed = urlsplit(url)

    if parsed.scheme != "https":
        raise ValueError("External documents must use HTTPS")

    if not allowed_host(parsed.hostname):
        raise ValueError("Unsupported external document host")

    if parsed.username or parsed.password:
        raise ValueError("Credentials in URLs are not permitted")

    if parsed.port not in (None, 443):
        raise ValueError("Non-standard ports are not permitted")

    addresses = socket.getaddrinfo(
        parsed.hostname,
        None,
        type=socket.SOCK_STREAM,
    )

    if not addresses:
        raise ValueError("Hostname could not be resolved")

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])

        if not ip.is_global:
            raise ValueError("Private or reserved IP address blocked")

    return parsed


def normalise_document_url(url):
    """Convert supported sharing links into download endpoints."""
    parsed = validate_public_url(url)

    host = parsed.hostname.lower()
    path = parsed.path
    query = parse_qs(parsed.query)

    # Google Docs
    match = re.match(
        r"^/document/d/([A-Za-z0-9_-]+)",
        path,
    )

    if host == "docs.google.com" and match:
        document_id = match.group(1)

        return (
            "https://docs.google.com/document/d/"
            f"{document_id}/export?format=pdf"
        )

    # Google Drive files
    match = re.match(
        r"^/file/d/([A-Za-z0-9_-]+)",
        path,
    )

    if host == "drive.google.com" and match:
        document_id = match.group(1)

        return (
            "https://drive.google.com/uc?"
            + urlencode({
                "export": "download",
                "id": document_id,
            })
        )

    # Google Drive query-based sharing links
    if host == "drive.google.com" and query.get("id"):
        return (
            "https://drive.google.com/uc?"
            + urlencode({
                "export": "download",
                "id": query["id"][0],
            })
        )

    # SharePoint and OneDrive direct downloads
    if host.endswith(".sharepoint.com"):
        query["download"] = ["1"]

        return urlunsplit((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urlencode(query, doseq=True),
            "",
        ))

    if host == "onedrive.live.com":
        query["download"] = ["1"]

        return urlunsplit((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urlencode(query, doseq=True),
            "",
        ))

    return url


def detect_document_type(content):
    """Identify actual file format rather than relying on extension."""
    if content.lstrip().startswith(b"%PDF-"):
        return "PDF"

    if content.startswith(b"PK\x03\x04"):
        return "DOCX"

    return None


def extract_pdf(content):
    """Extract PDF text and retain page boundaries."""
    reader = PdfReader(BytesIO(content), strict=False)

    if reader.is_encrypted:
        raise ValueError("Encrypted PDF")

    pages = []

    for page in reader.pages[:120]:
        try:
            text = page.extract_text(
                extraction_mode="layout"
            ) or ""
        except (TypeError, ValueError):
            text = page.extract_text() or ""

        pages.append(text[:100000])

    return pages


def extract_docx(content):
    """Extract Word paragraphs and table contents."""
    document = Document(BytesIO(content))

    sections = [p.text for p in document.paragraphs]

    for table in document.tables:
        for row in table.rows:
            sections.extend(
                cell.text for cell in row.cells
            )

    return ["\n".join(sections)[:400000]]


def download_document(url, client=None):
    """Download a public document with bounded, checked redirects."""
    current = normalise_document_url(url)

    owns_client = client is None

    if owns_client:
        client = httpx.Client(
            timeout=20,
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": USER_AGENT},
        )

    try:
        for _ in range(MAX_REDIRECTS + 1):
            validate_public_url(current)

            with client.stream("GET", current) as response:
                if response.status_code in (
                    301, 302, 303, 307, 308
                ):
                    location = response.headers.get("location")

                    if not location:
                        raise ValueError(
                            "Redirect has no destination"
                        )

                    from urllib.parse import urljoin

                    current = urljoin(current, location)
                    continue

                if response.status_code in (401, 403):
                    raise PermissionError(
                        "Document requires access permission"
                    )

                if response.status_code != 200:
                    raise ValueError(
                        f"Document returned HTTP "
                        f"{response.status_code}"
                    )

                chunks = []
                total = 0

                for chunk in response.iter_bytes():
                    total += len(chunk)

                    if total > MAX_BYTES:
                        raise ValueError(
                            "Document exceeds download limit"
                        )

                    chunks.append(chunk)

                content = b"".join(chunks)

            document_type = detect_document_type(content)

            if document_type == "PDF":
                pages = extract_pdf(content)

            elif document_type == "DOCX":
                pages = extract_docx(content)

            else:
                raise ValueError(
                    "Document is not a downloadable PDF or DOCX. "
                    "It may require authentication or use an "
                    "unsupported sharing format."
                )

            if not any(page.strip() for page in pages):
                raise ValueError(
                    "Document contains no extractable text; "
                    "OCR may be required"
                )

            return {
                "url": url,
                "download_url": current,
                "kind": document_type,
                "pages": pages,
                "text": " ".join(pages).lower()[:400000],
            }

        raise ValueError("Too many redirects")

    finally:
        if owns_client:
            client.close()


def process_external_documents(
    checkpoint_path,
    batch_size=MAX_DOCUMENTS_PER_BATCH,
    downloader=download_document,
):
    """Add external documents to the existing resumable checkpoint."""
    path = Path(checkpoint_path)

    state = json.loads(
        path.read_text(encoding="utf-8")
    )

    links = state.get("external_links", [])
    completed = set(state.get("external_done", []))

    processed = 0

    for item in links:
        if processed >= batch_size:
            break

        url = item["url"]

        if url in completed:
            continue

        title = item.get("title", "")

        try:
            document = downloader(url)

            document["title"] = title
            document["external"] = True

            state.setdefault("documents", []).append(
                document
            )

        except Exception as exc:
            state.setdefault("warnings", []).append(
                f"External document unavailable: "
                f"{url}: {type(exc).__name__}: {exc}"
            )

        completed.add(url)
        processed += 1

    state["external_done"] = sorted(completed)

    state["external_remaining"] = sum(
        item["url"] not in completed
        for item in links
    )

    path.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8",
    )

    return state


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--checkpoint",
        required=True,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=MAX_DOCUMENTS_PER_BATCH,
    )

    args = parser.parse_args()

    if not 1 <= args.batch_size <= MAX_DOCUMENTS_PER_BATCH:
        parser.error("Invalid external document batch size")

    state = process_external_documents(
        args.checkpoint,
        args.batch_size,
    )

    print(
        "External documents remaining:",
        state["external_remaining"],
    )


if __name__ == "__main__":
    main()
