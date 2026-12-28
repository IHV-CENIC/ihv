"""Turn the heading of each photo in an ODM images.json by an offset and recompute its OPK.

The ``ihv-odm`` image installs this file as ``/opt/ihv-odm/heading_offset.py``. Run it after
the dataset stage:

    python3 heading_offset.py WORKSPACE/images.json OFFSET_DEGREES
    python3 heading_offset.py WORKSPACE/images.json WORKSPACE/odm_heading_check.json

The offset is the median of reconstructed minus tag heading. A number, from the catalog survey
or our review, turns each photo by the same offset. The heading check record of
``pose_gate.py`` gives the offset of each flight, so each photo takes the offset of the flight
that holds its capture time, or of the nearest flight. The capture time comes from the DJI name
stamp, else from ``utc_time``. The script keeps the tag database as ``images.tags.json`` and
stops if that file exists, so it cannot apply an offset twice. It also stops if a photo with a
heading does not get a new OPK, or a check of several flights cannot place a photo.
"""

from __future__ import annotations

import calendar
import json
import re
import shutil
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

STAMP = re.compile(r"DJI_(\d{14})_")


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


def apply_offset(path: Path, offset: float | Mapping[str, Any], photo_class: type[Any]) -> int:
    """Turn each photo heading of an ODM image database and recompute its OPK.

    Args:
        path: ``images.json`` of the ODM project.
        offset: Degrees added to each yaw, or the heading check record of ``pose_gate.py``,
            whose flights give each photo the offset of its flight.
        photo_class: ODM's ``ODM_Photo``, or a stand-in with ``compute_opk``.

    Returns:
        The number of photos that took the offset.

    Raises:
        SystemExit: If ``images.tags.json`` exists, a photo gets no new OPK, or a check record
            has no flights or cannot place a photo in one.
    """
    keep = path.with_name("images.tags.json")
    if keep.exists():
        raise SystemExit(f"{keep} exists, the offset was applied before")
    data = json.loads(path.read_text())
    offset_of = photo_offsets(offset, data)
    shutil.copy2(path, keep)
    changed = 0
    for record in data:
        if record.get("yaw") is None:
            continue
        photo: Photo = object.__new__(photo_class)
        photo.__dict__.update(record)
        photo.yaw = turned(photo.yaw, offset_of(record))
        before = (photo.omega, photo.phi, photo.kappa)
        photo.compute_opk()
        if (photo.omega, photo.phi, photo.kappa) == before:
            raise SystemExit(f"{record.get('filename')}: compute_opk gave no new OPK")
        record.update(yaw=photo.yaw, omega=photo.omega, phi=photo.phi, kappa=photo.kappa)
        changed += 1
    path.write_text(json.dumps(data))
    return changed


def photo_offsets(
    offset: float | Mapping[str, Any], photos: Sequence[Mapping[str, Any]]
) -> Callable[[Mapping[str, Any]], float]:
    """Return the function that gives the offset of each photo record.

    Args:
        offset: Degrees for every photo, or a heading check record with ``flights``.
        photos: Records of ``images.json``, which give the capture time of each flight end.

    Raises:
        SystemExit: If the check record has no flights, or a flight end has no capture time.
    """
    if not isinstance(offset, Mapping):
        degrees = float(offset)
        return lambda _record: degrees
    flights = list(offset.get("flights") or [])
    if not flights:
        raise SystemExit("the heading check record has no flights")
    if len(flights) == 1:
        degrees = float(flights[0]["offset"])
        return lambda _record: degrees
    by_name = {str(photo.get("filename")): photo for photo in photos}
    spans = [
        (
            _seconds(by_name.get(str(f["first"]), {"filename": f["first"]})),
            _seconds(by_name.get(str(f["last"]), {"filename": f["last"]})),
            float(f["offset"]),
        )
        for f in flights
    ]

    def offset_of(record: Mapping[str, Any]) -> float:
        """Return the offset of the flight that holds the capture time, or of the nearest."""
        at = _seconds(record)
        return min(spans, key=lambda span: max(span[0] - at, at - span[1], 0.0))[2]

    return offset_of


def _seconds(record: Mapping[str, Any]) -> float:
    """Return the capture time of a photo record: its DJI name stamp, else its utc_time.

    Raises:
        SystemExit: If the record has neither.
    """
    name = str(record.get("filename"))
    hit = STAMP.search(name)
    if hit:
        return float(calendar.timegm(time.strptime(hit.group(1), "%Y%m%d%H%M%S")))
    if record.get("utc_time") is not None:
        return float(record["utc_time"]) / 1000.0
    raise SystemExit(f"{name}: no capture time to find its flight")


def offset_argument(text: str) -> float | dict[str, Any]:
    """Return the offset of the command line: degrees, or the check record at a path."""
    try:
        return float(text)
    except ValueError:
        return dict(json.loads(Path(text).read_text()))


def _shown(offset: float | Mapping[str, Any]) -> str:
    """Return the offset for the log line: the degrees, or the degrees of each flight."""
    if not isinstance(offset, Mapping):
        return f"{offset:+.2f} degrees"
    flights = offset.get("flights") or []
    return "by flight " + ", ".join(
        f"{f['flight']}: {float(f['offset']):+.2f}" for f in flights
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Apply the offset of the command line with ODM's photo class and print the count."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        raise SystemExit("usage: heading_offset.py IMAGES_JSON OFFSET_DEGREES|CHECK_JSON")
    sys.path.insert(0, "/code")
    from opendm.photo import ODM_Photo

    path, offset = Path(args[0]), offset_argument(args[1])
    total = len(json.loads(path.read_text()))
    changed = apply_offset(path, offset, ODM_Photo)
    print(f"heading offset {_shown(offset)} on {changed} of {total} photos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
