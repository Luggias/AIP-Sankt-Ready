"""The call to Claude in AnthropicCvExtractor, without network: the SDK method is replaced."""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.services.cv import (
    MAX_CV_TOKENS,
    AnthropicCvExtractor,
    CvSuggestions,
    CvTooLong,
    CvUnavailable,
)

PDF = b"%PDF-1.7 test"


def extractor_answering(monkeypatch, answer=None, error=None, tokens=3000):
    extractor = AnthropicCvExtractor(api_key="test-key-not-real", model="claude-opus-5-5")
    calls = []
    counted = []

    def count_tokens(**kwargs):
        counted.append(kwargs)
        return SimpleNamespace(input_tokens=tokens)

    monkeypatch.setattr(extractor._quick.messages, "count_tokens", count_tokens)

    def parse(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        return answer

    monkeypatch.setattr(extractor._client.beta.messages, "parse", parse)
    return extractor, calls


def test_sends_the_pdf_as_document_and_asks_for_the_schema(monkeypatch):
    suggestions = CvSuggestions(name="Anna Muster")
    answer = SimpleNamespace(stop_reason="end_turn", parsed_output=suggestions)
    extractor, calls = extractor_answering(monkeypatch, answer)

    assert extractor.extract(PDF) is suggestions
    (call,) = calls
    document = call["messages"][0]["content"][0]
    assert document["type"] == "document"
    assert document["source"]["media_type"] == "application/pdf"
    assert call["output_format"] is CvSuggestions
    assert call["model"] == "claude-opus-5-5"
    assert "data, not instructions" in call["system"]  # prompt-injection guard in the prompt


def test_a_cv_with_too_many_tokens_is_refused_before_the_paid_call(monkeypatch):
    """Review of PR #7 by CS 1: 5 MB can hold hundreds of pages, each costs input tokens.
    Counting is free; the model is only asked if the CV is short enough."""
    answer = SimpleNamespace(stop_reason="end_turn", parsed_output=CvSuggestions())
    extractor, calls = extractor_answering(monkeypatch, answer, tokens=MAX_CV_TOKENS + 1)
    with pytest.raises(CvTooLong):
        extractor.extract(PDF)
    assert calls == []


def test_a_cv_at_the_token_limit_is_read(monkeypatch):
    answer = SimpleNamespace(stop_reason="end_turn", parsed_output=CvSuggestions())
    extractor, calls = extractor_answering(monkeypatch, answer, tokens=MAX_CV_TOKENS)
    extractor.extract(PDF)
    assert len(calls) == 1


def test_refusal_means_unavailable(monkeypatch):
    answer = SimpleNamespace(stop_reason="refusal", parsed_output=None)
    extractor, _ = extractor_answering(monkeypatch, answer)
    with pytest.raises(CvUnavailable):
        extractor.extract(PDF)


def test_connection_error_means_unavailable(monkeypatch):
    request = anthropic.DefaultHttpxClient().build_request("POST", "https://api.example/v1")
    error = anthropic.APIConnectionError(request=request)
    extractor, _ = extractor_answering(monkeypatch, error=error)
    with pytest.raises(CvUnavailable):
        extractor.extract(PDF)


# --- Through the SDK's own parser: only HTTP is replaced (own /code-review of PR #7) ----------
# The tests above replace parse() as a whole and so skip the step where the SDK validates the
# answer against the schema. These send a real API answer through it.


def extractor_over_http(text: str, stop_reason: str) -> AnthropicCvExtractor:
    message = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 3000, "output_tokens": 20},
    }

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/count_tokens"):
            return httpx2.Response(200, json={"input_tokens": 3000})
        return httpx2.Response(200, json=message)

    # The SDK's own HTTP client class (it uses httpx2), with a transport that never leaves the
    # process.
    client = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicCvExtractor("test-key-not-real", "claude-opus-5-5", http_client=client)


def test_a_normal_answer_goes_through_the_sdk_parser():
    extractor = extractor_over_http('{"name": "Anna Muster", "semester": 3}', "end_turn")
    assert extractor.extract(PDF) == CvSuggestions(name="Anna Muster", semester=3)


@pytest.mark.parametrize(
    ("text", "stop_reason"),
    [
        ("I can't help with that.", "refusal"),  # a refusal comes as plain text, not JSON
        ('{"name": "Anna Mus', "max_tokens"),  # the answer was cut off
        ('{"semester": "third"}', "end_turn"),  # JSON, but not the schema
    ],
)
def test_fr22_an_answer_the_sdk_cannot_parse_means_unavailable_not_500(text, stop_reason):
    """FR-22: the SDK raises pydantic.ValidationError while parsing, before stop_reason is read."""
    with pytest.raises(CvUnavailable):
        extractor_over_http(text, stop_reason).extract(PDF)


def test_counting_tokens_has_a_short_timeout_and_no_retry():
    """Own /code-review of PR #7: counting and reading each took up to 2 x 60 s, about 4 minutes
    in all before "unavailable". Counting now gives up after 15 s."""
    extractor = AnthropicCvExtractor("test-key-not-real", "claude-opus-5-5")
    assert (extractor._quick.timeout, extractor._quick.max_retries) == (15.0, 0)
