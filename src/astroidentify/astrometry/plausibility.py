"""Plausibility checks for blind plate-solving results.

Rejects obviously spurious WCS solutions (implausible pixel scales relative to
configured camera bounds, too few matched stars, or weak solver log-odds) using
fixed, inspectable rules without ever peeking at object names, coordinates or
filenames.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from astroidentify.astrometry.types import PlateSolution
from astroidentify.config import AstrometryConfig


@dataclass(frozen=True)
class PlausibilityCheck:
    """Outcome of a single rule within :func:`evaluate_plausibility`."""

    name: str
    passed: bool
    measured: Any
    threshold: Any
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PlausibilityReport:
    """Structured plausibility verdict written into ``plate_solution.json``."""

    passed: bool
    reasons: tuple[str, ...]
    checks: tuple[PlausibilityCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reasons": list(self.reasons),
            "checks": [check.to_dict() for check in self.checks],
        }


def evaluate_plausibility(solution: PlateSolution, config: AstrometryConfig) -> PlausibilityReport:
    """Evaluate plausibility checks on ``solution`` against ``config`` thresholds."""
    checks: list[PlausibilityCheck] = []

    scale = solution.geometry.pixel_scale_arcsec if solution.geometry is not None else None
    bounds = config.scale_bounds
    if bounds is not None and scale is not None:
        low, high = bounds
        min_scale = low / (1.0 + config.scale_tolerance)
        max_scale = high * (1.0 + config.scale_tolerance)
        ok = min_scale <= scale <= max_scale
        reason = (
            None
            if ok
            else (
                f'solved at {scale:.2f}"/px, outside the configured '
                f'{low:g}-{high:g}"/px (allowed {min_scale:.2f}-{max_scale:.2f}"/px)'
            )
        )
        checks.append(
            PlausibilityCheck(
                name="scale",
                passed=ok,
                measured=scale,
                threshold={
                    "scale_low_arcsec": low,
                    "scale_high_arcsec": high,
                    "scale_tolerance": config.scale_tolerance,
                    "allowed_min_arcsec": min_scale,
                    "allowed_max_arcsec": max_scale,
                },
                reason=reason,
            )
        )
    else:
        checks.append(
            PlausibilityCheck(
                name="scale",
                passed=True,
                measured=scale,
                threshold=None,
            )
        )

    stats = solution.match_statistics
    n_matched = stats.n_matched if stats is not None else 0
    stars_ok = n_matched >= config.min_matched_stars
    checks.append(
        PlausibilityCheck(
            name="min_matched_stars",
            passed=stars_ok,
            measured=n_matched,
            threshold=config.min_matched_stars,
            reason=(
                None
                if stars_ok
                else f"only {n_matched} stars matched (minimum {config.min_matched_stars})"
            ),
        )
    )

    log_odds = stats.solver_log_odds if stats is not None else None
    min_log_odds = config.min_solver_log_odds
    if min_log_odds is not None and log_odds is not None:
        odds_ok = log_odds >= min_log_odds
        checks.append(
            PlausibilityCheck(
                name="min_solver_log_odds",
                passed=odds_ok,
                measured=log_odds,
                threshold=min_log_odds,
                reason=(
                    None
                    if odds_ok
                    else f"solver log-odds {log_odds:.1f} below minimum {min_log_odds:g}"
                ),
            )
        )
    else:
        checks.append(
            PlausibilityCheck(
                name="min_solver_log_odds",
                passed=True,
                measured=log_odds,
                threshold=min_log_odds,
            )
        )

    reasons = tuple(check.reason for check in checks if not check.passed and check.reason)
    return PlausibilityReport(
        passed=all(check.passed for check in checks),
        reasons=reasons,
        checks=tuple(checks),
    )


def check_plausibility(solution: PlateSolution, config: AstrometryConfig) -> list[str]:
    """Return human-readable failure reasons for ``solution`` (empty means plausible)."""
    return list(evaluate_plausibility(solution, config).reasons)
