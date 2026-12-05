"""Phase 9 proposal: bounded, read-only Gmail intake (no attachment downloads)."""
from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import getaddresses
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from collections.abc import Mapping

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.agent.contracts import IncomingEmail, IncomingEmailError

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
MAX_MESSAGES = 500
MAX_BODY_BYTES = 1_000_000
MAX_MIME_DEPTH = 24
EXCLUDED_LABELS = frozenset({"SENT", "DRAFT", "SPAM", "TRASH", "CHAT"})


class GmailError(RuntimeError):
    """Safe code only; no mailbox content, credential path or remote error body."""


def fail(code):
    raise GmailError(code) from None


def validate_config(settings):
    if not all(isinstance(v, str) and v.strip() for v in (
        settings.gmail_token_file, settings.gmail_mailbox, settings.gmail_label_id
    )):
        fail("GMAIL_CONFIGURATION_MISSING")
    # Require a custom event label, not a broad system label such as INBOX.
    if not re.fullmatch(r"Label_[0-9]+", settings.gmail_label_id):
        fail("GMAIL_EVENT_LABEL_REQUIRED")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", settings.gmail_mailbox):
        fail("GMAIL_MAILBOX_INVALID")


def load_credentials(path):
    """Use an externally authorized, protected read-only user grant.

    Refresh rather than trusting a cached access token; do not write tokens
    back to disk. Never use the Sheets service account or default credentials.
    """
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(info, dict):
            fail("GMAIL_CREDENTIAL_INVALID")
        scopes = info.get("scopes")
        if isinstance(scopes, str):
            scopes = scopes.split()
        if not isinstance(scopes, list) or scopes != [GMAIL_SCOPE]:
            fail("GMAIL_SCOPE_INVALID")
        if info.get("type", "authorized_user") != "authorized_user":
            fail("GMAIL_CREDENTIAL_INVALID")
        if info.get("token_uri", "https://oauth2.googleapis.com/token") != "https://oauth2.googleapis.com/token":
            fail("GMAIL_CREDENTIAL_INVALID")
        credentials = Credentials.from_authorized_user_info(info, scopes=[GMAIL_SCOPE])
        credentials.refresh(Request())
        granted = credentials.granted_scopes
        if granted is not None and set(granted) != {GMAIL_SCOPE}:
            fail("GMAIL_SCOPE_INVALID")
        return credentials
    except (OSError, ValueError, TypeError, GoogleAuthError):
        fail("GMAIL_AUTH_FAILED")


def create_service(settings):
    validate_config(settings)
    try:
        return build("gmail", "v1", credentials=load_credentials(settings.gmail_token_file),
                     cache_discovery=False)
    except (GoogleAuthError, HttpError, OSError):
        fail("GMAIL_CONNECTION_FAILED")


def execute(request):
    try:
        result = request.execute(num_retries=2)
    except HttpError as exc:
        status = getattr(exc.resp, "status", None)
        if status in (401, 403):
            fail("GMAIL_ACCESS_DENIED")
        if status == 429:
            fail("GMAIL_RATE_LIMITED")
        if status == 404:
            fail("GMAIL_RESOURCE_NOT_FOUND")
        fail("GMAIL_API_ERROR")
    except (GoogleAuthError, OSError):
        fail("GMAIL_CONNECTION_FAILED")
    if not isinstance(result, dict):
        fail("GMAIL_RESPONSE_INVALID")
    return result


def check_mailbox(service, settings):
    validate_config(settings)
    profile = execute(service.users().getProfile(userId="me", fields="emailAddress"))
    mailbox = profile.get("emailAddress")
    if not isinstance(mailbox, str) or mailbox.casefold() != settings.gmail_mailbox.casefold():
        fail("GMAIL_MAILBOX_MISMATCH")


def list_ids(service, settings, query, limit):
    if type(limit) is not int or not 1 <= limit <= MAX_MESSAGES:
        fail("GMAIL_LIMIT_INVALID")
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        fail("GMAIL_QUERY_REQUIRED")
    ids, seen, tokens = [], set(), set()
    page_token = None
    while True:
        kwargs = dict(userId="me", q=query, labelIds=[settings.gmail_label_id],
                      includeSpamTrash=False, maxResults=min(100, limit + 1),
                      fields="messages(id,threadId),nextPageToken")
        if page_token:
            kwargs["pageToken"] = page_token
        page = execute(service.users().messages().list(**kwargs))
        messages = page.get("messages", [])
        if not isinstance(messages, list):
            fail("GMAIL_RESPONSE_INVALID")
        for item in messages:
            if not isinstance(item, dict):
                fail("GMAIL_RESPONSE_INVALID")
            mid, tid = item.get("id"), item.get("threadId")
            if not all(isinstance(value, str) and value.strip() for value in (mid, tid)):
                fail("GMAIL_RESPONSE_INVALID")
            if mid not in seen:
                seen.add(mid)
                ids.append((mid, tid))
                if len(ids) > limit:
                    fail("GMAIL_BATCH_LIMIT_EXCEEDED")
        page_token = page.get("nextPageToken")
        if not page_token:
            return ids
        if not isinstance(page_token, str) or page_token in tokens or len(tokens) >= MAX_MESSAGES:
            fail("GMAIL_PAGINATION_INVALID")
        tokens.add(page_token)


def headers(part):
    raw = part.get("headers", [])
    if not isinstance(raw, list):
        fail("GMAIL_MESSAGE_INVALID")
    result = {}
    for h in raw:
        if not isinstance(h, dict) or not isinstance(h.get("name"), str) or not isinstance(h.get("value"), str):
            fail("GMAIL_MESSAGE_INVALID")
        result.setdefault(h["name"].lower(), []).append(h["value"])
    return result


def single_header(values, name, *, required=False):
    items = values.get(name, [])
    if len(items) > 1 or (required and len(items) != 1):
        fail("GMAIL_HEADER_INVALID")
    return items[0] if items else None


def decode_subject(value):
    if value is None:
        return None
    try:
        return str(make_header(decode_header(value)))
    except (UnicodeError, LookupError, ValueError):
        fail("GMAIL_HEADER_INVALID")


class TextHTML(HTMLParser):
    BLOCK = {"p", "br", "div", "li", "tr", "td", "h1", "h2", "h3", "blockquote"}
    SKIP = {"script", "style", "head", "template", "noscript", "iframe", "object"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.output = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.hidden.append(tag)
        elif not self.hidden and tag in self.BLOCK:
            self.output.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in self.BLOCK:
            self.output.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.output.append(data)


def decode_part(part, h):
    body = part.get("body", {})
    if not isinstance(body, dict):
        fail("GMAIL_MESSAGE_INVALID")
    # External body/attachment references are never fetched.
    if body.get("attachmentId"):
        return ""
    data = body.get("data")
    if data is None:
        return ""
    if not isinstance(data, str) or len(data) > 4 * MAX_BODY_BYTES // 3 + 8:
        fail("GMAIL_BODY_TOO_LARGE")
    try:
        raw = base64.b64decode(data + "=" * (-len(data) % 4), altchars=b"-_", validate=True)
        if len(raw) > MAX_BODY_BYTES:
            fail("GMAIL_BODY_TOO_LARGE")
        content_type = single_header(h, "content-type") or ""
        match = re.search(r'charset\s*=\s*["\']?([^;"\'\s]+)', content_type, re.I)
        return raw.decode(match.group(1) if match else "utf-8", errors="strict")
    except (ValueError, UnicodeError, LookupError, binascii.Error):
        fail("GMAIL_BODY_INVALID")


def message_text(part, depth=0):
    if not isinstance(part, dict) or depth > MAX_MIME_DEPTH:
        fail("GMAIL_MIME_INVALID")
    h = headers(part)
    disposition = single_header(h, "content-disposition") or ""
    mime = part.get("mimeType", "")
    if not isinstance(mime, str):
        fail("GMAIL_MIME_INVALID")
    if part.get("filename") or disposition.lower().split(";", 1)[0].strip() == "attachment":
        return ""
    if mime.startswith("multipart/"):
        parts = part.get("parts", [])
        if not isinstance(parts, list):
            fail("GMAIL_MIME_INVALID")
        if mime == "multipart/alternative":
            # Prefer the plain alternative; never concatenate HTML duplicates.
            candidates = sorted(parts, key=lambda p: 0 if isinstance(p, dict) and p.get("mimeType") == "text/plain" else 1)
            for child in candidates:
                text = message_text(child, depth + 1)
                if text.strip():
                    return text
            return ""
        if mime in ("multipart/related", "multipart/signed"):
            # Only the root body; related images/signatures are not analyzed.
            return message_text(parts[0], depth + 1) if parts else ""
        return "\n".join(text for child in parts if (text := message_text(child, depth + 1)).strip())
    if mime == "text/plain":
        return decode_part(part, h)
    if mime == "text/html":
        parser = TextHTML()
        parser.feed(decode_part(part, h))
        parser.close()
        return "".join(parser.output).strip()
    return ""


def adapt_message(message, *, expected_id, expected_thread, label):
    if message.get("id") != expected_id or message.get("threadId") != expected_thread:
        fail("GMAIL_MESSAGE_ID_MISMATCH")
    labels = message.get("labelIds")
    if not isinstance(labels, list) or any(not isinstance(x, str) for x in labels):
        fail("GMAIL_MESSAGE_INVALID")
    if label not in labels:
        fail("GMAIL_SELECTION_CHANGED")
    if EXCLUDED_LABELS.intersection(labels):
        return None
    payload = message.get("payload")
    if not isinstance(payload, dict):
        fail("GMAIL_MESSAGE_INVALID")
    h = headers(payload)
    sender = single_header(h, "from", required=True)
    try:
        addresses = getaddresses([sender], strict=True)
        if len(addresses) != 1 or not addresses[0][1]:
            fail("GMAIL_HEADER_INVALID")
        timestamp = message.get("internalDate")
        if not isinstance(timestamp, str) or not re.fullmatch(r"[0-9]{1,15}", timestamp):
            fail("GMAIL_DATE_INVALID")
        received = datetime.fromtimestamp(int(timestamp) / 1000, tz=timezone.utc).isoformat(timespec="milliseconds")
        body = message_text(payload)
        if len(body.encode("utf-8")) > MAX_BODY_BYTES:
            fail("GMAIL_BODY_TOO_LARGE")
        return IncomingEmail(source="gmail", provider_message_id=expected_id,
                             thread_id=expected_thread, sender_email=addresses[0][1],
                             subject=decode_subject(single_header(h, "subject")),
                             rfc_message_id=single_header(h, "message-id"),
                             received_at=received, body=body)
    except (ValueError, OverflowError, OSError, IncomingEmailError):
        fail("GMAIL_MESSAGE_INVALID")


def fetch_batch(service, settings, *, query, limit=100):
    """Fetch and validate the entire bounded selection before any DB mutation."""
    check_mailbox(service, settings)
    emails = []
    for mid, tid in list_ids(service, settings, query, limit):
        message = execute(service.users().messages().get(userId="me", id=mid, format="full",
                          fields="id,threadId,labelIds,internalDate,payload"))
        email = adapt_message(message, expected_id=mid, expected_thread=tid, label=settings.gmail_label_id)
        if email is not None:
            emails.append(email)
    return sorted(emails, key=lambda e: (datetime.fromisoformat(e.received_at), e.provider_message_id))
