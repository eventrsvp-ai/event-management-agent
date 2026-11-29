import json
from dataclasses import asdict

import pytest

from app.agent import IncomingEmail, IncomingEmailError, load_demo_emails
from app.agent.ingest import DEMO_PATH


def rows():
    return json.loads(DEMO_PATH.read_text(encoding="utf-8"))


def test_all_demo_records_unchanged():
    actual = load_demo_emails()
    assert len(actual) == 10
    for item, raw in zip(actual, rows()):
        assert asdict(item) == raw
        assert item.body.encode("utf-8") == raw["body"].encode("utf-8")
        assert item.subject.encode("utf-8") == raw["subject"].encode("utf-8")


@pytest.mark.parametrize(
    "field", ["source", "provider_message_id", "sender_email", "received_at", "body"]
)
def test_missing_required(field):
    row = rows()[0]
    del row[field]
    with pytest.raises(IncomingEmailError):
        IncomingEmail.from_mapping(row)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source", "imap"),
        ("provider_message_id", " "),
        ("sender_email", "not-email"),
        ("sender_email", None),
        ("received_at", "2026-01-01T12:00:00"),
        ("received_at", "bad"),
        ("body", None),
        ("subject", 123),
        ("thread_id", []),
        ("rfc_message_id", False),
    ],
)
def test_invalid(field, value):
    row = rows()[0]
    row[field] = value
    with pytest.raises(IncomingEmailError):
        IncomingEmail.from_mapping(row)


def test_normalization_and_optional_fields():
    item = IncomingEmail.from_mapping(
        dict(
            source="gmail",
            provider_message_id="AbC",
            sender_email=" A@EXAMPLE.TEST ",
            received_at="2026-01-01T12:00:00Z",
            body="  a\r\nb  ",
        )
    )
    assert item.sender_email == "a@example.test"
    assert item.body == "  a\r\nb  "
    assert item.subject is None
    assert item.provider_message_id == "AbC"


def test_empty_body_is_for_precheck():
    row = rows()[0]
    row["body"] = ""
    assert IncomingEmail.from_mapping(row).body == ""


def test_loader_refuses_duplicate_ids(tmp_path):
    p = tmp_path / "emails.json"
    p.write_text(json.dumps([rows()[0]] * 2), encoding="utf-8")
    with pytest.raises(IncomingEmailError, match="duplicate provider"):
        load_demo_emails(p)


def test_loader_refuses_expected_results(tmp_path):
    with pytest.raises(IncomingEmailError):
        load_demo_emails(tmp_path / "expected_results.json")


def test_duplicate_json_keys(tmp_path):
    p = tmp_path / "emails.json"
    p.write_text('[{"source":"demo","source":"gmail"}]', encoding="utf-8")
    with pytest.raises(IncomingEmailError, match="duplicate JSON"):
        load_demo_emails(p)


@pytest.mark.parametrize(
    "message_id",
    [
        " demo-001",
        "demo-001 ",
        "demo-001\n",
        "demo\t001",
        "demo\r001",
        "demo\x00001",
        "demo\x7f001",
        "demo\x85001",
    ],
)
def test_provider_id_rejects_whitespace_and_controls(message_id):
    row = rows()[0]
    row["provider_message_id"] = message_id
    with pytest.raises(IncomingEmailError, match="provider_message_id"):
        IncomingEmail.from_mapping(row)


@pytest.mark.parametrize("thread_id", ["", "   ", "\t"])
def test_blank_thread_id_rejected(thread_id):
    row = rows()[0]
    row["thread_id"] = thread_id
    with pytest.raises(IncomingEmailError, match="thread_id"):
        IncomingEmail.from_mapping(row)


def test_null_thread_id_accepted():
    row = rows()[0]
    row["thread_id"] = None
    assert IncomingEmail.from_mapping(row).thread_id is None


@pytest.mark.parametrize("offset", ["+04:00", "-05:00", "+00:00", "Z"])
def test_timezone_offset_preserved(offset):
    row = rows()[0]
    row["received_at"] = "2026-01-01T12:00:00" + offset
    assert IncomingEmail.from_mapping(row).received_at == row["received_at"]
