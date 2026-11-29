"""Organization matching (DECISIONS D13, PHASE_5_WORKFLOW_DESIGN.md §4).

This module holds both matching steps of the approved design:

* P5.5 (implemented here): preliminary candidate selection. Chooses at most
  one invited organization *before* AI analysis, using only AI-independent
  facts: the normalized sender address, the sender's domain and the email's
  thread ID (ARCHITECTURE §2a step 1, §3 rules 1-3). Email body, subject,
  display names and AI output are never used. The result is a proposal for
  context building only: candidate selection is read-only, never calls
  ``db.assign_email_match``, never stores a match and never creates
  organizations.
* P5.8 (not yet implemented): final organization and invitation validation
  after analysis; only that step may persist a match.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app import db

from .contracts import IncomingEmail

EXACT_INVITED_CONTACT = "EXACT_INVITED_CONTACT"
ALTERNATIVE_SENDER = "ALTERNATIVE_SENDER"


@dataclass(frozen=True)
class OrganizationCandidate:
    """One preliminary candidate; not a persisted organization match."""

    organization_id: str
    match_method: str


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

    if email.thread_id is None:
        return None
    thread_orgs = [o for o in organizations if o["invitation_thread_id"] == email.thread_id]
    sender_domain = sender.rsplit("@", 1)[1]
    domain_orgs = [o for o in organizations if o["email_domain"] == sender_domain]
    if (len(thread_orgs) == 1 and len(domain_orgs) == 1
            and domain_orgs[0]["organization_id"] == thread_orgs[0]["organization_id"]):
        return OrganizationCandidate(thread_orgs[0]["organization_id"], ALTERNATIVE_SENDER)
    return None
