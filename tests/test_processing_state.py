import pytest
from app import db
from app.agent.states import transition, InvalidTransitionError

# Expected proposal is independent of the implementation mapping.
ALLOWED={"RECEIVED":{"ANALYZED","NEEDS_REVIEW","FAILED"},"ANALYZED":{"APPLIED","NO_CHANGE","NEEDS_REVIEW","FAILED"},"FAILED":{"RECEIVED"}}


@pytest.mark.parametrize("source",db.PROCESSING_STATES)
@pytest.mark.parametrize("target",db.PROCESSING_STATES)
def test_full_transition_table(tmp_path,source,target):
    c=db.connect(tmp_path/"state.db"); db.init_db(c)
    kw=dict(source="demo",provider_message_id="one",rfc_message_id=None,thread_id=None,sender_email="a@example.test",subject="s",body="b",received_at="2026-01-01T00:00:00Z",content_fingerprint="a"*64)
    try:
        email_id=db.insert_email(c,**kw)
        if source=="DUPLICATE_CONTENT":
            kw["provider_message_id"]="two"; email_id=db.insert_email(c,**kw,duplicate_of_email_id=email_id)
        elif source!="RECEIVED": db.set_processing_state(c,email_id,source)
        before=db.get_processing_logs(c,email_id)
        if target in ALLOWED.get(source,set()):
            transition(c,email_id,target,retry=source=="FAILED")
            assert db.get_email(c,email_id)["processing_state"]==target
            after=db.get_processing_logs(c,email_id)
            assert len(after)==len(before)+1 and after[-1]["step"]=="STATE_CHANGE" and after[-1]["result"]==target
        else:
            with pytest.raises(InvalidTransitionError): transition(c,email_id,target,retry=source=="FAILED")
            assert db.get_email(c,email_id)["processing_state"]==source
            assert db.get_processing_logs(c,email_id)==before
    finally: c.close()


def test_failed_requires_explicit_retry(tmp_path):
    c=db.connect(tmp_path/"state.db"); db.init_db(c)
    try:
        eid=db.insert_email(c,source="demo",provider_message_id="a",rfc_message_id=None,thread_id=None,sender_email="a@example.test",subject=None,body="b",received_at="2026-01-01T00:00:00Z",content_fingerprint="a"*64)
        transition(c,eid,"FAILED")
        with pytest.raises(InvalidTransitionError): transition(c,eid,"RECEIVED")
        transition(c,eid,"RECEIVED",retry=True)
    finally: c.close()


def test_unknown_email_id_is_rejected_without_logs(tmp_path):
    conn = db.connect(tmp_path / "unknown.db")
    db.init_db(conn)
    try:
        before = conn.execute("SELECT COUNT(*) FROM processing_logs").fetchone()[0]
        with pytest.raises(InvalidTransitionError, match="email does not exist"):
            transition(conn, 999999, "ANALYZED")
        assert conn.execute("SELECT COUNT(*) FROM processing_logs").fetchone()[0] == before
    finally:
        conn.close()


def test_retry_flag_on_non_failed_state_is_rejected(tmp_path):
    conn = db.connect(tmp_path / "not_failed.db")
    db.init_db(conn)
    try:
        eid = db.insert_email(
            conn, source="demo", provider_message_id="retry-guard",
            rfc_message_id=None, thread_id=None, sender_email="a@example.test",
            subject=None, body="b", received_at="2026-01-01T00:00:00Z",
            content_fingerprint="a" * 64,
        )
        before = db.get_processing_logs(conn, eid)
        with pytest.raises(InvalidTransitionError):
            transition(conn, eid, "ANALYZED", retry=True)
        assert db.get_email(conn, eid)["processing_state"] == "RECEIVED"
        assert db.get_processing_logs(conn, eid) == before
    finally:
        conn.close()
