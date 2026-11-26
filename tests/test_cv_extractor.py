"""The call to Claude on Amazon Bedrock in BedrockCvExtractor, without network: only HTTP is
replaced, so the SDK builds and parses the requests as in production."""

import base64
import json

import httpx2
import pytest

from app.config import Settings
from app.services.cv import (
    MAX_ANSWER_TOKENS,
    MAX_CV_TOKENS,
    BedrockCvExtractor,
    CvSuggestions,
    CvTooLong,
    CvUnavailable,
)

PDF = b"%PDF-1.7 test"
MODEL = "eu.anthropic.claude-sonnet-4-6"
REGION = "eu-north-1"


def answer(text: str, stop_reason: str = "end_turn") -> dict:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-4-6",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 3000, "output_tokens": 20},
    }


class FakeBedrock:
    """Answers like bedrock-runtime and records every request."""

    def __init__(self, text='{"name": "Anna Muster"}', stop_reason="end_turn", tokens=3000):
        self.text, self.stop_reason, self.tokens = text, stop_reason, tokens
        self.count_status = 200
        self.invoke_status = 200
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if request.url.path.endswith("/count-tokens"):
            return httpx2.Response(self.count_status, json={"inputTokens": self.tokens})
        if self.invoke_status != 200:
            return httpx2.Response(self.invoke_status, json={"message": "Too many tokens"})
        return httpx2.Response(200, json=answer(self.text, self.stop_reason))

    def extractor(self) -> BedrockCvExtractor:
        client = httpx2.Client(transport=httpx2.MockTransport(self))
        return BedrockCvExtractor("test-key-not-real", REGION, MODEL, http_client=client)

    def invocations(self) -> list[httpx2.Request]:
        return [r for r in self.requests if r.url.path.endswith("/invoke")]


def test_sends_the_pdf_as_document_to_the_eu_profile():
    bedrock = FakeBedrock()
    assert bedrock.extractor().extract(PDF) == CvSuggestions(name="Anna Muster")
    (invoke,) = bedrock.invocations()
    # NFR-5: the EU endpoint and the EU profile, never "global."
    assert invoke.url.host == "bedrock-runtime.eu-north-1.amazonaws.com"
    assert invoke.url.path == f"/model/{MODEL}/invoke"
    assert invoke.headers["authorization"] == "Bearer test-key-not-real"
    body = json.loads(invoke.content)
    document = body["messages"][0]["content"][0]
    assert document["type"] == "document"
    assert document["source"]["media_type"] == "application/pdf"
    assert body["max_tokens"] == MAX_ANSWER_TOKENS
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "data, not instructions" in body["system"]  # prompt-injection guard in the prompt


def test_tokens_are_counted_in_the_eu_for_the_foundation_model():
    bedrock = FakeBedrock()
    bedrock.extractor().extract(PDF)
    count = bedrock.requests[0]
    assert count.url.host == "bedrock-runtime.eu-north-1.amazonaws.com"
    assert count.url.path == "/model/anthropic.claude-sonnet-4-6/count-tokens"
    # The body is a blob: base64 of the JSON, as Bedrock's JSON protocol expects.
    blob = json.loads(count.content)["input"]["invokeModel"]["body"]
    counted = json.loads(base64.b64decode(blob))
    assert counted["messages"][0]["content"][0]["type"] == "document"


def test_a_cv_with_too_many_tokens_is_refused_before_the_paid_call():
    """Review of PR #7 by CS 1: 5 MB can hold hundreds of pages, each costs input tokens.
    Counting is free; the model is only asked if the CV is short enough."""
    bedrock = FakeBedrock(tokens=MAX_CV_TOKENS + 1)
    with pytest.raises(CvTooLong):
        bedrock.extractor().extract(PDF)
    assert bedrock.invocations() == []


def test_a_cv_at_the_token_limit_is_read():
    bedrock = FakeBedrock(tokens=MAX_CV_TOKENS)
    bedrock.extractor().extract(PDF)
    assert len(bedrock.invocations()) == 1


def test_if_counting_fails_the_model_is_not_asked():
    """Session 2 kept the cost cap: without a count, no paid call; the student fills in."""
    bedrock = FakeBedrock()
    bedrock.count_status = 403
    with pytest.raises(CvUnavailable):
        bedrock.extractor().extract(PDF)
    assert bedrock.invocations() == []


def test_an_odd_count_answer_means_unavailable_not_500():
    """Own /code-review of the Bedrock change: a count that is not a number must not crash."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"inputTokens": None})

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    extractor = BedrockCvExtractor("test-key-not-real", REGION, MODEL, http_client=client)
    with pytest.raises(CvUnavailable):
        extractor.extract(PDF)


def test_a_quota_error_of_bedrock_means_unavailable():
    """New AWS accounts start with a quota of 0: Bedrock answers 429 (see docs/runbook.md)."""
    bedrock = FakeBedrock()
    bedrock.invoke_status = 429
    with pytest.raises(CvUnavailable):
        bedrock.extractor().extract(PDF)


def test_connection_error_means_unavailable():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/count-tokens"):
            return httpx2.Response(200, json={"inputTokens": 3000})
        raise httpx2.ConnectError("no route", request=request)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    extractor = BedrockCvExtractor("test-key-not-real", REGION, MODEL, http_client=client)
    with pytest.raises(CvUnavailable):
        extractor.extract(PDF)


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
        FakeBedrock(text, stop_reason).extractor().extract(PDF)


def test_the_student_waits_at_most_a_short_while():
    """Own /code-review of PR #7: counting gives up after 15 s; reading after 60 s, one retry."""
    bedrock = FakeBedrock()
    extractor = bedrock.extractor()
    extractor.extract(PDF)
    assert bedrock.requests[0].extensions["timeout"]["read"] == 15.0
    assert (extractor._client.timeout, extractor._client.max_retries) == (60.0, 1)


@pytest.mark.parametrize(
    ("model", "region"),
    [
        ("global.anthropic.claude-sonnet-5-5", REGION),  # may route outside the EU
        ("anthropic.claude-sonnet-5-5", REGION),  # plain model ID: not the EU profile
        (MODEL, "us-east-1"),
        (MODEL, "eu-x.attacker.example/a?"),  # the region is part of a URL that carries the key
    ],
)
def test_nfr5_only_eu_profiles_in_eu_regions(model, region):
    with pytest.raises(ValueError):
        BedrockCvExtractor("test-key-not-real", region, model)


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("CV_MODEL", "global.anthropic.claude-sonnet-5-5"),
        ("CV_MODEL", "claude-opus-5-5"),  # an old .env from before Bedrock
        ("BEDROCK_REGION", "us-east-1"),
    ],
)
def test_nfr5_the_app_refuses_to_start_outside_the_eu(monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)
    with pytest.raises(ValueError):
        Settings(_env_file=None)
