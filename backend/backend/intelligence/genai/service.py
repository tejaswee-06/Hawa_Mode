"""Advisory orchestrator: Bedrock (optional) -> validation -> deterministic fallback. Always returns an explanation."""
from __future__ import annotations

import logging
import time

from .bedrock_client import BedrockAdvisor, BedrockError
from .facts import AdvisoryFacts
from .fallback import fallback_explanation
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .response_validator import parse_model_output, validate_explanation

log = logging.getLogger("hawa.advisory")


def deterministic_result(facts: AdvisoryFacts, language: str, reason: str | None = None) -> dict:
    text = fallback_explanation(facts, language)
    v = validate_explanation(text, facts)  # the template must pass the same checks as an LLM answer
    return {"explanation": text, "source": "deterministic_fallback", "language": language, "fallback_reason": reason, "validation": v.to_dict(), "model_id": None, "latency_ms": None}


def generate_advisory(facts: AdvisoryFacts, language: str = "en", advisor: BedrockAdvisor | None = None) -> dict:
    """`advisor=None` means Bedrock is not configured -> local mode (deterministic)."""
    if advisor is None:
        return deterministic_result(facts, language, "bedrock_not_configured")
    started = time.perf_counter()
    try:
        raw = advisor.generate(SYSTEM_PROMPT, build_user_prompt(facts, language))
        text = parse_model_output(raw)
    except BedrockError as exc:
        log.warning("advisory fallback: %s", exc.code)
        return deterministic_result(facts, language, f"bedrock_{exc.code}")
    except ValueError as exc:
        log.warning("advisory fallback: malformed model output")
        return deterministic_result(facts, language, f"malformed_output: {exc}")
    result = validate_explanation(text, facts)
    latency = round((time.perf_counter() - started) * 1000, 1)
    if not result.passed:
        log.warning("advisory fallback: validation failed %s", result.fail_reasons())
        out = deterministic_result(facts, language, "validation_failed: " + ",".join(result.fail_reasons()))
        out["rejected_model_output"] = text
        out["rejected_validation"] = result.to_dict()
        out["latency_ms"] = latency
        return out
    return {"explanation": text, "source": "bedrock", "language": language, "fallback_reason": None, "validation": result.to_dict(), "model_id": advisor.model_id, "latency_ms": latency}
