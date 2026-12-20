"""Deterministic, template-based explanation. Uses only supplied numbers; never invents a recommendation."""
from __future__ import annotations

from .facts import AdvisoryFacts

SUPPORTED_LANGUAGES = ("en", "hinglish")


def _fmt(x: float, nd: int = 1) -> str:
    return f"{abs(x):.{nd}f}"


def fallback_explanation(facts: AdvisoryFacts, language: str = "en") -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"unsupported language {language!r}; use one of {SUPPORTED_LANGUAGES}")
    hi = language == "hinglish"
    diff = facts.exposure_difference_percent or 0.0
    pen = facts.time_penalty_min or 0.0
    tol = facts.no_difference_tolerance_pct
    cov = round(facts.forecast_coverage * 100)
    pen_s = _fmt(pen)

    # ---- sentence 1: route comparison
    if abs(diff) < tol:
        s1 = (
            f"The lowest-exposure and fastest routes are within {_fmt(tol)}% of each other on the estimated exposure index, so no meaningful difference is shown, and the lowest-exposure route takes {pen_s} minutes longer."
            if not hi else
            f"Sabse kam exposure wale aur fastest route ka estimated exposure index {_fmt(tol)}% ke andar hi hai, isliye koi khaas fark nahi dikhta, aur lowest-exposure route mein {pen_s} minute zyada lagte hain."
        )
    else:
        word_en, word_hi = ("lower", "kam") if diff > 0 else ("higher", "zyada")
        s1 = (
            f"The lowest-exposure route has an estimated exposure index {_fmt(diff)}% {word_en} than the fastest route, with an additional {pen_s} minutes of travel time."
            if not hi else
            f"Sabse kam exposure wale route ka estimated exposure index fastest route se {_fmt(diff)}% {word_hi} hai, aur safar mein {pen_s} minute zyada lagte hain."
        )

    # ---- sentence 2: departure / coverage (never recommend without adequate coverage)
    if not facts.coverage_adequate:
        s2 = (
            f"Forecast coverage is only {cov}% of the route, so no departure recommendation is made."
            if not hi else
            f"Forecast route ke sirf {cov}% hisse ko cover karta hai, isliye koi departure sujhav nahi diya ja raha."
        )
    elif facts.departure_recommendation:
        dd = facts.departure_difference_percent
        gain_en = f", about {_fmt(dd)}% lower than leaving now," if dd is not None else ""
        gain_hi = f", abhi nikalne se lagbhag {_fmt(dd)}% kam," if dd is not None else ""
        s2 = (
            f"Among the evaluated windows, leaving at {facts.departure_recommendation}{gain_en} has the lowest modelled exposure, based on a forecast covering {cov}% of the route."
            if not hi else
            f"Evaluate kiye gaye windows mein {facts.departure_recommendation} par nikalna{gain_hi} sabse kam modelled exposure deta hai, jo route ke {cov}% hisse ko cover karne wale forecast par based hai."
        )
    elif facts.departure_confidence_status == "current_departure_is_lowest":
        s2 = (
            f"Among the evaluated windows, leaving now has the lowest modelled exposure, based on a forecast covering {cov}% of the route."
            if not hi else
            f"Evaluate kiye gaye windows mein abhi nikalna sabse kam modelled exposure deta hai, jo route ke {cov}% hisse ko cover karne wale forecast par based hai."
        )
    elif facts.departure_confidence_status == "no_meaningful_difference":
        s2 = (
            f"No evaluated departure window differs meaningfully from leaving now, based on a forecast covering {cov}% of the route."
            if not hi else
            f"Koi bhi evaluate ki gayi departure window abhi nikalne se khaas alag nahi hai, jo route ke {cov}% hisse ko cover karne wale forecast par based hai."
        )
    else:
        s2 = (
            f"The recommendation is based on the available forecast, which covers {cov}% of the route, and no better departure window was identified."
            if not hi else
            f"Yeh sujhav available forecast par based hai, jo route ke {cov}% hisse ko cover karta hai, aur koi behtar departure window nahi mili."
        )
    return f"{s1} {s2}"
