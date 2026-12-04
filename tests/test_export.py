"""P7.3 (#37): participant CSV export, "Cavab gözlənilir" rows and formula protection."""

import csv
import hashlib
import io

import pytest

from app import db, export
from tests.test_ui_processing import _process_demo_emails


def parse(text):
    assert text.startswith("﻿")
    return list(csv.reader(io.StringIO(text[1:])))


# ---------------------------------------------------------------- formula protection (§11)

@pytest.mark.parametrize("value, expected", [
    ("=1+1", "'=1+1"),
    ("  =1+1", "'  =1+1"),
    ("\t=cmd", "'\t=cmd"),
    ("\r=cmd", "'\r=cmd"),
    ("​@x", "'​@x"),           # zero-width space (Cf)
    ("\x00+1", "'\x00+1"),               # NUL (Cc)
    (" -2", "' -2"),           # no-break space (Zs)
    ("-5", "'-5"),
    ("+994 12 000 00 00", "'+994 12 000 00 00"),
    ("@handle", "'@handle"),
    ("Əliyev Tural", "Əliyev Tural"),
    ("a=b", "a=b"),
    ("info@example.test", "info@example.test"),
    ("", ""),
    ("   ", "   "),
])
def test_safe_cell(value, expected):
    assert export.safe_cell(value) == expected


def test_non_text_values_are_unchanged():
    assert export.safe_cell(2) == 2 and export.safe_cell(None) is None


# ---------------------------------------------------------------- endpoint

def test_export_before_processing_lists_every_organization_as_waiting(client):
    response = client.get("/api/v1/responses/export.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    rows = parse(response.content.decode("utf-8"))
    assert tuple(rows[0]) == export.HEADERS
    assert len(rows) == 8
    assert {row[3] for row in rows[1:]} == {"Cavab gözlənilir"}
    assert all(len(row) == len(export.HEADERS) for row in rows)


def test_export_after_processing_matches_the_api(client, api_db):
    _process_demo_emails(api_db)
    api = {r["organization_id"]: r for r in client.get("/api/v1/responses").json()["items"]}
    rows = parse(client.get("/api/v1/responses/export.csv").content.decode("utf-8"))
    by_id = {row[0]: dict(zip(export.HEADERS, row)) for row in rows[1:]}
    assert list(by_id) == sorted(by_id) and len(by_id) == 7
    assert by_id["ORG-003"]["Status"] == "İştirakdan imtina edildi"
    assert by_id["ORG-007"]["Status"] == "Qismən təsdiqləndi"
    assert by_id["ORG-006"]["Status"] == "Yoxlama tələb olunur"
    for org_id, row in by_id.items():
        reps = api[org_id]["representatives"]
        if reps:
            assert row["Nümayəndə 1 ad"] == export.safe_cell(reps[0]["first_name"] or "")
        assert row["Əl ilə yoxlama"] == ("Bəli" if api[org_id]["needs_manual_review"] else "Xeyr")
        assert row["Son məktub tarixi"]


def test_export_never_contains_email_bodies_and_protects_cells(client, api_db):
    conn = db.connect(api_db)
    try:
        email_id = db.insert_email(
            conn, source="demo", provider_message_id="csv-test", rfc_message_id=None, thread_id=None,
            sender_email="x@example.test", subject="s", body="PRIVATE BODY TEXT",
            received_at="2026-11-20T10:00:00+04:00",
            content_fingerprint=hashlib.sha256(b"csv-test").hexdigest())
        db.assign_email_match(conn, email_id, "ORG-001", "MANUAL")
        db.create_response_version(
            conn, organization_id="ORG-001", status="REJECTED", source="manual",
            rejection_reason="=HYPERLINK(\"http://evil.example\")",
            contact_details={"name": "@SUM(A1)", "position": None, "phone": "+994 50 000 00 00",
                             "email": None})
    finally:
        conn.close()
    text = client.get("/api/v1/responses/export.csv").content.decode("utf-8")
    assert "PRIVATE BODY TEXT" not in text
    row = dict(zip(export.HEADERS, parse(text)[1]))
    assert row["İmtina səbəbi"].startswith("'=")
    assert row["Əlaqə şəxsi"] == "'@SUM(A1)"
    assert row["Telefon"] == "'+994 50 000 00 00"
    assert row["Son məktub tarixi"] == "2026-11-20T10:00:00+04:00"


def test_export_writes_nothing(client, api_db):
    _process_demo_emails(api_db)
    conn = db.connect(api_db)
    try:
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.EXPECTED_TABLES}
    finally:
        conn.close()
    assert client.get("/api/v1/responses/export.csv").status_code == 200
    conn = db.connect(api_db)
    try:
        assert counts == {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                          for t in db.EXPECTED_TABLES}
    finally:
        conn.close()


def test_export_path_is_not_read_as_an_organization_id(client):
    assert client.get("/api/v1/responses/ORG-001").status_code == 404
    assert client.get("/api/v1/responses/export.csv").status_code == 200
