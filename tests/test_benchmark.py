"""Offline real-field regression checks. See data/benchmark/README.md for provenance."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from astropy.coordinates import SkyCoord
from astropy.wcs.utils import fit_wcs_from_points

from astroidentify import preprocess_image
from astroidentify.astrometry import describe_wcs
from astroidentify.config import DetectionConfig
from astroidentify.detection import detect_sources

ROOT = Path(__file__).resolve().parents[1] / "data" / "benchmark"
CASES = sorted(ROOT.glob("*/expected.json"))


def test_benchmark_inventory() -> None:
    assert len(CASES) >= 5
    assert {p.parent for p in CASES} == {p.parent for p in ROOT.glob("*/*.jpg")}


@pytest.mark.parametrize("path", CASES, ids=[p.parent.name for p in CASES])
def test_real_field(path: Path) -> None:
    expected = json.loads(path.read_text(encoding="utf-8"))
    image = path.parent / expected["image"]
    assert expected["source"] and expected["credit"] and expected["license"]
    assert hashlib.sha256(image.read_bytes()).hexdigest() == expected["sha256"]

    pre = preprocess_image(image)
    height, width = pre.image.data.shape[:2]
    assert (width, height) == (expected["width"], expected["height"])
    config = DetectionConfig(fwhm=expected.get("fwhm_px"))
    detection = detect_sources(pre, config)

    # Two crowded fields exercise candidate finding before the SNR cut.
    if "min_candidates" in expected:
        xy = detection.xy_flux(accepted_only=False)[:, :2]
        assert len(xy) >= expected["min_candidates"]
    else:
        xy = detection.xy_flux()[:, :2]
        assert len(xy) >= expected["min_stars_detected"]

    # Reject unrelated peaks even if the detector found thousands of them.
    stars = expected["landmarks"]
    pixels = np.array([[s["x"], s["y"]] for s in stars])
    distances = np.linalg.norm(pixels[:, None, :] - xy[None, :, :], axis=2)
    matches = distances.min(axis=1) <= 3
    indices = distances.argmin(axis=1)[matches]
    assert len(indices) >= 6 and len(indices) * 2 >= len(stars)
    assert len(np.unique(indices)) == len(indices)

    # The associations are supplied. Check real centroid geometry without a blind solver.
    sky = SkyCoord([s["ra_deg"] for s in stars], [s["dec_deg"] for s in stars], unit="deg")
    x, y = xy[indices].T
    wcs = fit_wcs_from_points((x, y), sky[matches], projection="TAN")
    geometry = describe_wcs(wcs, width, height)
    centre = SkyCoord(geometry.centre.ra_deg, geometry.centre.dec_deg, unit="deg")
    reference = SkyCoord(
        expected["approx_center_ra_deg"], expected["approx_center_dec_deg"], unit="deg"
    )
    assert centre.separation(reference).deg < expected["center_tolerance_deg"]
    assert geometry.pixel_scale_arcsec == pytest.approx(expected["pixel_scale_arcsec"], rel=0.03)
    assert geometry.parity == "normal"
