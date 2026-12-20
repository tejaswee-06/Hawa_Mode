from __future__ import annotations

import json

from .facts import AdvisoryFacts

SYSTEM_PROMPT = """You write a two-sentence explanation of route and departure results that were ALREADY computed by a deterministic engine.
Hard rules:
- Use ONLY numbers that appear in the JSON facts. Never calculate, estimate, round differently, or invent a number.
- Never change or question the ranking. Never say a route is guaranteed, safe, safer, healthier or clean.
- No medical statements or health advice. The metric is a modelled PM2.5 concentration-time exposure index, not a dose or a health risk.
- If departure_recommendation is null, do NOT recommend any departure time. Say the forecast is insufficient or shows no meaningful gain.
- If forecast_coverage is below 0.8, say coverage is limited.
- Output EXACTLY two sentences, at most 60 words in total.
- Respond with JSON only: {"explanation": "<two sentences>"}"""

LANG_INSTRUCTIONS = {
    "en": "Write in clear, simple English.",
    "hinglish": "Write in Hinglish: natural Hindi-English mix in Roman script (for example 'Yeh route ... se kam exposure dikhata hai'). Keep numbers exactly as given.",
}


def build_user_prompt(facts: AdvisoryFacts, language: str) -> str:
    payload = facts.model_dump(exclude={"limitations"})
    payload["limitations"] = facts.limitations[:4]
    payload["forecast_coverage_percent"] = round(facts.forecast_coverage * 100)
    return f"{LANG_INSTRUCTIONS.get(language, LANG_INSTRUCTIONS['en'])}\n\nFACTS (JSON):\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
