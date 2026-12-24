"""Turn the heading of each photo in an ODM images.json by one offset and recompute its OPK.

The ``ihv-odm`` image installs this file as ``/opt/ihv-odm/heading_offset.py``. Run it after
the dataset stage:

    python3 heading_offset.py WORKSPACE/images.json OFFSET_DEGREES

The offset is the median of reconstructed minus tag heading, from the heading check of
``pose_gate.py`` or from the catalog survey. The script keeps the tag database as
``images.tags.json`` and stops if that file exists, so it cannot apply an offset twice. It also
stops if a photo with a heading does not get a new OPK.
"""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol


class Photo(Protocol):
    """The part of ODM's ``ODM_Photo`` that the offset uses."""

    yaw: float
    omega: float
    phi: float
    kappa: float

    def compute_opk(self) -> None:
        """Set omega, phi, and kappa from the position, yaw, pitch, and roll."""


def turned(yaw: float, offset: float) -> float:
    """Return a yaw in degrees turned by the offset, wrapped to -180 to 180."""
    return (float(yaw) + offset + 180.0) % 360.0 - 180.0


def apply_offset(path: Path, offset: float, photo_class: type[Any]) -> int:
    """Turn each photo heading of an ODM image database and recompute its OPK.

    Args:
        path: ``images.json`` of the ODM project.
        offset: Degrees added to each yaw.
        photo_class: ODM's ``ODM_Photo``, or a stand-in with ``compute_opk``.

    Returns:
        The number of photos that took the offset.

    Raises:
        SystemExit: If ``images.tags.json`` exists, or a photo gets no new OPK.
    """
    keep = path.with_name("images.tags.json")
    if keep.exists():
        raise SystemExit(f"{keep} exists, the offset was applied before")
    shutil.copy2(path, keep)
    data = json.loads(path.read_text())
    changed = 0
    for record in data:
        if record.get("yaw") is None:
            continue
        photo: Photo = object.__new__(photo_class)
        photo.__dict__.update(record)
        photo.yaw = turned(photo.yaw, offset)
        before = (photo.omega, photo.phi, photo.kappa)
        photo.compute_opk()
        if (photo.omega, photo.phi, photo.kappa) == before:
            raise SystemExit(f"{record.get('filename')}: compute_opk gave no new OPK")
        record.update(yaw=photo.yaw, omega=photo.omega, phi=photo.phi, kappa=photo.kappa)
        changed += 1
    path.write_text(json.dumps(data))
    return changed


def main(argv: Sequence[str] | None = None) -> int:
    """Apply the offset of the command line with ODM's photo class and print the count."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        raise SystemExit("usage: heading_offset.py IMAGES_JSON OFFSET_DEGREES")
    sys.path.insert(0, "/code")
    from opendm.photo import ODM_Photo

    path, offset = Path(args[0]), float(args[1])
    total = len(json.loads(path.read_text()))
    changed = apply_offset(path, offset, ODM_Photo)
    print(f"heading offset {offset:+.2f} degrees on {changed} of {total} photos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
