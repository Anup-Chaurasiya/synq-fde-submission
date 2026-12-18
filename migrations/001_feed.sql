CREATE TABLE companies (id text PRIMARY KEY);
INSERT INTO companies VALUES ('alder'), ('birch');

CREATE TABLE events (
    company text NOT NULL REFERENCES companies,
    event_id text NOT NULL CHECK (event_id <> ''),
    document_id text NOT NULL CHECK (document_id <> ''),
    revision numeric NOT NULL CHECK (revision > 0 AND revision = trunc(revision)),
    operation text NOT NULL,
    supplier text,
    visibility text,
    excerpt text,
    outcome text NOT NULL CHECK (outcome IN ('applied','stale','duplicate_revision')),
    PRIMARY KEY (company, event_id),
    CHECK (
        (operation = 'withdraw' AND supplier IS NULL AND visibility IS NULL AND excerpt IS NULL)
        OR (operation = 'upsert' AND supplier IS NOT NULL AND excerpt IS NOT NULL
            AND visibility IS NOT NULL AND visibility IN ('operations','finance'))
    )
);

CREATE UNIQUE INDEX canonical_revision ON events (company, document_id, revision DESC)
WHERE outcome <> 'duplicate_revision';

CREATE VIEW current_documents AS
SELECT DISTINCT ON (company, document_id)
       company, document_id, revision, operation, supplier, visibility, excerpt
FROM events
WHERE outcome <> 'duplicate_revision'
ORDER BY company, document_id, revision DESC;
