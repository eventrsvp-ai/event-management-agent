"""P5.10 orchestration using the Phase 5 matching and context contracts."""
from dataclasses import dataclass
from typing import Any, Callable, Protocol
import sqlite3

from app import db
from app.analyzer import EmailInput, analyze_email
from app.config import load_settings
from .contracts import IncomingEmail, ProcessingResult
from .duplicates import ingest_email
from .states import transition
from .validation import validate_analysis
from .updates import decide_update


class Candidate(Protocol):
    organization_id: str


@dataclass(frozen=True)
class FinalMatch:
    organization_id: str | None
    method: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ProcessingDependencies:
    """Read-only selection/context and transactional final matching.

    The real P5.8 helper assigns a successful match, or writes MATCH/REVIEW
    and transitions to NEEDS_REVIEW on rejection. No second transition is made.
    Injected adapters are used only for isolated tests.
    """
    select_candidate: Callable[[sqlite3.Connection, IncomingEmail], Candidate | None]
    build_context: Callable[[sqlite3.Connection, str], Any]
    final_match: Callable[[sqlite3.Connection, int, IncomingEmail, Candidate | None, dict], FinalMatch]


class IntegrationNotReadyError(RuntimeError):
    """Required team-owned adapter interfaces are not yet available."""


def create_dependencies() -> ProcessingDependencies:
    # P5.5/P5.8 are implemented by matching.py; use their real contracts.
    try:
        from .matching import select_candidate, validate_final_match
        from .context import build_current_response_context
    except ImportError as exc:
        raise IntegrationNotReadyError(
            "#12/#15 matching modulları və #13 context builder tələb olunur."
        ) from exc

    def final_match(conn, email_id, email, candidate, analysis):
        result = validate_final_match(conn, email_id, candidate, analysis)
        return FinalMatch(result.organization_id, result.match_method, result.reason)

    return ProcessingDependencies(select_candidate, build_current_response_context, final_match)


REVIEW_ERRORS = frozenset({"EMPTY_INPUT", "INPUT_TOO_LONG", "CONTEXT_TOO_LARGE",
                           "REFUSED", "INCOMPLETE", "INVALID_OUTPUT"})
OPERATIONAL_ERRORS = frozenset({"CONFIGURATION_MISSING", "AUTHENTICATION_FAILED",
                                "RATE_LIMITED", "TIMEOUT", "CONNECTION_ERROR",
                                "BAD_REQUEST", "API_ERROR"})


def _result(conn, eid, action, reasons=(), error_code=None):
    row = db.get_email(conn, eid)
    return ProcessingResult(eid, row["processing_state"], row["matched_organization_id"],
                            action, tuple(dict.fromkeys(reasons)), row["match_method"], error_code)


def _review(conn, eid, step, reasons, *, error_code=None, ai_output=None):
    for index, reason in enumerate(dict.fromkeys(reasons)):
        db.add_processing_log(conn, eid, step, reason,
                              ai_output=ai_output if index == 0 else None)
    transition(conn, eid, "NEEDS_REVIEW")
    return _result(conn, eid, "needs_review", reasons, error_code)


def _fail(conn, eid, code, detail=""):
    db.add_processing_log(conn, eid, "ANALYZE", "FAILED", error=db.redact_text(f"{code}: {detail}"))
    transition(conn, eid, "FAILED")
    return _result(conn, eid, "failed", error_code=code)


def ordering_watermark(conn, organization_id: str) -> str | None:
    """Provider ``received_at`` of the latest AI version's source email (Phase 7, P7-3).

    A manual version does not move the watermark: new emails are still ordered by
    the provider time of the last email the AI applied, never by processing order.
    Without any AI version the result is None, which keeps the conservative
    OUT_OF_ORDER_CONFLICT policy; no provider time is invented.
    """
    for version in reversed(db.get_response_history(conn, organization_id)):
        if version["source"] == "ai" and version["source_email_id"] is not None:
            return db.get_email(conn, version["source_email_id"])["received_at"]
    return None


def _version_token(conn, candidate):
    current = db.get_current_response(conn, candidate.organization_id) if candidate else None
    return current["version_id"] if current else None


def _safe_output(value, secret):
    """Redact configured secret even if it does not resemble an API key."""
    if isinstance(value, dict):
        return {_safe_output(k, secret): _safe_output(v, secret) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe_output(v, secret) for v in value]
    if isinstance(value, str) and secret:
        return value.replace(secret, db.REDACTED)
    return value


def run_received(conn, email_id: int, email: IncomingEmail, *, dependencies: ProcessingDependencies,
                 settings=None, client=None, analyzer=None):
    if conn.in_transaction:
        raise RuntimeError("processing must not start in a write transaction")
    row = db.get_email(conn, email_id)
    if row is None or row["processing_state"] != "RECEIVED":
        raise ValueError("email must be RECEIVED")
    if (row["source"], row["provider_message_id"]) != (email.source, email.provider_message_id):
        raise ValueError("email does not match stored record")
    try:
        settings = settings if settings is not None else load_settings()
        with db.transaction(conn):
            if not email.body.strip():
                return _review(conn, email_id, "PRE_CHECK", ("VALIDATION_FAILED",), error_code="EMPTY_INPUT")
            db.add_processing_log(conn, email_id, "PRE_CHECK", "OK")
        candidate = dependencies.select_candidate(conn, email)
        previous_token = _version_token(conn, candidate)
        context = dependencies.build_context(conn, candidate.organization_id) if candidate else None
        if conn.in_transaction:
            raise RuntimeError("read-only adapter left a transaction open")
        email_input = EmailInput(email.subject, email.body, context)
        result = (analyzer(email_input, settings=settings) if analyzer is not None
                  else analyze_email(email_input, settings=settings, client=client))
        if conn.in_transaction:
            raise RuntimeError("analyzer left a transaction open")
        with db.transaction(conn):
            if db.get_email(conn, email_id)["processing_state"] != "RECEIVED":
                return _result(conn, email_id, "already_processed")
            if not result.ok:
                code = result.error_code
                if code in REVIEW_ERRORS:
                    db.add_processing_log(conn, email_id, "ANALYZE", "FAILED", error=code)
                    return _review(conn, email_id, "VALIDATE", ("VALIDATION_FAILED",), error_code=code)
                code = code if code in OPERATIONAL_ERRORS else "API_ERROR"
                detail = _safe_output(result.error_detail or "", settings.openai_api_key)
                return _fail(conn, email_id, code, detail)
            db.add_processing_log(conn, email_id, "ANALYZE", "OK")
            transition(conn, email_id, "ANALYZED")
            # Keep the redacted proposal with the actual validation outcome.
            # VALIDATE / OK must never precede a failed validation.
            safe = _safe_output(result.output, settings.openai_api_key)
            safe = safe if isinstance(safe, dict) else None
            validation = validate_analysis(result.output, email.body)
            if not validation.ok:
                return _review(conn, email_id, "VALIDATE", validation.reasons,
                               error_code="VALIDATION_FAILED", ai_output=safe)
            db.add_processing_log(conn, email_id, "VALIDATE", "OK", ai_output=safe)
            p = validation.analysis
            # No final writes if the response changed while the analyzer was running.
            if _version_token(conn, candidate) != previous_token:
                return _review(conn, email_id, "APPLY_UPDATE", ("OUT_OF_ORDER_CONFLICT",))
            match = dependencies.final_match(conn, email_id, email, candidate, p)
            stored = db.get_email(conn, email_id)
            if match.organization_id is None:
                if stored["matched_organization_id"] is not None:
                    raise RuntimeError("final matching persisted a rejected candidate")
                reason = match.reason if match.reason in db.MATCH_FAILURE_RESULTS else "ORGANIZATION_NOT_MATCHED"
                security = tuple(r for r in validation.reasons if r == "SUSPICIOUS_INSTRUCTIONS")
                reasons = (reason, *security)
                if stored["processing_state"] == "NEEDS_REVIEW":
                    # P5.8 already logs MATCH and REVIEW, then changes state.
                    # Keep the independent security reason without repeating either
                    # the matching reason or the terminal state transition.
                    for item in security:
                        db.add_processing_log(conn, email_id, "REVIEW", item)
                    return _result(conn, email_id, "needs_review", reasons)
                if stored["processing_state"] != "ANALYZED":
                    raise RuntimeError("unexpected state after failed final matching")
                # Isolated test adapters may return a rejection without writes.
                db.add_processing_log(conn, email_id, "MATCH", reason)
                return _review(conn, email_id, "REVIEW", reasons)
            org = match.organization_id
            if (candidate is None or org != candidate.organization_id
                    or match.method not in ("EXACT_INVITED_CONTACT", "ALTERNATIVE_SENDER")
                    or stored["matched_organization_id"] != org or stored["match_method"] != match.method
                    or stored["processing_state"] != "ANALYZED"):
                raise RuntimeError("final matching violated the adapter contract")
            current = db.get_current_response(conn, org)
            previous_stamp = None
            if current is not None:
                previous_stamp = ordering_watermark(conn, org)
            decision = decide_update(p, current, received_at=email.received_at, current_received_at=previous_stamp)
            if decision.action == "needs_review":
                return _review(conn, email_id, "APPLY_UPDATE", decision.reasons)
            if decision.action == "create_version":
                db.create_response_version(conn, organization_id=org, source="ai", source_email_id=email_id,
                                           response_type=p["response_type"], **decision.payload)
                db.add_processing_log(conn, email_id, "APPLY_UPDATE", "VERSION_CREATED")
                transition(conn, email_id, "APPLIED")
            elif decision.action in ("no_change", "superseded"):
                db.add_processing_log(conn, email_id, "APPLY_UPDATE", "SUPERSEDED" if decision.action == "superseded" else "NO_CHANGE")
                transition(conn, email_id, "NO_CHANGE")
            else:
                raise RuntimeError("unexpected update decision")
            # Public processing actions distinguish successful business outcomes.
            # Internal update-engine decisions and persisted log codes stay unchanged.
            action = decision.action
            if action == "create_version":
                action = {
                    "ADDITIONAL_INFO": "FILL_EMPTY_FIELDS",
                    "CORRECTION": "APPLY_CORRECTION",
                }.get(p["response_type"], "CREATE_RESPONSE_VERSION")
            return _result(conn, email_id, action, decision.reasons)
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        with db.transaction(conn):
            if db.get_email(conn, email_id)["processing_state"] in ("RECEIVED", "ANALYZED"):
                _fail(conn, email_id, "PIPELINE_EXCEPTION")
        raise


def process_email(email: IncomingEmail, *, conn, settings=None, client=None,
                  dependencies=None, analyzer=None) -> ProcessingResult:
    """Approved public signature; injected adapters/analyzer are for tests."""
    if conn.in_transaction:
        raise RuntimeError("processing must not start in a write transaction")
    if not isinstance(email, IncomingEmail):
        raise TypeError("email must be IncomingEmail")
    dependencies = dependencies if dependencies is not None else create_dependencies()
    ingested = ingest_email(conn, email)
    if not ingested.should_analyze:
        action = ("SKIP_DUPLICATE_CONTENT" if ingested.action == "DUPLICATE_CONTENT"
                  else ingested.action)
        return _result(conn, ingested.email_id, action)
    return run_received(conn, ingested.email_id, email, dependencies=dependencies,
                        settings=settings, client=client, analyzer=analyzer)
