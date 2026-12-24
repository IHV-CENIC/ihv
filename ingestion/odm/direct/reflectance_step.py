"""Render the reflectance step of a multispectral direct-ODM processor.

ODM ``--radiometric-calibration camera`` gives values in proportion to reflectance. Our panel
sets the absolute scale. After the home-shot step, the processor runs
``/opt/ihv-odm/panel_factors.py`` of the ``ihv-odm`` image. The script measures the panel in
the held home shots and writes ``odm-reflectance-factors.json``: the factors of each flight,
from its panel shots or the survey medians, and the flight of each photo. The processor then
exports the file to ODM, whose patched ``dn_to_reflectance`` multiplies each photo by the
factor of its flight before ODM blends the photos. So a map of one flight and a map of several
flights take the same path. The upload keeps the file with the ODM output, in node-local mode
and in claim mode.

The patched ODM writes the SHA-256 of the factor file to a stamp beside the undistorted
images. The processor stops with exit 93 before ODM when undistorted images of an earlier
attempt have no stamp or another one, and after ODM when the stamp is not there. ODM reuses
finished undistorted images, so without the check a workspace of an earlier image would give a
map without the factors.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from ingestion.odm.image import ihv_reflectance, panel_factors

SCRIPT = "/opt/ihv-odm/panel_factors.py"
STAMP_PATH = "opensfm/undistorted/ihv-reflectance-factors.sha256"
# ODM writes these flags when it has undistorted every photo, and then skips the work.
UNDISTORTED_FLAGS = (
    "opensfm/undistorted/nominal_done.txt",
    "opensfm/undistorted/primary_done.txt",
)
STAMP_EXIT = 93


def reflectance_applies(entry: Mapping[str, Any], *, require_metadata: bool) -> bool:
    """Return whether a processor applies the panel factors to its photos.

    The step needs the home-shot review, so it runs on the metadata preflight path. An
    orthophoto recovery reuses earlier undistorted images and keeps its own script.
    """

    return (
        require_metadata
        and entry.get("asset_class") == "drone_multispectral"
        and entry.get("odm_orthophoto_strategy") is None
    )


def factor_script(workdir: str) -> str:
    """Return bash that writes the factor file and exports it to each later ODM command.

    Args:
        workdir: ODM project folder after the home-shot step.

    Returns:
        Bash lines for the processor, before its first ODM command.
    """

    factors = shlex.quote(f"{workdir}/{panel_factors.FACTORS_NAME}")
    return (
        f"python3 {SCRIPT} {shlex.quote(workdir)}\n"
        f"export {ihv_reflectance.FACTORS_ENV}={factors}\n"
        f"export {ihv_reflectance.STAMP_ENV}={shlex.quote(f'{workdir}/{STAMP_PATH}')}\n"
        + _stamp_check(workdir, only_when_undistorted=True)
    )


def stamp_check(workdir: str) -> str:
    """Return bash that fails the processor unless ODM applied this factor file."""

    return _stamp_check(workdir, only_when_undistorted=False)


def _stamp_check(workdir: str, *, only_when_undistorted: bool) -> str:
    """Return bash that compares the stamp of the undistorted images with the factor file."""

    factors = shlex.quote(f"{workdir}/{panel_factors.FACTORS_NAME}")
    stamp = shlex.quote(f"{workdir}/{STAMP_PATH}")
    digest = f"$(sha256sum < {factors} | cut -d ' ' -f 1)"
    body = (
        f'if [ "$(cat {stamp} 2>/dev/null)" != "{digest}" ]; then\n'
        '  echo "undistorted images without the reflectance factors of'
        f' {panel_factors.FACTORS_NAME}: rerun from opensfm" >&2\n'
        f"  exit {STAMP_EXIT}\n"
        "fi\n"
    )
    if not only_when_undistorted:
        return body
    flags = " || ".join(
        f"[ -e {shlex.quote(f'{workdir}/{flag}')} ]" for flag in UNDISTORTED_FLAGS
    )
    indented = "".join(f"  {line}\n" for line in body.splitlines())
    return f"if {flags}; then\n{indented}fi\n"


__all__ = [
    "STAMP_EXIT",
    "factor_script",
    "reflectance_applies",
    "stamp_check",
]
