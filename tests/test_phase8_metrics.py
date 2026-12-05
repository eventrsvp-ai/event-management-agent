"""Test performance and cost accounting without contacting a provider."""
from decimal import Decimal
from types import SimpleNamespace as NS

import pytest

from tests.phase8_metrics import Pricing, read_usage, performance_summary, classification_matrix


def test_cost_counts_cached_input_separately():
    rates = Pricing.from_arguments("2", "0.5", "8")
    usage = read_usage(NS(usage=NS(input_tokens=1000, output_tokens=500,
                                   input_tokens_details=NS(cached_tokens=200))))
    assert Decimal(rates.estimate(usage)) == Decimal("0.0057")
    assert rates.estimate(None) is None


@pytest.mark.parametrize("values", [(None, "1", "1"), ("NaN", "1", "1"),
                                    ("-1", "1", "1"), ("Infinity", "1", "1")])
def test_invalid_pricing(values):
    with pytest.raises(ValueError):
        Pricing.from_arguments(*values)


def test_missing_usage_not_zero_cost():
    assert read_usage(NS()) is None
    assert read_usage(NS(usage=NS(input_tokens=1, output_tokens=1,
                                 input_tokens_details=NS(cached_tokens=2)))) is None
    report = performance_summary([
        {"workflow_seconds": 1, "provider": {"seconds": 0.5, "logical_requests": 1,
                                               "usage": None, "estimated_usd": None}},
        {"workflow_seconds": 2, "provider": None},
    ])
    assert report["logical_requests"] == 1
    assert report["observed_estimated_usd"] is None
    assert report["observed_tokens"] is None
    assert not report["cost_complete_for_logical_requests"]
    assert report["workflow"]["p95_seconds_nearest_rank"] == 2


def test_confusion_includes_unusable_and_excludes_duplicates():
    rows = [{"analysis": {}, "expected_status": "CONFIRMED", "actual_status": "UNUSABLE"},
            {"analysis": {}, "expected_status": None, "actual_status": None},
            {"analysis": None, "expected_status": None, "actual_status": None}]
    assert classification_matrix(rows) == [
        {"expected": "CONFIRMED", "actual": "UNUSABLE", "count": 1},
        {"expected": "NO_STATUS", "actual": "NO_STATUS", "count": 1},
    ]


def test_live_adapter_captures_usage_with_real_parser_and_mock_sdk(monkeypatch):
    from contextlib import nullcontext
    from app.analyzer import EmailInput
    from app.config import Settings
    from tests import phase8_metrics
    from tests.phase8_evaluation import load_cases
    from tests.test_analyzer import FakeClient, fake_response

    emails, cases = load_cases()
    email = emails[0]
    payload = cases[email.provider_message_id]["expected_ai_output"]
    response = fake_response(payload)
    response.usage = NS(input_tokens=1000, output_tokens=500,
                        input_tokens_details=NS(cached_tokens=200))
    client = FakeClient(response)
    monkeypatch.setattr(phase8_metrics, "create_client", lambda settings: nullcontext(client))
    settings = Settings(openai_api_key="fake", openai_model="fake")
    adapter = phase8_metrics.LiveAnalyzer(settings, pricing=Pricing.from_arguments("2", "0.5", "8"))
    result = adapter(EmailInput(email.subject, email.body), settings=settings)
    assert result.ok
    assert adapter.last["logical_requests"] == 1
    assert adapter.last["usage"]["cached_input_tokens"] == 200
    assert Decimal(adapter.last["estimated_usd"]) == Decimal("0.0057")
    assert adapter.last["seconds"] >= 0
    assert len(client.responses.calls) == 1


def test_live_adapter_records_failed_request_without_usage(monkeypatch):
    from contextlib import nullcontext
    import openai
    from app.analyzer import EmailInput
    from app.config import Settings
    from tests import phase8_metrics
    from tests.test_analyzer import FakeClient, _request

    client = FakeClient(openai.APITimeoutError(request=_request()))
    monkeypatch.setattr(phase8_metrics, "create_client", lambda settings: nullcontext(client))
    settings = Settings(openai_api_key="fake", openai_model="fake")
    adapter = phase8_metrics.LiveAnalyzer(settings, pricing=Pricing.from_arguments("2", "0.5", "8"))
    result = adapter(EmailInput("subject", "Synthetic text"), settings=settings)
    assert not result.ok and result.error_code == "TIMEOUT"
    assert adapter.last["logical_requests"] == 1
    assert adapter.last["usage"] is None and adapter.last["estimated_usd"] is None


def test_chat_usage_with_cached_tokens_is_read_and_priced():
    rates = Pricing.from_arguments("2", "0.5", "8")
    usage = read_usage(NS(usage=NS(prompt_tokens=1000, completion_tokens=500,
                                   prompt_tokens_details=NS(cached_tokens=200))))
    assert usage == {"input_tokens": 1000, "cached_input_tokens": 200, "output_tokens": 500}
    assert Decimal(rates.estimate(usage)) == Decimal("0.0057")


def test_chat_usage_without_cached_count_is_unknown_not_zero():
    rates = Pricing.from_arguments("2", "0.5", "8")
    usage = read_usage(NS(usage=NS(prompt_tokens=1000, completion_tokens=500,
                                   prompt_tokens_details=None)))
    assert usage == {"input_tokens": 1000, "cached_input_tokens": None, "output_tokens": 500}
    assert rates.estimate(usage) is None  # cost unknown, never an assumed split
    report = performance_summary([{"workflow_seconds": 1, "provider": {
        "seconds": 0.5, "logical_requests": 1, "usage": usage, "estimated_usd": None}}])
    assert report["observed_tokens"] == {"input_tokens": 1000, "cached_input_tokens": None,
                                         "output_tokens": 500}
    assert report["observed_estimated_usd"] is None


@pytest.mark.parametrize("usage", [
    NS(prompt_tokens=-1, completion_tokens=5),
    NS(prompt_tokens=10, completion_tokens=None),
    NS(prompt_tokens=10, completion_tokens=5, prompt_tokens_details=NS(cached_tokens=11)),
    NS(prompt_tokens=True, completion_tokens=5),
])
def test_invalid_chat_usage_is_none(usage):
    assert read_usage(NS(usage=usage)) is None


def test_live_adapter_measures_chat_completions_path(monkeypatch):
    from contextlib import nullcontext
    from app.analyzer import EmailInput
    from app.config import Settings
    from tests import phase8_metrics
    from tests.phase8_evaluation import load_cases
    from tests.test_analyzer_chat import FakeChatClient, chat_response

    emails, cases = load_cases()
    email = emails[0]
    response = chat_response(cases[email.provider_message_id]["expected_ai_output"])
    response.usage = NS(prompt_tokens=900, completion_tokens=300, prompt_tokens_details=None)
    client = FakeChatClient(response)
    monkeypatch.setattr(phase8_metrics, "create_client", lambda settings: nullcontext(client))
    settings = Settings(openai_api_key="fake", openai_model="fake",
                        openai_api_style="chat_completions")
    adapter = phase8_metrics.LiveAnalyzer(settings, pricing=Pricing.from_arguments("2", "0.5", "8"))
    result = adapter(EmailInput(email.subject, email.body), settings=settings)
    assert result.ok, result
    assert adapter.last["logical_requests"] == 1
    assert adapter.last["usage"] == {"input_tokens": 900, "cached_input_tokens": None,
                                     "output_tokens": 300}
    assert adapter.last["estimated_usd"] is None
    assert client.responses.calls == [] and len(client.chat.completions.calls) == 1
