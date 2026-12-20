"""Validate an LLM explanation against the facts it was given. Anything unsupported => reject => deterministic fallback."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .facts import AdvisoryFacts

BANNED = [
    r"diagnos", r"medical", r"disease", r"asthma", r"cancer", r"\bcure", r"\bprevent", r"health risk", r"healthier",
    r"\bsafer\b", r"\bsafe\b", r"guarantee", r"absorbed", r"clean air", r"cleaner air", r"definitely", r"\bcertain(ly)?\b",
]
# Word boundaries: the noun "departure" (as in "no departure window differs") is not a recommendation.
RECOMMEND = re.compile(r"(\bleave\b|\bleaving\b|\bdepart\b|\bdeparting\b|nikal|best time|behtar samay|\bgo at\b|\bstart at\b)", re.I)
CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
ALLOWED_CONSTANTS = {6.0}  # the six-hour window


@dataclass
class ValidationResult:
    passed: bool
    checks: list[dict] = field(default_factory=list)
    explanation: str | None = None

    def fail_reasons(self) -> list[str]:
        return [c["name"] for c in self.checks if not c["passed"]]

    def to_dict(self) -> dict:
        return {"passed": self.passed, "checks": self.checks}


def parse_model_output(raw: str) -> str:
    """Accepts {"explanation": "..."} optionally wrapped in code fences. Raises ValueError if malformed."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"model output is not valid JSON: {exc.msg}") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("explanation"), str) or not obj["explanation"].strip():
        raise ValueError("model output JSON lacks a non-empty 'explanation' string")
    return obj["explanation"].strip()


def _allowed_numbers(f: AdvisoryFacts) -> set[float]:
    vals: list[float | None] = [
        f.fastest_duration_min, f.green_duration_min, f.fastest_exposure, f.green_exposure, f.exposure_difference_percent,
        f.time_penalty_min, f.departure_difference_percent, f.forecast_coverage * 100.0, f.forecast_coverage, f.no_difference_tolerance_pct,
    ]
    out = {abs(float(v)) for v in vals if v is not None}
    if f.departure_recommendation:
        out |= {float(n) for n in NUMBER.findall(f.departure_recommendation)}
    if f.source_timestamp:
        out |= {float(n) for n in NUMBER.findall(f.source_timestamp)}
    return out | ALLOWED_CONSTANTS


def _number_supported(token: str, allowed: set[float]) -> bool:
    decimals = len(token.split(".")[1]) if "." in token else 0
    n = float(token)
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return any(abs(a - n) <= tol for a in allowed)


def split_sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def validate_explanation(text: str, facts: AdvisoryFacts) -> ValidationResult:
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    sentences = split_sentences(text)
    add("two_sentences", len(sentences) == 2, f"found {len(sentences)}")
    add("length_limit", len(text) <= 480 and len(text.split()) <= 90, f"{len(text)} chars / {len(text.split())} words")

    allowed = _allowed_numbers(facts)
    unsupported = [t for t in NUMBER.findall(text) if not _number_supported(t, allowed)]
    add("numbers_grounded_in_facts", not unsupported, f"unsupported numbers: {unsupported}" if unsupported else "all numbers trace to supplied facts")

    hits = [p for p in BANNED if re.search(p, text, re.I)]
    add("no_medical_or_guarantee_claims", not hits, f"matched: {hits}" if hits else "")

    if facts.departure_recommendation is None or not facts.coverage_adequate:
        probe = text
        if facts.coverage_adequate and facts.departure_confidence_status in {"current_departure_is_lowest", "no_meaningful_difference"}:
            # "leaving now" is a grounded statement for these statuses; any other departure language is not
            probe = re.sub(r"leav(?:e|ing) now|abhi nikal(?:na|ne)?", "", text, flags=re.I)
        bad = bool(CLOCK.search(text)) or bool(RECOMMEND.search(probe))
        # allow explicit negation phrases such as "no departure recommendation"
        negated = re.search(r"no (departure )?recommendation|not (made|recommend)|koi (departure )?sujhav|no better departure|koi behtar", text, re.I)
        add("no_unsupported_recommendation", (not bad) or bool(negated), "recommendation language present without a supported recommendation" if bad and not negated else "")
    else:
        add("no_unsupported_recommendation", True, "")
    if not facts.coverage_adequate:
        mentions = re.search(r"coverage|cover|limited|insufficient|hisse", text, re.I)
        add("coverage_limitation_disclosed", bool(mentions), "")
    return ValidationResult(all(c["passed"] for c in checks), checks, text)
