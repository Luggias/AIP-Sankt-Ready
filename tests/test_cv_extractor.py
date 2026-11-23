"""The call to Claude in AnthropicCvExtractor, without network: the SDK method is replaced."""

from types import SimpleNamespace

import anthropic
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

    monkeypatch.setattr(extractor._client.messages, "count_tokens", count_tokens)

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
