import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest

from app import Event
from feed import record


def event(key, revision, days=30):
    return dict(event_id=key, document_id="race", revision=revision, operation="upsert",
                supplier="Test", visibility="operations", excerpt=f"Payment terms: net {days} days.")


def test_history(db, post):
    def send(data, expected):
        response = post("alder_feed", data)
        if expected == 409:
            assert response.status_code == 409
        else:
            assert response.status_code == 200 and response.json()["status"] == expected

    withdraw = dict(event_id="w", document_id="race", revision=4, operation="withdraw")
    send(withdraw, "applied")
    send(event("s", 3), "stale")
    send(dict(reversed(event("s", 3).items())), "retry")
    send(event("s", 5), 409)
    send(event("d", 3), "duplicate_revision")
    send(event("d", 3), "retry")
    send(event("y", 3, 61), 409)
    send(event("z", 4), 409)
    assert db.execute("SELECT revision,operation FROM current_documents").fetchone() == (4, "withdraw")
    send(event("r", 5), "applied")
    assert db.execute("SELECT revision,operation FROM current_documents").fetchone() == (5, "upsert")
    assert db.execute("SELECT count(*) FROM events").fetchone() == (4,)


def test_rollback(db, post, caplog):
    db.execute("""CREATE FUNCTION fail_commit() RETURNS trigger LANGUAGE plpgsql AS $$
                  BEGIN RAISE EXCEPTION 'restricted test detail'; END $$""")
    db.execute("""CREATE CONSTRAINT TRIGGER failure AFTER INSERT ON events
                  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION fail_commit()""")
    response = post("alder_feed", event("e", 1))
    assert response.status_code == 503
    assert "restricted test detail" not in response.text + caplog.text
    assert not db.execute("SELECT * FROM events").fetchall()
    db.execute("DROP TRIGGER failure ON events")
    assert post("alder_feed", event("e", 1)).json()["status"] == "applied"


@pytest.mark.parametrize("other,allowed", [
    (event("b", 2), {"applied", "stale"}),
    (event("a", 1), {"retry"}),
    (event("b", 1), {"duplicate_revision"}),
    (event("b", 1, 45), {"conflict"}),
    (event("a", 1, 45), {"conflict"}),
])
def test_race(db, other, allowed):
    barrier = Barrier(2, timeout=10)
    url = os.environ["DATABASE_URL"]

    def write(data):
        with psycopg.connect(url) as conn:
            conn.execute("SET LOCAL lock_timeout='5s'")
            barrier.wait()
            return record(conn, "alder", Event(**data))

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(write, [event("a", 1), other]))
    with psycopg.connect(url) as check:
        rev, line = check.execute("SELECT revision,excerpt FROM current_documents").fetchone()
        count = check.execute("SELECT count(*) FROM events").fetchone()[0]
    print(f"race {results} -> revision {rev}, {line}, rows {count}")
    assert rev == other["revision"]
    assert line == (other if results[1] == "applied" else event("a", 1))["excerpt"]
    assert count == (1 if allowed & {"retry", "conflict"} else 2)
    results.remove("applied")
    assert results[0] in allowed
