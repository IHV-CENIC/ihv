"""Check the reflectance-factor edit of the ODM layer image inside that image.

The image build runs this script after patch_reflectance.py, from /code so that opendm
imports. It stops the build when ``dn_to_reflectance`` without a factor file differs from the
stock formula, when a photo does not get the factor of its flight and band, when the clip to 1
does not follow the factor, when an unknown photo passes, when the stamp is not the SHA-256 of
the factor file, or when ``/opt/ihv-odm/panel_factors.py`` cannot find and measure a synthetic
panel.

Usage: cd /code && python3 reflectance_selftest.py
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from opendm import ihv_reflectance, multispectral

sys.path.insert(0, "/opt/ihv-odm")
panel_factors = importlib.import_module("panel_factors")

IRRADIANCE = 4000.0
FACTORS = (
    {"G": 5.0, "R": 5.5, "RE": 4.5, "NIR": 4.0},
    {"G": 6.0, "R": 6.5, "RE": 5.5, "NIR": 5.0},
)
PHOTOS = {"DJI_20260101120000_0001_MS_G.TIF": 0, "DJI_20260101123000_0001_MS_NIR.TIF": 1}


def photo(filename: str, band_name: str) -> SimpleNamespace:
    """Return a stand-in ODM photo with the methods that dn_to_reflectance calls."""

    return SimpleNamespace(
        filename=filename,
        band_name=band_name,
        camera_make="DJI",
        width=8,
        height=4,
        exposure_time=0.001,
        gain_adjustment=1.0,
        is_thermal=lambda: False,
        get_radiometric_calibration=lambda: (None, None, None),
        get_dark_level=lambda: 0.0,
        get_gain=lambda: 1.0,
        get_bit_depth_max=lambda: 65535.0,
        get_vignetting_center=lambda: (None, None),
        get_vignetting_polynomial=lambda: None,
        get_horizontal_irradiance=lambda: IRRADIANCE,
        get_sun_sensor=lambda: None,
    )


def image() -> np.ndarray:
    """Return digital numbers whose plain reflectance runs from about 0.002 to 0.5."""

    return np.linspace(100, 30000, 32, dtype="float32").reshape(4, 8, 1)


def plain(shot: SimpleNamespace) -> np.ndarray:
    """Return the stock ODM 3.6.2 reflectance of the test image, without our factor."""

    radiance = multispectral.dn_to_radiance(shot, image())
    return np.clip(radiance * math.pi / IRRADIANCE, 0.0, 1.0)


def check(name: str, ok: bool, detail: str) -> bool:
    """Print one result line and return whether it passed."""

    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return ok


def synthetic_panel() -> tuple[np.ndarray, np.ndarray]:
    """Return digital numbers and reflectance of a band frame with the marker over a panel."""

    marker = cv2.aruco.generateImageMarker(
        cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250), 63, 40
    )
    dn = np.full((300, 300), 20000, dtype="uint16")
    dn[100:140, 100:140] = np.where(marker > 0, 40000, 2000)
    reflectance = np.full(dn.shape, 0.05, dtype="float32")
    reflectance[140:200, 80:160] = 0.02
    return dn, reflectance


def main() -> int:
    """Run each check and return 1 when any check fails."""

    results = []
    green = photo("DJI_20260101120000_0001_MS_G.TIF", "Green")
    nir = photo("DJI_20260101123000_0001_MS_NIR.TIF", "NIR")
    os.environ.pop(ihv_reflectance.FACTORS_ENV, None)
    unset = multispectral.dn_to_reflectance(green, image(), use_sun_sensor=False)
    results.append(
        check(
            "stock without a file",
            np.array_equal(unset, plain(green)),
            f"largest value {float(unset.max()):.4f} equals the stock formula",
        )
    )
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "odm-reflectance-factors.json"
        record = {
            "schema": 1,
            "flights": [{"flight": i, "factors": f} for i, f in enumerate(FACTORS)],
            "photos": PHOTOS,
        }
        path.write_text(json.dumps(record))
        stamp = Path(temp) / "undistorted" / "ihv-reflectance-factors.sha256"
        os.environ[ihv_reflectance.FACTORS_ENV] = str(path)
        os.environ[ihv_reflectance.STAMP_ENV] = str(stamp)
        for shot, factor in ((green, FACTORS[0]["G"]), (nir, FACTORS[1]["NIR"])):
            scaled = multispectral.dn_to_reflectance(shot, image(), use_sun_sensor=False)
            expected = np.clip(
                multispectral.dn_to_radiance(shot, image()) * math.pi / IRRADIANCE * factor,
                0.0,
                1.0,
            )
            results.append(
                check(
                    f"factor of {shot.band_name}",
                    bool(np.allclose(scaled, expected, rtol=1e-6)),
                    f"{factor} on {shot.filename}, then the clip to 1 "
                    f"({int((expected >= 1.0).sum())} of {expected.size} pixels at 1)",
                )
            )
        try:
            multispectral.dn_to_reflectance(
                photo("DJI_20260101130000_0001_MS_G.TIF", "Green"), image()
            )
            refused = False
        except ValueError:
            refused = True
        results.append(check("unknown photo", refused, "a photo without a factor stops ODM"))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        written = stamp.read_text().strip() if stamp.is_file() else ""
        results.append(check("stamp", written == digest, f"stamp {written[:12]}"))
        os.environ.pop(ihv_reflectance.FACTORS_ENV)
        os.environ.pop(ihv_reflectance.STAMP_ENV)

    dn, reflectance = synthetic_panel()
    corners = panel_factors.find_marker(dn)
    spot = None if corners is None else panel_factors.panel_spot(reflectance, dn, corners)
    measured: float | None = None
    if spot is not None:
        measured = panel_factors.REFLECTANCE["NIR"] / spot["value"]
    results.append(
        check(
            "panel",
            measured is not None
            and abs(measured - panel_factors.REFLECTANCE["NIR"] / 0.02) < 1e-6,
            f"marker 63 found, panel factor {measured}",
        )
    )
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
