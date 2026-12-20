import logging
import os
import time

import pytest
from botocore.exceptions import ClientError, NoCredentialsError

from backend.intelligence.genai.bedrock_client import BedrockAdvisor, BedrockInvalidResponse, BedrockNotConfigured, BedrockTimeout, BedrockUnavailable
from backend.intelligence.genai.facts import AdvisoryFacts
from backend.intelligence.genai.fallback import fallback_explanation
from backend.intelligence.genai.prompts import SYSTEM_PROMPT, build_user_prompt
from backend.intelligence.genai.response_validator import parse_model_output, validate_explanation
from backend.intelligence.genai.service import generate_advisory


def facts(**kw):
    base = dict(fastest_duration_min=22.4, green_duration_min=26.1, fastest_exposure=18.52, green_exposure=17.2, forecast_coverage=0.92,
                departure_recommendation="17:30", departure_difference_percent=9.99, departure_confidence_status="supported", source_timestamp="2026-12-20T08:00:00+05:30")
    base.update(kw)
    return AdvisoryFacts(**base)


GOOD = "The lowest-exposure route has an estimated exposure index 7.1% lower than the fastest route, with an additional 3.7 minutes of travel time. Leaving at 17:30 has the lowest modelled exposure, based on a forecast covering 92% of the route."


class FakeRuntime:
    def __init__(self, text=None, exc=None, delay=0.0):
        self.text, self.exc, self.delay, self.calls = text, exc, delay, []

    def converse(self, **kw):
        self.calls.append(kw)
        if self.delay:
            time.sleep(self.delay)
        if self.exc:
            raise self.exc
        return {"output": {"message": {"content": [{"text": self.text}]}}}


def advisor(rt, timeout=2.0):
    return BedrockAdvisor("ap-south-1", "test-model", timeout, 300, runtime_client=rt)


# ----------------------------------------------------------------- facts
def test_facts_derive_and_validate_consistency():
    f = facts()
    assert f.exposure_difference_percent == pytest.approx(7.127, abs=0.01) and f.time_penalty_min == pytest.approx(3.7)
    with pytest.raises(ValueError, match="disagrees"):
        facts(exposure_difference_percent=40.0)
    with pytest.raises(ValueError, match="inadequate"):
        facts(forecast_coverage=0.5)  # recommendation supplied with inadequate coverage
    with pytest.raises(ValueError):
        facts(forecast_coverage=1.4)


# ----------------------------------------------------------------- fallback
def test_fallback_uses_actual_values_en_and_hinglish():
    f = facts()
    en = fallback_explanation(f, "en")
    assert "7.1% lower" in en and "3.7 minutes" in en and "92%" in en and "17:30" in en
    hi = fallback_explanation(f, "hinglish")
    assert "7.1%" in hi and "3.7 minute" in hi and "92%" in hi and "kam" in hi
    for t in (en, hi):
        assert validate_explanation(t, f).passed


def test_fallback_never_recommends_with_inadequate_coverage():
    f = facts(forecast_coverage=0.5, departure_recommendation=None, departure_difference_percent=None)
    t = fallback_explanation(f)
    assert "50%" in t and "no departure recommendation" in t and "17:30" not in t
    assert validate_explanation(t, f).passed


def test_fallback_no_difference_and_higher_cases():
    near = facts(green_exposure=18.45, departure_recommendation=None, departure_difference_percent=None, departure_confidence_status="no_meaningful_difference")
    assert "no meaningful difference" in fallback_explanation(near)
    worse = facts(green_exposure=19.0, departure_recommendation=None, departure_difference_percent=None)
    assert "higher than the fastest" in fallback_explanation(worse)
    now = facts(departure_recommendation=None, departure_difference_percent=None, departure_confidence_status="current_departure_is_lowest")
    t = fallback_explanation(now)
    assert "leaving now" in t and validate_explanation(t, now).passed


def test_fallback_rejects_unknown_language():
    with pytest.raises(ValueError):
        fallback_explanation(facts(), "fr")


# ----------------------------------------------------------------- validator
def test_validator_accepts_grounded_text():
    assert validate_explanation(GOOD, facts()).passed


@pytest.mark.parametrize("text,check", [
    (GOOD.replace("7.1%", "12.4%"), "numbers_grounded_in_facts"),
    (GOOD + " It is also safer for asthma patients.", "no_medical_or_guarantee_claims"),
    (GOOD.replace("lowest modelled", "guaranteed cleaner"), "no_medical_or_guarantee_claims"),
    ("Only one sentence here.", "two_sentences"),
    (GOOD + " A third sentence.", "two_sentences"),
])
def test_validator_rejects_ungrounded_or_unsafe_text(text, check):
    r = validate_explanation(text, facts())
    assert not r.passed and check in r.fail_reasons()


def test_validator_blocks_recommendation_when_none_supported():
    f = facts(forecast_coverage=0.4, departure_recommendation=None, departure_difference_percent=None)
    bad = "The lowest-exposure route is 7.1% lower with 3.7 more minutes. You should leave at 17:30 for the best result."
    r = validate_explanation(bad, f)
    assert "no_unsupported_recommendation" in r.fail_reasons() or "numbers_grounded_in_facts" in r.fail_reasons()
    nocov = "The lowest-exposure route is 7.1% lower with 3.7 more minutes. Everything looks fine overall."
    assert "coverage_limitation_disclosed" in validate_explanation(nocov, f).fail_reasons()


def test_parse_model_output_variants_and_malformed():
    assert parse_model_output('{"explanation": "A. B."}') == "A. B."
    assert parse_model_output('```json\n{"explanation": "A. B."}\n```') == "A. B."
    for bad in ("not json", "[]", '{"x": 1}', '{"explanation": ""}', '{"explanation": 5}'):
        with pytest.raises(ValueError):
            parse_model_output(bad)


# ----------------------------------------------------------------- prompts
def test_prompt_contains_facts_and_guardrails_but_no_secrets(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "TOPSECRETVALUE")
    p = build_user_prompt(facts(), "hinglish")
    assert "Hinglish" in p and "17:30" in p and "TOPSECRETVALUE" not in p
    assert "Never change or question the ranking" in SYSTEM_PROMPT and "Use ONLY numbers" in SYSTEM_PROMPT


# ----------------------------------------------------------------- orchestration
def test_core_works_without_bedrock():
    r = generate_advisory(facts(), "en", None)
    assert r["source"] == "deterministic_fallback" and r["fallback_reason"] == "bedrock_not_configured" and r["validation"]["passed"]


def test_bedrock_success_path_and_request_shape():
    rt = FakeRuntime(text='{"explanation": "%s"}' % GOOD)
    r = generate_advisory(facts(), "en", advisor(rt))
    assert r["source"] == "bedrock" and r["explanation"] == GOOD and r["model_id"] == "test-model" and r["latency_ms"] is not None
    call = rt.calls[0]
    assert call["modelId"] == "test-model" and call["inferenceConfig"]["maxTokens"] == 300
    assert call["system"][0]["text"] == SYSTEM_PROMPT and "17:30" in call["messages"][0]["content"][0]["text"]


def test_invalid_ai_response_falls_back_with_reason_and_keeps_rejected_text():
    rt = FakeRuntime(text='{"explanation": "Route A is 55% cleaner and medically safer. Leave at 9:00."}')
    r = generate_advisory(facts(), "en", advisor(rt))
    assert r["source"] == "deterministic_fallback" and r["fallback_reason"].startswith("validation_failed")
    assert "55%" in r["rejected_model_output"] and "55%" not in r["explanation"] and r["validation"]["passed"]


def test_malformed_json_falls_back():
    r = generate_advisory(facts(), "en", advisor(FakeRuntime(text="Sure! Here you go: route A is better")))
    assert r["source"] == "deterministic_fallback" and r["fallback_reason"].startswith("malformed_output")


def test_bedrock_timeout_falls_back():
    t0 = time.perf_counter()
    r = generate_advisory(facts(), "en", advisor(FakeRuntime(text="{}", delay=3.0), timeout=0.2))
    assert r["fallback_reason"] == "bedrock_timeout" and r["source"] == "deterministic_fallback"
    assert time.perf_counter() - t0 < 2.5  # wall-clock budget enforced, we did not wait for the slow model


@pytest.mark.parametrize("exc,reason", [
    (ClientError({"Error": {"Code": "AccessDeniedException", "Message": "x"}}, "Converse"), "bedrock_unavailable"),
    (ClientError({"Error": {"Code": "ThrottlingException", "Message": "x"}}, "Converse"), "bedrock_unavailable"),
    (ClientError({"Error": {"Code": "ModelTimeoutException", "Message": "x"}}, "Converse"), "bedrock_timeout"),
    (NoCredentialsError(), "bedrock_unavailable"),
    (RuntimeError("boom"), "bedrock_unavailable"),
])
def test_aws_errors_map_to_fallback(exc, reason):
    r = generate_advisory(facts(), "en", advisor(FakeRuntime(exc=exc)))
    assert r["source"] == "deterministic_fallback" and r["fallback_reason"] == reason


def test_unconfigured_model_and_bad_response_shape():
    with pytest.raises(BedrockNotConfigured):
        BedrockAdvisor("ap-south-1", "", runtime_client=FakeRuntime()).generate("s", "u")

    class Weird:
        def converse(self, **kw):
            return {"unexpected": True}
    with pytest.raises(BedrockInvalidResponse):
        advisor(Weird()).generate("s", "u")
    r = generate_advisory(facts(), "en", advisor(Weird()))
    assert r["fallback_reason"] == "bedrock_invalid_response"


def test_logs_never_contain_credentials(monkeypatch, caplog):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "TOPSECRETVALUE")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIATOPSECRET")
    with caplog.at_level(logging.DEBUG):
        generate_advisory(facts(), "en", advisor(FakeRuntime(exc=ClientError({"Error": {"Code": "AccessDeniedException", "Message": "TOPSECRETVALUE"}}, "Converse"))))
        generate_advisory(facts(), "en", advisor(FakeRuntime(text='{"explanation": "%s"}' % GOOD)))
    assert "TOPSECRETVALUE" not in caplog.text and "AKIATOPSECRET" not in caplog.text


def test_cloudwatch_publish_is_optional_and_safe():
    from backend.intelligence.observability import publish_metrics

    class CW:
        def put_metric_data(self, **kw):
            self.kw = kw
    cw = CW()
    assert publish_metrics("NS", "ap-south-1", {"M": (1.5, "Percent")}, client=cw)["published"] and cw.kw["Namespace"] == "NS"
    assert not publish_metrics("NS", "ap-south-1", {"M": (None, "Percent")})["published"]

    class Boom:
        def put_metric_data(self, **kw):
            raise RuntimeError("x")
    assert not publish_metrics("NS", "r", {"M": (1, "Count")}, client=Boom())["published"]
