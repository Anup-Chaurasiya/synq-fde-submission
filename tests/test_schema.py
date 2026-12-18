import psycopg
import pytest

from migrate import migrate


def test_schema(db):
    migrate(db)
    assert db.execute("SELECT count(*) FROM migrations").fetchone() == (1,)
    insert = """INSERT INTO events(company,event_id,document_id,revision,operation,outcome)
                VALUES (%s,%s,'doc',%s,'withdraw','applied')"""
    db.execute(insert, ("alder", "e", 2))
    db.execute(insert, ("birch", "e", 1))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute(insert, ("alder", "f", 2))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(insert, ("alder", "f", 0))
    assert db.execute("SELECT company, revision FROM current_documents ORDER BY company").fetchall() == [
        ("alder", 2), ("birch", 1)
    ]
