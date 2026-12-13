from checker.audit import RULES, make_pdf, validate
import pytest

def test_rules():
    assert len(RULES)>=15

def test_block_localhost():
    with pytest.raises(ValueError):validate('http://localhost')

def test_block_private():
    with pytest.raises(ValueError):validate('http://127.0.0.1')

def test_block_credentials():
    with pytest.raises(ValueError):validate('https://x:y@example.com')

def test_pdf(tmp_path):
    result={'school_url':'https://example.org','school_type':'maintained','generated_utc':'now','pages_examined':0,'pdfs_examined':0,'limitations':'Test','findings':[],'crawl_warnings':[],'sources':{}}
    path=tmp_path/'test.pdf';make_pdf(result,path)
    assert path.read_bytes().startswith(b'%PDF')
