"""Offline tests of the evaluator, not evidence of real AI accuracy."""
from copy import deepcopy
import socket

import pytest

from app.analyzer import AnalysisResult
from app.config import Settings
from tests.phase8_evaluation import compare_analysis, evaluate, load_cases, matches, main

SETTINGS = Settings(openai_api_key="test-only", openai_model="test-double")


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network forbidden in offline evaluation tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def result(output):
    return AnalysisResult(True, output, None, None, None, "test-double", None)


def fixture_analyzer(mutate=None):
    emails, cases = load_cases()
    by_body = {e.body: e.provider_message_id for e in emails
               if cases[e.provider_message_id]["expected_ai_output"] is not None}

    def analyze(email, *, settings):
        pid = by_body[email.body]
        output = deepcopy(cases[pid]["expected_ai_output"])
        if mutate:
            mutate(pid, output)
        return result(output)
    return analyze


def test_fixture_coverage():
    emails, cases = load_cases()
    assert len(emails) == 10
    assert sum(c["expected_ai_output"] is not None for c in cases.values()) == 9
    assert {c["language"] for c in cases.values()} == {"az", "en", "ru"}
    assert cases["demo-004"]["expected_ai_output"]["contains_instructions"] is True
    assert cases["demo-006"]["expected_status"] == "NEEDS_REVIEW"
    assert cases["demo-007"]["expected_response_type"] == "ADDITIONAL_INFO"
    assert cases["demo-009"]["expected_response_type"] == "CORRECTION"
    assert cases["demo-010"]["expected_duplicate_of"] == "demo-001"


def test_complete_fixture_replay_is_not_live():
    report = evaluate(SETTINGS, analyzer=fixture_analyzer())
    assert report["mode"] == "test-double"
    assert report["analyzer_calls"] == 9
    assert report["analysis"]["exact_matches"] == 9
    assert report["workflow"]["exact_matches"] == 10
    assert report["all_checks_passed"]
    assert report["isolated_e2e"]["passed"]
    assert report["isolated_e2e"]["csv_rows"] == 200
    assert report["cases"][-1]["analysis"] is None
    assert report["cases"][-1]["analysis_attempts"] == 0
    assert report["provider"] == "api.openai.com" and report["api_style"] == "responses"


def test_report_records_compatible_provider_without_secrets():
    from dataclasses import replace
    settings = replace(SETTINGS, openai_base_url="https://generativelanguage.test/v1beta/openai/",
                       openai_api_style="chat_completions")
    report = evaluate(settings, analyzer=fixture_analyzer())
    assert report["provider"] == "generativelanguage.test"
    assert report["api_style"] == "chat_completions"
    assert settings.openai_api_key not in str(report)


def test_wrong_classification_and_injection_flag_are_detected():
    def mutate(pid, output):
        if pid == "demo-004":
            output["status"] = "CONFIRMED"
            output["contains_instructions"] = False
    report = evaluate(SETTINGS, analyzer=fixture_analyzer(mutate))
    assert not report["all_checks_passed"]
    case = next(row for row in report["cases"] if row["id"] == "demo-004")
    assert {"status", "contains_instructions"} <= set(case["analysis_mismatches"])
    assert report["analysis"]["fields"]["status"] == {"correct": 8, "total": 9}


def test_invalid_evidence_and_missing_null_are_detected():
    emails, cases = load_cases()
    expected = cases["demo-001"]["expected_ai_output"]
    actual = deepcopy(expected)
    actual["evidence"][0]["quote"] = "not in the original email"
    del actual["rejection_reason"]
    checks = compare_analysis(result(actual), expected, emails[0].body)
    assert not checks["evidence"]
    assert not checks["rejection_reason"]


def test_failure_has_no_successful_only_denominator():
    emails, cases = load_cases()
    checks = compare_analysis(None, cases["demo-001"]["expected_ai_output"], emails[0].body)
    assert checks and not any(checks.values())


def test_comparison_is_type_sensitive_and_order_aware():
    assert not matches(True, 1)
    assert not matches({}, {"a": None})
    assert matches(["B", "A"], ["A", "B"], "review_reasons")
    assert not matches([1, 2], [2, 1], "previous_versions")


def test_live_cli_is_opt_in(monkeypatch):
    monkeypatch.delenv("RUN_LIVE_OPENAI_TESTS", raising=False)
    monkeypatch.setattr("sys.argv", ["phase8_evaluation", "--live"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_delay_pauses_between_emails_but_not_before_first_and_not_in_timings():
    pauses = []
    report = evaluate(SETTINGS, analyzer=fixture_analyzer(), delay_seconds=7, pause=pauses.append)
    assert pauses == [7] * (len(report["cases"]) - 1)
    assert report["delay_seconds_between_emails"] == 7
    assert all(row["workflow_seconds"] < 7 for row in report["cases"])
