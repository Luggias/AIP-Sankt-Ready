"""The call to Claude in AnthropicCvExtractor, without network: the SDK method is replaced."""

from types import SimpleNamespace

import anthropic
import pytest

from app.services.cv import AnthropicCvExtractor, CvSuggestions, CvUnavailable

PDF = b"%PDF-1.7 test"


def extractor_answering(monkeypatch, answer=None, error=None):
    extractor = AnthropicCvExtractor(api_key="test-key-not-real", model="claude-opus-5-5")
    calls = []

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
