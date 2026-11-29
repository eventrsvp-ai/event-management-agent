"""Untrusted email fields are shown as plain text, never rendered as Markdown (offline).

Streamlit renders Markdown in st.markdown and in widget labels such as st.expander.
Email subject / sender / thread id come from outside (later from Gmail), so a subject
like ``[x](http://evil.test)`` must not become a clickable link, an image or an icon.
"""

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.ui import api_client
from app.ui.api_client import ApiResult
from app.ui.components.layout import WORD_JOINER, plain_text

ROOT = Path(__file__).resolve().parents[1]
MAIN = str(ROOT / "app" / "main.py")

MALICIOUS_SUBJECT = ("[x](http://evil.test) ![img](http://evil.test/p.png) **bold** "
                     ":material/warning: WWW.evil.test")
MALICIOUS_SENDER = "a`b`[c](http://evil.test)@example.test"
MALICIOUS_THREAD = "t-1](http://evil.test)"
BODY = "Body line with [link](http://evil.test) kept as plain text."

UNESCAPED_LINK = re.compile(r"(?<!\\)\]\(")  # "](" not preceded by a backslash


def _assert_inert(text: str) -> None:
    """No Markdown link/image syntax, no autolink trigger, no shortcode left."""
    assert not UNESCAPED_LINK.search(text), text
    assert "://" not in text, text
    assert not re.search(r"(?i)www", text), text
    assert ":material/" not in text, text
    assert re.search("[^" + WORD_JOINER + "]@", text) is None, text  # every "@" follows a word joiner


def _visible(text: str) -> str:
    """What the reader sees: escapes resolved, word joiners invisible."""
    return re.sub(r"\\(.)", r"\1", text.replace(WORD_JOINER, ""))


@pytest.fixture
def ui_with_malicious_email(monkeypatch):
    email = {"source": "demo", "provider_message_id": "demo-x", "thread_id": MALICIOUS_THREAD,
             "sender_email": MALICIOUS_SENDER, "subject": MALICIOUS_SUBJECT,
             "received_at": "2026-11-28T09:00:00+04:00", "body": BODY}

    def fake_get_json(path, client=None):
        if path.endswith("/health"):
            return ApiResult(ok=True, data={"status": "ok", "openai_configured": False,
                                            "database": {"available": True, "organizations": 0}})
        if path.endswith("/demo/emails"):
            return ApiResult(ok=True, data={"total": 1, "items": [email]})
        return ApiResult(ok=True, data={"total": 0, "items": []})

    monkeypatch.setattr(api_client, "get_json", fake_get_json)


# ---------------------------------------------------------------- plain_text unit tests

@pytest.mark.parametrize("raw", [MALICIOUS_SUBJECT, MALICIOUS_SENDER, MALICIOUS_THREAD,
                                 "**b** _i_ `c` # h $x$ <b> :smile: mailto:x@y.test &copy;"])
def test_plain_text_makes_markdown_inert_but_keeps_visible_text(raw):
    escaped = plain_text(raw)
    _assert_inert(escaped)
    assert _visible(escaped) == raw


def test_plain_text_escapes_links_and_images():
    assert plain_text("[x](u)") == r"\[x\]\(u\)"
    assert plain_text("![i](u)") == r"\!\[i\]\(u\)"


def test_plain_text_escapes_html_entities():
    assert plain_text("&copy; &#169; AT&T") == r"\&copy; \&\#169; AT\&T"
    assert _visible(plain_text("&copy; &#169;")) == "&copy; &#169;"


def test_plain_text_keeps_letters_and_collapses_newlines():
    assert plain_text("Tədbirə dəvət — Приглашение") == "Tədbirə dəvət — Приглашение"
    assert plain_text("line1\nline2\r\n  line3") == "line1 line2 line3"


# ---------------------------------------------------------------- page rendering

def test_demo_email_subject_is_not_rendered_as_markdown(ui_with_malicious_email):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/demo_emails.py").run()
    assert not at.exception
    assert len(at.expander) == 1
    label = at.expander[0].label
    assert label == f"demo\\-x · {plain_text(MALICIOUS_SUBJECT)}"
    _assert_inert(label)


def test_demo_email_metadata_is_not_rendered_as_markdown(ui_with_malicious_email):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/demo_emails.py").run()
    markdown = [m.value for m in at.markdown]
    sender_line = next(m for m in markdown if m.startswith("**Göndərən:**"))
    thread_line = next(m for m in markdown if m.startswith("**Yazışma:**"))
    assert sender_line == f"**Göndərən:** {plain_text(MALICIOUS_SENDER)}"
    assert thread_line == f"**Yazışma:** {plain_text(MALICIOUS_THREAD)}"
    for line in (sender_line, thread_line):
        _assert_inert(line.split("** ", 1)[1])


def test_demo_email_body_is_still_shown_verbatim_as_plain_text(ui_with_malicious_email):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/demo_emails.py").run()
    assert [t.value for t in at.text] == [BODY]
