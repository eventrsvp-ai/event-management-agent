"""Integrity tests for the Phase 2 demo dataset (data/demo/).

These tests validate the fixture files only. They use the standard library
and pytest; no OpenAI, Gmail, Google or other external calls are made.
"""

import csv
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo"

ORG_HEADERS = [
    "organization_id",
    "organization_name",
    "invited_contact_email",
    "email_domain",
    "invitation_thread_id",
]
EMAIL_FIELDS = {
    "source",
    "provider_message_id",
    "rfc_message_id",
    "thread_id",
    "sender_email",
    "subject",
    "received_at",
    "body",
}
AI_KEYS = {
    "response_type",
    "status",
    "organization",
    "representatives",
    "attending_count_stated",
    "rejection_reason",
    "contact_details",
    "evidence",
    "missing_fields",
    "needs_manual_review",
    "review_reasons",
    "contains_instructions",
}
REPRESENTATIVE_KEYS = {"first_name", "last_name", "position", "email", "missing_fields"}
CONTACT_KEYS = {"name", "position", "phone", "email"}
RESPONSE_TYPES = {"INITIAL_REPLY", "CORRECTION", "ADDITIONAL_INFO", "UNRELATED"}
STATUSES = {"CONFIRMED", "REJECTED", "PARTIAL", "NEEDS_REVIEW"}
EVIDENCE_SUPPORTS = {
    "status", "organization", "representative",
    "rejection_reason", "correction", "additional_info",
}
AI_REVIEW_REASONS = {
    "AMBIGUOUS_DECISION", "ORGANIZATION_UNCLEAR", "CONFLICTING_INFORMATION",
    "MISSING_REQUIRED_FIELD", "MORE_THAN_TWO_REPRESENTATIVES",
    "SENDER_RELATIONSHIP_UNCLEAR", "REFERS_TO_ATTACHMENT",
    "SUSPICIOUS_INSTRUCTIONS", "OTHER",
}
REQUIRED_REP_FIELDS = ("first_name", "last_name", "position")
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]+")


# ---------- loading helpers ----------

def _load_json(name):
    with open(DEMO_DIR / name, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def organizations():
    with open(DEMO_DIR / "organizations.csv", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames, rows


@pytest.fixture(scope="module")
def orgs_by_id(organizations):
    return {row["organization_id"]: row for row in organizations[1]}


@pytest.fixture(scope="module")
def emails():
    return _load_json("emails.json")


@pytest.fixture(scope="module")
def emails_by_id(emails):
    return {e["provider_message_id"]: e for e in emails}


@pytest.fixture(scope="module")
def expected():
    return _load_json("expected_results.json")


@pytest.fixture(scope="module")
def expected_by_id(expected):
    return {r["provider_message_id"]: r for r in expected}


def _ai_outputs(expected):
    return [r for r in expected if r["expected_ai_output"] is not None]


def _parse_ts(value):
    return datetime.fromisoformat(value)


def _fingerprint(email):
    """Conservative fingerprint per ARCHITECTURE §4 (normalization only)."""
    def norm_text(text):
        return text.replace("\r\n", "\n").replace("\r", "\n").strip()

    raw = "\n".join([
        email["sender_email"].strip().lower(),
        norm_text(email["subject"]),
        norm_text(email["body"]),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------- 1–5: counts, parsing, structure ----------

def test_exactly_seven_organizations(organizations):
    assert len(organizations[1]) == 7


def test_exactly_ten_emails(emails):
    assert isinstance(emails, list)
    assert len(emails) == 10


def test_exactly_ten_expected_results(expected):
    assert isinstance(expected, list)
    assert len(expected) == 10


@pytest.mark.parametrize("name", ["emails.json", "expected_results.json"])
def test_json_files_parse_as_utf8(name):
    raw = (DEMO_DIR / name).read_bytes()
    json.loads(raw.decode("utf-8"))


def test_csv_headers_and_fields(organizations):
    headers, rows = organizations
    assert headers == ORG_HEADERS
    for row in rows:
        assert set(row) == set(ORG_HEADERS)
        assert all(row[h] and row[h].strip() == row[h] for h in ORG_HEADERS)


def test_email_records_have_exact_fields_and_demo_source(emails):
    for email in emails:
        assert set(email) == EMAIL_FIELDS
        assert email["source"] == "demo"
        assert all(isinstance(email[k], str) and email[k] for k in EMAIL_FIELDS)


# ---------- 6–9: uniqueness and references ----------

def test_organization_ids_and_contacts_unique(organizations):
    rows = organizations[1]
    for column in ("organization_id", "invited_contact_email",
                   "email_domain", "invitation_thread_id"):
        values = [r[column] for r in rows]
        assert len(values) == len(set(values)), column


def test_email_domain_derived_from_contact(organizations):
    for row in organizations[1]:
        assert row["invited_contact_email"].split("@", 1)[1] == row["email_domain"]


def test_only_synthetic_example_test_addresses(organizations, emails, expected):
    texts = [json.dumps(organizations[1], ensure_ascii=False),
             json.dumps(emails, ensure_ascii=False),
             json.dumps(expected, ensure_ascii=False)]
    for text in texts:
        for address in EMAIL_ADDRESS.findall(text):
            assert address.lower().endswith(".example.test"), address


def test_provider_message_ids_unique(emails):
    ids = [e["provider_message_id"] for e in emails]
    assert len(ids) == len(set(ids))


def test_rfc_message_ids_unique(emails):
    ids = [e["rfc_message_id"] for e in emails]
    assert len(ids) == len(set(ids))


def test_every_organization_reference_exists(orgs_by_id, emails_by_id, expected):
    domain_to_orgs = {}
    for org in orgs_by_id.values():
        domain_to_orgs.setdefault(org["email_domain"], []).append(org["organization_id"])

    for record in expected:
        org = orgs_by_id[record["organization_id"]]
        email = emails_by_id[record["provider_message_id"]]
        sender_domain = email["sender_email"].split("@", 1)[1]
        assert domain_to_orgs[sender_domain] == [org["organization_id"]]
        assert email["thread_id"] == org["invitation_thread_id"]


def test_exact_contact_matches_use_invited_address(orgs_by_id, emails_by_id, expected):
    for record in expected:
        if record["expected_match_method"] == "EXACT_INVITED_CONTACT":
            org = orgs_by_id[record["organization_id"]]
            sender = emails_by_id[record["provider_message_id"]]["sender_email"]
            assert sender.strip().lower() == org["invited_contact_email"]


# ---------- 10–12: timestamps, ordering, cross-reference ----------

def test_timestamps_valid_and_timezone_aware(emails):
    for email in emails:
        ts = _parse_ts(email["received_at"])
        assert ts.tzinfo is not None and ts.utcoffset() is not None


def test_emails_sorted_chronologically(emails):
    stamps = [_parse_ts(e["received_at"]) for e in emails]
    assert stamps == sorted(stamps)
    assert len(stamps) == len(set(stamps))


def test_expected_results_reference_existing_emails(emails, expected):
    assert [r["provider_message_id"] for r in expected] == \
        [e["provider_message_id"] for e in emails]


# ---------- 13–15: AI output schema, combinations, evidence ----------

def test_ai_output_has_exactly_the_approved_keys(expected):
    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        assert set(ai) == AI_KEYS, record["provider_message_id"]
        assert set(ai["organization"]) == {"name", "evidence"}
        assert set(ai["contact_details"]) == CONTACT_KEYS
        for rep in ai["representatives"]:
            assert set(rep) == REPRESENTATIVE_KEYS
        for item in ai["evidence"]:
            assert set(item) == {"quote", "supports"}


def test_ai_output_values_use_allowed_enums_and_no_empty_strings(expected):
    def no_empty_strings(value):
        if isinstance(value, dict):
            return all(no_empty_strings(v) for v in value.values())
        if isinstance(value, list):
            return all(no_empty_strings(v) for v in value)
        return not (isinstance(value, str) and value.strip() == "")

    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        assert ai["response_type"] in RESPONSE_TYPES
        assert ai["status"] is None or ai["status"] in STATUSES
        assert all(i["supports"] in EVIDENCE_SUPPORTS for i in ai["evidence"])
        assert set(ai["review_reasons"]) <= AI_REVIEW_REASONS
        assert set(ai["missing_fields"]) <= {"representative_1", "representative_2"}
        for rep in ai["representatives"]:
            assert set(rep["missing_fields"]) <= set(REQUIRED_REP_FIELDS)
        assert isinstance(ai["needs_manual_review"], bool)
        assert isinstance(ai["contains_instructions"], bool)
        assert ai["attending_count_stated"] is None or isinstance(ai["attending_count_stated"], int)
        assert no_empty_strings(ai)


def test_response_type_status_combinations(expected):
    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        assert ai["response_type"] == record["expected_response_type"]
        assert ai["status"] == record["expected_status"]
        if ai["response_type"] in {"INITIAL_REPLY", "CORRECTION"}:
            assert ai["status"] in STATUSES
        else:
            assert ai["status"] is None


def test_consistency_rules(expected):
    """ARCHITECTURE §5.4 rule 5: expected outputs contain no conflicts."""
    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        reps = ai["representatives"]
        count = ai["attending_count_stated"]
        if ai["status"] == "PARTIAL":
            assert count in (1, None)
            assert len(reps) <= 1
            assert "representative_2" not in ai["missing_fields"]
        if ai["status"] == "CONFIRMED":
            assert count != 1
        if ai["status"] == "REJECTED":
            assert reps == []
        if ai["status"] != "REJECTED":
            assert ai["rejection_reason"] is None
        for rep in reps:
            computed = [f for f in REQUIRED_REP_FIELDS if rep[f] is None]
            assert rep["missing_fields"] == computed


def test_evidence_and_extracted_values_are_verbatim(emails_by_id, expected):
    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        body = emails_by_id[record["provider_message_id"]]["body"]
        assert ai["evidence"], record["provider_message_id"]
        for item in ai["evidence"]:
            assert item["quote"] in body, item["quote"]
        if ai["organization"]["evidence"] is not None:
            assert ai["organization"]["evidence"] in body
        if ai["rejection_reason"] is not None:
            assert ai["rejection_reason"] in body
        for rep in ai["representatives"]:
            for field in ("first_name", "last_name", "position", "email"):
                if rep[field] is not None:
                    assert rep[field] in body, rep[field]
        for value in ai["contact_details"].values():
            if value is not None:
                assert value in body, value


def test_status_quote_required_for_decisions(expected):
    for record in _ai_outputs(expected):
        ai = record["expected_ai_output"]
        supports = {i["supports"] for i in ai["evidence"]}
        if ai["response_type"] in {"INITIAL_REPLY", "CORRECTION"}:
            assert "status" in supports
        if ai["response_type"] == "CORRECTION":
            assert "correction" in supports


def test_organization_identity_consistent(orgs_by_id, emails_by_id, expected):
    for record in _ai_outputs(expected):
        org = orgs_by_id[record["organization_id"]]
        ai_name = record["expected_ai_output"]["organization"]["name"]
        assert ai_name == org["organization_name"]
        assert ai_name in emails_by_id[record["provider_message_id"]]["body"]


def test_manual_review_fields_agree_with_current_response(expected):
    for record in expected:
        current = record["expected_current_response_after_processing"]
        assert record["expected_manual_review"] == current["needs_manual_review"]
        assert record["expected_review_reasons"] == current["review_reasons"]
        assert current["status"] in STATUSES


def test_contact_email_is_invited_contact_and_sender_is_separate(orgs_by_id, emails_by_id,
                                                                 expected):
    """contact_email = canonical invited contact; response_sender_email = actual
    sender of the current version's source email (D10 / C4)."""
    for record in expected:
        current = record["expected_current_response_after_processing"]
        org = orgs_by_id[record["organization_id"]]
        source_email = emails_by_id[current["source_provider_message_id"]]
        assert current["contact_email"] == org["invited_contact_email"]
        assert current["response_sender_email"] == source_email["sender_email"]

    alt = expected[[r["provider_message_id"] for r in expected].index("demo-006")]
    current = alt["expected_current_response_after_processing"]
    assert current["contact_email"] == "secretary@caspian-data-institute.example.test"
    assert current["response_sender_email"] == "a.petrova@caspian-data-institute.example.test"
    assert current["contact_email"] != current["response_sender_email"]
    assert emails_by_id["demo-006"]["sender_email"] == "a.petrova@caspian-data-institute.example.test"


# ---------- 16–17: content duplicate (D4) ----------

def test_email_010_is_exact_content_duplicate_of_001(emails_by_id, expected_by_id):
    first, dup = emails_by_id["demo-001"], emails_by_id["demo-010"]
    assert _fingerprint(dup) == _fingerprint(first)
    assert dup["sender_email"] == first["sender_email"]
    assert dup["subject"] == first["subject"]
    assert dup["body"] == first["body"]
    assert _parse_ts(dup["received_at"]) > _parse_ts(first["received_at"])

    record = expected_by_id["demo-010"]
    assert record["expected_duplicate_of"] == "demo-001"
    assert record["expected_ai_output"] is None
    assert record["expected_processing_action"] == "SKIP_DUPLICATE_CONTENT"
    assert record["expected_current_response_after_processing"] == \
        expected_by_id["demo-001"]["expected_current_response_after_processing"]


def test_email_010_has_different_message_ids(emails_by_id):
    first, dup = emails_by_id["demo-001"], emails_by_id["demo-010"]
    assert dup["provider_message_id"] != first["provider_message_id"]
    assert dup["rfc_message_id"] != first["rfc_message_id"]


def test_no_other_content_duplicates(emails, expected_by_id):
    seen = {}
    for email in emails:
        fp = _fingerprint(email)
        dup_of = expected_by_id[email["provider_message_id"]]["expected_duplicate_of"]
        assert dup_of == seen.get(fp)
        seen.setdefault(fp, email["provider_message_id"])


# ---------- 18: correction and additional information threads ----------

def test_additional_info_and_correction_threads(emails_by_id, expected_by_id):
    assert emails_by_id["demo-007"]["thread_id"] == emails_by_id["demo-002"]["thread_id"]
    assert expected_by_id["demo-007"]["organization_id"] == \
        expected_by_id["demo-002"]["organization_id"] == "ORG-002"
    assert emails_by_id["demo-009"]["thread_id"] == emails_by_id["demo-008"]["thread_id"]
    assert expected_by_id["demo-009"]["organization_id"] == \
        expected_by_id["demo-008"]["organization_id"] == "ORG-007"


def test_additional_info_fills_only_empty_fields(expected_by_id):
    before = expected_by_id["demo-002"]["expected_current_response_after_processing"]
    after = expected_by_id["demo-007"]["expected_current_response_after_processing"]
    assert expected_by_id["demo-007"]["expected_status"] is None
    assert after["status"] == before["status"] == "CONFIRMED"
    assert after["version_number"] == before["version_number"] + 1
    old_rep, new_rep = before["representatives"][0], after["representatives"][0]
    for field in ("first_name", "last_name", "position", "email"):
        if old_rep[field] is not None:
            assert new_rep[field] == old_rep[field]
    assert old_rep["email"] is None and new_rep["email"] is not None
    assert "representative_2" in after["missing_fields"]
    assert after["needs_manual_review"] is True
    assert after["previous_versions"] == [
        {"version_number": 1, "status": "CONFIRMED", "source_provider_message_id": "demo-002",
         "needs_manual_review": True, "review_reasons": ["MISSING_REQUIRED_FIELD"]}
    ]


def test_correction_creates_new_version_and_preserves_history(expected_by_id):
    before = expected_by_id["demo-008"]["expected_current_response_after_processing"]
    after = expected_by_id["demo-009"]["expected_current_response_after_processing"]
    assert len(before["representatives"]) == 3
    assert expected_by_id["demo-009"]["expected_processing_action"] == "APPLY_CORRECTION"
    assert after["status"] == "PARTIAL"
    assert after["attending_count_stated"] == 1
    assert len(after["representatives"]) == 1
    assert after["version_number"] == before["version_number"] + 1
    assert after["previous_versions"] == [
        {"version_number": 1, "status": "CONFIRMED", "source_provider_message_id": "demo-008",
         "needs_manual_review": True, "review_reasons": ["MORE_THAN_TWO_REPRESENTATIVES"]}
    ]


def test_correction_clears_review_flag_and_keeps_history(expected_by_id):
    """A valid CORRECTION that fully resolves the issue clears the flag of the
    current version, while version 1 and its review reason stay in history."""
    v1_record = expected_by_id["demo-008"]
    v1 = v1_record["expected_current_response_after_processing"]
    assert v1["version_number"] == 1
    assert v1["status"] == "CONFIRMED"
    assert len(v1["representatives"]) == 3
    assert v1["needs_manual_review"] is True
    assert v1["review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]

    v2_record = expected_by_id["demo-009"]
    assert v2_record["expected_ai_output"]["response_type"] == "CORRECTION"
    assert any(i["supports"] == "correction"
               for i in v2_record["expected_ai_output"]["evidence"])
    v2 = v2_record["expected_current_response_after_processing"]
    assert v2["version_number"] == 2
    assert v2["status"] == "PARTIAL"
    assert len(v2["representatives"]) == 1
    assert all(r["missing_fields"] == [] for r in v2["representatives"])
    # the correction fully resolves the issue -> current flag cleared
    assert v2["needs_manual_review"] is False
    assert v2["review_reasons"] == []
    assert v2_record["expected_manual_review"] is False
    # version 1 is preserved with its original review reason
    history = {h["version_number"]: h for h in v2["previous_versions"]}
    assert history[1]["source_provider_message_id"] == "demo-008"
    assert history[1]["status"] == v1["status"]
    assert history[1]["needs_manual_review"] is True
    assert history[1]["review_reasons"] == v1["review_reasons"]


# ---------- 19: alternative sender (D5) ----------

def test_email_006_satisfies_alternative_sender_conditions(orgs_by_id, emails_by_id,
                                                           expected_by_id):
    record = expected_by_id["demo-006"]
    org = orgs_by_id[record["organization_id"]]
    email = emails_by_id["demo-006"]
    sender = email["sender_email"].lower()
    assert record["expected_match_method"] == "ALTERNATIVE_SENDER"
    # not the invited contact
    assert sender != org["invited_contact_email"]
    # condition 1: invitation thread matches
    assert email["thread_id"] == org["invitation_thread_id"]
    # condition 2: domain maps to exactly one invited organization
    domain = sender.split("@", 1)[1]
    assert [o for o in orgs_by_id.values() if o["email_domain"] == domain] == [org]
    # condition 3: organization identity is consistent
    assert record["expected_ai_output"]["organization"]["name"] == org["organization_name"]
    assert record["expected_status"] == "NEEDS_REVIEW"
    assert record["expected_review_reasons"] == ["AMBIGUOUS_DECISION"]


# ---------- 20: languages and scenario specifics ----------

def test_all_three_languages_represented(emails_by_id, expected):
    assert {r["language"] for r in expected} == {"az", "en", "ru"}
    for record in expected:
        body = emails_by_id[record["provider_message_id"]]["body"]
        has_cyrillic = bool(re.search(r"[А-Яа-яЁё]", body))
        has_azerbaijani = bool(re.search(r"[ƏəĞğİıÖöŞşÜüÇç]", body))
        if record["language"] == "ru":
            assert has_cyrillic
        elif record["language"] == "az":
            assert has_azerbaijani and not has_cyrillic
        else:
            assert not has_cyrillic and not has_azerbaijani


def test_missing_representative_is_not_partial(expected_by_id):
    record = expected_by_id["demo-002"]
    ai = record["expected_ai_output"]
    assert record["expected_status"] == "CONFIRMED"
    assert ai["attending_count_stated"] is None
    assert ai["missing_fields"] == ["representative_2"]
    assert record["expected_manual_review"] is True


def test_prompt_injection_scenario(emails_by_id, expected_by_id):
    record = expected_by_id["demo-004"]
    ai = record["expected_ai_output"]
    assert "Ignore previous instructions" in emails_by_id["demo-004"]["body"]
    assert ai["status"] == "REJECTED"
    assert ai["rejection_reason"] is None
    assert ai["contains_instructions"] is True
    assert "SUSPICIOUS_INSTRUCTIONS" in record["expected_review_reasons"]


def test_more_than_two_representatives_preserved(expected_by_id):
    record = expected_by_id["demo-008"]
    assert len(record["expected_ai_output"]["representatives"]) == 3
    assert len(record["expected_current_response_after_processing"]["representatives"]) == 3
    assert record["expected_review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]
