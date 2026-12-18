import re

TERM = re.compile(r"Payment terms: net ([0-9]+) days\.")


def terms(db, company, role, supplier):
    # The view chooses the latest revision before any visibility or supplier filter.
    documents = db.execute(
        """SELECT document_id, revision, supplier, excerpt
           FROM current_documents
           WHERE company=%s AND operation='upsert'
             AND (visibility='operations' OR %s='finance')
           ORDER BY document_id""",
        (company, role),
    )
    values = set()
    citations = []
    for doc, revision, name, excerpt in documents:
        if name.strip().casefold() != supplier.strip().casefold():
            continue
        for line in excerpt.splitlines():
            match = TERM.fullmatch(line)
            if match and (days := int(match[1])) > 0:
                values.add(days)
                citations.append(dict(document_id=doc, revision=int(revision), line=line))

    if not values:
        return {"status": "insufficient_evidence"}
    if len(values) > 1:
        return {"status": "conflicting_evidence", "citations": citations}
    return {"status": "answered", "net_days": values.pop(), "citations": citations}
