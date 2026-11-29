from dataclasses import asdict, replace
import pytest
from app import db
from app.agent import load_demo_emails
from app.agent.duplicates import content_fingerprint, ingest_email
from tests.test_demo_dataset import _fingerprint


@pytest.fixture
def conn(tmp_path):
    c=db.connect(tmp_path/"test.db"); db.init_db(c)
    yield c
    c.close()


def test_fingerprints_match_existing_helper():
    for e in load_demo_emails():
        assert content_fingerprint(e.sender_email,e.subject,e.body)==_fingerprint(asdict(e))


def test_exact_normalization_only():
    assert content_fingerprint(" A@EXAMPLE.TEST "," s\r\n "," x\ry ")==content_fingerprint("a@example.test","s","x\ny")
    assert content_fingerprint("a@example.test","s","x y")!=content_fingerprint("a@example.test","s","xy")
    assert content_fingerprint("a@example.test",None,"x")==content_fingerprint("a@example.test","","x")


def test_ingest_canonical_and_duplicates(conn):
    emails=load_demo_emails(); first=ingest_email(conn,emails[0]); dup=ingest_email(conn,emails[-1])
    assert first.should_analyze and not dup.should_analyze
    assert dup.action=="DUPLICATE_CONTENT" and dup.duplicate_of_email_id==first.email_id
    assert db.get_email(conn,dup.email_id)["processing_state"]=="DUPLICATE_CONTENT"
    third=ingest_email(conn,replace(emails[-1],provider_message_id="another"))
    assert third.duplicate_of_email_id==first.email_id
    before=len(db.get_processing_logs(conn,first.email_id))
    repeated=ingest_email(conn,emails[0]); assert repeated.action=="DUPLICATE_MESSAGE_ID"
    logs=db.get_processing_logs(conn,first.email_id); assert len(logs)==before+1
    assert (logs[-1]["step"],logs[-1]["result"])==("INGEST","DUPLICATE_MESSAGE_ID")
    assert conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]==3
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0]==0


def test_thread_is_not_duplicate(conn):
    first=load_demo_emails()[0]; ingest_email(conn,first)
    second=ingest_email(conn,replace(first,provider_message_id="new",body=first.body+"!"))
    assert second.should_analyze


def test_provider_id_namespace(conn):
    first=load_demo_emails()[0]; ingest_email(conn,first)
    second=ingest_email(conn,replace(first,source="gmail",body="Different body"))
    assert second.should_analyze
