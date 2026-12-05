"""Phase 9 offline Gmail adapter and integration regressions."""
import base64
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from googleapiclient.errors import HttpError
import httplib2

from app import db
from app.config import Settings
from app.gmail import (GMAIL_SCOPE, GmailError, adapt_message, fetch_batch,
                       load_credentials, validate_config, execute)
from app.process_gmail import process_batch
from tests.test_analyzer import FakeClient, fake_response, EXPECTED

SETTINGS = Settings(gmail_token_file="credentials/token.json", gmail_mailbox="event@example.test",
                    gmail_label_id="Label_123", openai_api_key="fake", openai_model="fake")


def part(text, mime="text/plain", **changes):
    return {"mimeType": mime, "body": {"data": base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")},
            **changes}


def message(mid="m1", thread="t1", ms="1796115600000", body="We confirm.", **changes):
    payload = part(body)
    payload["headers"] = [{"name":"From","value":"Event Contact <info@xezer-reqemsal.example.test>"},
                          {"name":"Subject","value":"=?UTF-8?B?VMOZ?="},
                          {"name":"Message-ID","value":"<mail@example.test>"}]
    return {"id":mid,"threadId":thread,"internalDate":ms,"labelIds":["Label_123","INBOX"],
            "payload":payload, **changes}


def adapt(msg):
    return adapt_message(msg, expected_id=msg["id"], expected_thread=msg["threadId"], label="Label_123")


class Request:
    def __init__(self, result):
        self.result = result

    def execute(self, num_retries=0):
        assert num_retries == 2
        if isinstance(self.result, Exception):
            raise self.result
        return deepcopy(self.result)


class Gmail:
    def __init__(self, pages, messages, mailbox="event@example.test"):
        self.pages = pages
        self.data = messages
        self.mailbox = mailbox
        self.calls = []

    def users(self):
        return self

    def messages(self):
        return self

    def getProfile(self, **kwargs):
        self.calls.append(("profile", kwargs))
        return Request({"emailAddress":self.mailbox})

    def list(self, **kwargs):
        self.calls.append(("list", kwargs))
        return Request(self.pages[kwargs.get("pageToken")])

    def get(self, **kwargs):
        self.calls.append(("get", kwargs))
        return Request(self.data[kwargs["id"]])


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket
    def blocked(*args, **kwargs):
        raise AssertionError("Network forbidden in offline tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def test_adapter_metadata_and_unicode():
    email = adapt(message(body="Salam, iştirak edirik. Участвуем."))
    assert email.source == "gmail"
    assert email.provider_message_id == "m1" and email.thread_id == "t1"
    assert email.sender_email == "info@xezer-reqemsal.example.test"
    assert email.rfc_message_id == "<mail@example.test>"
    assert email.received_at.endswith("+00:00")
    assert email.body == "Salam, iştirak edirik. Участвуем."


def test_multipart_plain_preferred_attachments_excluded():
    msg = message()
    h = msg["payload"]["headers"]
    msg["payload"] = {"mimeType":"multipart/mixed","headers":h,"parts":[
        {"mimeType":"multipart/alternative","parts":[part("<p>HTML duplicate</p>", "text/html"),part("Plain reply")]},
        part("SECRET ATTACHMENT", filename="note.txt"),
        {"mimeType":"text/plain","body":{"attachmentId":"never-fetch"}},
        part("FORWARDED PRIVATE", "message/rfc822")
    ]}
    assert adapt(msg).body == "Plain reply"


def test_html_only_no_scripts_or_links_loaded():
    msg = message()
    h = msg["payload"]["headers"]
    msg["payload"] = part('<p>Yes &amp; confirmed</p><script>hidden</script><img src="https://example.test/x">', "text/html", headers=h)
    assert adapt(msg).body == "Yes & confirmed"


@pytest.mark.parametrize("field,value",[("internalDate","bad"),("payload",None),("labelIds",[]),("labelIds","INBOX")])
def test_bad_metadata_rejected(field,value):
    msg = message()
    msg[field] = value
    with pytest.raises(GmailError):
        adapt(msg)


def test_multiple_from_headers_fail_closed():
    msg = message()
    msg["payload"]["headers"].append({"name":"From","value":"other@example.test"})
    with pytest.raises(GmailError):
        adapt(msg)


def test_invalid_base64_rejected():
    msg = message()
    msg["payload"]["body"]["data"] = "!!"
    with pytest.raises(GmailError):
        adapt(msg)


def test_pagination_order_dedup_and_filter():
    a,b,c = message("a","ta","1796115601000"),message("b","tb","1796115600000"),message("c","tc", labelIds=["Label_123","SENT"])
    pages = {None:{"messages":[{"id":"a","threadId":"ta"}],"nextPageToken":"page2"},
             "page2":{"messages":[{"id":"b","threadId":"tb"},{"id":"a","threadId":"ta"},{"id":"c","threadId":"tc"}]}}
    service = Gmail(pages, {"a":a,"b":b,"c":c})
    emails = fetch_batch(service, SETTINGS, query="after:2026/12/01", limit=5)
    assert [e.provider_message_id for e in emails] == ["b","a"]
    assert [name for name,_ in service.calls] == ["profile","list","list","get","get","get"]
    for name, kwargs in service.calls:
        if name == "list":
            assert kwargs["labelIds"] == ["Label_123"] and kwargs["includeSpamTrash"] is False
            assert kwargs["q"] == "after:2026/12/01"
        if name == "get":
            assert kwargs["format"] == "full"


def test_wrong_mailbox_no_message_fetch():
    service = Gmail({}, {}, mailbox="other@example.test")
    with pytest.raises(GmailError, match="MAILBOX_MISMATCH"):
        fetch_batch(service, SETTINGS, query="after:2026/12/01")
    assert len(service.calls) == 1


def test_limit_aborts_before_fetch():
    service = Gmail({None:{"messages":[{"id":"a","threadId":"t"},{"id":"b","threadId":"t"}]}}, {})
    with pytest.raises(GmailError, match="BATCH_LIMIT"):
        fetch_batch(service, SETTINGS, query="after:2026/12/01", limit=1)
    assert [name for name,_ in service.calls] == ["profile","list"]


def test_pagination_cycle():
    service = Gmail({None:{"nextPageToken":"x"},"x":{"nextPageToken":"x"}}, {})
    with pytest.raises(GmailError, match="PAGINATION_INVALID"):
        fetch_batch(service, SETTINGS, query="after:2026/12/01")


@pytest.mark.parametrize("status,code",[(401,"ACCESS_DENIED"),(403,"ACCESS_DENIED"),(429,"RATE_LIMITED"),(404,"RESOURCE_NOT_FOUND"),(500,"API_ERROR")])
def test_api_errors_redacted(status,code):
    err = HttpError(httplib2.Response({"status":str(status)}), b'{"error":{"message":"PRIVATE TOKEN"}}')
    with pytest.raises(GmailError, match=code) as exc:
        execute(Request(err))
    assert "PRIVATE" not in str(exc.value)


def test_missing_or_broad_config():
    with pytest.raises(GmailError):
        validate_config(Settings())
    with pytest.raises(GmailError, match="EVENT_LABEL"):
        validate_config(Settings(gmail_token_file="token.json",gmail_mailbox="event@example.test",gmail_label_id="INBOX"))


def test_auth_rejects_broad_scope_without_refresh(tmp_path):
    p = tmp_path / "token.json"
    p.write_text('{"scopes":["https://mail.google.com/"]}')
    with pytest.raises(GmailError, match="SCOPE_INVALID"):
        load_credentials(p)


def test_auth_uses_exact_readonly_grant(tmp_path,monkeypatch):
    import json
    from app import gmail
    p = tmp_path / "token.json"
    p.write_text(json.dumps({"scopes":[GMAIL_SCOPE],"client_id":"fake","client_secret":"fake","refresh_token":"fake"}))
    cred = Mock(granted_scopes=[GMAIL_SCOPE])
    factory = Mock(return_value=cred)
    monkeypatch.setattr(gmail.Credentials,"from_authorized_user_info",factory)
    assert load_credentials(p) is cred
    assert factory.call_args.kwargs["scopes"] == [GMAIL_SCOPE]
    cred.refresh.assert_called_once()
    cred.granted_scopes = ["https://mail.google.com/"]
    with pytest.raises(GmailError, match="SCOPE_INVALID"):
        load_credentials(p)


def test_end_to_end_gmail_duplicate_and_content_duplicate(api_db):
    from app.agent import load_demo_emails
    demo = load_demo_emails()[0]
    msg = message(body=demo.body)
    msg["payload"]["headers"][0]["value"] = demo.sender_email
    msg["payload"]["headers"][1]["value"] = demo.subject
    first = adapt(msg)
    duplicate = adapt({**msg,"id":"m2"})
    conn = db.connect(api_db)
    try:
        client = FakeClient(fake_response(EXPECTED["demo-001"]["expected_ai_output"]))
        results = process_batch(conn,[first,duplicate],settings=SETTINGS,client=client)
        assert [x.final_state for x in results] == ["APPLIED","DUPLICATE_CONTENT"]
        again = process_batch(conn,[first,duplicate],settings=SETTINGS,client=client)
        assert {x.action for x in again} == {"DUPLICATE_MESSAGE_ID"}
        assert len(client.responses.calls) == 1
        assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 1
        assert db.get_email_by_provider_id(conn,"gmail","m1")["thread_id"] == "t1"
    finally:
        conn.close()


def test_cli_requires_explicit_openai_consent(monkeypatch):
    from app.process_gmail import main
    monkeypatch.setattr("sys.argv",["process_gmail","--query","after:2026/12/01","--apply"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


@pytest.mark.parametrize("base_url,style", [
    ("https://generativelanguage.googleapis.com/v1beta/openai/", "chat_completions"),
    ("https://api.groq.com/openai/v1", "responses"),
    ("", "chat_completions"),
])
def test_cli_blocks_unapproved_provider_before_gmail_access(monkeypatch, base_url, style):
    from dataclasses import replace
    from app import process_gmail
    monkeypatch.setattr("sys.argv", ["process_gmail", "--query", "after:2026/12/01",
                                    "--apply", "--allow-openai"])
    monkeypatch.setattr(process_gmail, "load_settings", lambda: replace(
        SETTINGS, openai_base_url=base_url, openai_api_style=style))
    service = Mock(side_effect=AssertionError("Gmail must not be accessed"))
    monkeypatch.setattr(process_gmail, "create_service", service)
    with pytest.raises(SystemExit) as exc:
        process_gmail.main()
    assert exc.value.code == 2
    service.assert_not_called()
