"""Demo input adapter; production code never loads expected results."""
import json
from pathlib import Path

from .contracts import IncomingEmail, IncomingEmailError

DEMO_PATH = Path(__file__).resolve().parents[2] / "data" / "demo" / "emails.json"

def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise IncomingEmailError("duplicate JSON object key")
        result[key] = value
    return result


def load_demo_emails(path: str | Path = DEMO_PATH) -> list[IncomingEmail]:
    """Read only a demo email file. Optional metadata stays null, text is verbatim."""
    path = Path(path)
    if path.name != "emails.json":
        raise IncomingEmailError("demo loader requires emails.json")
    try:
        rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise IncomingEmailError("cannot read demo emails JSON") from None
    if not isinstance(rows, list):
        raise IncomingEmailError("demo emails must be a JSON array")
    result, seen = [], set()
    for index, row in enumerate(rows, 1):
        try:
            email = IncomingEmail.from_mapping(row)
            if email.source != "demo":
                raise IncomingEmailError("demo dataset requires source=demo")
            if email.provider_message_id in seen:
                raise IncomingEmailError("duplicate provider_message_id")
        except IncomingEmailError as exc:
            raise IncomingEmailError(f"demo record {index}: {exc}") from None
        seen.add(email.provider_message_id)
        result.append(email)
    return result
