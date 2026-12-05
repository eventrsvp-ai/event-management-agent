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
