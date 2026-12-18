from app import IDENTITIES


def test_access(db, post):
    event = dict(event_id="e", document_id="d", revision=1, operation="withdraw")
    for name in ("", "unknown"):
        for path in ("/events", "/answers"):
            assert post(name, event, path).status_code == 401
    for name, (_, role) in IDENTITIES.items():
        path = "/answers" if role == "feed" else "/events"
        assert post(name, event, path).status_code == 403
    for change in [dict(company="birch"), dict(feed="birch_feed"), dict(event_id=""),
                   dict(document_id=""), dict(operation="delete"), dict(operation="upsert"),
                   dict(excerpt=None), dict(supplier="secret"), dict(visibility="finance"),
                   dict(operation="upsert", supplier="s", excerpt="secret", visibility="all"),
                   *[dict(revision=r) for r in (True, 0, -1, 1.5, "2")]]:
        response = post("alder_feed", event | change)
        assert response.status_code == 422
        assert "secret" not in response.text
    assert db.execute("SELECT count(*) FROM events").fetchone() == (0,)
