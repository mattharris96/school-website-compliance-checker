import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from .rules import RULES

app = FastAPI(title="School Website Compliance Checker", version="0.1.0")

class AuditRequest(BaseModel):
    url: str = Field(max_length=2048)
    school_type: str = Field(default="maintained", pattern="^(maintained|academy)$")


def validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
        raise ValueError("Use a public HTTP(S) URL without credentials or custom ports")
    if parsed.hostname.lower() in ("localhost",) or parsed.hostname.lower().endswith((".local", ".internal")):
        raise ValueError("Private hosts are not allowed")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, None, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError("Only public IP addresses are allowed")
    except socket.gaierror as exc:
        raise ValueError("Hostname cannot be resolved") from exc
    return url


async def crawl(url: str):
    # MVP safety: revalidate redirects, same host only, small bounded crawl.
    origin = urlparse(url).hostname
    queue = [url]
    seen = set()
    pages = []
    async with httpx.AsyncClient(timeout=8, follow_redirects=False, headers={"User-Agent":"SchoolSiteChecker/0.1 (respectful audit prototype)"}) as client:
        while queue and len(seen) < 12:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            validate_url(current)
            try:
                response = await client.get(current)
                if response.status_code in (301,302,303,307,308):
                    target = urljoin(current, response.headers.get("location", ""))
                    if urlparse(target).hostname == origin and target not in seen:
                        queue.append(target)
                    continue
                if response.status_code != 200 or "text/html" not in response.headers.get("content-type", "") or len(response.content) > 2_000_000:
                    continue
                soup = BeautifulSoup(response.text, "html.parser")
                for tag in soup(["script","style","nav","footer"]):
                    tag.decompose()
                text = soup.get_text(" ", strip=True).lower()
                pages.append({"url":current,"text":text[:200000]})
                for a in soup.select("a[href]"):
                    link = urljoin(current, a.get("href", "")).split("#")[0]
                    parsed = urlparse(link)
                    if parsed.hostname == origin and parsed.scheme in ("http","https") and link not in seen and link not in queue and len(queue) < 40:
                        queue.append(link)
            except (httpx.HTTPError, ValueError, UnicodeError):
                continue
    return pages


@app.post("/api/audit")
async def audit(request: AuditRequest):
    try:
        validate_url(request.url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    pages = await crawl(request.url)
    findings = []
    for rule in RULES:
        evidence = []
        for page in pages:
            for term in rule["terms"]:
                pos = page["text"].find(term)
                if pos >= 0:
                    evidence.append({"url":page["url"],"term":term,"snippet":page["text"][max(0,pos-70):pos+130]})
                    break
            if len(evidence) >= 3:
                break
        findings.append({"id":rule["id"],"title":rule["title"],"status":"potential_evidence_review_required" if evidence else "not_found_review_required", "evidence":evidence,"source":rule["source"]})
    return {"url":request.url,"school_type":request.school_type,"pages_checked":len(pages),"disclaimer":"Preliminary keyword discovery only. Not a statutory compliance determination. PDFs and dynamic pages are not inspected in this MVP.","findings":findings}


@app.get("/", response_class=HTMLResponse)
def home():
    return HTML

HTML = """<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>School Site Checker</title><style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:1rem;color:#172334}input,select,button{font:inherit;padding:.65rem;margin:.3rem}input{width:min(90%,450px)}button{background:#124c85;color:white;border:0;border-radius:5px;cursor:pointer}article{border:1px solid #ccd5df;border-radius:8px;margin:1rem 0;padding:1rem}small{color:#455}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><main><h1>School Website Compliance Checker</h1><p>Evidence discovery prototype for English school websites. Human review is essential.</p><form id='form'><label for='url'>School website</label><br><input id='url' type='url' required placeholder='https://example-school.org.uk'><br><label for='type'>School type</label><select id='type'><option value='maintained'>Maintained</option><option value='academy'>Academy</option></select><button>Run audit</button></form><p id='status' role='status' aria-live='polite'></p><section id='results'></section></main><script>const form=document.querySelector('#form'),status=document.querySelector('#status'),results=document.querySelector('#results');form.addEventListener('submit',async e=>{e.preventDefault();results.replaceChildren();status.textContent='Checking pages…';try{const r=await fetch('/api/audit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:document.querySelector('#url').value,school_type:document.querySelector('#type').value})});const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Audit failed');status.textContent=`Checked ${data.pages_checked} HTML pages. ${data.disclaimer}`;for(const f of data.findings){const card=document.createElement('article');const title=document.createElement('h2');title.textContent=f.title;const summary=document.createElement('p');summary.textContent=f.status.replaceAll('_',' ');card.append(title,summary);for(const ev of f.evidence){const line=document.createElement('p');line.textContent=`${ev.url}: ${ev.snippet}`;card.append(line)}results.append(card)}}catch(err){status.textContent=err.message}});</script></html>"""
