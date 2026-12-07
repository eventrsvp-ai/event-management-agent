"""Evaluation-only provider timing and optional cost estimates."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import ceil
from time import perf_counter
from types import SimpleNamespace

from app.analyzer import analyze_email, create_client


@dataclass(frozen=True)
class Pricing:
    input: Decimal
    cached_input: Decimal
    output: Decimal

    @classmethod
    def from_arguments(cls, input_price, cached_price, output_price):
        values = (input_price, cached_price, output_price)
        if all(value is None for value in values):
            return None
        if any(value is None for value in values):
            raise ValueError("Bütün üç tarif birlikdə göstərilməlidir.")
        try:
            rates = tuple(Decimal(value) for value in values)
        except InvalidOperation:
            raise ValueError("Tariflər ədədi olmalıdır.") from None
        if any(not rate.is_finite() or rate < 0 for rate in rates):
            raise ValueError("Tariflər sonlu və mənfi olmayan ədədlər olmalıdır.")
        return cls(*rates)

    def as_dict(self):
        return {key: format(getattr(self, key), 'f') for key in ('input', 'cached_input', 'output')}

    def estimate(self, usage):
        # Unknown cached-token split (some Chat Completions providers do not report it)
        # means the cost is unknown, not an estimate with an assumed value.
        if usage is None or usage["cached_input_tokens"] is None:
            return None
        uncached = usage["input_tokens"] - usage["cached_input_tokens"]
        total = (uncached * self.input + usage["cached_input_tokens"] * self.cached_input
                 + usage["output_tokens"] * self.output) / Decimal(1000000)
        return format(total, "f")


def _count(value):
    return type(value) is int and value >= 0


def read_usage(response):
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    if getattr(usage, "prompt_tokens", None) is not None:
        return _read_chat_usage(usage)
    input_tokens = getattr(usage, "input_tokens", None)
    output_tokens = getattr(usage, "output_tokens", None)
    details = getattr(usage, "input_tokens_details", None)
    cached = getattr(details, "cached_tokens", None)
    if any(type(value) is not int or value < 0 for value in (input_tokens, output_tokens, cached)):
        return None
    if cached > input_tokens:
        return None
    return {"input_tokens": input_tokens, "cached_input_tokens": cached, "output_tokens": output_tokens}


def _read_chat_usage(usage):
    """Chat Completions usage (prompt/completion tokens); cached count may be unreported."""
    input_tokens = getattr(usage, "prompt_tokens", None)
    output_tokens = getattr(usage, "completion_tokens", None)
    if not (_count(input_tokens) and _count(output_tokens)):
        return None
    cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None)
    if cached is not None and (not _count(cached) or cached > input_tokens):
        return None
    return {"input_tokens": input_tokens, "cached_input_tokens": cached, "output_tokens": output_tokens}


class MeasuredResponses:
    def __init__(self, responses):
        self.responses = responses
        self.calls = 0
        self.usage = None

    def create(self, **kwargs):
        self.calls += 1
        response = self.responses.create(**kwargs)
        self.usage = read_usage(response)
        return response


class LiveAnalyzer:
    """Reuse the production request builder and SDK policy; capture metadata only."""

    def __init__(self, settings, *, pricing=None):
        self.settings = settings
        self.pricing = pricing
        self.last = None

    def __call__(self, email, *, settings):
        started = perf_counter()
        from app.gemini_native import is_gemini
        if is_gemini(settings):
            # Native Gemini must not be passed an OpenAI client. Token usage is
            # not exposed by the native result, so leave cost/usage unknown.
            result = analyze_email(email, settings=settings)
            self.last = {
                "seconds": round(perf_counter() - started, 6),
                "logical_requests": 1,
                "usage": None,
                "estimated_usd": None,
                "model": result.model,
            }
            return result
        with create_client(settings) as client:
            # Wrap both APIs; the analyzer uses the one selected by OPENAI_API_STYLE.
            responses = MeasuredResponses(client.responses)
            completions = getattr(getattr(client, "chat", None), "completions", None)
            chat = MeasuredResponses(completions) if completions is not None else None
            result = analyze_email(email, settings=settings, client=SimpleNamespace(
                responses=responses, chat=SimpleNamespace(completions=chat)))
        measured = chat if chat is not None and chat.calls else responses
        self.last = {
            "seconds": round(perf_counter() - started, 6),
            "logical_requests": responses.calls + (chat.calls if chat is not None else 0),
            "usage": measured.usage,
            "estimated_usd": self.pricing.estimate(measured.usage) if self.pricing else None,
            "model": result.model,
        }
        return result


def duration_summary(values):
    if not values:
        return None
    ordered = sorted(values)
    return {"count": len(ordered), "total_seconds": round(sum(ordered), 6),
            "mean_seconds": round(sum(ordered) / len(ordered), 6),
            "p95_seconds_nearest_rank": ordered[ceil(0.95 * len(ordered)) - 1],
            "max_seconds": ordered[-1]}


def performance_summary(rows):
    provider = [row["provider"] for row in rows if row["provider"] is not None]
    attempted = [item for item in provider if item["logical_requests"]]
    known_usage = [item["usage"] for item in attempted if item["usage"] is not None]
    known_cost = [Decimal(item["estimated_usd"]) for item in attempted if item["estimated_usd"] is not None]
    return {
        "workflow": duration_summary([row["workflow_seconds"] for row in rows]),
        "provider": duration_summary([item["seconds"] for item in attempted]),
        "logical_requests": sum(item["logical_requests"] for item in attempted),
        "requests_with_usage": len(known_usage),
        "requests_with_cost_estimate": len(known_cost),
        "observed_tokens": ({key: (None if any(item[key] is None for item in known_usage)
                                   else sum(item[key] for item in known_usage))
                             for key in ("input_tokens", "cached_input_tokens", "output_tokens")}
                            if known_usage else None),
        "observed_estimated_usd": format(sum(known_cost), "f") if known_cost else None,
        "cost_complete_for_logical_requests": bool(attempted and len(known_cost) == len(attempted)),
        "note": "SDK retries and unreported failed requests may incur additional cost; not a billing total.",
    }


def classification_matrix(rows):
    counts = Counter()
    for row in rows:
        if row["analysis"] is not None:
            expected = row["expected_status"] or "NO_STATUS"
            actual = row["actual_status"] or "NO_STATUS"
            counts[(expected, actual)] += 1
    return [{"expected": expected, "actual": actual, "count": count}
            for (expected, actual), count in sorted(counts.items())]
