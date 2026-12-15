"""Tests for version-2 resumable crawler checkpoints and titled links."""

import pytest

from checker.resumable import enqueue, kind, load, save


def make_state():
    return {
        "version": 3,
        "url": "https://school.org",
        "school_type": "maintained",
        "pending": ["https://school.org/a"],
        "seen": [],
        "documents": [],
        "images": [],
        "warnings": [],
        "attempts": {},
        "link_titles": {},
        "complete": False,
        "discovered": 1,
    }


def test_asp_pdf_signature():
    assert kind(
        "https://school.org/attachments/documents.asp?id=12",
        "application/octet-stream",
        b"%PDF-1.7",
    ) == "PDF"


def test_batch_queue_persists(tmp_path):
    state = make_state()
    document_url = "https://school.org/attachments/documents.asp?id=12"

    enqueue(
        state,
        [
            (document_url, "School Policy PDF"),
            ("https://school.org/a", "Home"),
        ],
        "school.org",
    )

    assert state["pending"][0] == document_url
    assert state["link_titles"][document_url] == "School Policy PDF"

    checkpoint = tmp_path / "checkpoint.json"
    save(state, checkpoint)
    restored = load(checkpoint, "https://school.org", "maintained")

    assert restored["pending"] == state["pending"]
    assert restored["link_titles"] == state["link_titles"]


def test_old_checkpoint_rejected(tmp_path):
    state = make_state()
    state["version"] = 2
    checkpoint = tmp_path / "checkpoint.json"
    save(state, checkpoint)

    with pytest.raises(ValueError, match="Old/incompatible checkpoint"):
        load(checkpoint, "https://school.org", "maintained")


def test_duplicate_link_not_queued():
    state = make_state()
    enqueue(state, [("https://school.org/a", "Home")], "school.org")
    assert state["pending"] == ["https://school.org/a"]
