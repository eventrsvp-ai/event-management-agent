"""Phase 8 proposal: synthetic-only evaluation, never imported by app/."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import csv
import io
import json
import os
from urllib.parse import urlsplit

from app import db
from app.export import participants_csv
from app.agent import load_demo_emails, process_email
from app.analyzer import ERROR_CODES
from tests.phase8_metrics import LiveAnalyzer, Pricing, performance_summary, classification_matrix
from time import perf_counter, sleep
from app.config import load_settings

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "data" / "demo" / "expected_results.json"
RAW_FIELDS = (
    "response_type", "status", "representatives", "attending_count_stated",
    "rejection_reason", "contact_details", "missing_fields",
    "needs_manual_review", "review_reasons", "contains_instructions",
)
STATE_BY_ACTION = {
    "CREATE_RESPONSE_VERSION": "APPLIED",
    "FILL_EMPTY_FIELDS": "APPLIED",
    "APPLY_CORRECTION": "APPLIED",
    "SKIP_DUPLICATE_CONTENT": "DUPLICATE_CONTENT",
}
SET_FIELDS = {"missing_fields", "review_reasons"}


def load_cases():
    rows = json.loads(ORACLE.read_text(encoding="utf-8"))
    cases = {row["provider_message_id"]: row for row in rows}
    if len(cases) != len(rows):
        raise ValueError("Duplicate oracle ID")
    emails = sorted(load_demo_emails(), key=lambda e: datetime.fromisoformat(e.received_at))
    ids = [e.provider_message_id for e in emails]
    if len(set(ids)) != len(ids) or set(ids) != set(cases):
        raise ValueError("Demo and oracle IDs differ")
    return emails, cases


def canonical(value, field=""):
    """Ignore ordering only for set-like reason/field lists and representatives."""
    if isinstance(value, dict):
        return {k: canonical(v, k) for k, v in value.items()}
    if isinstance(value, list):
        items = [canonical(v) for v in value]
        if field in SET_FIELDS or field == "representatives":
            return sorted(items, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))
        return items
    return value


def matches(actual, expected, field=""):
    # History entries have additional DB metadata; compare all oracle keys,
    # never accept a missing key as an explicit null.
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and matches(actual[k], v, k) for k, v in expected.items()
        )
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        if field in SET_FIELDS or field == "representatives":
            actual, expected = canonical(actual, field), canonical(expected, field)
        return all(matches(a, e) for a, e in zip(actual, expected))
    return type(actual) is type(expected) and actual == expected


def text_key(value):
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def evidence_checks(actual, expected, body):
    org = actual.get("organization")
    org = org if isinstance(org, dict) else {}
    want = expected["organization"]
    quote = org.get("evidence")
    required_quote = want["evidence"]
    org_evidence = (
        quote is None if required_quote is None
        else isinstance(quote, str) and bool(quote.strip()) and quote in body
    )
    items = actual.get("evidence")
    required_supports = {item["supports"] for item in expected["evidence"]}
    valid = isinstance(items, list) and all(
        isinstance(item, dict)
        and isinstance(item.get("quote"), str)
        and bool(item["quote"].strip())
        and item["quote"] in body
        and isinstance(item.get("supports"), str)
        for item in items
    )
    return {
        "organization_name": "name" in org and text_key(org["name"]) == text_key(want["name"]),
        "organization_evidence": "evidence" in org and org_evidence,
        "evidence": bool(valid and required_supports <= {item["supports"] for item in items}),
    }


def compare_analysis(result, expected, body):
    """Failures count against every metric; no successful-only denominator."""
    checks = {field: False for field in (*RAW_FIELDS, "organization_name",
                                       "organization_evidence", "evidence", "usable_output")}
    if result is None or not result.ok or not isinstance(result.output, dict):
        return checks
    actual = result.output
    checks.update({field: field in actual and matches(actual[field], expected[field], field)
                   for field in RAW_FIELDS})
    checks.update(evidence_checks(actual, expected, body))
    checks["usable_output"] = True
    return checks


def compare_workflow(result, current, duplicate_of, expected):
    action = expected["expected_processing_action"]
    checks = {
        "action": result.action == action,
        "state": result.final_state == STATE_BY_ACTION[action],
        "match_method": result.match_method == expected["expected_match_method"],
        "organization": result.organization_id == (
            expected["organization_id"] if expected["expected_match_method"] else None
        ),
        "duplicate_of": duplicate_of == expected["expected_duplicate_of"],
    }
    checks.update({
        "current." + field: current is not None and field in current
        and matches(current[field], value, field)
        for field, value in expected["expected_current_response_after_processing"].items()
    })
    return checks


def score(rows, key):
    checks = [row[key] for row in rows if row[key] is not None]
    fields = sorted({field for check in checks for field in check})
    return {
        "cases": len(checks),
        "exact_matches": sum(all(check.values()) for check in checks),
        "fields": {
            field: {"correct": sum(check.get(field, False) for check in checks),
                    "total": len(checks)}
            for field in fields
        },
    }


def evaluate(settings, *, analyzer=None, pricing=None, delay_seconds=0, pause=sleep):
    """Replay actual outputs through the workflow in a disposable database.

    Only a test may inject a fake analyzer. The CLI always uses the real one.
    No oracle data is passed to the real analyzer. Reports contain no email
    text, raw output, extracted values, or exception details.
    """
    emails, cases = load_cases()
    analyze = analyzer if analyzer is not None else LiveAnalyzer(settings, pricing=pricing)
    rows = []
    calls = 0
    with TemporaryDirectory(prefix="phase8-") as directory:
        conn = db.connect(Path(directory) / "evaluation.db")
        try:
            db.init_db(conn)
            counts = db.import_organizations(conn, ROOT / "data/demo/invitations_200.csv")
            initial_waiting = conn.execute("SELECT COUNT(*) FROM organizations WHERE initial_status = 'WAITING'").fetchone()[0]
            repeated = db.import_organizations(conn, ROOT / "data/demo/invitations_200.csv")
            for email in emails:
                pid = email.provider_message_id
                expected = cases[pid]
                outputs = []
                if delay_seconds and rows:
                    # Free-tier providers limit requests per minute; the pause is outside all timings.
                    pause(delay_seconds)
                started = perf_counter()

                def capture(email_input, *, settings):
                    nonlocal calls
                    calls += 1
                    result = analyze(email_input, settings=settings)
                    outputs.append(result)
                    return result

                result = process_email(email, conn=conn, settings=settings, analyzer=capture)
                current = db.get_current_response(conn, expected["organization_id"])
                stored = db.get_email_by_provider_id(conn, "demo", pid)
                duplicate_id = stored["duplicate_of_email_id"]
                duplicate_of = (db.get_email(conn, duplicate_id)["provider_message_id"]
                                if duplicate_id is not None else None)
                ai_expected = expected["expected_ai_output"]
                raw = (compare_analysis(outputs[0] if outputs else None, ai_expected, email.body)
                       if ai_expected is not None else None)
                workflow = compare_workflow(result, current, duplicate_of, expected)
                workflow["analyzer_call_count"] = len(outputs) == (1 if ai_expected is not None else 0)
                actual = outputs[0] if outputs else None
                actual_status = (actual.output.get("status", "INVALID") if actual and actual.ok and isinstance(actual.output, dict) else "UNUSABLE")
                if actual_status not in (None, "CONFIRMED", "REJECTED", "PARTIAL", "NEEDS_REVIEW", "UNUSABLE"):
                    actual_status = "INVALID"
                error = actual.error_code if actual and not actual.ok else None
                rows.append({
                    "id": pid, "scenario": expected["scenario"], "language": expected["language"],
                    "analysis": raw, "workflow": workflow,
                    "analysis_mismatches": [k for k, ok in (raw or {}).items() if not ok],
                    "workflow_mismatches": [k for k, ok in workflow.items() if not ok],
                    "actual_state": result.final_state,
                    "actual_model": actual.model if actual else None,
                    "analysis_attempts": len(outputs),
                    "expected_status": expected["expected_status"],
                    "actual_status": actual_status if ai_expected is not None else None,
                    "error_code": error if error in ERROR_CODES else ("UNKNOWN" if error else None),
                    "workflow_seconds": round(perf_counter() - started, 6),
                    "provider": analyze.last if analyzer is None and outputs else None,
                })
            exported = list(csv.reader(io.StringIO(participants_csv(conn).lstrip("\ufeff"))))
            e2e = {"imported": counts["inserted"], "initial_waiting": initial_waiting,
                   "duplicate_import_unchanged": repeated["unchanged"], "csv_rows": len(exported)-1,
                   "unique_csv_ids": len({row[0] for row in exported[1:]}),
                   "stored_emails": conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0],
                   "foreign_key_violations": len(conn.execute("PRAGMA foreign_key_check").fetchall())}
            e2e["passed"] = all(e2e[k] == v for k,v in {"imported":200,"initial_waiting":200,"duplicate_import_unchanged":200,"csv_rows":200,"unique_csv_ids":200,"stored_emails":10,"foreign_key_violations":0}.items())
        finally:
            conn.close()
    return {
        "isolated_e2e": e2e,
        "mode": "test-double" if analyzer is not None else "live",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": settings.openai_model,
        "provider": urlsplit(settings.openai_base_url).hostname if settings.openai_base_url else "api.openai.com",
        "api_style": settings.openai_api_style or "responses",
        "pricing_usd_per_million": pricing.as_dict() if pricing else None,
        "delay_seconds_between_emails": delay_seconds,
        "analyzer_calls": calls,
        "analysis": score(rows, "analysis"),
        "workflow": score(rows, "workflow"),
        "by_language": {
            language: score([row for row in rows if row["language"] == language], "analysis")
            for language in sorted({row["language"] for row in rows})
        },
        "performance": performance_summary(rows),
        "status_confusion_matrix": classification_matrix(rows),
        "problem_cases": [row["id"] for row in rows if row["analysis_mismatches"] or row["workflow_mismatches"]],
        "cases": rows,
        "all_checks_passed": e2e["passed"] and all(all(row["workflow"].values()) and
                                 (row["analysis"] is None or all(row["analysis"].values()))
                                 for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description="Sintetik AI dəqiqlik qiymətləndirməsi")
    parser.add_argument("--live", action="store_true", help="Real OpenAI sorğularını aktivləşdir")
    parser.add_argument("--input-price", help="USD / 1M uncached input tokens")
    parser.add_argument("--cached-input-price", help="USD / 1M cached input tokens")
    parser.add_argument("--output-price", help="USD / 1M output tokens")
    parser.add_argument("--delay", type=float, default=0.0,
                        help="Məktublar arasında fasilə (saniyə), pulsuz tier limitləri üçün")
    args = parser.parse_args()
    if not 0 <= args.delay <= 120:
        parser.error("--delay 0 ilə 120 saniyə arasında olmalıdır")
    try:
        pricing = Pricing.from_arguments(args.input_price, args.cached_input_price, args.output_price)
    except ValueError as exc:
        parser.error(str(exc))
    if not args.live or os.getenv("RUN_LIVE_OPENAI_TESTS") != "1":
        parser.error("--live və RUN_LIVE_OPENAI_TESTS=1 tələb olunur")
    settings = load_settings()
    if not settings.openai_api_key or not settings.openai_model:
        parser.error("OPENAI_API_KEY və OPENAI_MODEL lokal mühitdə konfiqurasiya edilməlidir")
    report = evaluate(settings, pricing=pricing, delay_seconds=args.delay)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["all_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
