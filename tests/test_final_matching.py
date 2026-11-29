"""P5.8 final organization and invitation validation."""
import hashlib
import json
from pathlib import Path

import pytest

from app import bootstrap, db
from app.agent.contracts import IncomingEmail
from app.agent.ingest import load_demo_emails
from app.agent.matching import (
    EXACT_INVITED_CONTACT,
    OrganizationCandidate,
    select_candidate,
    validate_final_match,
)

EXPECTED_PATH = Path(__file__).resolve().parents[1] / "data" / "demo" / "expected_results.json"


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "final-matching.db"
    bootstrap.run(path)
    connection = db.connect(path)
    yield connection
    connection.close()


def stored_email(conn, email):
    email_id = db.insert_email(
        conn, source=email.source, provider_message_id=email.provider_message_id,
        rfc_message_id=email.rfc_message_id, thread_id=email.thread_id,
        sender_email=email.sender_email, subject=email.subject, body=email.body,
        received_at=email.received_at,
        content_fingerprint=hashlib.sha256(email.provider_message_id.encode()).hexdigest(),
    )
    db.set_processing_state(conn, email_id, "ANALYZED")
    return email_id


def make_email(sender, thread_id, provider_message_id="test"):
    return IncomingEmail(
        source="demo", provider_message_id=provider_message_id, sender_email=sender,
        received_at="2026-11-20T10:00:00+04:00", body="Response text.",
        thread_id=thread_id, subject="Re: invitation",
    )


def analysis(name, response_type="INITIAL_REPLY"):
    return {"organization": {"name": name}, "response_type": response_type}


def test_demo_emails_match_fixture_organization_and_method(conn):
    expected = {
        row["provider_message_id"]: row
        for row in json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    }
    for email in load_demo_emails():
        fixture = expected[email.provider_message_id]
        if fixture["expected_duplicate_of"] is not None:
            continue

        email_id = stored_email(conn, email)
        candidate = select_candidate(conn, email)
        result = validate_final_match(conn, email_id, candidate, fixture["expected_ai_output"])

        assert result.ok, email.provider_message_id
        assert result.organization_id == fixture["organization_id"]
        assert result.match_method == fixture["expected_match_method"]
        stored = db.get_email(conn, email_id)
        assert stored["matched_organization_id"] == fixture["organization_id"]
        assert stored["match_method"] == fixture["expected_match_method"]


@pytest.mark.parametrize(
    ("organization_id", "sender", "thread_id", "name"),
    [
        ("ORG-003", "office@severny-most.example.test", "demo-thread-org-003",
         "\u0421\u0415\u0412\u0415\u0420\u041d\u042b\u0419 \u041c\u041e\u0421\u0422 \u041a\u041e\u041d\u0421\u0410\u041b\u0422\u0418\u041d\u0413"),
        ("ORG-005", "tedbir@abseron-enerji.example.test", "demo-thread-org-005",
         "AB\u015eERON YA\u015eIL ENERJ\u0130 ASSOS\u0130AS\u0130YASI"),
    ],
)
def test_name_comparison_accepts_russian_and_azerbaijani_case_forms(
    conn, organization_id, sender, thread_id, name
):
    email = make_email(sender, thread_id, f"name-{organization_id}")
    email_id = stored_email(conn, email)
    candidate = select_candidate(conn, email)

    result = validate_final_match(conn, email_id, candidate, analysis(name))

    assert result.ok
    assert result.organization_id == organization_id


def test_azerbaijani_dotted_capital_i_matches_without_other_markers(conn, tmp_path):
    organizations = tmp_path / "bilik-organizations.csv"
    organizations.write_text(
        "organization_id,organization_name,invited_contact_email,email_domain,invitation_thread_id\n"
        "ORG-BILIK,Bilik,contact@bilik.example.test,bilik.example.test,bilik-thread\n",
        encoding="utf-8",
    )
    db.import_organizations(conn, organizations)
    email = make_email("contact@bilik.example.test", "bilik-thread", "bilik-case")
    email_id = stored_email(conn, email)
    candidate = select_candidate(conn, email)

    result = validate_final_match(conn, email_id, candidate, analysis("B\u0130L\u0130K"))

    assert result.ok
    assert result.organization_id == "ORG-BILIK"


def test_azerbaijani_dotted_and_dotless_i_are_not_interchangeable(conn):
    email = make_email(
        "tedbir@abseron-enerji.example.test", "demo-thread-org-005", "wrong-turkic-i")
    email_id = stored_email(conn, email)
    candidate = select_candidate(conn, email)

    result = validate_final_match(
        conn, email_id, candidate, analysis("Abşeron Yaşil Enerji Assosiasiyası"))

    assert not result.ok
    assert result.reason == "ORGANIZATION_NOT_MATCHED"
    assert db.get_email(conn, email_id)["matched_organization_id"] is None


def test_contradictory_organization_name_routes_to_review_without_changes(conn, monkeypatch):
    prior = stored_email(conn, make_email(
        "info@xezer-reqemsal.example.test", "demo-thread-org-001", "prior"))
    db.assign_email_match(conn, prior, "ORG-001", EXACT_INVITED_CONTACT)
    db.create_response_version(
        conn, organization_id="ORG-001", status="CONFIRMED", source="ai",
        response_type="INITIAL_REPLY", source_email_id=prior,
    )
    current_before = db.get_current_response(conn, "ORG-001")
    email = make_email("info@xezer-reqemsal.example.test", "demo-thread-org-001", "conflict")
    email_id = stored_email(conn, email)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("a failed candidate must not be assigned")

    monkeypatch.setattr(db, "assign_email_match", forbidden)
    result = validate_final_match(
        conn, email_id, select_candidate(conn, email), analysis("Different Organization"))

    assert not result.ok
    assert result.reason == "ORGANIZATION_NOT_MATCHED"
    assert db.get_email(conn, email_id)["matched_organization_id"] is None
    assert db.get_email(conn, email_id)["processing_state"] == "NEEDS_REVIEW"
    assert [log["step"] for log in db.get_processing_logs(conn, email_id)][-3:] == [
        "MATCH", "REVIEW", "STATE_CHANGE",
    ]
    assert [log["result"] for log in db.get_processing_logs(conn, email_id)][-3:] == [
        "ORGANIZATION_NOT_MATCHED", "ORGANIZATION_NOT_MATCHED", "NEEDS_REVIEW",
    ]
    assert db.get_current_response(conn, "ORG-001") == current_before


def test_exact_contact_in_another_organizations_thread_is_rejected(conn):
    email = make_email(
        "info@xezer-reqemsal.example.test", "demo-thread-org-006", "cross-thread")
    email_id = stored_email(conn, email)
    candidate = select_candidate(conn, email)

    result = validate_final_match(conn, email_id, candidate, analysis("Xəzər Rəqəmsal Həllər MMC"))

    assert candidate == OrganizationCandidate("ORG-001", EXACT_INVITED_CONTACT)
    assert not result.ok
    assert result.reason == "INVITATION_NOT_ESTABLISHED"
    assert db.get_email(conn, email_id)["matched_organization_id"] is None
    assert db.get_email(conn, email_id)["processing_state"] == "NEEDS_REVIEW"


def test_unrelated_exact_contact_without_own_invitation_thread_is_rejected(conn):
    email = make_email("info@xezer-reqemsal.example.test", None, "unrelated")
    email_id = stored_email(conn, email)

    result = validate_final_match(
        conn, email_id, select_candidate(conn, email), analysis(None, "UNRELATED"))

    assert not result.ok
    assert result.reason == "INVITATION_NOT_ESTABLISHED"
    assert db.get_email(conn, email_id)["matched_organization_id"] is None


def test_no_candidate_is_logged_and_routed_to_review(conn):
    email = make_email("unknown@unknown.example.test", None, "no-candidate")
    email_id = stored_email(conn, email)

    result = validate_final_match(conn, email_id, None, analysis(None))

    assert not result.ok
    assert result.reason == "ORGANIZATION_NOT_MATCHED"
    assert db.get_email(conn, email_id)["processing_state"] == "NEEDS_REVIEW"
    assert [log["result"] for log in db.get_processing_logs(conn, email_id)][-3:] == [
        "ORGANIZATION_NOT_MATCHED", "ORGANIZATION_NOT_MATCHED", "NEEDS_REVIEW",
    ]
