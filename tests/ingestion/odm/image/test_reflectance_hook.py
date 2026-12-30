"""The reflectance-factor edit of the ODM layer image and its factor module."""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ingestion.odm.image import ihv_reflectance
from ingestion.odm.image.patch_odm import apply
from ingestion.odm.image.patch_reflectance import ANCHOR, EDIT, MARKER, TEXT

# The ODM 3.6.2 dn_to_reflectance, with radiance and irradiance as arguments.
STOCK = (
    "import math\n"
    "def dn_to_reflectance(photo, radiance, irradiance):\n"
    f"{ANCHOR}"
    "    reflectance[reflectance < 0.0] = 0.0\n"
    "    reflectance[reflectance > 1.0] = 1.0\n"
    "    return reflectance\n"
)
FACTORS = {
    "schema": 1,
    "flights": [
        {"flight": 0, "factors": {"G": 5.0, "R": 5.5, "RE": 4.5, "NIR": 4.0}},
        {"flight": 1, "factors": {"G": 6.0, "R": 6.5, "RE": 5.5, "NIR": 5.0}},
    ],
    "photos": {"DJI_20260101120000_0001_MS_G.TIF": 0, "DJI_20260101123000_0001_MS_NIR.TIF": 1},
}


@pytest.fixture
def factor_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write a factor file of two flights and point the module at it and at a stamp."""
    path = tmp_path / "odm-reflectance-factors.json"
    path.write_text(json.dumps(FACTORS))
    monkeypatch.setenv(ihv_reflectance.FACTORS_ENV, str(path))
    monkeypatch.setenv(ihv_reflectance.STAMP_ENV, str(tmp_path / "undistorted" / "stamp"))
    monkeypatch.setattr(ihv_reflectance, "_loaded", {})
    return path


def _patched(monkeypatch: pytest.MonkeyPatch):
    """Return the patched dn_to_reflectance, importing the factor module as ODM does."""
    import sys
    import types

    opendm = types.ModuleType("opendm")
    opendm.ihv_reflectance = ihv_reflectance  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "opendm", opendm)
    monkeypatch.setitem(sys.modules, "opendm.ihv_reflectance", ihv_reflectance)
    namespace: dict[str, object] = {}
    exec(apply(STOCK, EDIT), namespace)  # noqa: S102
    return namespace["dn_to_reflectance"]


def _photo(name: str, band: str) -> SimpleNamespace:
    return SimpleNamespace(filename=name, band_name=band)


def test_the_edit_scales_before_the_clip(factor_file: Path, monkeypatch) -> None:
    """Each photo gets the factor of its flight and band, and then ODM clips to 1."""
    function = _patched(monkeypatch)
    radiance = np.array([0.01, 0.1, 0.3], dtype="float32")
    green = function(_photo("DJI_20260101120000_0001_MS_G.TIF", "Green"), radiance, math.pi)
    nir = function(_photo("DJI_20260101123000_0001_MS_NIR.TIF", "NIR"), radiance, math.pi)
    assert green.tolist() == pytest.approx([0.05, 0.5, 1.0])
    assert nir.tolist() == pytest.approx([0.05, 0.5, 1.0])
    digest = hashlib.sha256(factor_file.read_bytes()).hexdigest()
    stamp = factor_file.parent / "undistorted" / "stamp"
    assert stamp.read_text().strip() == digest


def test_without_a_file_the_edit_keeps_stock_odm(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no factor file each factor is 1."""
    monkeypatch.delenv(ihv_reflectance.FACTORS_ENV, raising=False)
    function = _patched(monkeypatch)
    radiance = np.array([0.01, 0.4], dtype="float32")
    result = function(_photo("anything.TIF", "Red"), radiance, math.pi)
    assert result.tolist() == pytest.approx([0.01, 0.4])


def test_a_photo_or_band_without_a_factor_stops_odm(factor_file: Path) -> None:
    """A photo that the file does not name, or an RGB photo, raises."""
    with pytest.raises(ValueError, match="no reflectance factor"):
        ihv_reflectance.photo_factor(_photo("DJI_20260101130000_0001_MS_G.TIF", "Green"))
    with pytest.raises(ValueError, match="has band RGB"):
        ihv_reflectance.photo_factor(_photo("DJI_20260101120000_0001_MS_G.TIF", "RGB"))


def test_threads_of_one_process_stamp_the_factor_file_once(
    factor_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Undistort threads that take their first factor together each get it, with no race.

    OpenSfM undistorts in threads of one process. In the staged trial of December 24 two
    threads wrote the same temporary stamp file, and the second rename failed. Here each
    rename waits until four threads reach it, or for half a second.
    """
    real_replace = os.replace
    renames = threading.Barrier(4, timeout=0.5)

    def held_replace(source: str, target: str) -> None:
        try:
            renames.wait()
        except threading.BrokenBarrierError:
            pass
        real_replace(source, target)

    monkeypatch.setattr(ihv_reflectance.os, "replace", held_replace)
    start = threading.Barrier(4)
    errors: list[BaseException] = []
    factors: list[float] = []

    def take() -> None:
        start.wait()
        try:
            factors.append(
                ihv_reflectance.photo_factor(
                    _photo("DJI_20260101120000_0001_MS_G.TIF", "Green")
                )
            )
        except BaseException as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=take) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert factors == [5.0] * 4
    stamp = Path(os.environ[ihv_reflectance.STAMP_ENV])
    digest = hashlib.sha256(factor_file.read_bytes()).hexdigest()
    assert stamp.read_text().strip() == digest
    assert [p.name for p in stamp.parent.iterdir()] == [stamp.name]


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(schema=2),
        lambda r: r["flights"][0]["factors"].update(NIR=0.0),
        lambda r: r["photos"].update({"x.TIF": 7}),
    ],
)
def test_a_bad_factor_file_is_refused(tmp_path: Path, change) -> None:
    """Another schema, a factor that is not above 0, and a missing flight stop ODM."""
    record = json.loads(json.dumps(FACTORS))
    change(record)
    path = tmp_path / "factors.json"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        ihv_reflectance.load(str(path))


@pytest.mark.parametrize("count", [0, 2])
def test_the_anchor_must_occur_once(count: int) -> None:
    """A moved or repeated anchor means the source is not the ODM that we checked."""
    with pytest.raises(ValueError, match=f"found {count} times"):
        apply("x = 1\n" + ANCHOR * count, EDIT)


def test_a_second_run_is_refused() -> None:
    """The edit applies once."""
    with pytest.raises(ValueError, match="already holds"):
        apply(apply(STOCK, EDIT), EDIT)
    assert MARKER in TEXT
