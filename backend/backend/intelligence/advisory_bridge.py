"""Bridge between the route engine and the grounded advisory (Shreya's genai package).

The advisory only ever sees facts that the route engine already computed (durations,
exposure indices, coverage, the departure recommendation and the source timestamp).
It cannot change a ranking, invent a number or recommend a departure the engine did
not recommend: AdvisoryFacts validates consistency, the response validator rejects
ungrounded numbers or banned claims, and the deterministic template is the fallback.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from .genai.bedrock_client import BedrockAdvisor
from .genai.facts import MIN_ADEQUATE_COVERAGE, AdvisoryFacts
from .genai.service import deterministic_result, generate_advisory

LANGUAGES = ("en", "hinglish")


def make_advisor(settings) -> BedrockAdvisor | None:
    if not getattr(settings, "bedrock_ready", False):
        return None
    return BedrockAdvisor(settings.region, settings.bedrock_model_id, settings.bedrock_timeout_s,
                          settings.bedrock_max_tokens)


def _hhmm(local_iso: str | None) -> str | None:
    if not local_iso:
        return None
    try:
        return datetime.fromisoformat(local_iso).strftime("%H:%M")
    except ValueError:
        return None


def departure_confidence(dw: dict | None) -> str:
    """Map the authoritative departure engine output to the advisory vocabulary."""
    if not dw or not dw.get("recommendation"):
        return "insufficient_coverage"
    rec = dw["recommendation"]
    if rec.get("meaningful"):
        return "supported"
    if rec.get("best_offset_hours") == 0 and rec.get("leave_now_exposure_ug_h_m3") is not None:
        return "current_departure_is_lowest"
    if rec.get("leave_now_exposure_ug_h_m3") is None:
        return "insufficient_coverage"
    return "no_meaningful_difference"


def build_facts(result: dict, tolerance: float) -> AdvisoryFacts | None:
    fr, cr = result.get("fastest_route"), result.get("cleanest_route")
    if not fr or not cr:
        return None
    cmp = result.get("comparison") or {}
    ef, ec = cmp.get("fastest_exposure_ug_h_m3"), cmp.get("cleanest_exposure_ug_h_m3")
    if ef is None or ec is None or fr.get("duration_min", 0) <= 0 or cr.get("duration_min", 0) <= 0:
        return None
    coverage = min(float(fr.get("coverage_time_fraction") or 0.0), float(cr.get("coverage_time_fraction") or 0.0))
    dw = result.get("departure_windows")
    status = departure_confidence(dw)
    rec = (dw or {}).get("recommendation") or {}
    dep_time = _hhmm((rec.get("best_departure") or {}).get("local")) if status == "supported" else None
    dep_diff = rec.get("improvement_vs_now_percent") if status == "supported" else None
    if coverage < MIN_ADEQUATE_COVERAGE:
        dep_time, dep_diff = None, None
    env = ((result.get("source_metadata") or {}).get("environment") or {})
    return AdvisoryFacts(
        fastest_duration_min=round(float(fr["duration_min"]), 1),
        green_duration_min=round(float(cr["duration_min"]), 1),
        fastest_exposure=round(float(ef), 2),
        green_exposure=round(float(ec), 2),
        departure_recommendation=dep_time,
        departure_difference_percent=round(float(dep_diff), 1) if dep_diff is not None else None,
        departure_confidence_status=status,
        forecast_coverage=round(coverage, 3),
        source_timestamp=env.get("retrieved_at_max"),
        no_difference_tolerance_pct=round(tolerance * 100.0, 1),
        limitations=[
            "Modelled PM2.5 (Open-Meteo CAMS, ~45 km grid) with declared road-class multipliers; not a measurement.",
            "Travel times are modelled free-flow times, not live traffic.",
            "The exposure index is a comparative concentration-time estimate, not a dose or a health risk.",
        ],
    )


def advisory_for_result(result: dict, settings, language: str = "en", use_bedrock: bool = True) -> dict[str, Any]:
    language = language if language in LANGUAGES else "en"
    try:
        facts = build_facts(result, settings.uncertainty_tolerance)
    except ValueError as exc:  # inconsistent facts -> never send them to an LLM
        return {"explanation": None, "source": "unavailable", "language": language,
                "fallback_reason": f"facts_inconsistent: {exc}", "facts": None}
    if facts is None:
        text = ("Only the fastest route could be computed because no valid PM2.5 forecast covers this departure, "
                "so no exposure comparison or departure advice is given.")
        if language == "hinglish":
            text = ("Is departure ke liye koi valid PM2.5 forecast nahi hai, isliye sirf fastest route dikhaya gaya hai "
                    "aur koi exposure comparison ya departure sujhav nahi diya ja raha.")
        return {"explanation": text, "source": "deterministic_fallback", "language": language,
                "fallback_reason": "no_exposure_comparison", "facts": None, "model_id": None, "latency_ms": None}
    advisor = make_advisor(settings) if use_bedrock else None
    out = generate_advisory(facts, language, advisor) if advisor else deterministic_result(
        facts, language, "bedrock_not_configured" if use_bedrock else "requested_fallback")
    out["facts"] = facts.model_dump()
    out["grounding"] = ("Explains only the numbers above, computed by the route engine. It cannot change the "
                        "ranking, invent values or give medical advice.")
    return out
