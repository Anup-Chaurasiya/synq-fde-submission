import os

from fastapi.testclient import TestClient

from app import app
from replay import replay


def ask(post, name, supplier="Kite Bearings"):
    data = {"supplier": supplier, "question": "  WHAT Are the payment terms? "}
    response = post(name, data, "/answers")
    assert response.status_code == 200
    return response.json()


def cite(doc, rev, days):
    return dict(document_id=doc, revision=rev, line=f"Payment terms: net {days} days.")


def answered(days, *citations):
    return dict(status="answered", net_days=days, citations=list(citations))


EMPTY = {"status": "insufficient_evidence"}


def test_fixture(db, post):
    tokens = {name: os.environ[name.upper() + "_TOKEN"] for name in ("alder_feed", "birch_feed")}
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        assert replay(client, tokens) == [
            "applied", "applied", "applied", "stale", "retry", "duplicate_revision",
            "applied", "applied", "stale", "applied", "applied", 409,
        ]
        before = db.execute("SELECT * FROM events ORDER BY company,event_id").fetchall()
        assert len(before) == 10
        assert replay(client, tokens) == ["retry"] * 11 + [409]
        assert db.execute("SELECT * FROM events ORDER BY company,event_id").fetchall() == before

    a = cite("terms-02", 1, 30)
    assert ask(post, "alder_operations", "  kite BEARINGS ") == answered(30, a)
    assert ask(post, "alder_finance") == dict(
        status="conflicting_evidence", citations=[cite("terms-01", 3, 45), a])
    for name in ("birch_operations", "birch_finance"):
        assert ask(post, name) == answered(90, cite("terms-01", 1, 90))
    for name in ("alder_operations", "alder_finance", "birch_operations", "birch_finance"):
        for supplier in ("Finch Metals", "Cedar Components", "Missing", "Kite"):
            assert ask(post, name, supplier) == EMPTY
        expected = answered(75, cite("terms-05", 2, 75)) if name == "alder_finance" else EMPTY
        assert ask(post, name, "Wren Plastics") == expected
    assert post("alder_operations", dict(supplier="Kite", question="Other"), "/answers").status_code == 422


def test_lines_and_replacement(post):
    def write(revision, text, supplier="  Test "):
        data = dict(event_id=str(revision), document_id="d", revision=revision,
                    operation="upsert", visibility="operations", supplier=supplier, excerpt=text)
        assert post("alder_feed", data).status_code == 200

    reader = "alder_operations"
    line = "Payment terms: net 30 days."
    write(1, f"Note {line}\n{line} extra\nPayment terms: net 0 days.\n{line[:-1]}")
    assert ask(post, reader, "test") == EMPTY
    write(2, f"{line}\r\n{line}")
    assert ask(post, reader, "test") == answered(30, cite("d", 2, 30), cite("d", 2, 30))
    write(3, f"{line}\nPayment terms: net 45 days.")
    assert ask(post, reader, "test") == dict(
        status="conflicting_evidence", citations=[cite("d", 3, 30), cite("d", 3, 45)])
    write(4, line, "New")
    assert ask(post, reader, "test") == EMPTY
    assert ask(post, reader, "new") == answered(30, cite("d", 4, 30))
