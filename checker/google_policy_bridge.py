"""Reprocess public Google Workspace links and refresh existing audit evidence."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from .google_workspace import fetch_google_document
from .policy_evidence import infer_title, document_evidence


def enhance_state(state, downloader=fetch_google_document):
    state.setdefault('documents', [])
    state.setdefault('warnings', [])
    state.setdefault('external_links', [])
    extracted={d.get('url') for d in state['documents']}
    successes=0
    for item in state['external_links']:
        url=item.get('url','')
        if urlsplit(url).hostname not in ('docs.google.com','drive.google.com') or url in extracted:
            continue
        try:
            doc=downloader(url)
            doc['title']=infer_title({**doc,'title':item.get('title','')})
            state['documents'].append(doc)
            extracted.add(url)
            successes+=1
        except Exception as exc:
            message=f'Google Workspace extraction unsuccessful: {url}: {type(exc).__name__}: {str(exc)[:160]}'
            if message not in state['warnings']:
                state['warnings'].append(message)
    for document in state['documents']:
        if document.get('external'):
            document['title'] = infer_title(document)
    return successes


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--checkpoint',default='reports/checkpoint.json')
    p.add_argument('--audit',default='reports/audit.json')
    args=p.parse_args()
    checkpoint=Path(args.checkpoint)
    state=json.loads(checkpoint.read_text(encoding='utf-8'))
    n=enhance_state(state)
    checkpoint.write_text(json.dumps(state,indent=2),encoding='utf-8')
    # Build audit again so Google Docs/Slides/Sheets enter existing policy-date,
    # DfE publication, and extended policy-content checks.
    from .resumable import build_audit
    result=build_audit(state)
    result['external_policy_evidence']=[document_evidence(d) for d in state['documents'] if d.get('external')]
    result['google_workspace_documents_extracted']=sum(d.get('provider')=='google_workspace' for d in state['documents'])
    Path(args.audit).write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('New Google Workspace documents extracted:',n)
if __name__=='__main__':main()
