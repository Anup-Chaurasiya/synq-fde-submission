# Synq payment terms pilot

One FastAPI service handles the synthetic Alder and Birch feeds. PostgreSQL holds the history and selects the current revision. A whole-line match supplies the evidence.

**Live sandbox** — [Check readiness](https://synq-fde-sandbox.vercel.app/ready) or use `https://synq-fde-sandbox.vercel.app` as the API base URL. The two POST endpoints require private demo tokens. There is no homepage.

## Run locally

Use Python 3.13 and Docker Compose v2 with Linux containers. From a clean directory, run the following commands in order. The first command creates a private `.env` and refuses to overwrite it. Keep that file for subsequent runs. The database volume persists between restarts.

```sh
python demo.py
docker compose build
docker compose run --rm api python migrate.py
docker compose run --rm api python -m pytest -q -s
docker compose up -d api
curl http://127.0.0.1:8000/ready
docker compose exec api python replay.py http://127.0.0.1:8000
```

Wait for readiness before replay. For a clean replay use a new Compose project name with a fresh volume. Stop with `docker compose down`. The tests require real PostgreSQL and create and remove their own randomly named schemas. Use a disposable database.

### Without Docker

Use an empty local PostgreSQL database with schema creation privileges. Set `DATABASE_URL`, `MIGRATION_URL` and `TEST_DATABASE_URL` in your shell. For this disposable local instance they can point to the same database. Use a separate test database if working with a live service.

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python demo.py
Get-Content .env | ForEach-Object {
    $key, $value = $_.Split('=', 2)
    [Environment]::SetEnvironmentVariable($key, $value, 'Process')
}
.venv/Scripts/python migrate.py
.venv/Scripts/python -m pytest -q -s
.venv/Scripts/python -m uvicorn app:app --no-access-log
```

In a second PowerShell window load the same six tokens with the Get-Content block. Run `.venv/Scripts/python replay.py http://127.0.0.1:8000`. This local path is the offline demo if the hosted service expires. Install dependencies before going offline.

## Verify an answer

Use tokens for the target environment. The local files and hosted credentials are different. This PowerShell example assumes the tokens are in the process environment.

```powershell
$base = 'https://synq-fde-sandbox.vercel.app'  # For local tokens use http://127.0.0.1:8000
$headers = @{Authorization = "Bearer $env:ALDER_OPERATIONS_TOKEN"}
$body = @{supplier='Kite Bearings'; question='What are the payment terms?'} | ConvertTo-Json
Invoke-RestMethod "$base/answers" -Method Post -Headers $headers -ContentType application/json -Body $body | ConvertTo-Json -Depth 4
```

Alder Operations should see 30 days from terms-02 revision 1. To verify it, compare the returned line verbatim with that revision in the authorized source. The newer terms-01 revision is restricted. Never use a superseded copy to fill the gap. Alder Finance sees two different terms and should ask procurement which agreement governs. Both Birch readers see 90 days. Never show another reader restricted details when explaining an answer.

- Send one event object to `POST /events`. The replay script selects ALDER_FEED_TOKEN or BIRCH_FEED_TOKEN from the wrapper and sends only its event. The other four variables follow the pattern COMPANY_ROLE_TOKEN with OPERATIONS or FINANCE. Only readers may use `POST /answers`.
- Responses use 401 for invalid credentials, 403 for the wrong role, 422 for validation or an unsupported question, 409 for a conflicting write and 503 for database failure. Successful requests use 200. Retry a transient failure with the original ID and payload.
- The question and supplier ignore outer whitespace and case. Only complete lines matching `Payment terms: net N days.` with a positive integer count. Every supporting line gets a citation. Disagreement returns conflicting_evidence without a chosen number. No evidence returns the same insufficient_evidence response for absent, withdrawn and inaccessible records.

## Trace a transaction

1. The server derives company and role from a generated bearer token. The feed takes a row lock on that company inside a PostgreSQL transaction at the default READ COMMITTED isolation level. A second writer for that company waits. Its next statement sees the committed result. Different companies lock different rows.
2. Compare an existing event ID field by field. Equal content is a retry even if the JSON keys moved. Next check that document revision's business fields, including old revisions. An identical revision under another ID gets its own duplicate_revision record so retrying that ID works.
3. For a new revision record stale if a higher one exists, otherwise applied. A partial unique index allows one canonical record per company, document and revision. The view picks the highest canonical revision, including a withdrawal. The insert and the visible change commit together. A failed commit leaves neither.
4. Read only current rows for the company and allowed visibility. Match supplier and extract lines in Python. See `tests/test_feed.py` for a deferred failure at commit and separate connections synchronized by a barrier.

**A mistake the tests catch.** If the stale check runs first, line 12 looks harmless. Revision 2 already said 60 days and the new delivery says 61. The fixture test requires 409, even though revision 3 remains current.

## Deployment and operations

Use a fresh Neon sandbox. Put its direct TLS connection in MIGRATION_URL for the migration process only. Run `python migrate.py` and repeat once to check that the migrations table prevents reapplication. Rehearse first on an empty disposable database. Use a separate login for the API. After creating that login privately, grant these privileges as the migration owner.

```sql
GRANT USAGE ON SCHEMA public TO synq_app;
GRANT SELECT, UPDATE ON companies TO synq_app;
GRANT SELECT, INSERT ON events TO synq_app;
GRANT SELECT ON current_documents TO synq_app;
```

The company lock needs UPDATE privilege. No event updates or deletes are required. Use that login’s direct TLS URL as DATABASE_URL. Direct connections keep the pilot simple. Each request opens one connection. No session state is needed between transactions. A busy service would need a connection budget and pooling.

Deploy only app.py, feed.py, evidence.py, requirements.txt and .python-version to Vercel as a Python service. Set DATABASE_URL and the six fresh demo tokens as runtime variables. Alternatively build the Dockerfile and supply the same seven variables at runtime. Keep secrets out of the build context, shell history, screenshots and shared files. Share individual demo credentials privately and rotate them after the review.

With the two matching feed tokens in the environment, reproduce the hosted check from the source directory.

```sh
curl -fsS https://synq-fde-sandbox.vercel.app/ready
python replay.py https://synq-fde-sandbox.vercel.app
```

The sandbox already contains the fixture. Expect retries on lines 1–11 and a conflict on line 12. Use the PowerShell example above with each reader's token to check the citations. For a first-load demonstration use a separate empty database.

- **Repeated failures.** Compare the first failure time to the release. Check readiness, migration version, database connectivity, application permissions and error category. For 401 or 403 check the configured identity and endpoint. For 409 compare the original ID and revision in the authorized source. Keep tokens, bodies and database error details out of logs.
- **Bad release.** Route traffic to the last compatible build or redeploy that revision with the same database. Pause ingestion if the prior code cannot safely read the new schema. Preserve new events, fix the schema forward, verify reads and retry unacknowledged IDs. Never restore an older database just to roll back code.
- **Limits.** A slow write delays other writes for that company. The view and Python supplier matching favor a small fixture. Measure lock waits and read latency before changing them. The first operational priority is a repeatable rehearsal in the target runtime before each release.

## Observed checks on 18 December 2026

### Live Vercel service and Neon

The dashboard deployment passed the hosted checks at 09:07–09:08 UTC. `GET /ready` returned HTTP 200 and `{"status":"ready"}` after querying the current documents view. A separate connection to Neon PostgreSQL 18.7 using the restricted service role compared every field in the event history and current view before and after the run. All 10 event records and all 6 current rows were unchanged. The database session counter rose by 45, matching the 45 requests that reached the database.

| Hosted check | Observed result |
| --- | --- |
| Missing or invalid tokens on both routes | All 4 returned 401 |
| Four readers posting events and two feeds asking questions | All 6 returned 403 |
| Invalid events, supplied company fields and unsupported question | All 6 returned 422 |
| Original file in order | Lines 1–11 returned 200 retry. Line 12 returned 409 |
| Reordered keys and changed contents under an existing ID | Reordered keys returned retry. Changed contents returned 409 |
| Two simultaneous deliveries of the same recorded event | Both returned 200 retry |

All 28 authorized answer checks returned HTTP 200 and matched the complete expected JSON, including each citation's document ID, revision and exact line. Each reader was tested with Kite Bearings twice, including mixed case and whitespace, plus Wren Plastics, Finch Metals, Cedar Components, a missing supplier and a partial supplier name.

| Reader | Kite Bearings | Wren Plastics |
| --- | --- | --- |
| Alder Operations | 30 days from terms-02 r1 | Insufficient evidence |
| Alder Finance | Conflict between terms-01 r3 and terms-02 r1, with no chosen value | 75 days from terms-05 r2 |
| Birch Operations and Birch Finance | 90 days from terms-01 r1 | Insufficient evidence |

Every reader received the same insufficient_evidence response for Finch, Cedar, the absent supplier and the partial match. No restricted citation appeared in an unauthorized response.

### Local PostgreSQL and concurrency

Python 3.13 and local PostgreSQL 19.0 passed 11 pytest cases. The migration committed twice on a disposable database, with one recorded version. The failure test forced a deferred database error at commit, observed 503 and no event, then retried successfully.

The following results came from one run of the separate-connection tests. The labels are the transaction function's results. The HTTP layer maps conflict to 409. Writer order can change on each run.

| Race | First writer result | Second writer result | Final revision | Event rows |
| --- | --- | --- | --- | --- |
| Revisions 1 and 2 | stale | applied | 2 | 2 |
| Identical event | retry | applied | 1 | 1 |
| Same revision, new ID | applied | duplicate_revision | 1 | 2 |
| Conflicting revision | conflict | applied | 1 | 1 |
| Reused ID, changed contents | conflict | applied | 1 | 1 |

### Initial Neon load before the Vercel deployment

Local Uvicorn connected to a fresh Neon PostgreSQL 18.7 sandbox using the restricted role. The first view read found zero current documents. GET /ready returned 200. An unauthenticated feed request returned 401. Replaying the original file over HTTP gave the following results.

| Lines | HTTP | Result |
| --- | --- | --- |
| 1–3 | 200 | applied |
| 4 | 200 | stale |
| 5 | 200 | retry |
| 6 | 200 | duplicate_revision |
| 7–8 | 200 | applied |
| 9 | 200 | stale |
| 10–11 | 200 | applied |
| 12 | 409 | conflict |

All four authenticated Kite queries returned 200 and matched the exact expected citations. The local PostgreSQL fixture test also checked that a repeat run produced 11 retries and the same conflict without changing history.

**Remaining gap.** Docker Compose configuration validated. Windows Virtual Machine Platform was disabled during local setup, so the Docker image has not been built or run here. Vercel runs the Python service directly. The next priority is to build the image and repeat the tests and first-load replay on a Docker-capable machine.

## Assistance

I used Codex to help design and implement the service, write tests and prepare documentation. I deployed the service through the Vercel dashboard. Codex ran the automated tests and hosted checks reported above.
