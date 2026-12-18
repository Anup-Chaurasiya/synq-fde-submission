import os
import secrets
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from app import IDENTITIES, app
from psycopg.conninfo import make_conninfo

from migrate import migrate


@pytest.fixture
def db(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    schema = "test_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f"CREATE SCHEMA {schema}")
        try:
            test_url = make_conninfo(url, options=f"-c search_path={schema}")
            monkeypatch.setenv("DATABASE_URL", test_url)
            with psycopg.connect(test_url, autocommit=True) as conn:
                migrate(conn)
                yield conn
        finally:
            admin.execute(f"DROP SCHEMA {schema} CASCADE")



@pytest.fixture
def post(db, monkeypatch):
    tokens = {name: secrets.token_hex(24) for name in IDENTITIES}
    for name, token in tokens.items():
        monkeypatch.setenv(name.upper() + "_TOKEN", token)
    with TestClient(app) as client:
        def send(name, data, path="/events"):
            headers = {"Authorization": "Bearer " + tokens.get(name, "bad")} if name else {}
            return client.post(path, json=data, headers=headers)
        yield send
