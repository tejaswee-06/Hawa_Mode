"""Structured, already-computed facts handed to the advisory layer. The LLM never computes any of these."""
from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

MIN_ADEQUATE_COVERAGE = 0.8


class AdvisoryFacts(BaseModel):
    fastest_duration_min: float = Field(gt=0)
    green_duration_min: float = Field(gt=0)
    fastest_exposure: float = Field(ge=0)
    green_exposure: float = Field(ge=0)
    exposure_unit: str = "ug.h/m3"
    exposure_difference_percent: float | None = Field(default=None, description="(fastest - green) / fastest * 100; positive = green lower")
    time_penalty_min: float | None = None
    departure_recommendation: str | None = Field(default=None, description="e.g. '17:30' - None when no recommendation is supported")
    departure_difference_percent: float | None = None
    departure_confidence_status: str | None = None
    forecast_coverage: float = Field(ge=0, le=1)
    source_timestamp: str | None = None
    no_difference_tolerance_pct: float = Field(default=1.0, ge=0)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "AdvisoryFacts":
        problems = []
        if self.fastest_exposure > 0:
            expected = (self.fastest_exposure - self.green_exposure) / self.fastest_exposure * 100.0
            if self.exposure_difference_percent is None:
                self.exposure_difference_percent = round(expected, 3)
            elif abs(expected - self.exposure_difference_percent) > 0.5:
                problems.append(f"exposure_difference_percent {self.exposure_difference_percent} disagrees with exposures (expected {expected:.2f})")
        elif self.exposure_difference_percent is None:
            problems.append("fastest_exposure is 0 so the percentage difference is undefined")
        penalty = self.green_duration_min - self.fastest_duration_min
        if self.time_penalty_min is None:
            self.time_penalty_min = round(penalty, 3)
        elif abs(penalty - self.time_penalty_min) > 0.1:
            problems.append(f"time_penalty_min {self.time_penalty_min} disagrees with durations (expected {penalty:.2f})")
        if self.departure_recommendation and self.forecast_coverage < MIN_ADEQUATE_COVERAGE:
            problems.append("a departure recommendation was supplied although forecast coverage is inadequate")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def coverage_adequate(self) -> bool:
        return self.forecast_coverage >= MIN_ADEQUATE_COVERAGE
