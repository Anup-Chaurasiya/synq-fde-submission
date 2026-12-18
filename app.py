import logging
import os
import secrets
from typing import Annotated, Literal

import psycopg
from evidence import terms
from feed import record
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
IDENTITIES = {
    f"{company}_{role}": (company, role)
    for company in ("alder", "birch")
    for role in ("feed", "operations", "finance")
}


def credentials():
    keys = {os.environ[name.upper() + "_TOKEN"]: identity
            for name, identity in IDENTITIES.items()}
    if len(keys) != len(IDENTITIES) or "" in keys:
        raise RuntimeError("Provide six distinct nonempty tokens")
    return keys


def authenticate(authorization: Annotated[str, Header()] = ""):
    for token, identity in credentials().items():
        if secrets.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            return identity
    raise HTTPException(401, "Invalid credentials")


def feed(identity=Depends(authenticate)):
    company, role = identity
    if role != "feed":
        raise HTTPException(403, "Feed required")
    return company


def reader(identity=Depends(authenticate)):
    if identity[1] == "feed":
        raise HTTPException(403, "Reader required")
    return identity


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.exception_handler(psycopg.Error)
async def database_error(request, error):
    logging.error("Database failure: %s", type(error).__name__)
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


class Payload(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @model_validator(mode="after")
    def valid_text(self):
        for value in vars(self).values():
            if isinstance(value, str) and "\x00" in value:
                raise ValueError("Invalid text")
        return self


class Event(Payload):
    event_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    revision: int = Field(gt=0)
    operation: Literal["upsert", "withdraw"]
    supplier: str | None = None
    visibility: Literal["operations", "finance"] | None = None
    excerpt: str | None = None

    @model_validator(mode="after")
    def business_fields(self):
        fields = {"supplier", "visibility", "excerpt"}
        if self.operation == "withdraw":
            if fields & self.model_fields_set:
                raise ValueError("Withdrawals cannot include business fields")
        elif any(getattr(self, name) is None for name in fields):
            raise ValueError("Incomplete upsert")
        return self


class Question(Payload):
    supplier: str
    question: str


@app.post("/events")
def ingest(event: Event, company=Depends(feed)):
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        status = record(db, company, event)
    if status == "conflict":
        raise HTTPException(409, "Event or revision conflict")
    return {"status": status}


@app.post("/answers")
def answer(query: Question, identity=Depends(reader)):
    if query.question.strip().casefold() != "what are the payment terms?":
        raise HTTPException(422, "Unsupported question")
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        return terms(db, *identity, query.supplier)


@app.get("/ready")
def ready():
    credentials()
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute("SELECT revision FROM current_documents LIMIT 1")
    return {"status": "ready"}
