"""P5.12: explicit retry of stored FAILED messages; never a background retry."""
from app import db
from .contracts import IncomingEmail, ProcessingResult
from .pipeline import create_dependencies, run_received, _result
from .states import transition


def retry_failed(conn, email_id: int, *, dependencies=None, settings=None,
                 client=None, analyzer=None) -> ProcessingResult:
    """Retry once, on the original row. Do not replay terminal successes.

    A legacy FAILED row with an existing match is not safe to replay through
    the write-once matching contract. The pipeline's atomic writes normally
    make such a row impossible; leave it unchanged for manual investigation.
    """
    if conn.in_transaction:
        raise RuntimeError("retry must not start in a write transaction")
    with db.transaction(conn):
        row = db.get_email(conn, email_id)
        if row is None:
            raise LookupError("email does not exist")
        if (row["processing_state"] != "FAILED"
                or row["duplicate_of_email_id"] is not None
                or row["matched_organization_id"] is not None
                or conn.execute("SELECT 1 FROM response_versions WHERE source_email_id = ?",
                                (email_id,)).fetchone()):
            return _result(conn, email_id, "not_reprocessed")
        # Check dependencies and reconstruct before changing the saved state.
        deps = dependencies if dependencies is not None else create_dependencies()
        email = IncomingEmail(
            source=row["source"], provider_message_id=row["provider_message_id"],
            rfc_message_id=row["rfc_message_id"], thread_id=row["thread_id"],
            sender_email=row["sender_email_normalized"], subject=row["subject"],
            received_at=row["received_at"], body=row["body"],
        )
        transition(conn, email_id, "RECEIVED", retry=True)
        db.add_processing_log(conn, email_id, "INGEST", "OK")
    return run_received(conn, email_id, email, dependencies=deps,
                        settings=settings, client=client, analyzer=analyzer)


def retry_all_failed(conn, *, dependencies=None, settings=None, client=None,
                     analyzer=None, source=None) -> list[ProcessingResult]:
    """Snapshot the failed IDs; each is attempted at most once per invocation."""
    if conn.in_transaction:
        raise RuntimeError("retry must not start in a write transaction")
    query = "SELECT id FROM emails WHERE processing_state = 'FAILED'"
    args = ()
    if source is not None:
        query += " AND source = ?"
        args = (source,)
    ids = [r[0] for r in conn.execute(query + " ORDER BY julianday(received_at), id", args)]
    return [retry_failed(conn, eid, dependencies=dependencies, settings=settings,
                         client=client, analyzer=analyzer) for eid in ids]
