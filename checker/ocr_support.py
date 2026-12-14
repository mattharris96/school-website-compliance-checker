"""Optional OCR for already-downloaded image-only PDFs, not a crawler bypass."""
import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from pypdf import PdfReader


def ocr_pdf(path,max_pages=30,timeout=25):
    """Return page-indexed text. Requires pdftoppm and tesseract on PATH."""
    path=Path(path)
    reader=PdfReader(str(path))
    output=[]
    with TemporaryDirectory() as tmp:
        for index,page in enumerate(reader.pages[:max_pages],1):
            text=page.extract_text() or ''
            if len(text.strip())>80:
                output.append({'page':index,'text':text,'method':'embedded'});continue
            prefix=str(Path(tmp)/f'page{index}')
            subprocess.run(['pdftoppm','-f',str(index),'-l',str(index),'-r','150','-png','-singlefile',str(path),prefix],check=True,timeout=timeout,capture_output=True)
            result=subprocess.run(['tesseract',prefix+'.png','stdout','-l','eng'],check=True,timeout=timeout,capture_output=True,text=True)
            output.append({'page':index,'text':result.stdout,'method':'ocr'})
    return output

def main():
    p=argparse.ArgumentParser();p.add_argument('pdf');args=p.parse_args()
    for item in ocr_pdf(args.pdf):print(f"Page {item['page']} ({item['method']}): {item['text'][:160]}")
if __name__=='__main__':main()
