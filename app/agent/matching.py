"""Organization matching (DECISIONS D13, PHASE_5_WORKFLOW_DESIGN.md §4).

This module holds both matching steps of the approved design:

* P5.5 (implemented here): preliminary candidate selection. Chooses at most
  one invited organization *before* AI analysis, using only AI-independent
  facts: the normalized sender address, the sender's domain and the email's
  thread ID (ARCHITECTURE §2a step 1, §3 rules 1-3). Email body, subject,
  display names and AI output are never used for candidate selection. Final validation
  additionally rejects conflicting explicit organization IDs in the subject. The result is a proposal for
  context building only: candidate selection is read-only, never calls
  ``db.assign_email_match``, never stores a match and never creates
  organizations.
* P5.8: final organization and invitation validation after analysis; only
  that step may persist a match.
"""
from __future__ import annotations

import sqlite3
import re
from dataclasses import dataclass
from typing import Any
from unicodedata import normalize

from app import db

from .contracts import IncomingEmail
from .states import transition

EXACT_INVITED_CONTACT = "EXACT_INVITED_CONTACT"
ALTERNATIVE_SENDER = "ALTERNATIVE_SENDER"


@dataclass(frozen=True)
class OrganizationCandidate:
    """One preliminary candidate; not a persisted organization match."""

    organization_id: str
    match_method: str


@dataclass(frozen=True)
class FinalMatchResult:
    """Outcome of validating and, when safe, persisting a candidate match."""

    organization_id: str | None
    match_method: str | None
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.reason is None


_AZERBAIJANI_NAME_MARKERS = frozenset("əçğıöşü")


def _has_azerbaijani_name_marker(value: str) -> bool:
    normalized = normalize("NFC", value)
    return "İ" in normalized or any(
        marker in normalized.casefold() for marker in _AZERBAIJANI_NAME_MARKERS)


def _organization_names_match(left: str, right: str) -> bool:
    """Compare names with Azerbaijani casing when their script indicates it."""
    turkic_name = any(_has_azerbaijani_name_marker(value) for value in (left, right))
    if turkic_name:
        turkic_i = str.maketrans({"I": "ı", "İ": "i"})
        left = normalize("NFC", left).translate(turkic_i)
        right = normalize("NFC", right).translate(turkic_i)
    return db.normalize_name(left) == db.normalize_name(right)


def select_candidate(conn: sqlite3.Connection,
                     email: IncomingEmail) -> OrganizationCandidate | None:
    """Return the single reliable candidate for ``email``, or ``None``.

    Rule 1 (preferred): the normalized sender equals an organization's
    ``invited_contact_email`` -> ``EXACT_INVITED_CONTACT``.

    Rule 2: the email's ``thread_id`` equals an organization's
    ``invitation_thread_id`` AND the sender's domain belongs to exactly one
    invited organization, which is that same organization ->
    ``ALTERNATIVE_SENDER``. A domain match alone is never sufficient.
    """
    if not isinstance(email, IncomingEmail):
        raise TypeError("email must be an IncomingEmail")

    organizations = db.list_organizations(conn)
    sender = db.normalize_email(email.sender_email)

    for org in organizations:
        if org["invited_contact_email"] == sender:
            return OrganizationCandidate(org["organization_id"], EXACT_INVITED_CONTACT)

    if email.thread_id is None or email.thread_id.startswith('local-missing-thread:'):
        return None
    thread_orgs = [o for o in organizations if o["invitation_thread_id"] == email.thread_id]
    sender_domain = sender.rsplit("@", 1)[1]
    domain_orgs = [o for o in organizations if o["email_domain"] == sender_domain]
    if (len(thread_orgs) == 1 and len(domain_orgs) == 1
            and domain_orgs[0]["organization_id"] == thread_orgs[0]["organization_id"]):
        return OrganizationCandidate(thread_orgs[0]["organization_id"], ALTERNATIVE_SENDER)
    return None


def validate_final_match(conn: sqlite3.Connection, email_id: int,
                         candidate: OrganizationCandidate | None,
                         analysis: dict[str, Any]) -> FinalMatchResult:
    """Validate identity and invitation association before recording a match.

    The caller must pass the backend-validated analysis from P5.7. A failed
    validation is logged and routed to review without assigning an organization.
    """
    if candidate is not None and not isinstance(candidate, OrganizationCandidate):
        raise TypeError("candidate must be an OrganizationCandidate or None")
    if not isinstance(analysis, dict):
        raise TypeError("analysis must be a validated analysis object")
    organization = analysis.get("organization")
    response_type = analysis.get("response_type")
    if not isinstance(organization, dict) or not isinstance(response_type, str):
        raise ValueError("analysis is missing validated organization or response type")
    organization_name = organization.get("name")
    if organization_name is not None and not isinstance(organization_name, str):
        raise ValueError("analysis organization name must be text or null")

    with db.transaction(conn):
        email = db.get_email(conn, email_id)
        if email is None:
            raise ValueError(f"email {email_id} does not exist")
        if email["processing_state"] != "ANALYZED":
            raise ValueError("final matching requires an ANALYZED email")
        if email["matched_organization_id"] is not None:
            raise ValueError("email already has an organization match")

        reason = None
        organization_row = None
        if candidate is None:
            reason = "ORGANIZATION_NOT_MATCHED"
        else:
            if candidate.match_method not in (EXACT_INVITED_CONTACT, ALTERNATIVE_SENDER):
                raise ValueError("candidate has an unsupported match method")
            organization_row = db.get_organization(conn, candidate.organization_id)
            if organization_row is None:
                reason = "ORGANIZATION_NOT_MATCHED"
            elif (organization_name is not None
                  and not _organization_names_match(
                      organization_name, organization_row["organization_name"])):
                reason = "ORGANIZATION_NOT_MATCHED"

        if reason is None and email.get("subject"):
            # A subject can be spoofed; only use explicit invitation IDs as a conflict signal.
            subject = email["subject"]
            mentions = [o["organization_id"] for o in db.list_organizations(conn)
                        if re.search(r"(?<![\w-])" + re.escape(o["organization_id"]) + r"(?![\w-])", subject, re.IGNORECASE)]
            if mentions and (len(mentions) != 1 or mentions[0] != candidate.organization_id):
                reason = "INVITATION_NOT_ESTABLISHED"

        if reason is None:
            if candidate is None or organization_row is None:
                raise RuntimeError("validated candidate is unexpectedly missing")
            thread_owner = next(
                (org for org in db.list_organizations(conn)
                 if email["thread_id"] is not None
                 and not email["thread_id"].startswith('local-missing-thread:')
                 and org["invitation_thread_id"] == email["thread_id"]),
                None,
            )
            if (thread_owner is not None
                    and thread_owner["organization_id"] != candidate.organization_id):
                reason = "INVITATION_NOT_ESTABLISHED"
            elif (email["thread_id"] is not None
                  and not email["thread_id"].startswith('local-missing-thread:')
                  and email["thread_id"] == organization_row["invitation_thread_id"]):
                pass
            elif (email["sender_email_normalized"] == organization_row["invited_contact_email"]
                  and response_type != "UNRELATED"):
                pass
            else:
                reason = "INVITATION_NOT_ESTABLISHED"

        if reason is not None:
            db.add_processing_log(conn, email_id, "MATCH", reason)
            db.add_processing_log(conn, email_id, "REVIEW", reason)
            transition(conn, email_id, "NEEDS_REVIEW")
            return FinalMatchResult(None, None, reason)

        if candidate is None or organization_row is None:
            raise RuntimeError("validated candidate is unexpectedly missing")
        db.assign_email_match(
            conn, email_id, candidate.organization_id, candidate.match_method)
        return FinalMatchResult(candidate.organization_id, candidate.match_method)
