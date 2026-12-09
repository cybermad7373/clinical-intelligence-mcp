"""Validated statistics ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). No calculations are implemented
here; reference vectors arrive with the functional math engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Interval:
    """A confidence interval around a point estimate."""

    lower: float
    upper: float
    confidence_level: float = 0.95


@dataclass(frozen=True, slots=True)
class EffectEstimate:
    """A point estimate with its interval."""

    point: float
    interval: Interval


@dataclass(frozen=True, slots=True)
class ReferenceVector:
    """One published input/expected-output pair used to validate a formula."""

    name: str
    inputs: Sequence[float]
    expected: EffectEstimate | float


@runtime_checkable
class Disproportionality(Protocol):
    """PRR and ROR with confidence intervals."""

    def prr(
        self,
        exposed: int,
        total_exposed: int,
        comparator: int,
        total_comparator: int,
    ) -> EffectEstimate: ...

    def ror(
        self,
        exposed: int,
        total_exposed: int,
        comparator: int,
        total_comparator: int,
    ) -> EffectEstimate: ...


@runtime_checkable
class IntervalEstimator(Protocol):
    """Wilson score interval."""

    def wilson(self, successes: int, trials: int, confidence_level: float = 0.95) -> Interval: ...


@runtime_checkable
class ForecastModel(Protocol):
    """Poisson-Gamma enrolment forecast."""

    def poisson_gamma(
        self,
        history: Sequence[float],
        horizon: int,
    ) -> Sequence[Interval]: ...


@runtime_checkable
class MetaAnalysis(Protocol):
    """Pooled effect estimate across studies."""

    def pool(
        self,
        effects: Sequence[EffectEstimate],
        variances: Sequence[float],
    ) -> EffectEstimate: ...


@runtime_checkable
class SurvivalEstimator(Protocol):
    """Kaplan-Meier survival curve."""

    def kaplan_meier(
        self,
        times: Sequence[float],
        events: Sequence[bool],
    ) -> Sequence[EffectEstimate]: ...
