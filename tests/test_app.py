"""Legacy regression test replaced after removing FastAPI."""
from checker.audit import RULES, SOURCES
from checker.main import main

def test_cli_entrypoint():
    assert callable(main)
    assert RULES
    assert 'maintained' in SOURCES
