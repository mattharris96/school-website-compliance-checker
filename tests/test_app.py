from checker.main import validate_url, app
from checker.rules import RULES
import pytest

def test_rules_have_sources():
    assert len(RULES) >= 8
    assert all(r["source"].startswith("https://") for r in RULES)

def test_localhost_blocked():
    with pytest.raises(ValueError):
        validate_url("http://localhost/")

def test_private_ip_blocked():
    with pytest.raises(ValueError):
        validate_url("http://127.0.0.1/")

def test_credentials_blocked():
    with pytest.raises(ValueError):
        validate_url("https://user:pass@example.com/")

def test_app_exists():
    assert app.title
