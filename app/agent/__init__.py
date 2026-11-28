"""Public entry points for the Phase 5 agent package."""
from .contracts import IncomingEmail, IncomingEmailError
from .ingest import load_demo_emails

__all__ = ["IncomingEmail", "IncomingEmailError", "load_demo_emails"]
