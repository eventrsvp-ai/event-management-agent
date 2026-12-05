"""Chat Completions path of the analyzer (OpenAI-compatible providers, e.g. Gemini).

Uses a FAKE client only: verifies request construction and response handling
for ``OPENAI_API_STYLE=chat_completions``, not any real model behaviour.
"""

import copy
import json
from types import SimpleNamespace

import httpx2
import openai
import pytest

from app import analyzer
from app.analyzer import analyze_email, build_chat_request, build_request, create_client
from app.config import Settings, load_settings
from tests.test_analyzer import EXPECTED, FAKE_KEY, FakeClient, fixture_input, valid_payload

CHAT = Settings(openai_api_key=FAKE_KEY, openai_model="gemini-test-model",
                openai_api_style="chat_completions")


class FakeCompletions:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


class FakeChatClient:
    """Exposes both APIs so a test can prove which one was used."""

    def __init__(self, result=None):
        self.chat = SimpleNamespace(completions=FakeCompletions(result))
        self.responses = FakeClient().responses


def chat_response(payload=None, *, text=None, finish_reason="stop", refusal=None,
                  model="gemini-from-response", request_id="req_chat", choices=True):
    content = text if text is not None else (json.dumps(payload, ensure_ascii=False)
                                             if payload is not None else None)
    message = SimpleNamespace(role="assistant", content=content, refusal=refusal)
    return SimpleNamespace(
        choices=[SimpleNamespace(index=0, finish_reason=finish_reason, message=message)]
        if choices else [],
        model=model, _request_id=request_id)


# ---------------------------------------------------------------- request

def test_chat_request_uses_same_prompt_schema_and_limits_as_responses_request():
    email = fixture_input("demo-001")
    chat = build_chat_request(email, "m")
    responses = build_request(email, "m")
    assert chat["model"] == "m"
    assert chat["messages"] == [
        {"role": "system", "content": responses["instructions"]},
        {"role": "user", "content": responses["input"][0]["content"]},
    ]
    schema = chat["response_format"]["json_schema"]
    assert chat["response_format"]["type"] == "json_schema"
    assert schema["schema"] == responses["text"]["format"]["schema"]
    assert schema["name"] == responses["text"]["format"]["name"]
    assert schema["strict"] is True
    assert chat["max_tokens"] == responses["max_output_tokens"]
    assert chat["timeout"] == responses["timeout"]


def test_chat_request_schema_is_a_copy():
    chat = build_chat_request(fixture_input("demo-001"), "m")
    chat["response_format"]["json_schema"]["schema"]["properties"].clear()
    assert analyzer.RESPONSE_SCHEMA["properties"]


def test_chat_style_calls_chat_completions_only():
    client = FakeChatClient(chat_response(valid_payload()))
    result = analyze_email(fixture_input("demo-001"), settings=CHAT, client=client)
    assert result.ok, result
    assert len(client.chat.completions.calls) == 1
    assert client.responses.calls == []
    assert client.chat.completions.calls[0]["model"] == "gemini-test-model"


def test_default_style_still_uses_responses_api():
    from tests.test_analyzer import SETTINGS, fake_response
    client = FakeChatClient()
    client.responses.result = fake_response(valid_payload())
    result = analyze_email(fixture_input("demo-001"), settings=SETTINGS, client=client)
    assert result.ok
    assert client.chat.completions.calls == []
    assert len(client.responses.calls) == 1


# ---------------------------------------------------------------- responses

@pytest.mark.parametrize("pid", [pid for pid, row in EXPECTED.items()
                                 if row["expected_ai_output"] is not None])
def test_every_fixture_output_is_accepted_through_chat_path(pid):
    expected = EXPECTED[pid]["expected_ai_output"]
    client = FakeChatClient(chat_response(expected))
    result = analyze_email(fixture_input(pid), settings=CHAT, client=client)
    assert result.ok, result
    assert result.output == analyzer._empty_strings_to_none(copy.deepcopy(expected))
    assert result.model == "gemini-from-response"
    assert result.request_id == "req_chat"


@pytest.mark.parametrize("response, code", [
    (chat_response(valid_payload(), finish_reason="length"), "INCOMPLETE"),
    (chat_response(valid_payload(), finish_reason="content_filter"), "REFUSED"),
    (chat_response(None, refusal="I can't help with that"), "REFUSED"),
    (chat_response(valid_payload(), finish_reason="tool_calls"), "API_ERROR"),
    (chat_response(valid_payload(), finish_reason=None), "API_ERROR"),
    (chat_response(choices=False), "API_ERROR"),
    (chat_response(None), "INVALID_OUTPUT"),
    (chat_response(text="   "), "INVALID_OUTPUT"),
    (chat_response(text="not json"), "INVALID_OUTPUT"),
    (chat_response(text='{"status": "CONFIRMED", "status": "REJECTED"}'), "INVALID_OUTPUT"),
    (chat_response({"status": "CONFIRMED"}), "INVALID_OUTPUT"),
])
def test_unusable_chat_responses_are_controlled_errors(response, code):
    result = analyze_email(fixture_input("demo-001"), settings=CHAT,
                           client=FakeChatClient(response))
    assert not result.ok
    assert result.error_code == code
    assert result.output is None


def test_chat_api_errors_are_mapped_and_key_is_redacted():
    request = httpx2.Request("POST", "https://generativelanguage.test/v1beta/openai/chat/completions")
    error = openai.AuthenticationError(
        f"bad key {FAKE_KEY}", response=httpx2.Response(401, request=request), body=None)
    result = analyze_email(fixture_input("demo-001"), settings=CHAT, client=FakeChatClient(error))
    assert result.error_code == "AUTHENTICATION_FAILED"
    assert FAKE_KEY not in json.dumps(result.__dict__, default=str)


def test_unknown_api_style_is_a_configuration_error_without_any_request():
    settings = Settings(openai_api_key=FAKE_KEY, openai_model="m", openai_api_style="grpc")
    client = FakeChatClient()
    result = analyze_email(fixture_input("demo-001"), settings=settings, client=client)
    assert result.error_code == "CONFIGURATION_MISSING"
    assert client.chat.completions.calls == [] and client.responses.calls == []


# ---------------------------------------------------------------- client and settings

def test_client_uses_base_url_only_when_configured():
    default = create_client(Settings(openai_api_key=FAKE_KEY, openai_model="m"))
    gemini = create_client(Settings(openai_api_key=FAKE_KEY, openai_model="m",
                                    openai_base_url="https://generativelanguage.test/v1beta/openai/"))
    try:
        assert str(default.base_url).startswith("https://api.openai.com/")
        assert str(gemini.base_url) == "https://generativelanguage.test/v1beta/openai/"
        assert gemini.max_retries == analyzer.SDK_MAX_RETRIES
    finally:
        default.close()
        gemini.close()


def test_settings_read_provider_options(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", " https://generativelanguage.test/v1beta/openai/ ")
    monkeypatch.setenv("OPENAI_API_STYLE", " Chat_Completions ")
    settings = load_settings(env_file=None)
    assert settings.openai_base_url == "https://generativelanguage.test/v1beta/openai/"
    assert settings.openai_api_style == "chat_completions"


def test_settings_default_to_openai_responses(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_STYLE", raising=False)
    settings = load_settings(env_file=None)
    assert settings.openai_base_url == ""
    assert settings.openai_api_style == "responses"
