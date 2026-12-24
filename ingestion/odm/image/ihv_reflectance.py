"""Give each calibrated photo of ODM the reflectance factor of its flight.

The layer image installs this file as ``opendm/ihv_reflectance.py``, and
:mod:`patch_reflectance` makes ``opendm.multispectral.dn_to_reflectance`` multiply its result
by :func:`photo_factor` before ODM clips it to 0 to 1. So each photo of a map of one flight or
of several flights gets the factor of its own flight before ODM blends the photos.

``IHV_REFLECTANCE_FACTORS`` names the factor file of ``panel_factors.py``. Without it each
factor is 1, as in stock ODM. A photo or a band that the file lacks stops ODM.
``IHV_REFLECTANCE_STAMP`` names a file that gets the SHA-256 of the factor file at the first
factor of each process, written by one thread of it. The processor compares it with the factor
file, so undistorted images of an earlier attempt without these factors stop the run.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from typing import Any

FACTORS_ENV = "IHV_REFLECTANCE_FACTORS"
STAMP_ENV = "IHV_REFLECTANCE_STAMP"
BANDS = ("G", "R", "RE", "NIR")
# ODM band names of the M3M, as ODM_Photo reads them from Camera:BandName.
ODM_BAND_NAMES = {"Green": "G", "Red": "R", "RedEdge": "RE", "NIR": "NIR"}

_loaded: dict[str, dict[str, dict[str, float]]] = {}
# OpenSfM undistorts in threads of one process, so one thread loads the file and stamps it.
_load_lock = threading.Lock()


def load(path: str) -> tuple[dict[str, dict[str, float]], str]:
    """Return the factors of each photo of a factor file, and the SHA-256 of the file.

    Raises:
        ValueError: If the file is not schema 1, a flight lacks a positive factor of a band,
            or a photo names no flight of the file.
    """

    with open(path, "rb") as stream:
        raw = stream.read()
    record: dict[str, Any] = json.loads(raw)
    if record.get("schema") != 1:
        raise ValueError(f"{path} is not a schema 1 reflectance factor file")
    flights: dict[int, dict[str, float]] = {}
    for flight in record["flights"]:
        factors = {band: float(flight["factors"][band]) for band in BANDS}
        if not all(math.isfinite(value) and value > 0 for value in factors.values()):
            raise ValueError(
                f"flight {flight['flight']} of {path} has a factor that is not > 0"
            )
        flights[int(flight["flight"])] = factors
    photos = {}
    for name, index in record["photos"].items():
        if int(index) not in flights:
            raise ValueError(f"{name} names flight {index}, which {path} lacks")
        photos[str(name)] = flights[int(index)]
    return photos, hashlib.sha256(raw).hexdigest()


def photo_factor(photo: Any) -> float:
    """Return the factor of one ODM photo, or 1 when no factor file is set.

    Args:
        photo: ``ODM_Photo`` with ``filename`` and ``band_name``.

    Raises:
        ValueError: If the factor file has no factor for the photo or its band.
    """

    path = os.environ.get(FACTORS_ENV)
    if not path:
        return 1.0
    if path not in _loaded:
        with _load_lock:
            if path not in _loaded:
                photos, digest = load(path)
                _stamp(digest)
                _loaded[path] = photos
    factors = _loaded[path].get(photo.filename)
    if factors is None:
        raise ValueError(f"{photo.filename} has no reflectance factor in {path}")
    band = ODM_BAND_NAMES.get(photo.band_name, photo.band_name)
    if band not in factors:
        raise ValueError(f"{photo.filename} has band {photo.band_name}, which has no factor")
    return factors[band]


def _stamp(digest: str) -> None:
    """Write the SHA-256 of the factor file to the stamp file, if the Job names one."""

    stamp = os.environ.get(STAMP_ENV)
    if not stamp:
        return
    if os.path.isfile(stamp):
        with open(stamp, encoding="utf-8") as stream:
            if stream.read().strip() == digest:
                return
    os.makedirs(os.path.dirname(stamp) or ".", exist_ok=True)
    part = f"{stamp}.{os.getpid()}.{threading.get_ident()}"
    with open(part, "w", encoding="utf-8") as stream:
        stream.write(digest + "\n")
    os.replace(part, stamp)
