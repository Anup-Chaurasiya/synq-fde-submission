def record(db, company, event):
    """Caller owns the transaction. Lock before reading any event history."""
    db.execute("SELECT id FROM companies WHERE id=%s FOR UPDATE", (company,))
    business = (event.operation, event.supplier, event.visibility, event.excerpt)
    payload = (event.document_id, event.revision, *business)
    existing = db.execute(
        """SELECT document_id, revision, operation, supplier, visibility, excerpt
           FROM events WHERE company=%s AND event_id=%s""",
        (company, event.event_id),
    ).fetchone()
    if existing:
        return "retry" if existing == payload else "conflict"

    # Even a superseded revision can conflict with a previous delivery.
    prior = db.execute(
        """SELECT operation, supplier, visibility, excerpt FROM events
           WHERE company=%s AND document_id=%s AND revision=%s
             AND outcome <> 'duplicate_revision'""",
        (company, event.document_id, event.revision),
    ).fetchone()
    if prior:
        if prior != business:
            return "conflict"
        status = "duplicate_revision"
    else:
        newer = db.execute(
            "SELECT 1 FROM events WHERE company=%s AND document_id=%s AND revision>%s",
            (company, event.document_id, event.revision),
        ).fetchone()
        status = "stale" if newer else "applied"

    db.execute(
        """INSERT INTO events (company,event_id,document_id,revision,operation,
                               supplier,visibility,excerpt,outcome)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (company, event.event_id, *payload, status),
    )
    return status
