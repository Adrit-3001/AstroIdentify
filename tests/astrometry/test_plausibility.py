from __future__ import annotations

from dataclasses import replace

from astroidentify.astrometry.plausibility import check_plausibility, evaluate_plausibility
from astroidentify.astrometry.types import (
    MatchStatistics,
    PlateSolution,
    SkyPosition,
    WcsGeometry,
)
from astroidentify.config import AstrometryConfig


def _solution(
    *,
    pixel_scale_arcsec: float = 1.5,
    n_matched: int = 12,
    solver_log_odds: float | None = 120.0,
) -> PlateSolution:
    corners = {
        name: SkyPosition(0.0, 0.0)
        for name in ("top_left", "top_right", "bottom_right", "bottom_left")
    }
    geometry = WcsGeometry(
        centre=SkyPosition(210.0, -35.0),
        corners=corners,
        pixel_scale_arcsec=pixel_scale_arcsec,
        pixel_scale_x_arcsec=pixel_scale_arcsec,
        pixel_scale_y_arcsec=pixel_scale_arcsec,
        field_width_deg=0.1,
        field_height_deg=0.1,
        up_position_angle_deg=0.0,
        parity="normal",
    )
    stats = MatchStatistics(
        n_matched=n_matched,
        n_selected=20,
        match_fraction=n_matched / 20.0,
        median_residual_arcsec=0.2,
        rms_residual_arcsec=0.25,
        max_residual_arcsec=0.5,
        median_residual_px=0.15,
        rms_residual_px=0.18,
        solver_log_odds=solver_log_odds,
    )
    return PlateSolution(
        solved=True,
        status="solved",
        backend="astrometry.net",
        backend_version="0.93",
        mode="blind",
        constraints={},
        selection=None,
        attempts=(),
        solved_attempt=1,
        geometry=geometry,
        wcs=None,
        wcs_header=None,
        correspondences=(),
        match_statistics=stats,
        solver_report={},
        runtime_seconds=1.0,
        solver_log="",
    )


def test_scale_bounds_plausibility() -> None:
    cfg = AstrometryConfig(scale_low_arcsec=1.4, scale_high_arcsec=2.1, scale_tolerance=0.25)
    assert check_plausibility(_solution(pixel_scale_arcsec=1.7), cfg) == []
    assert check_plausibility(_solution(pixel_scale_arcsec=1.15), cfg) == []
    assert check_plausibility(_solution(pixel_scale_arcsec=2.6), cfg) == []

    reasons = check_plausibility(_solution(pixel_scale_arcsec=9.55), cfg)
    assert len(reasons) == 1 and '9.55"/px' in reasons[0]

    # When no scale bounds are configured, the scale check is skipped.
    no_bounds_cfg = AstrometryConfig()
    assert check_plausibility(_solution(pixel_scale_arcsec=9.55), no_bounds_cfg) == []


def test_min_matched_stars_and_log_odds() -> None:
    cfg = AstrometryConfig(min_matched_stars=10, min_solver_log_odds=50.0)
    assert check_plausibility(_solution(n_matched=10, solver_log_odds=50.0), cfg) == []

    low_stars = check_plausibility(_solution(n_matched=6, solver_log_odds=120.0), cfg)
    assert len(low_stars) == 1 and "only 6 stars matched (minimum 10)" in low_stars[0]

    low_odds = check_plausibility(_solution(n_matched=12, solver_log_odds=20.8), cfg)
    assert len(low_odds) == 1 and "log-odds 20.8 below minimum 50" in low_odds[0]

    # Optional log-odds check can be disabled or ignored when .match had no log_odds.
    assert (
        check_plausibility(
            _solution(n_matched=12, solver_log_odds=20.8),
            replace(cfg, min_solver_log_odds=None),
        )
        == []
    )
    report = evaluate_plausibility(_solution(n_matched=12, solver_log_odds=None), cfg)
    assert report.passed
