"""Public entry points for the Phase 5 agent package."""
from .contracts import IncomingEmail, IncomingEmailError, ProcessingResult
from .ingest import load_demo_emails
from .pipeline import process_email

__all__ = ["IncomingEmail", "IncomingEmailError", "ProcessingResult", "load_demo_emails", "process_email"]
